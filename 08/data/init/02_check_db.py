"""Read-only database verification; --baseline checks the initial data."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code/backend"))
from mongo_config import connect, parser, select_database
from checks import check_database

if __name__ == "__main__":
    cli = parser("只读核对数据和索引")
    cli.add_argument("--baseline", action="store_true")
    args = cli.parse_args()
    with connect() as client:
        result = check_database(select_database(client, args.db), args.baseline)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(0 if result["ok"] else 1)
