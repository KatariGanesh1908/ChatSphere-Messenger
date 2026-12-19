
import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
import re

# Email masking filter
class SensitiveDataFilter(logging.Filter):

    def filter(self, record):

        message = record.getMessage()

        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'

        masked_message = re.sub(
            email_pattern,
            "[REDACTED_EMAIL]",
            message
        )

        record.msg = masked_message
        record.args = ()

        return True

BASE_DIR = Path(__file__).resolve().parent

# Create logs folder automatically
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

# Create logger
logger = logging.getLogger("chatsphere")
logger.setLevel(logging.DEBUG)
logger.propagate = False

# Configure handlers only once
if not logger.handlers:

    # Common log format
    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %I:%M:%S %p"
    )

    # 1. Application log handler
    app_handler = TimedRotatingFileHandler(
        LOG_DIR / "application.log",
        when="midnight",
        interval=1,
        backupCount=7,
        encoding="utf-8",
        utc=False
    )

    app_handler.setLevel(logging.DEBUG)
    app_handler.setFormatter(formatter)

    # 2. Error log handler
    error_handler = TimedRotatingFileHandler(
        LOG_DIR / "errors.log",
        when="midnight",
        interval=1,
        backupCount=7,
        encoding="utf-8",
        utc=False
    )

    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)

    # Attach both handlers
    # Create sensitive data filter
    sensitive_filter = SensitiveDataFilter()
    
    # Attach filter to application handler
    app_handler.addFilter(sensitive_filter)

    # Attach filter to error handler
    error_handler.addFilter(sensitive_filter)

    # Attach both handlers
    logger.addHandler(app_handler)
    logger.addHandler(error_handler)

# Startup log
logger.info("ChatSphere logging system initialized")
