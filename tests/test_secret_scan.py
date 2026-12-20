from voice_agent.secret_scan import scan_text


def test_clean_config_is_clean():
    text = "policy:\n  failed_pin_lockout: 3\nkeyring_service: voice-agent\n"
    assert scan_text("config.yaml", text) == []


def test_placeholder_is_not_flagged():
    assert scan_text("a.py", 'api_key = "changeme"\n') == []


def test_github_token_is_flagged():
    token = "ghp_" + "a" * 36  # built at runtime so this file stays clean
    findings = scan_text("leak.txt", f"token: {token}\n")
    assert findings
    assert findings[0].kind == "github token"


def test_assigned_secret_is_flagged():
    line = 'api_key = "' + "abcd1234efgh" + '"\n'
    findings = scan_text("leak.py", line)
    assert findings
    assert findings[0].kind == "assigned secret"


def test_private_key_block_is_flagged():
    text = "-----BEGIN " + "RSA PRIVATE KEY-----\n"
    assert scan_text("k.pem", text)
