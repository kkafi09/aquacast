from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class ImporterSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    data_dir: Path = Path("/data")
    import_database_url: str = "postgresql://import_worker:import-pass@postgres:5432/mancing"

    airflow_url: str = "http://airflow:8080"
    airflow_api_user: str = ""
    airflow_api_password: str = ""

    operator_username: str = ""
    operator_password: str = ""
    operator_password_hash: str = ""
    operator_session_secret: str = ""
    operator_session_ttl_hours: int = 12
    operator_cookie_secure: bool = False

    max_upload_bytes: int = 250 * 1024 * 1024  # 250 MiB
    max_extract_bytes: int = 1_610_612_736  # 1.5 GiB
    temp_ttl_seconds: int = 3600
    dispatcher_enabled: bool = True
    dispatcher_poll_seconds: float = 5.0

    @property
    def auth_configured(self) -> bool:
        return bool(
            self.operator_username
            and (self.operator_password_hash or self.operator_password)
            and self.operator_session_secret
        )

    @property
    def download_dir(self) -> Path:
        return self.data_dir / "_download"

    @property
    def inbox_dir(self) -> Path:
        return self.data_dir / "_inbox"

    @property
    def tmp_dir(self) -> Path:
        return self.inbox_dir / "_tmp"


@lru_cache
def get_importer_settings() -> ImporterSettings:
    return ImporterSettings()
