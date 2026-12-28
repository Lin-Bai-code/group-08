"""Import validated course data into an empty formal database."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code/backend"))
from mongo_config import connect, DEMO_DB, select_database
from backup_restore import import_database
import argparse
import json

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="只向空的 SocialAppDB 导入正式库备份")
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    with connect() as client:
        result = import_database(select_database(client, DEMO_DB), args.folder)
        print(json.dumps(result, ensure_ascii=False, indent=2))
