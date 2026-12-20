import json

from voice_agent.logging_setup import setup_logging


def test_json_file_logging_and_redaction(make_config, tmp_path):
    log_file = tmp_path / "agent.jsonl"
    config = make_config(
        {
            "logging": {
                "file": str(log_file),
                "audit_file": str(tmp_path / "audit.jsonl"),
                "level": "INFO",
                "console_format": "text",
            }
        }
    )
    logger = setup_logging(config)
    logger.info("hello", extra={"data": {"pin": "1234", "text": "ok"}})
    for handler in logger.handlers:
        handler.flush()

    record = json.loads(log_file.read_text(encoding="utf-8").splitlines()[-1])
    assert record["event"] == "hello"
    assert record["data"]["pin"] == "***redacted***"
    assert record["data"]["text"] == "ok"
