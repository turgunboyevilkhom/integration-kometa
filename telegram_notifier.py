import logging
import asyncio
import aiohttp
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self):
        self.bot_token = Config.TELEGRAM_BOT_TOKEN
        self.chat_id = Config.TELEGRAM_CHAT_ID

    def send_message(self, message: str):
        """Send message to Telegram group using aiohttp (async wrapper for sync context)"""
        if not self.bot_token or not self.chat_id:
            logger.warning("Telegram bot not configured, skipping notification")
            return

        try:
            # Run async function in new event loop
            asyncio.run(self._send_async(message))
            logger.info("Successfully sent Telegram notification")
        except Exception as e:
            logger.error(f"Failed to send Telegram message: {str(e)}")

    async def _send_async(self, message: str):
        """Async function to send message using aiohttp"""
        # Split long messages into chunks (Telegram has 4096 char limit)
        max_length = 4000
        messages = []

        if len(message) <= max_length:
            messages = [message]
        else:
            # Split into chunks
            messages = [message[i:i+max_length] for i in range(0, len(message), max_length)]

        # Send each message
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"

        async with aiohttp.ClientSession() as session:
            for msg in messages:
                payload = {
                    "chat_id": self.chat_id,
                    "text": msg,
                    "parse_mode": "HTML"
                }

                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    response.raise_for_status()

    def notify_integration_error(self, doc_entry: int, doc_num: int, org_name: str, total: float, error_message: str):
        """Send notification about integration error"""
        from datetime import datetime

        message = f"❌ INTEGRATION FAILED\n\n"
        message += f"🏢 {org_name}\n"
        message += f"📋 Invoice #{doc_num}\n"
        message += f"💰 {total:,.2f} sum\n\n"
        message += f"⚠️ {error_message[:150]}\n\n"
        message += f"🕐 {datetime.now().strftime('%H:%M:%S')}\n"
        message += f"━━━━━━━━━━━━━━━━━━━━\n"
        message += f"🔄 Will retry automatically in 1 hour\n"
        message += f"🆔 DocEntry: {doc_entry}"
        self.send_message(message)

    def notify_integration_success(self, doc_entry: int, doc_num: int, org_name: str, total: float, item_count: int):
        """Send notification about successful integration"""
        from datetime import datetime

        message = f"✅ INVOICE INTEGRATED\n\n"
        message += f"🏢 {org_name}\n"
        message += f"📋 Invoice #{doc_num}\n"
        message += f"💰 {total:,.2f} sum\n"
        message += f"📦 {item_count} product{'s' if item_count != 1 else ''}\n\n"
        message += f"🕐 {datetime.now().strftime('%H:%M:%S')}\n"
        message += f"━━━━━━━━━━━━━━━━━━━━\n"
        message += f"✓ Sent to Mdokon\n"
        message += f"✓ SAP status updated\n"
        message += f"🆔 DocEntry: {doc_entry}"
        self.send_message(message)

    def notify_retry_success(self, doc_entry: int, doc_num: int, org_name: str, retry_count: int):
        """Send notification about successful retry"""
        from datetime import datetime

        message = f"✅ RETRY SUCCESSFUL\n\n"
        message += f"🏢 {org_name}\n"
        message += f"📋 Invoice #{doc_num}\n"
        message += f"🔄 Succeeded after {retry_count} attempt{'s' if retry_count != 1 else ''}\n\n"
        message += f"🕐 {datetime.now().strftime('%H:%M:%S')}\n"
        message += f"━━━━━━━━━━━━━━━━━━━━\n"
        message += f"✓ Now integrated in Mdokon\n"
        message += f"🆔 DocEntry: {doc_entry}"
        self.send_message(message)

    def notify_retry_failure(self, doc_entry: int, doc_num: int, retry_count: int, error_message: str):
        """Send notification about failed retry"""
        from datetime import datetime

        message = f"❌ RETRY FAILED\n\n"
        message += f"📋 Invoice #{doc_num}\n"
        message += f"🔄 Attempt #{retry_count} failed\n\n"
        message += f"⚠️ {error_message[:150]}\n\n"
        message += f"🕐 {datetime.now().strftime('%H:%M:%S')}\n"
        message += f"━━━━━━━━━━━━━━━━━━━━\n"
        message += f"🔄 Will retry again in 1 hour\n"
        message += f"🆔 DocEntry: {doc_entry}"
        self.send_message(message)

    def notify_batch_summary(self, successful: int, failed: int, total_amount: float = 0, processing_time: float = 0):
        """Send batch processing summary with enhanced details"""
        from datetime import datetime

        icon = "✅" if failed == 0 else "⚠️" if successful > 0 else "❌"
        total = successful + failed

        message = f"{icon} PROCESSING COMPLETE\n\n"

        if successful > 0:
            message += f"✅ {successful} invoice{'s' if successful != 1 else ''} integrated\n"
        if failed > 0:
            message += f"❌ {failed} invoice{'s' if failed != 1 else ''} failed\n"

        if total > 0:
            message += f"📊 Total: {total} invoice{'s' if total != 1 else ''}\n\n"

        if total_amount > 0:
            message += f"💰 Total amount: {total_amount:,.2f} sum\n"

        if processing_time > 0:
            message += f"⏱️ Processing time: {processing_time:.1f}s\n"

        message += f"🕐 {datetime.now().strftime('%H:%M:%S')}\n"
        message += f"━━━━━━━━━━━━━━━━━━━━\n"

        if failed > 0:
            message += f"🔄 Failed invoices will retry in 1 hour"
        elif successful > 0:
            message += f"✓ All invoices processed successfully"

        self.send_message(message)
