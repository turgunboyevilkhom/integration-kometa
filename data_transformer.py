import logging
from typing import List, Dict
from collections import defaultdict
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DataTransformer:
    @staticmethod
    def transform_to_mdokon_format(purchase_details: Dict) -> Dict:
        """
        Transform SAP purchase order details to Mdokon format.

        Takes the complete purchase order from GetPurchaseOrderDetails API
        and transforms it to the format expected by Mdokon.

        Args:
            purchase_details: Dict from GetPurchaseOrderDetails containing:
                - DocEntry, SupplierMDokonId, CardName, DocTotal
                - DocumentLines: list of items

        Returns:
            Dict formatted for Mdokon API
        """
        try:
            # Extract header information
            doc_entry = int(purchase_details.get('DocEntry') or 0)
            supplier_mdokon_id = int(purchase_details.get('SupplierMDokonId') or 0)
            card_name = purchase_details.get('CardName') or ''
            doc_total = float(purchase_details.get('DocTotal') or 0)

            # Transform document lines to product list
            product_list = []
            document_lines = purchase_details.get('DocumentLines', [])

            for line in document_lines:
                # Handle None values with proper defaults
                uom = int(line.get('UOM') or 0)
                u_id = line.get('U_ID')
                u_price = line.get('U_price')
                quantity = line.get('Quantity')
                price = line.get('Price')

                product = {
                    "sapProductId": int(u_id) if u_id is not None else 0,
                    "productName": line.get('Description') or '',
                    "productBarcode": line.get('ItemCode') or '',
                    "productUomId": uom,
                    "salePrice": str(int(float(u_price))) if u_price is not None else "0",
                    "quantity": float(quantity) if quantity is not None else 0.0,
                    "price": float(price) if price is not None else 0.0
                }
                product_list.append(product)

            # Build final payload
            payload = {
                "apiKey": Config.MDOKON_API_KEY,
                "DocEntry": doc_entry,
                "organizationName": card_name,
                "sapOrganizationId": supplier_mdokon_id,
                "totalAmount": doc_total,
                "productList": product_list
            }

            logger.info(f"Transformed data for DocEntry {doc_entry} with {len(product_list)} products")
            return payload

        except Exception as e:
            logger.error(f"Failed to transform data: {str(e)}")
            raise
