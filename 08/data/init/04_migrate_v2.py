"""Preflight by default. Stop writers before applying or rolling back."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code/backend"))
from mongo_config import connect, parser, select_database
from migration import migrate_database

if __name__ == "__main__":
    cli = parser("预检或执行 V2 升级，记录文件用于续跑和回退")
    cli.add_argument("--journal", type=Path)
    cli.add_argument("--apply", action="store_true")
    cli.add_argument("--confirm-db")
    cli.add_argument("--rollback", action="store_true")
    args = cli.parse_args()
    with connect() as client:
        print(json.dumps(migrate_database(select_database(client, args.db), args.journal,
              args.apply, args.confirm_db, args.rollback), ensure_ascii=False, indent=2))
