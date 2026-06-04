import logging
import os
import zipfile
import shutil
import time
from logging.handlers import TimedRotatingFileHandler

# Log directories
LOG_DIR = "logs"
ARCHIVE_DIR = os.path.join(LOG_DIR, "archive")

os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(ARCHIVE_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, "app.log")


class ZipTimedRotatingFileHandler(TimedRotatingFileHandler):
    """
    Rotate logs daily, compress them, and move logs older than 30 days to archive.
    """

    def doRollover(self):
        super().doRollover()

        now = time.time()

        for filename in os.listdir(LOG_DIR):

            file_path = os.path.join(LOG_DIR, filename)

            # Skip archive folder
            if filename == "archive":
                continue

            # Compress rotated logs
            if filename.startswith("app.log.") and not filename.endswith(".zip"):

                zip_path = file_path + ".zip"

                try:
                    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
                        zipf.write(file_path, arcname=filename)

                    os.remove(file_path)

                except Exception as e:
                    logging.error(f"Error compressing log file {filename}: {e}")

            # Move zip files older than 30 days to archive
            if filename.endswith(".zip"):

                file_age = now - os.path.getmtime(file_path)

                if file_age > 30 * 24 * 60 * 60:  # 30 days

                    try:
                        shutil.move(file_path, os.path.join(ARCHIVE_DIR, filename))
                        logging.info(f"Archived log file: {filename}")

                    except Exception as e:
                        logging.error(f"Error archiving log file {filename}: {e}")


# Log format
formatter = logging.Formatter(
    "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

# Rotate daily
file_handler = ZipTimedRotatingFileHandler(
    LOG_FILE,
    when="midnight",
    interval=1,
    backupCount=30,  # keep 30 rotated logs
    encoding="utf-8"
)

file_handler.setFormatter(formatter)

# Console logs
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)

logging.basicConfig(
    level=logging.INFO,
    handlers=[file_handler, console_handler]
)

# Reduce noisy logs
logging.getLogger("watchfiles").setLevel(logging.ERROR)
logging.getLogger("watchfiles.main").setLevel(logging.ERROR)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str):
    return logging.getLogger(name)


