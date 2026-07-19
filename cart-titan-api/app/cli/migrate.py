from __future__ import annotations

from pathlib import Path
import os

from alembic import command
from alembic.config import Config


def main() -> None:
    config_path = _resolve_alembic_config_path()
    config = Config(str(config_path))
    command.upgrade(config, "head")


def _resolve_alembic_config_path() -> Path:
    cwd_config = Path(os.getcwd()) / "alembic.ini"
    if cwd_config.exists():
        return cwd_config
    app_root_config = Path("/app/alembic.ini")
    if app_root_config.exists():
        return app_root_config
    return Path(__file__).resolve().parents[2] / "alembic.ini"


if __name__ == "__main__":
    main()
