"""Linux local acceptance. Run the suite and CLIs against a disposable mongod."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError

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


def main():
    with tempfile.TemporaryDirectory(prefix="group08-") as directory:
        temp = Path(directory)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        uri = f"mongodb://127.0.0.1:{port}/"
        with subprocess.Popen(["mongod", "--dbpath", directory, "--bind_ip", "127.0.0.1",
                               "--port", str(port), "--logpath", str(temp / "mongodb.log"),
                               "--wiredTigerCacheSizeGB", "0.25"]) as server:
            try:
                with MongoClient(uri, serverSelectionTimeoutMS=500) as client:
                    for _ in range(30):
                        if server.poll() is not None:
                            raise RuntimeError((temp / "mongodb.log").read_text()[-2000:])
                        try:
                            if client.admin.command("serverStatus")["pid"] != server.pid:
                                raise RuntimeError("端口上的服务不是本次临时实例")
                            break
                        except ServerSelectionTimeoutError:
                            time.sleep(0.2)
                    else:
                        raise TimeoutError("临时 MongoDB 未就绪")
                verify(uri, temp)
            finally:
                if server.poll() is None:
                    server.terminate()


if __name__ == "__main__":
    main()
