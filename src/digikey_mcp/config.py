import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

_PRODUCTION_BASE_URL = "https://api.digikey.com"
_SANDBOX_BASE_URL = "https://sandbox-api.digikey.com"


@dataclass(frozen=True)
class DigiKeyConfig:
    client_id: str
    client_secret: str
    env: str
    locale_site: str
    locale_language: str
    locale_currency: str

    @property
    def base_url(self) -> str:
        return _PRODUCTION_BASE_URL if self.env == "production" else _SANDBOX_BASE_URL

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    @classmethod
    def from_env(cls) -> "DigiKeyConfig":
        return cls(
            client_id=os.environ.get("DIGIKEY_CLIENT_ID", ""),
            client_secret=os.environ.get("DIGIKEY_CLIENT_SECRET", ""),
            env=os.environ.get("DIGIKEY_ENV", "sandbox").strip().lower(),
            locale_site=os.environ.get("DIGIKEY_LOCALE_SITE", "US"),
            locale_language=os.environ.get("DIGIKEY_LOCALE_LANGUAGE", "en"),
            locale_currency=os.environ.get("DIGIKEY_LOCALE_CURRENCY", "USD"),
        )
