import json
import logging
from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from stellar_sdk import Keypair

logger = logging.getLogger("sepbox.config")

DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000,"
    "http://127.0.0.1:3000,"
    "http://localhost:3001,"
    "https://demo-wallet.stellar.org"
)
DEFAULT_SOROBAN_CONTRACT_ID = "CDZ6RWOXAOBBUWHH2PPRJ3USN7TD4S2JEY7LUOZIZEV34MMAAOTRZWSK"


def parse_cors_origins(raw: str) -> list[str]:
    cleaned = raw.strip()
    if not cleaned:
        return []
    if cleaned.startswith("["):
        parsed = json.loads(cleaned)
        return [str(item).strip() for item in parsed if str(item).strip()]
    return [item.strip() for item in cleaned.split(",") if item.strip()]


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://sepbox:sepbox@localhost:5432/sepbox"
    stellar_network_passphrase: str = "Test SDF Network ; September 2015"
    stellar_horizon_url: str = "https://horizon-testnet.stellar.org"
    stellar_rpc_url: str = "https://soroban-testnet.stellar.org"
    anchor_signing_seed: str = ""
    anchor_home_domain: str = "localhost:8000"
    jwt_secret: str = "sepbox-local-dev-jwt-secret-key-min-32-bytes"
    jwt_expiration_seconds: int = 86400
    sep10_challenge_timeout: int = 900
    sepbox_cors_origins: str = DEFAULT_CORS_ORIGINS
    soroban_contract_id: str = DEFAULT_SOROBAN_CONTRACT_ID

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("stellar_network_passphrase", mode="before")
    @classmethod
    def _default_network_passphrase(cls, value: object) -> str:
        if value is None:
            return "Test SDF Network ; September 2015"
        cleaned = str(value).strip()
        return cleaned or "Test SDF Network ; September 2015"

    @field_validator("soroban_contract_id", mode="before")
    @classmethod
    def _default_soroban_contract_id(cls, value: object) -> str:
        if value is None:
            return DEFAULT_SOROBAN_CONTRACT_ID
        cleaned = str(value).strip()
        return cleaned or DEFAULT_SOROBAN_CONTRACT_ID

    @property
    def cors_origins(self) -> list[str]:
        return parse_cors_origins(self.sepbox_cors_origins)


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_anchor_keypair() -> Keypair:
    settings = get_settings()
    if settings.anchor_signing_seed.strip():
        return Keypair.from_secret(settings.anchor_signing_seed.strip())

    ephemeral = Keypair.random()
    logger.warning(
        "ANCHOR_SIGNING_SEED not set; using ephemeral dev keypair %s",
        ephemeral.public_key,
    )
    return ephemeral