"""Restore only into the isolated restore database."""
import json
from pathlib import Path
from mongo_config import connect, parser, select_database, RESTORE_DB
from backup_restore import restore_database

if __name__ == "__main__":
    cli = parser("在隔离恢复库还原 Extended JSON")
    cli.set_defaults(db=RESTORE_DB)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--replace", action="store_true")
    cli.add_argument("--confirm-db")
    args = cli.parse_args()
    with connect() as client:
        print(json.dumps(restore_database(select_database(client, args.db),
            args.folder, args.replace, args.confirm_db), ensure_ascii=False, indent=2))
