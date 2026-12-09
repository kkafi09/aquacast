"""write backend/openapi.json without a database. usage: uv run python scripts/export_openapi.py"""

import json
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
os.environ.setdefault("DATABASE_URL", "postgresql://unused@localhost/unused")


def main() -> None:
    from app.main import app

    out = root / "openapi.json"
    out.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n")
    print(out)


main()
