"""Canonical Extended JSON backup with checksums and isolated restore."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from bson import ObjectId, json_util
from indexes import ensure_indexes
from mongo_config import DEMO_DB, RESTORE_DB, require_target, validate_database, DATABASES
from checks import check_database

COLLECTIONS = ("users", "posts")
OPTIONS = json_util.CANONICAL_JSON_OPTIONS

def canonical(documents):
    return json_util.dumps(documents, json_options=OPTIONS,
                           ensure_ascii=False, sort_keys=True, indent=2) + "\n"

def snapshot(db):
    return {col: canonical(list(db[col].find().sort("_id", 1)))
            for col in COLLECTIONS}

def backup_database(db, root):
    validate_database(db.name)
    report = check_database(db)
    if not report["ok"] or not report["users"] or not report["posts"]:
        raise ValueError("源数据库为空或模型/索引检查失败")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:6]
    temporary = root / ("." + stamp + ".partial")
    destination = root / stamp
    temporary.mkdir()
    try:
        # Quiesce writers during export. Detect changes before publishing backup.
        first = snapshot(db)
        if first != snapshot(db):
            raise RuntimeError("导出期间数据发生变化，请暂停写入后重试")
        metadata = {"schema_version": 1, "source_database": db.name,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "format": "Canonical Extended JSON v2", "collections": {}}
        for col, body in first.items():
            raw = body.encode("utf-8")
            (temporary / (col + ".json")).write_bytes(raw)
            metadata["collections"][col] = {
                "file": col + ".json", "count": len(json_util.loads(body)),
                "sha256": hashlib.sha256(raw).hexdigest()}
        (temporary / "manifest.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        load_backup(temporary)
        os.replace(temporary, destination)
        return destination
    except Exception:
        # Keep a failed export for diagnostics. It is never a published backup.
        raise

def load_backup(folder, expected_source=None):
    folder = Path(folder)
    metadata = json.loads((folder / "manifest.json").read_text(encoding="utf-8-sig"))
    if (metadata.get("schema_version") != 1
            or metadata.get("format") != "Canonical Extended JSON v2"
            or metadata.get("source_database") not in DATABASES
            or set(metadata.get("collections", {})) != set(COLLECTIONS)):
        raise ValueError("不支持的备份清单")
    if expected_source and metadata["source_database"] != expected_source:
        raise ValueError("备份来源必须为 " + expected_source)
    data = {}
    for col in COLLECTIONS:
        spec = metadata["collections"][col]
        if spec.get("file") != col + ".json":
            raise ValueError("备份文件名不符合约定")
        raw = (folder / spec["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != spec.get("sha256"):
            raise ValueError("备份校验值错误: " + col)
        rows = json_util.loads(raw.decode("utf-8"))
        if not isinstance(rows, list) or len(rows) != spec.get("count"):
            raise ValueError("备份数量错误: " + col)
        if not all(isinstance(r, dict) and isinstance(r.get("_id"), ObjectId) for r in rows):
            raise ValueError("备份文档 _id 类型错误")
        if len({r["_id"] for r in rows}) != len(rows):
            raise ValueError("备份存在重复 _id")
        data[col] = rows
    if not all(data.values()):
        raise ValueError("拒绝空集合备份")
    users = {u["_id"] for u in data["users"]}
    for u in data["users"]:
        loc = u.get("location", {})
        xy = loc.get("coordinates", [])
        if (not isinstance(u.get("username"), str) or not isinstance(u.get("age"), int)
                or not isinstance(u.get("followers"), int)
                or loc.get("type") != "Point" or len(xy) != 2
                or not all(isinstance(n, (int, float)) for n in xy)
                or not (-180 <= xy[0] <= 180 and -90 <= xy[1] <= 90)):
            raise ValueError("备份用户模型不合法")
    for p in data["posts"]:
        if (p.get("author_id") not in users
                or not isinstance(p.get("author_id"), ObjectId)
                or not isinstance(p.get("created_at"), datetime)
                or not isinstance(p.get("content"), str)
                or not isinstance(p.get("likes"), int)
                or not isinstance(p.get("tags"), list)
                or not all(isinstance(t, str) for t in p["tags"])):
            raise ValueError("备份帖子类型或作者引用不合法")
    return data

def restore_database(db, folder, replace=False, confirmation=None):
    require_target(db.name, RESTORE_DB)
    data = load_backup(folder)  # Validate everything before changing target.
    if any(db[c].count_documents({}) for c in COLLECTIONS):
        if not replace or confirmation != RESTORE_DB:
            raise ValueError("恢复库已有数据，需 --replace --confirm-db SocialAppDB_Restore")
    return _write_and_verify(db, data, clear=replace)


def import_database(db, folder):
    require_target(db.name, DEMO_DB)
    data = load_backup(folder, expected_source=DEMO_DB)
    if any(db[c].find_one({}, {"_id": 1}) is not None for c in COLLECTIONS):
        raise ValueError("正式库已有数据，拒绝导入。请使用隔离恢复库核验备份")
    return _write_and_verify(db, data, clear=False)


def _write_and_verify(db, data, *, clear):
    if clear:
        require_target(db.name, RESTORE_DB)
    ensure_indexes(db)
    for col in COLLECTIONS:
        if clear:
            db[col].delete_many({})
        db[col].insert_many(data[col])
    expected = {c: canonical(sorted(data[c], key=lambda r: r["_id"])) for c in COLLECTIONS}
    if snapshot(db) != expected:
        raise RuntimeError("恢复后数据或 BSON 类型不一致")
    report = check_database(db)
    if not report["ok"]:
        raise RuntimeError(str(report))
    return report
