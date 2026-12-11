"""Application settings loaded from the environment or a local .env file."""

from pydantic import AnyHttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration for the DeepSeek client and opt-in live tests."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: AnyHttpUrl = "https://api.deepseek.com"
    deepseek_model: str | None = None
    run_live_tests: bool = False

    @field_validator("deepseek_base_url")
    @classmethod
    def validate_model_endpoint(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        """Require HTTPS and avoid embedding secrets in a model URL."""
        if value.scheme != "https" or any(
            part is not None for part in (value.username, value.password, value.query, value.fragment)
        ):
            raise ValueError("DeepSeek base URL must use HTTPS without credentials, query or fragment")
        return value
