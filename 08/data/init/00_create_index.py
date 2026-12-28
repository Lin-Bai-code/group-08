"""Create and verify #1 indexes without dropping existing indexes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code/backend"))
from mongo_config import connect, parser, select_database
from indexes import ensure_indexes, verify_indexes

def create_indexes(client, db_name=None):
    return ensure_indexes(select_database(client, db_name))

if __name__ == "__main__":
    args = parser("创建三个业务索引").parse_args()
    with connect() as client:
        db = select_database(client, args.db)
        print(ensure_indexes(db))
        checks = verify_indexes(db)
        print(checks)
        if not all(checks.values()):
            raise SystemExit(1)
