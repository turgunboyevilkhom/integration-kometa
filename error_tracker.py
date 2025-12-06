import json
import logging
from datetime import datetime
from typing import Dict, List
from pathlib import Path
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ErrorTracker:
    def __init__(self):
        self.error_file = Path(Config.ERROR_LOG_FILE)
        self._ensure_file_exists()

    def _ensure_file_exists(self):
        """Create error log file if it doesn't exist"""
        if not self.error_file.exists():
            self.error_file.write_text('[]')

    def _read_errors(self) -> List[Dict]:
        """Read errors from JSON file"""
        try:
            with open(self.error_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read error log: {str(e)}")
            return []

    def _write_errors(self, errors: List[Dict]):
        """Write errors to JSON file"""
        try:
            with open(self.error_file, 'w', encoding='utf-8') as f:
                json.dump(errors, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Failed to write error log: {str(e)}")

    def add_error(self, doc_entry: int, payload: Dict, error_message: str):
        """Add a failed integration to error log"""
        errors = self._read_errors()

        error_entry = {
            "doc_entry": doc_entry,
            "payload": payload,
            "error_message": error_message,
            "first_attempt": datetime.now().isoformat(),
            "last_attempt": datetime.now().isoformat(),
            "retry_count": 0
        }

        # Check if already exists
        existing_index = next(
            (i for i, e in enumerate(errors) if e['doc_entry'] == doc_entry),
            None
        )

        if existing_index is not None:
            # Update existing error
            errors[existing_index]['error_message'] = error_message
            errors[existing_index]['last_attempt'] = datetime.now().isoformat()
            errors[existing_index]['retry_count'] += 1
            logger.info(f"Updated error log for DocEntry {doc_entry}, retry count: {errors[existing_index]['retry_count']}")
        else:
            # Add new error
            errors.append(error_entry)
            logger.info(f"Added new error log for DocEntry {doc_entry}")

        self._write_errors(errors)

    def get_all_errors(self) -> List[Dict]:
        """Get all failed integrations"""
        return self._read_errors()

    def remove_error(self, doc_entry: int):
        """Remove an error after successful retry"""
        errors = self._read_errors()
        errors = [e for e in errors if e['doc_entry'] != doc_entry]
        self._write_errors(errors)
        logger.info(f"Removed error log for DocEntry {doc_entry}")

    def get_error_summary(self) -> str:
        """Get a summary of all errors for reporting"""
        errors = self._read_errors()

        if not errors:
            return "No errors in log"

        summary = f"Total errors: {len(errors)}\n\n"

        for error in errors:
            summary += f"DocEntry: {error['doc_entry']}\n"
            summary += f"Error: {error['error_message']}\n"
            summary += f"Retry count: {error['retry_count']}\n"
            summary += f"Last attempt: {error['last_attempt']}\n"
            summary += "-" * 40 + "\n"

        return summary
