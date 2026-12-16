"""Logging configuration (spec §15.8) and exception hooks (spec §15.6).

Handlers: a rotating file at ``<data>/logs/imposter.log`` (1 MB × 3) and, with ``--debug``,
the console. Messages follow S5 and S8: no words, word IDs, hints, alternates, the active
round's category, player names, role assignments or the RNG seed.
"""

from __future__ import annotations

import logging
import logging.handlers
import sys
import threading
import traceback
from collections.abc import Callable
from pathlib import Path
from types import TracebackType

LOGGER_NAME = "imposter"
LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
LOG_FILE_BYTES = 1_000_000
LOG_FILE_COUNT = 3
_HANDLER_TAG = "_imposter_handler"


def configure_logging(data_dir: Path | None, *, debug: bool = False) -> Path | None:
    """Configure the ``imposter`` logger; safe to call more than once.

    Args:
        data_dir: The data directory (``logs/`` is created inside), or ``None`` for none.
        debug: DEBUG level and console output.

    Returns:
        The log file path, or ``None`` if no file handler could be created.
    """
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    for handler in list(logger.handlers):
        if getattr(handler, _HANDLER_TAG, False):
            logger.removeHandler(handler)
            handler.close()
    formatter = logging.Formatter(LOG_FORMAT)
    log_file: Path | None = None
    if data_dir is not None:
        try:
            (data_dir / "logs").mkdir(parents=True, exist_ok=True)
            log_file = data_dir / "logs" / "imposter.log"
            file_handler = logging.handlers.RotatingFileHandler(
                log_file, maxBytes=LOG_FILE_BYTES, backupCount=LOG_FILE_COUNT, encoding="utf-8"
            )
        except OSError:
            log_file = None
        else:
            _add(logger, file_handler, formatter)
    if debug:
        _add(logger, logging.StreamHandler(sys.stderr), formatter)
    return log_file


def _add(logger: logging.Logger, handler: logging.Handler, formatter: logging.Formatter) -> None:
    handler.setFormatter(formatter)
    setattr(handler, _HANDLER_TAG, True)
    logger.addHandler(handler)


def format_exception(
    exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None
) -> str:
    """A traceback without local variables; exception messages carry no secrets (S4)."""
    return "".join(traceback.format_exception(exc_type, exc, tb))


def install_exception_hooks(on_error: Callable[[str], None] | None = None) -> None:
    """Log uncaught exceptions from any thread and optionally notify the UI.

    Args:
        on_error: Called with the formatted traceback (the UI shows the error dialog).
    """
    logger = logging.getLogger(LOGGER_NAME)

    def handle(exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        details = format_exception(exc_type, exc, tb)
        logger.error("unhandled exception\n%s", details)
        if on_error is not None:
            on_error(details)

    def handle_thread(args: threading.ExceptHookArgs) -> None:
        if args.exc_value is not None:
            handle(args.exc_type, args.exc_value, args.exc_traceback)

    sys.excepthook = handle
    threading.excepthook = handle_thread
