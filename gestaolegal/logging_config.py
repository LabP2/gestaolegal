import logging
import os


class LastPartFilter(logging.Filter):
    def filter(self, record):
        record.name_last = record.name.rsplit(".", 1)[-1]
        return True


def setup_logging():
    log_format = (
        "[%(levelname)s] [%(asctime)s] [%(name_last)s@%(funcName)s]: %(message)s"
    )
    date_format = "%Y-%m-%d %H:%M:%S"

    root_logger = logging.getLogger()

    console_handler = logging.StreamHandler()

    env = os.environ.get("FLASK_ENV", "production")
    console_handler.setLevel(logging.DEBUG if env == "development" else logging.INFO)

    console_handler.setFormatter(logging.Formatter(log_format, datefmt=date_format))
    console_handler.addFilter(LastPartFilter())

    root_logger.setLevel(logging.DEBUG if env == "development" else logging.INFO)
    root_logger.addHandler(console_handler)
    setup_security_logging()


def setup_security_logging():
    """Canal restrito separado; logrotate usa rename/create (WatchedFileHandler)."""
    from logging.handlers import WatchedFileHandler
    from pathlib import Path
    directory = Path(os.environ.get("SECURITY_LOG_DIR", "instance/security"))
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / "upload-security.jsonl"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.close(fd)
    logger = logging.getLogger("upload_security")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not any(getattr(handler, 'baseFilename', None) == str(path.resolve()) for handler in logger.handlers):
        handler = WatchedFileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
