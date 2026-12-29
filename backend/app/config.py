"""Settings, read from environment variables, or from the project's .env file when run locally."""

from pathlib import Path
from typing import Literal

from pydantic import PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    database_url: str = "postgresql+psycopg://clausetrace:clausetrace@localhost:5432/clausetrace"
    upload_dir: Path = Path("uploads")
    cookie_secure: bool = False  # set to true when the site is served over HTTPS
    # When set, people need this code to create an account. When empty, anyone can.
    signup_code: SecretStr = SecretStr("")
    llm_provider: Literal["gemini", "mistral"] = "gemini"
    llm_requests_per_minute: PositiveInt = 10
    # SecretStr prints as '**********', so a key cannot leak through a log or an error.
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"
    mistral_api_key: SecretStr = SecretStr("")
    mistral_model: str = "mistral-small-2603"


settings = Settings()
