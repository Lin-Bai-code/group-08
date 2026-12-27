"""Initialize empty collections, or explicitly reset a named database."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code/backend"))
from mongo_config import connect, parser, select_database
from data_model import seed_database

if __name__ == "__main__":
    cli = parser("生成模拟数据，已有数据默认保留")
    cli.add_argument("--reset", action="store_true")
    cli.add_argument("--confirm-db")
    cli.add_argument("--model-version", type=int, choices=(1, 2), default=1)
    args = cli.parse_args()
    with connect() as client:
        print(seed_database(select_database(client, args.db), args.reset, args.confirm_db, args.model_version))
