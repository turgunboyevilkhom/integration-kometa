import requests
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SAPB1Client:
    _instance = None
    _login_time = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(SAPB1Client, cls).__new__(cls)
            cls._instance.base_url = Config.SAP_BASE_URL
            cls._instance.session_id = None
            cls._instance.session = requests.Session()
            cls._instance.session.verify = False
            cls._login_time = None
        return cls._instance

    def ensure_logged_in(self) -> bool:
        """Ensure we have a valid session, login if needed"""
        now = datetime.now()

        # If never logged in or session expired (3.5 hours)
        if self.session_id is None or self._login_time is None:
            return self.login()

        # Check if session is about to expire (refresh after 3.5 hours)
        if now - self._login_time > timedelta(hours=3, minutes=30):
            logger.info("Session about to expire, refreshing...")
            return self.login()

        return True

    def login(self) -> bool:
        """Login to SAP B1 and obtain session ID"""
        try:
            login_url = f"{self.base_url}/Login"
            payload = {
                "CompanyDB": Config.SAP_COMPANY_DB,
                "Password": Config.SAP_PASSWORD,
                "UserName": Config.SAP_USERNAME
            }

            response = self.session.post(login_url, json=payload)
            response.raise_for_status()

            data = response.json()
            self.session_id = data.get('SessionId')
            self._login_time = datetime.now()
            logger.info(f"Successfully logged in to SAP B1. Session ID: {self.session_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to login to SAP B1: {str(e)}")
            return False

    def logout(self):
        """Logout from SAP B1"""
        try:
            if self.session_id:
                logout_url = f"{self.base_url}/Logout"
                self.session.post(logout_url)
                logger.info("Successfully logged out from SAP B1")
        except Exception as e:
            logger.error(f"Failed to logout: {str(e)}")

    def get_pending_invoices(self) -> List[Dict]:
        """Get all pending purchase invoices with proper pagination using OData nextLink"""
        if not self.ensure_logged_in():
            return []

        try:
            all_invoices = []
            url = f"{self.base_url}/PurchaseInvoices"
            params = {
                "$filter": "U_Integration eq 'No' and Cancelled eq 'tNO'",
                "$select": "DocEntry,DocNum"
            }

            page_num = 1
            while url:
                # Use params only for the first request
                response = self.session.get(url, params=params if page_num == 1 else None)
                response.raise_for_status()

                data = response.json()
                invoices = data.get('value', [])

                if invoices:
                    all_invoices.extend(invoices)
                    logger.info(f"Page {page_num}: Retrieved {len(invoices)} invoices")

                # Check for next page using OData nextLink
                next_link = data.get('odata.nextLink') or data.get('@odata.nextLink')
                if next_link:
                    # nextLink is relative, make it absolute
                    if next_link.startswith('/'):
                        url = f"{self.base_url.rsplit('/b1s/v2', 1)[0]}{next_link}"
                    elif not next_link.startswith('http'):
                        url = f"{self.base_url}/{next_link}"
                    else:
                        url = next_link
                    params = None  # Clear params for subsequent requests
                    page_num += 1
                else:
                    break

                # Safety check: if no more invoices, stop
                if not invoices:
                    break

            logger.info(f"Total pending invoices retrieved: {len(all_invoices)} across {page_num} page(s)")
            return all_invoices

        except Exception as e:
            logger.error(f"Failed to get pending invoices: {str(e)}")
            return []

    def get_purchase_order_details(self, doc_entry: int) -> Optional[Dict]:
        """
        Get complete purchase order details using GetPurchaseOrderDetails API.

        This endpoint returns header and line items with pagination support for DocumentLines.
        Uses OData nextLink to retrieve all lines across multiple pages if needed.

        Returns:
            Dict with structure:
            {
                "DocEntry": int,
                "SupplierMDokonId": int,
                "CardName": str,
                "DocTotal": float,
                "DocumentLines": [
                    {
                        "U_ID": str,
                        "Description": str,
                        "ItemCode": str,
                        "UOM": int,
                        "U_price": float,
                        "Quantity": float,
                        "Price": float
                    }
                ]
            }
        """
        if not self.ensure_logged_in():
            return None

        try:
            # Construct URL for the custom XSJS endpoint
            # base_url is like: https://su15-04.sb1.cloud/ServiceLayer/b1s/v2
            # we need: https://su15-04.sb1.cloud:4300/Kometa/app.xsjs/GetPurchaseOrderDetails
            url_parts = self.base_url.split('/ServiceLayer/')
            if len(url_parts) == 2:
                base = url_parts[0]  # https://su15-04.sb1.cloud
            else:
                base = self.base_url.rsplit('/b1s/v2', 1)[0]

            # Add port 4300 for XSJS endpoint
            url = f"{base}:4300/Kometa/app.xsjs/GetPurchaseOrderDetails"
            params = {"DocEntry": str(doc_entry)}

            # Use Basic Auth header
            import base64
            auth_string = "llc_res_sb102-su15_adm:heCad360SOp8"
            auth_bytes = auth_string.encode('ascii')
            base64_auth = base64.b64encode(auth_bytes).decode('ascii')

            headers = {
                'Authorization': f'Basic {base64_auth}',
                'Accept': 'application/json',
                'Content-Type': 'application/json'
            }

            # First request to get header and initial lines
            response = self.session.get(url, params=params, headers=headers, verify=False)
            response.raise_for_status()

            data = response.json()

            # Log the raw response to understand structure
            logger.info(f"First page response keys: {list(data.keys())}")

            # Check for nextLink at top level
            has_odata_nextlink = 'odata.nextLink' in data
            has_at_odata_nextlink = '@odata.nextLink' in data
            logger.info(f"Pagination indicators - odata.nextLink: {has_odata_nextlink}, @odata.nextLink: {has_at_odata_nextlink}")

            values = data.get('value', [])

            if not values:
                logger.warning(f"No purchase order details found for DocEntry: {doc_entry}")
                return None

            # The XSJS endpoint returns array of line items in 'value'
            # Each item in 'value' represents one DocumentLine with header info repeated
            # We need to extract header from first item and collect all DocumentLines
            first_item = values[0]

            # Debug: Log first item to see what fields we're getting
            logger.info(f"First item keys: {list(first_item.keys())}")

            # Check if DocumentLines is nested or flattened
            if 'DocumentLines' in first_item:
                # DocumentLines is nested inside the response
                logger.info(f"Response structure: Nested DocumentLines array")

                # Collect all DocumentLines from all items in the first page
                all_doc_lines = []
                for item in values:
                    doc_lines = item.get('DocumentLines', [])
                    all_doc_lines.extend(doc_lines)

                if all_doc_lines:
                    logger.info(f"First line sample keys: {list(all_doc_lines[0].keys())}")

                logger.info(f"First page: {len(values)} record(s) with {len(all_doc_lines)} total DocumentLines")

                # Build invoice data from nested structure
                invoice_data = {
                    'DocEntry': first_item.get('DocEntry'),
                    'SupplierMDokonId': first_item.get('SupplierMDokonId'),
                    'CardName': first_item.get('CardName'),
                    'DocTotal': first_item.get('DocTotal'),
                    'DocumentLines': all_doc_lines
                }
            else:
                # Flattened structure - each value item is a line
                logger.info(f"Response structure: Flattened rows")
                logger.info(f"First item sample data: DocEntry={first_item.get('DocEntry')}, "
                           f"CardName={first_item.get('CardName')}, "
                           f"U_ID={first_item.get('U_ID')}, "
                           f"ItemCode={first_item.get('ItemCode')}")

                # Build header data (same across all items)
                invoice_data = {
                    'DocEntry': first_item.get('DocEntry'),
                    'SupplierMDokonId': first_item.get('SupplierMDokonId'),
                    'CardName': first_item.get('CardName'),
                    'DocTotal': first_item.get('DocTotal'),
                    'DocumentLines': []
                }

                # Collect all document lines from first page
                for item in values:
                    line = {
                        'U_ID': item.get('U_ID'),
                        'Description': item.get('Description'),
                        'ItemCode': item.get('ItemCode'),
                        'UOM': item.get('UOM'),
                        'U_price': item.get('U_price'),
                        'Quantity': item.get('Quantity'),
                        'Price': item.get('Price')
                    }
                    invoice_data['DocumentLines'].append(line)

            # Log first page
            page_num = 1
            logger.info(f"Page {page_num}: Retrieved {len(values)} record(s) for DocEntry {doc_entry}")
            logger.info(f"Current total: {len(invoice_data['DocumentLines'])} lines")

            # Handle pagination
            # The backend may not return nextLink even when there's more data
            # So we'll manually paginate using $skip parameter
            has_nested_structure = 'DocumentLines' in first_item
            page_size = 20  # Backend default page size

            logger.info(f"Checking for more data using manual pagination with $skip...")

            # Safety limit to prevent infinite loops (max 100 pages = 2000 items with pageSize 20)
            max_pages = 100

            # Continue fetching pages until we get empty results
            while page_num < max_pages:
                page_num += 1
                skip = (page_num - 1) * page_size

                # Manually construct URL with $skip parameter
                next_url = f"{url}?DocEntry={doc_entry}&$skip={skip}"

                # Log every 10 pages for large datasets, otherwise every page
                if page_num % 10 == 0 or page_num <= 5:
                    logger.info(f"Fetching page {page_num} with $skip={skip}... (total so far: {len(invoice_data['DocumentLines'])} lines)")

                # Fetch next page with same headers
                response = self.session.get(next_url, headers=headers, verify=False)
                response.raise_for_status()

                data = response.json()
                values = data.get('value', [])

                # Stop if no more results
                if not values:
                    logger.info(f"Page {page_num} returned no values, pagination complete")
                    break

                lines_before = len(invoice_data['DocumentLines'])

                if has_nested_structure:
                    # Nested: DocumentLines is inside each value item
                    for item in values:
                        doc_lines = item.get('DocumentLines', [])
                        invoice_data['DocumentLines'].extend(doc_lines)
                else:
                    # Flattened: Each item in values is a document line with header repeated
                    for item in values:
                        line = {
                            'U_ID': item.get('U_ID'),
                            'Description': item.get('Description'),
                            'ItemCode': item.get('ItemCode'),
                            'UOM': item.get('UOM'),
                            'U_price': item.get('U_price'),
                            'Quantity': item.get('Quantity'),
                            'Price': item.get('Price')
                        }
                        invoice_data['DocumentLines'].append(line)

                lines_added = len(invoice_data['DocumentLines']) - lines_before

                if page_num % 10 == 0 or page_num <= 5:
                    logger.info(f"Page {page_num}: +{lines_added} lines (total: {len(invoice_data['DocumentLines'])})")

                # Stop if we got fewer results than expected (partial page = last page)
                if has_nested_structure:
                    # For nested, check if we got fewer items than page_size
                    if len(values) < page_size:
                        logger.info(f"Got {len(values)} records (< {page_size}), assuming last page")
                        break
                else:
                    # For flattened, check if we got fewer lines than page_size
                    if lines_added < page_size:
                        logger.info(f"Got {lines_added} lines (< {page_size}), assuming last page")
                        break

            if page_num >= max_pages:
                logger.warning(f"Reached maximum page limit ({max_pages}). There may be more data.")

            logger.info(f"✓ Pagination complete for DocEntry {doc_entry}: "
                       f"{len(invoice_data['DocumentLines'])} total lines across {page_num} page(s)")
            return invoice_data

        except Exception as e:
            logger.error(f"Failed to get purchase order details for DocEntry {doc_entry}: {str(e)}")
            return None

    def update_invoice_integration_status(self, doc_entry: int) -> bool:
        """Update invoice integration status to 'Yes'"""
        if not self.ensure_logged_in():
            return False

        try:
            url = f"{self.base_url}/PurchaseInvoices({doc_entry})"
            payload = {"U_Integration": "Yes"}

            response = self.session.patch(url, json=payload)
            response.raise_for_status()

            logger.info(f"Successfully updated integration status for DocEntry {doc_entry}")
            return True

        except Exception as e:
            logger.error(f"Failed to update integration status for DocEntry {doc_entry}: {str(e)}")
            return False
