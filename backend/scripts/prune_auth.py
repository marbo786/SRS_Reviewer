"""Preview expired session/challenge cleanup; --apply deletes eligible records only."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app  # noqa: F401  (register models)
from app.core.database import SessionLocal
from app.services.retention import prune_auth_records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with SessionLocal() as db:
        print(json.dumps(prune_auth_records(db, apply=args.apply)))
