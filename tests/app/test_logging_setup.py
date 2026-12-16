"""Logging configuration and exception hooks (spec §15.6, §15.8)."""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

import pytest

from imposter.app.logging_setup import LOGGER_NAME, configure_logging, install_exception_hooks


@pytest.fixture(autouse=True)
def _restore_logging_and_hooks():  # type: ignore[no-untyped-def]
    logger = logging.getLogger(LOGGER_NAME)
    handlers, level = list(logger.handlers), logger.level
    hooks = (sys.excepthook, threading.excepthook)
    yield
    for handler in list(logger.handlers):
        if handler not in handlers:
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(level)
    sys.excepthook, threading.excepthook = hooks


def test_file_handler_is_created_once(tmp_path: Path) -> None:
    path = configure_logging(tmp_path)
    configure_logging(tmp_path)
    assert path == tmp_path / "logs" / "imposter.log"
    logger = logging.getLogger(LOGGER_NAME)
    assert logger.level == logging.INFO
    assert sum(isinstance(h, logging.FileHandler) for h in logger.handlers) == 1
    logging.getLogger("imposter.test").info("hello")
    for handler in logger.handlers:
        handler.flush()
    assert "INFO    imposter.test: hello" in path.read_text(encoding="utf-8")


def test_debug_adds_console(tmp_path: Path) -> None:
    configure_logging(None, debug=True)
    logger = logging.getLogger(LOGGER_NAME)
    assert logger.level == logging.DEBUG
    assert any(type(h) is logging.StreamHandler for h in logger.handlers)


def test_unwritable_log_dir_is_tolerated(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert configure_logging(blocker) is None


def test_exception_hook_logs_and_notifies(caplog: pytest.LogCaptureFixture) -> None:
    seen: list[str] = []
    install_exception_hooks(seen.append)
    try:
        raise RuntimeError("boom")
    except RuntimeError as exc:
        with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
            sys.excepthook(type(exc), exc, exc.__traceback__)
    assert seen and "RuntimeError: boom" in seen[0]
    assert "unhandled exception" in caplog.text


def test_thread_exceptions_are_routed() -> None:
    seen: list[str] = []
    install_exception_hooks(seen.append)

    def fail() -> None:
        raise ValueError("in thread")

    worker = threading.Thread(target=fail)
    worker.start()
    worker.join()
    assert seen and "ValueError: in thread" in seen[0]
