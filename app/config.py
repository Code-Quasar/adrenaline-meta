from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    meta_app_id: str = Field(min_length=1)
    meta_app_secret: str = Field(min_length=1)
    meta_login_config_id: str = Field(min_length=1)
    meta_redirect_uri: str = Field(min_length=1)
    meta_verify_token: str = Field(min_length=1)
    meta_graph_api_version: str = Field(min_length=1)

    # Optional: no auto-reply when these are empty
    llm_api_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""


settings = Settings()
