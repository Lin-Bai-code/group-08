"""Linux local acceptance. Run the suite and CLIs against a disposable mongod."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[3]


def verify(uri, temp):
    env = dict(os.environ, MONGODB_URI=uri, MONGODB_DB="SocialAppDB")

    def run(*args, reject=False):
        result = subprocess.run([sys.executable, *args], cwd=ROOT, env=env,
                                text=True, capture_output=reject)
        if reject:
            if result.returncode == 0 or "正式库已有数据" not in result.stderr:
                raise RuntimeError("未按预期拒绝重复导入 " + result.stderr)
        else:
            result.check_returncode()

    run("-m", "unittest", "discover", "-s", "08/code/tests", "-v")
    # Both documented working directories must discover the same suite.
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                   cwd=ROOT / "08/code", env=env, check=True)
    init = "08/data/init/"
    backend = "08/code/backend/"
    backup = "08/data/backup/20261226T104244-4e14a1"
    run(init + "00_create_index.py")
    run(init + "03_import.py", backup)
    run(init + "03_import.py", backup, reject=True)
    run(init + "01_seed.py")
    run(init + "02_check_db.py", "--baseline")
    run(backend + "03_crud_aggregation.py")
    run(backend + "04_backup.py", "--output", temp / "export")
    folder, = (temp / "export").iterdir()
    run(backend + "05_restore.py", folder, "--replace", "--confirm-db", "SocialAppDB_Restore")
    run(backend + "01_mongodb_demo.py", "--db", "SocialAppDB_Restore")
    run(init + "02_check_db.py", "--db", "SocialAppDB_Restore", "--baseline")
    run(init + "01_seed.py", "--db", "SocialAppDB_Test", "--reset", "--confirm-db", "SocialAppDB_Test")
    run(init + "02_check_db.py", "--db", "SocialAppDB_Test", "--baseline")
    print("隔离测试、首次导入、重复导入保护、导出和恢复检查通过")


def demo(uri):
    sys.path[:0] = [str(ROOT / "08/code/backend"), str(ROOT / "08/code/tests")]
    from pymongo import MongoClient
    from data_model import seed_database
    from mongo_config import TEST_DB
    from demo_business import demonstrate
    with MongoClient(uri) as client:
        db = client[TEST_DB]
        seed_database(db, reset=True, confirmation=TEST_DB, model_version=2)
        demonstrate(db)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--demo", choices=("tags", "business"))
    args = cli.parse_args()
    sys.path.insert(0, str(ROOT / "08/code/backend"))
    from disposable_mongo import disposable_mongo
    with tempfile.TemporaryDirectory(prefix="group08-check-") as directory:
        with disposable_mongo() as (_, uri):
            if not args.demo:
                verify(uri, Path(directory))
            demo(uri)


if __name__ == "__main__":
    main()
