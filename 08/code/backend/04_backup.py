"""Export the demonstration database. Pause application writers first."""
from pathlib import Path
from mongo_config import connect, parser, select_database, require_target, DEMO_DB
from backup_restore import backup_database

if __name__ == "__main__":
    cli = parser("导出正式库 Extended JSON")
    cli.add_argument("--output", type=Path,
                     default=Path(__file__).resolve().parents[2] / "data" / "backup")
    args = cli.parse_args()
    require_target(args.db, DEMO_DB)
    with connect() as client:
        print(backup_database(select_database(client, args.db), args.output))
