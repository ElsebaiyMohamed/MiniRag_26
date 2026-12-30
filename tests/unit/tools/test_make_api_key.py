import hashlib
import re
import runpy
import secrets


def test_cli_prints_generated_key_and_sha256_digest(monkeypatch, capsys):
    api_key = "test-generated-api-key_123"
    monkeypatch.setattr(secrets, "token_urlsafe", lambda length: api_key)

    runpy.run_module("minirag.tools.make_api_key", run_name="__main__")

    output = capsys.readouterr().out.splitlines()
    expected_digest = hashlib.sha256(api_key.encode("utf-8")).hexdigest()

    assert output == [
        f"API key (store securely; show to clients once): {api_key}",
        f"SHA-256 hash (store in API_KEYS): {expected_digest}",
    ]
    assert re.fullmatch(r"[0-9a-f]{64}", output[1].rsplit(" ", 1)[1])


def test_cli_requests_32_bytes_of_url_safe_randomness(monkeypatch, capsys):
    calls = []

    def fake_token_urlsafe(length):
        calls.append(length)
        return "fixed-key"

    monkeypatch.setattr(secrets, "token_urlsafe", fake_token_urlsafe)

    runpy.run_module("minirag.tools.make_api_key", run_name="__main__")

    assert calls == [32]
    assert "fixed-key" in capsys.readouterr().out
