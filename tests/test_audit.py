import json

from voice_agent.audit import AuditLog


def _lines(path):
    return path.read_text(encoding="utf-8").splitlines()


def test_chain_verifies(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    for index in range(3):
        audit.record("event", n=index)
    ok, message = AuditLog.verify(audit.path)
    assert ok, message
    assert "3 records" in message


def test_tampering_is_detected(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    audit.record("one", value=1)
    audit.record("two", value=2)
    lines = _lines(audit.path)
    record = json.loads(lines[1])
    record["data"]["value"] = 999  # edited after the fact
    lines[1] = json.dumps(record)
    audit.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, message = AuditLog.verify(audit.path)
    assert not ok
    assert "mismatch" in message


def test_removed_record_is_detected(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    for index in range(3):
        audit.record("event", n=index)
    lines = _lines(audit.path)
    audit.path.write_text(lines[0] + "\n" + lines[2] + "\n", encoding="utf-8")
    ok, message = AuditLog.verify(audit.path)
    assert not ok
    assert "broken chain" in message


def test_chain_continues_across_instances(tmp_path):
    AuditLog(tmp_path / "audit.jsonl").record("one")
    second = AuditLog(tmp_path / "audit.jsonl")
    second.record("two")
    ok, _ = AuditLog.verify(second.path)
    assert ok
    seqs = [json.loads(line)["seq"] for line in _lines(second.path)]
    assert seqs == [0, 1]


def test_stale_instance_resyncs_before_appending(tmp_path):
    # Two agents can run at once (CLI + daemon): the second must re-read the
    # tail under the lock instead of forking the chain.
    first = AuditLog(tmp_path / "audit.jsonl")
    first.record("one")
    second = AuditLog(tmp_path / "audit.jsonl")  # same tail as first
    first.record("two")  # first appends while second is still open
    second.record("three")  # second must notice and chain onto "two"
    ok, message = AuditLog.verify(second.path)
    assert ok, message
    seqs = [json.loads(line)["seq"] for line in _lines(second.path)]
    assert seqs == [0, 1, 2]


def test_secrets_are_redacted(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    audit.record("pin_check", pin="1234", text="hello")
    text = (tmp_path / "audit.jsonl").read_text(encoding="utf-8")
    assert "1234" not in text
    assert "hello" in text


def test_missing_log_verifies(tmp_path):
    ok, message = AuditLog.verify(tmp_path / "missing.jsonl")
    assert ok
    assert "no audit log" in message
