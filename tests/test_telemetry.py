import json
import logging

from app.telemetry import JsonFormatter


def test_log_is_single_json_line():
    record = logging.LogRecord("shop", logging.INFO, "", 1, "created %s", ("a\nb",), None)
    line = JsonFormatter().format(record)
    assert len(line.splitlines()) == 1
    assert json.loads(line) == dict(logger="shop", level="INFO", message="created a\nb")
