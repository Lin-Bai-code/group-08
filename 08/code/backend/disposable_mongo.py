"""Own a disposable local mongod. Never accepts an external URI or data path."""
from contextlib import contextmanager
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError


@contextmanager
def disposable_mongo():
    with tempfile.TemporaryDirectory(prefix="group08-mongo-") as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        uri = f"mongodb://127.0.0.1:{port}/"
        server = subprocess.Popen([
            "mongod", "--dbpath", directory, "--bind_ip", "127.0.0.1",
            "--port", str(port), "--logpath", directory + "/mongod.log",
            "--wiredTigerCacheSizeGB", "0.25"])
        client = MongoClient(uri, serverSelectionTimeoutMS=500)
        try:
            for _ in range(40):
                if server.poll() is not None:
                    raise RuntimeError(Path(directory, "mongod.log").read_text()[-2000:])
                try:
                    if client.admin.command("serverStatus")["pid"] != server.pid:
                        raise RuntimeError("临时端口服务进程不匹配")
                    break
                except ServerSelectionTimeoutError:
                    time.sleep(0.2)
            else:
                raise TimeoutError("临时 MongoDB 未就绪")
            yield client, uri
        finally:
            client.close()
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
