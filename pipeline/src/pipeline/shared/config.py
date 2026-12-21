from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    data_dir: Path = Path("data")
    database_url: str = "postgresql://pipeline_writer:writer-pass@localhost:5433/mancing"
    database_admin_url: str = "postgresql://postgres:change-me@localhost:5433/mancing"
    pipeline_writer_password: str = "writer-pass"
    dashboard_ro_password: str = "readonly-pass"
    import_worker_password: str = "import-pass"

    zenodo_record_id: int = 14982712
    keep_zip: bool = False

    spark_driver_memory: str = "1g"
    spark_local_cores: int = 2
    spark_shuffle_partitions: int = 16
    ml_threads: int = 2
    pipeline_jdbc_jar: str = "/opt/jars/postgresql.jar"

    # sumber nama berkas dan checksum pada record zenodo
    zenodo_api: str = "https://zenodo.org/api"

    @property
    def download_dir(self) -> Path:
        return self.data_dir / "_download"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def silver_dir(self) -> Path:
        return self.data_dir / "silver"

    @property
    def gold_dir(self) -> Path:
        return self.data_dir / "gold"

    @property
    def features_dir(self) -> Path:
        return self.data_dir / "features"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def inbox_dir(self) -> Path:
        return self.data_dir / "_inbox"

    @property
    def workspaces_dir(self) -> Path:
        return self.data_dir / "_workspaces"

    @property
    def locks_dir(self) -> Path:
        return self.data_dir / "_locks"


@lru_cache
def get_settings() -> Settings:
    return Settings()
