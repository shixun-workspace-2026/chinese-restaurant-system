import json
import logging
from datetime import UTC, datetime

_STANDARD_RECORD_FIELDS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)


class JsonLogFormatter(logging.Formatter):
    """Render concise single-line JSON records including structured extra fields."""

    def format(self, record: logging.LogRecord) -> str:
        raw_message = record.getMessage()
        try:
            parsed = json.loads(raw_message) if raw_message.startswith("{") else None
        except ValueError:
            parsed = None
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
        }
        if isinstance(parsed, dict):
            payload.update(parsed)
        else:
            payload["event"] = raw_message
        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_FIELDS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    """Ensure package loggers emit structured JSON without duplicating root handlers."""
    pkg_logger = logging.getLogger("restaurant")
    pkg_logger.setLevel(level)
    if not pkg_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        pkg_logger.addHandler(handler)
    pkg_logger.propagate = False
