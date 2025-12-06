import logging
import threading
import asyncio
import aiohttp
from telegram_notifier import TelegramNotifier
from integration_service import IntegrationService
from config import Config
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TelegramBotCommands:
    """
    Handles Telegram bot commands for manual control of the integration service.

    Supported commands:
    - /status - Get current service health status
    - /run - Manually trigger invoice processing
    - /retry - Manually trigger failed invoice retry
    - /errors - Show pending error queue
    - /help - Show available commands
    """

    def __init__(self, integration_service: IntegrationService):
        self.integration_service = integration_service
        self.telegram = TelegramNotifier()
        self.bot_token = Config.TELEGRAM_BOT_TOKEN
        self.last_update_id = 0
        self.running = False
        self.thread = None

    def start(self):
        """Start listening for bot commands in background thread"""
        if self.running:
            logger.warning("Bot command handler already running")
            return

        self.running = True
        self.thread = threading.Thread(target=self._poll_updates, daemon=True)
        self.thread.start()
        logger.info("Bot command handler started")

    def stop(self):
        """Stop listening for bot commands"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
        logger.info("Bot command handler stopped")

    def _poll_updates(self):
        """Poll Telegram for new messages (runs in background thread)"""
        while self.running:
            try:
                # Run async polling in event loop
                asyncio.run(self._poll_updates_async())
            except Exception as e:
                logger.error(f"Error in polling loop: {str(e)}")
                time.sleep(5)

    async def _poll_updates_async(self):
        """Async function to poll Telegram using aiohttp"""
        url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates"
        params = {
            "offset": self.last_update_id + 1,
            "timeout": 30,  # Long polling
            "allowed_updates": ["message"]
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=35)) as response:
                    response.raise_for_status()
                    data = await response.json()

                    if data.get("ok"):
                        updates = data.get("result", [])

                        for update in updates:
                            self.last_update_id = update["update_id"]
                            self._handle_update(update)

        except asyncio.TimeoutError:
            # Timeout is expected with long polling
            pass
        except Exception as e:
            logger.error(f"Error polling updates: {str(e)}")

    def _handle_update(self, update: dict):
        """Handle a single update from Telegram"""
        try:
            message = update.get("message", {})
            text = message.get("text", "")
            chat_id = message.get("chat", {}).get("id")

            # Only respond to configured chat
            if str(chat_id) != str(Config.TELEGRAM_CHAT_ID):
                return

            # Handle commands
            if text.startswith("/"):
                self._handle_command(text.strip())

        except Exception as e:
            logger.error(f"Error handling update: {str(e)}")

    def _handle_command(self, command: str):
        """Execute bot command"""
        logger.info(f"Received command: {command}")

        try:
            if command == "/status":
                self._cmd_status()
            elif command == "/run":
                self._cmd_run()
            elif command == "/retry":
                self._cmd_retry()
            elif command == "/errors":
                self._cmd_errors()
            elif command == "/help":
                self._cmd_help()
            else:
                self.telegram.send_message(
                    f"❓ Unknown command: {command}\n\n"
                    f"Use /help to see available commands"
                )
        except Exception as e:
            logger.error(f"Error executing command {command}: {str(e)}")
            self.telegram.send_message(f"❌ Error executing command:\n{str(e)}")

    def _cmd_status(self):
        """Handle /status command"""
        status_msg = self.integration_service.get_status()
        self.telegram.send_message(status_msg)

    def _cmd_run(self):
        """Handle /run command"""
        self.telegram.send_message("▶️ Starting manual invoice processing...")

        # Run in separate thread to avoid blocking
        def run_process():
            try:
                self.integration_service.process_pending_invoices()
                self.telegram.send_message("✅ Manual processing completed")
            except Exception as e:
                self.telegram.send_message(f"❌ Processing failed:\n{str(e)}")

        thread = threading.Thread(target=run_process, daemon=True)
        thread.start()

    def _cmd_retry(self):
        """Handle /retry command"""
        self.telegram.send_message("🔄 Starting manual retry of failed invoices...")

        # Run in separate thread to avoid blocking
        def run_retry():
            try:
                self.integration_service.retry_failed_integrations()
                self.telegram.send_message("✅ Manual retry completed")
            except Exception as e:
                self.telegram.send_message(f"❌ Retry failed:\n{str(e)}")

        thread = threading.Thread(target=run_retry, daemon=True)
        thread.start()

    def _cmd_errors(self):
        """Handle /errors command"""
        try:
            errors = self.integration_service.error_tracker.get_all_errors()

            if not errors:
                self.telegram.send_message("✅ No pending errors")
                return

            message = f"📋 PENDING ERRORS ({len(errors)})\n\n"

            # Show up to 10 most recent errors
            for i, error in enumerate(errors[:10], 1):
                doc_entry = error.get('doc_entry')
                retry_count = error.get('retry_count', 0)
                error_msg = error.get('error_message', 'Unknown error')
                last_attempt = error.get('last_attempt', '')

                message += f"{i}. DocEntry: {doc_entry}\n"
                message += f"   Retries: {retry_count}\n"
                message += f"   Error: {error_msg[:100]}\n"
                if last_attempt:
                    message += f"   Last: {last_attempt}\n"
                message += "\n"

            if len(errors) > 10:
                message += f"\n... and {len(errors) - 10} more errors"

            message += f"\nUse /retry to retry all failed invoices"

            self.telegram.send_message(message)

        except Exception as e:
            self.telegram.send_message(f"❌ Error fetching error queue:\n{str(e)}")

    def _cmd_help(self):
        """Handle /help command"""
        help_msg = """
📖 AVAILABLE COMMANDS

/status - Get service health status
  • Shows SAP/Mdokon connection status
  • Shows error queue size
  • Shows session information

/run - Manually process pending invoices
  • Triggers immediate invoice check
  • Processes all pending invoices
  • Same as scheduled 2-minute run

/retry - Manually retry failed invoices
  • Retries all invoices in error queue
  • Same as scheduled 1-hour retry

/errors - Show pending error queue
  • Lists up to 10 recent errors
  • Shows retry counts
  • Shows error messages

/help - Show this help message

━━━━━━━━━━━━━━━━━━━━
💡 TIP: The service runs automatically every 2 minutes. Use these commands for manual control when needed.
"""
        self.telegram.send_message(help_msg)
