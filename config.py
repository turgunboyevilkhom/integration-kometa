import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # SAP B1 Configuration
    SAP_BASE_URL = os.getenv('SAP_BASE_URL')
    SAP_COMPANY_DB = os.getenv('SAP_COMPANY_DB')
    SAP_USERNAME = os.getenv('SAP_USERNAME')
    SAP_PASSWORD = os.getenv('SAP_PASSWORD')

    # Mdokon Configuration
    MDOKON_API_URL = os.getenv('MDOKON_API_URL')
    MDOKON_API_KEY = os.getenv('MDOKON_API_KEY')

    # Telegram Configuration
    TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
    TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

    # Application Configuration
    CHECK_INTERVAL_MINUTES = int(os.getenv('CHECK_INTERVAL_MINUTES', 2))
    RETRY_INTERVAL_HOURS = int(os.getenv('RETRY_INTERVAL_HOURS', 1))
    ERROR_LOG_FILE = os.getenv('ERROR_LOG_FILE', 'errors.json')
