import logging
import asyncio
import aiohttp
from typing import Dict, Tuple
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MdokonClient:
    def __init__(self):
        self.api_url = Config.MDOKON_API_URL

    def send_document(self, payload: Dict) -> Tuple[bool, str]:
        """
        Send document to Mdokon API (sync wrapper for async call)
        Returns: (success: bool, message: str)
        """
        try:
            return asyncio.run(self._send_document_async(payload))
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Unexpected error while sending document to Mdokon: {error_msg}")
            return False, error_msg

    async def _send_document_async(self, payload: Dict) -> Tuple[bool, str]:
        """Async function to send document using aiohttp"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 200:
                        logger.info(f"Successfully sent document DocEntry {payload.get('DocEntry')} to Mdokon")
                        return True, "Success"
                    else:
                        text = await response.text()
                        error_msg = f"HTTP {response.status}: {text}"
                        logger.error(f"Failed to send document to Mdokon: {error_msg}")
                        return False, error_msg

        except asyncio.TimeoutError:
            error_msg = "Request timeout"
            logger.error(f"Timeout while sending document to Mdokon")
            return False, error_msg

        except aiohttp.ClientConnectionError:
            error_msg = "Connection error"
            logger.error(f"Connection error while sending document to Mdokon")
            return False, error_msg

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error in async send: {error_msg}")
            return False, error_msg
