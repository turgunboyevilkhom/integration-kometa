import logging
import time
from typing import List, Dict, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
from sap_client import SAPB1Client
from mdokon_client import MdokonClient
from data_transformer import DataTransformer
from error_tracker import ErrorTracker
from telegram_notifier import TelegramNotifier
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class IntegrationService:
    def __init__(self):
        self.sap_client = SAPB1Client()
        self.mdokon_client = MdokonClient()
        self.data_transformer = DataTransformer()
        self.error_tracker = ErrorTracker()
        self.telegram = TelegramNotifier()
        # Thread safety for counters
        self.lock = Lock()

    def _process_single_invoice(self, invoice: Dict) -> Tuple[bool, float]:
        """
        Process a single invoice (designed for parallel execution).

        Returns:
            Tuple of (success: bool, amount: float)
        """
        doc_entry = invoice.get('DocEntry')
        doc_num = invoice.get('DocNum')

        logger.info(f"Processing DocEntry: {doc_entry}, DocNum: {doc_num}")

        try:
            # Get complete purchase order details in one API call
            purchase_details = self.sap_client.get_purchase_order_details(doc_entry)
            if not purchase_details:
                logger.error(f"Failed to get purchase order details for DocEntry {doc_entry}")
                return False, 0.0

            # Extract data for notifications
            org_name = purchase_details.get('CardName', 'Unknown')
            doc_total = float(purchase_details.get('DocTotal', 0))

            # Transform SAP data to Mdokon format
            mdokon_payload = self.data_transformer.transform_to_mdokon_format(purchase_details)
            item_count = len(mdokon_payload.get('productList', []))

            # Send to Mdokon API
            success, error_msg = self.mdokon_client.send_document(mdokon_payload)

            if success:
                # Update SAP integration status to prevent reprocessing
                if self.sap_client.update_invoice_integration_status(doc_entry):
                    logger.info(f"✓ Successfully integrated DocEntry {doc_entry}")
                    self.telegram.notify_integration_success(
                        doc_entry, doc_num, org_name, doc_total, item_count
                    )
                    return True, doc_total
                else:
                    logger.warning(f"Sent to Mdokon but failed to update SAP status for DocEntry {doc_entry}")
                    return False, 0.0
            else:
                # Log error for automatic retry in 1 hour
                self.error_tracker.add_error(doc_entry, mdokon_payload, error_msg)
                self.telegram.notify_integration_error(
                    doc_entry, doc_num, org_name, doc_total, error_msg
                )
                return False, 0.0

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to process DocEntry {doc_entry}: {error_msg}")
            # Try to send notification with available info
            try:
                if 'purchase_details' in locals():
                    org_name = purchase_details.get('CardName', 'Unknown')
                    doc_total = float(purchase_details.get('DocTotal', 0))
                else:
                    org_name = 'Unknown'
                    doc_total = 0.0
                self.telegram.notify_integration_error(
                    doc_entry, doc_num, org_name, doc_total, error_msg
                )
            except:
                pass
            return False, 0.0

    def process_pending_invoices(self):
        """
        Main process to integrate pending invoices.

        Uses parallel processing with ThreadPoolExecutor to handle multiple invoices
        simultaneously, significantly reducing total processing time.
        """
        logger.info("=" * 60)
        logger.info("Starting pending invoice processing")
        logger.info("=" * 60)

        start_time = time.time()

        try:
            # Get all pending invoices using OData pagination
            pending_invoices = self.sap_client.get_pending_invoices()

            if not pending_invoices:
                logger.info("No pending invoices to process")
                return

            logger.info(f"Found {len(pending_invoices)} pending invoices")

            successful = 0
            failed = 0
            total_amount = 0.0

            # Process invoices in parallel using thread pool
            # Default: 5 concurrent workers for balanced performance
            max_workers = getattr(Config, 'MAX_WORKERS', 5)

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                # Submit all invoices for parallel processing
                future_to_invoice = {
                    executor.submit(self._process_single_invoice, invoice): invoice
                    for invoice in pending_invoices
                }

                # Collect results as they complete
                for future in as_completed(future_to_invoice):
                    invoice = future_to_invoice[future]
                    try:
                        success, amount = future.result()
                        with self.lock:
                            if success:
                                successful += 1
                                total_amount += amount
                            else:
                                failed += 1
                    except Exception as e:
                        logger.error(f"Unexpected error in thread for DocEntry {invoice.get('DocEntry')}: {str(e)}")
                        with self.lock:
                            failed += 1

            # Calculate processing time
            processing_time = time.time() - start_time

            # Log summary
            logger.info(f"Processing complete: {successful} successful, {failed} failed in {processing_time:.1f}s")
            if len(pending_invoices) > 1:
                logger.info(f"Average time per invoice: {processing_time/len(pending_invoices):.1f}s")

        except Exception as e:
            logger.error(f"Error in process_pending_invoices: {str(e)}")
            self.telegram.send_message(f"❌ CRITICAL ERROR\n\n{str(e)}")

    def retry_failed_integrations(self):
        """Retry all failed integrations from error log"""
        logger.info("=" * 60)
        logger.info("Starting failed integration retry")
        logger.info("=" * 60)

        errors = self.error_tracker.get_all_errors()

        if not errors:
            logger.info("No failed integrations to retry")
            return

        logger.info(f"Found {len(errors)} failed integrations to retry")

        try:
            successful = 0
            failed = 0

            for error_entry in errors:
                doc_entry = error_entry['doc_entry']
                payload = error_entry['payload']
                retry_count = error_entry['retry_count']

                # Extract info from payload
                doc_num = payload.get('DocEntry', doc_entry)  # Use DocEntry as fallback
                org_name = payload.get('organizationName', 'Unknown')

                logger.info(f"Retrying DocEntry: {doc_entry} (attempt #{retry_count + 1})")

                try:
                    # Retry sending to Mdokon
                    success, error_msg = self.mdokon_client.send_document(payload)

                    if success:
                        # Update SAP integration status
                        if self.sap_client.update_invoice_integration_status(doc_entry):
                            # Remove from error log
                            self.error_tracker.remove_error(doc_entry)
                            self.telegram.notify_retry_success(doc_entry, doc_num, org_name, retry_count + 1)
                            successful += 1
                            logger.info(f"✓ Retry successful for DocEntry {doc_entry}")
                        else:
                            logger.warning(f"Sent to Mdokon but failed to update SAP status for DocEntry {doc_entry}")
                            self.error_tracker.add_error(doc_entry, payload, "Failed to update SAP status")
                            self.telegram.notify_retry_failure(doc_entry, doc_num, retry_count + 1, "Failed to update SAP status")
                            failed += 1
                    else:
                        # Update error log with new attempt
                        self.error_tracker.add_error(doc_entry, payload, error_msg)
                        self.telegram.notify_retry_failure(doc_entry, doc_num, retry_count + 1, error_msg)
                        failed += 1

                except Exception as e:
                    error_msg = str(e)
                    logger.error(f"Failed to retry DocEntry {doc_entry}: {error_msg}")
                    self.error_tracker.add_error(doc_entry, payload, error_msg)
                    self.telegram.notify_retry_failure(doc_entry, doc_num, retry_count + 1, error_msg)
                    failed += 1

            logger.info(f"Retry complete: {successful} successful, {failed} failed")

            if successful > 0 or failed > 0:
                message = f"🔄 RETRY SUMMARY\n"
                message += f"━━━━━━━━━━━━━━━━━━━━\n"
                message += f"✓ Successful: {successful}\n"
                message += f"✗ Failed: {failed}\n"
                message += f"📊 Total: {successful + failed}\n"
                message += f"━━━━━━━━━━━━━━━━━━━━\n"
                if successful > 0:
                    message += f"✓ {successful} invoice(s) recovered\n"
                if failed > 0:
                    message += f"⚠️ {failed} invoice(s) still failing"
                self.telegram.send_message(message)

        except Exception as e:
            logger.error(f"Error in retry_failed_integrations: {str(e)}")

    def health_check(self) -> Dict[str, any]:
        """
        Check health of all connected systems.

        Returns:
            Dict with health status of SAP, Mdokon, and overall service
        """
        logger.info("Running health check...")

        health_status = {
            'timestamp': time.time(),
            'overall': 'healthy',
            'services': {}
        }

        # Check SAP B1 connection
        try:
            if self.sap_client.ensure_logged_in():
                # Try to fetch a single invoice to verify API is working
                test_url = f"{self.sap_client.base_url}/PurchaseInvoices"
                params = {"$top": "1"}
                response = self.sap_client.session.get(test_url, params=params)
                response.raise_for_status()

                health_status['services']['sap'] = {
                    'status': 'healthy',
                    'session_age_hours': (time.time() - self.sap_client._login_time.timestamp()) / 3600 if self.sap_client._login_time else 0,
                    'message': 'Connected and responding'
                }
            else:
                health_status['services']['sap'] = {
                    'status': 'unhealthy',
                    'message': 'Login failed'
                }
                health_status['overall'] = 'degraded'
        except Exception as e:
            health_status['services']['sap'] = {
                'status': 'unhealthy',
                'message': str(e)
            }
            health_status['overall'] = 'degraded'

        # Check Mdokon API connection
        try:
            # Simple connectivity check to Mdokon endpoint using aiohttp
            import asyncio
            import aiohttp

            async def check_mdokon():
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        self.mdokon_client.api_url.rsplit('/documents-in-sap', 1)[0],
                        timeout=aiohttp.ClientTimeout(total=5)
                    ) as response:
                        return response.status

            asyncio.run(check_mdokon())
            health_status['services']['mdokon'] = {
                'status': 'healthy',
                'message': 'Endpoint reachable'
            }
        except Exception as e:
            health_status['services']['mdokon'] = {
                'status': 'unhealthy',
                'message': str(e)
            }
            health_status['overall'] = 'degraded'

        # Check error queue
        try:
            errors = self.error_tracker.get_all_errors()
            health_status['error_queue'] = {
                'count': len(errors),
                'status': 'ok' if len(errors) < 10 else 'warning' if len(errors) < 50 else 'critical'
            }
            if len(errors) >= 50:
                health_status['overall'] = 'degraded'
        except Exception as e:
            health_status['error_queue'] = {
                'count': -1,
                'status': 'error',
                'message': str(e)
            }

        logger.info(f"Health check complete: {health_status['overall']}")
        return health_status

    def get_status(self) -> str:
        """
        Get current service status as formatted string.

        Returns:
            Formatted status message for display
        """
        from datetime import datetime

        health = self.health_check()

        status_msg = "📊 SERVICE STATUS\n\n"

        # Overall status
        if health['overall'] == 'healthy':
            status_msg += "✅ Overall: HEALTHY\n\n"
        else:
            status_msg += "⚠️ Overall: DEGRADED\n\n"

        # SAP status
        sap = health['services'].get('sap', {})
        if sap.get('status') == 'healthy':
            session_age = sap.get('session_age_hours', 0)
            status_msg += f"✅ SAP B1: Connected\n"
            status_msg += f"   Session: {session_age:.1f}h old\n\n"
        else:
            status_msg += f"❌ SAP B1: {sap.get('message', 'Unknown')}\n\n"

        # Mdokon status
        mdokon = health['services'].get('mdokon', {})
        if mdokon.get('status') == 'healthy':
            status_msg += f"✅ Mdokon: Connected\n\n"
        else:
            status_msg += f"❌ Mdokon: {mdokon.get('message', 'Unknown')}\n\n"

        # Error queue
        error_queue = health.get('error_queue', {})
        count = error_queue.get('count', 0)
        if count == 0:
            status_msg += f"✅ Error Queue: Empty\n"
        elif count < 10:
            status_msg += f"⚠️ Error Queue: {count} pending\n"
        else:
            status_msg += f"❌ Error Queue: {count} pending (critical)\n"

        status_msg += f"\n🕐 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        return status_msg
