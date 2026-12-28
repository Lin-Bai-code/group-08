"""Rehearse V1 restore, V2 upgrade, rollback and backup in an owned temporary server."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from backup_restore import restore_database, snapshot, backup_database
from checks import check_database
from disposable_mongo import disposable_mongo
from migration import migrate_database
from indexes import text_indexes


def rehearse(folder):
    with tempfile.TemporaryDirectory(prefix="group08-rehearsal-") as directory:
        with disposable_mongo() as (client, _):
            db = client["SocialAppDB_Restore"]
            restore_database(db, folder)
            before = snapshot(db)
            original_indexes = text_indexes(db)
            journal = Path(directory) / "migration.json"
            preview = migrate_database(db)
            if snapshot(db) != before:
                raise RuntimeError("预检修改了文档")
            upgrade = migrate_database(db, journal, True, db.name)
            upgraded = snapshot(db)
            if not check_database(db, True)["ok"]:
                raise RuntimeError("升级基准失败")
            if migrate_database(db, journal, True, db.name)["changed"] != 0:
                raise RuntimeError("升级不幂等")
            rollback = migrate_database(db, journal, True, db.name, rollback=True)
            if snapshot(db) != before or text_indexes(db) != original_indexes:
                raise RuntimeError("回退不能原样恢复文档与文本索引")
            migrate_database(db, journal, True, db.name)
            if snapshot(db) != upgraded:
                raise RuntimeError("再次升级结果不同")
            exported = backup_database(db, Path(directory) / "backup")
            restore_database(db, exported, True, db.name)
            if snapshot(db) != upgraded:
                raise RuntimeError("V2 备份往返不同")
            return {"preview": preview, "upgrade": upgrade, "rollback": rollback,
                    "idempotent": True, "exact_rollback": True, "v2_roundtrip": True,
                    "validation": check_database(db, True)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    print(json.dumps(rehearse(args.folder), ensure_ascii=False, indent=2))
