from digikey_mcp.config import DigiKeyConfig


def make_config(env: str) -> DigiKeyConfig:
    return DigiKeyConfig(
        client_id="id",
        client_secret="secret",
        env=env,
        locale_site="US",
        locale_language="en",
        locale_currency="USD",
    )


def test_defaults_to_production(monkeypatch):
    """Sandbox 403s on product endpoints for client_credentials tokens, so the
    unset-env default must be production, not sandbox."""
    monkeypatch.delenv("DIGIKEY_ENV", raising=False)
    config = DigiKeyConfig.from_env()
    assert config.env == "production"
    assert config.base_url == "https://api.digikey.com"


def test_sandbox_env_selects_sandbox_url():
    assert make_config("sandbox").base_url == "https://sandbox-api.digikey.com"


def test_unrecognized_env_falls_back_to_production():
    assert make_config("staging").base_url == "https://api.digikey.com"
