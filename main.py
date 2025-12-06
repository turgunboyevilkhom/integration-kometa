import logging
import schedule
import time
import warnings
from integration_service import IntegrationService
from bot_commands import TelegramBotCommands
from config import Config

# Suppress SSL warnings
warnings.filterwarnings('ignore', message='Unverified HTTPS request')

# Configure logging with file rotation
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('integration.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)


def main():
    logger.info("=" * 80)
    logger.info("SAP B1 to Mdokon Integration Service Starting")
    logger.info("=" * 80)
    logger.info(f"Check interval: Every {Config.CHECK_INTERVAL_MINUTES} minutes")
    logger.info(f"Retry interval: Every {Config.RETRY_INTERVAL_HOURS} hour(s)")
    logger.info(f"Parallel workers: {getattr(Config, 'MAX_WORKERS', 5)}")
    logger.info("=" * 80)

    # Create integration service
    service = IntegrationService()

    # Start bot command handler for manual control
    bot_handler = TelegramBotCommands(service)
    bot_handler.start()
    logger.info("Telegram bot command handler enabled")
    logger.info("Available commands: /status, /run, /retry, /errors, /help")

    # Schedule automated tasks
    schedule.every(Config.CHECK_INTERVAL_MINUTES).minutes.do(service.process_pending_invoices)
    schedule.every(Config.RETRY_INTERVAL_HOURS).hours.do(service.retry_failed_integrations)

    # Run immediately on startup
    logger.info("Running initial integration check...")
    try:
        service.process_pending_invoices()
    except Exception as e:
        logger.error(f"Error in initial run: {str(e)}")

    # Main loop
    logger.info("Entering main scheduler loop...")
    try:
        while True:
            try:
                schedule.run_pending()
                time.sleep(10)  # Check every 10 seconds
            except KeyboardInterrupt:
                logger.info("Received shutdown signal, exiting...")
                break
            except Exception as e:
                logger.error(f"Error in main loop: {str(e)}")
                time.sleep(60)  # Wait a bit before continuing
    finally:
        # Cleanup
        bot_handler.stop()
        logger.info("Service stopped")


if __name__ == "__main__":
    main()
