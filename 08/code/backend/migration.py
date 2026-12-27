"""Explicit, quiescent V1 -> V2 migration and exact journal rollback.

Stop every writer first. The journal is written before any data mutation.
Interrupted migrations can be resumed with the same journal, or rolled back.
"""

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from bson import json_util
from pymongo import ReplaceOne
from mongo_config import validate_database
from schema import model_version, render_content, validate_documents

COLLECTIONS = ("users", "posts")


def upgrade_documents(data, now=None):
    errors = validate_documents(data)
    if errors:
        raise ValueError("; ".join(errors))
    result = deepcopy(data)
    if model_version(data) == 2:
        return result
    now = now or datetime.now(timezone.utc)
    names = [u["username"] for u in data["users"]]
    if len(set(names)) != len(names):
        raise ValueError("用户名重复，请先处理冲突")
    for u in result["users"]:
        u.update(
            schema_version=2,
            status="active",
            nickname=u.get("nickname", u["username"]),
            gender=u.get("gender", "未填写"),
            updated_at=now,
            deactivated_at=None,
        )
    for p in result["posts"]:
        prefix = " ".join(p["tags"]) + "  " if p["tags"] else ""
        if not p["content"].startswith(prefix):
            raise ValueError("标签前缀无法识别: " + str(p["_id"]))
        p.update(
            schema_version=2,
            title=p.get("title", ""),
            body=p["content"][len(prefix) :],
            base_likes=p["likes"],
            liked_by=[],
            revision=0,
            updated_at=now,
        )
        p["content"] = render_content(p["body"], p["tags"])
    errors = validate_documents(result, 2)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def _read(db):
    return {c: list(db[c].find().sort("_id", 1)) for c in COLLECTIONS}


def _equal(a, b):
    return json_util.dumps(
        a, json_options=json_util.CANONICAL_JSON_OPTIONS, sort_keys=True
    ) == json_util.dumps(
        b, json_options=json_util.CANONICAL_JSON_OPTIONS, sort_keys=True
    )


def migrate_database(db, journal=None, apply=False, confirmation=None, rollback=False):
    validate_database(db.name)
    if apply and confirmation != db.name:
        raise ValueError("写入迁移需确认目标数据库名称")
    current = _read(db)
    path = Path(journal) if journal else None
    if path and path.exists():
        record = json_util.loads(path.read_text(encoding="utf-8"))
        if record.get("database") != db.name or record.get("journal_version") != 1:
            raise ValueError("迁移记录与目标不一致")
        before, after = record["before"], record["after"]
        if not _equal(upgrade_documents(before, record["at"]), after):
            raise ValueError("迁移记录内容不合法")
    else:
        if rollback:
            raise ValueError("回退需要现有迁移记录")
        before = current
        at = datetime.now(timezone.utc)
        after = upgrade_documents(before, at)
        record = {
            "journal_version": 1,
            "database": db.name,
            "at": at,
            "before": before,
            "after": after,
        }
    # Preflight the entire database before touching any document.
    for col in COLLECTIONS:
        if [r["_id"] for r in current[col]] != [r["_id"] for r in before[col]]:
            raise ValueError("文档集合已变化，拒绝迁移或回退")
        for actual, old, new in zip(current[col], before[col], after[col]):
            if not _equal(actual, old) and not _equal(actual, new):
                raise ValueError("文档存在迁移外修改: " + str(actual["_id"]))
    target = before if rollback else after
    from indexes import text_indexes, _managed, _matches

    current_indexes = text_indexes(db)
    if (
        current_indexes
        and not _matches(current_indexes[0], model_version(target))
        and not _managed(current_indexes[0])
    ):
        raise ValueError("未知文本索引定义，拒绝迁移，请人工核对")
    changes = sum(
        not _equal(a, t) for c in COLLECTIONS for a, t in zip(current[c], target[c])
    )
    if apply and changes:
        if path is None:
            raise ValueError("执行迁移必须指定记录文件")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as stream:
                stream.write(
                    json_util.dumps(
                        record,
                        json_options=json_util.CANONICAL_JSON_OPTIONS,
                        ensure_ascii=False,
                    )
                )
        for col in COLLECTIONS:
            operations = [
                ReplaceOne(actual, desired)
                for actual, desired in zip(current[col], target[col])
                if not _equal(actual, desired)
            ]
            if operations:
                result = db[col].bulk_write(operations, ordered=True)
                if result.matched_count != len(operations):
                    raise RuntimeError(
                        "迁移期间出现并发修改，请暂停写入后使用相同记录重试"
                    )
        if not _equal(_read(db), target):
            raise RuntimeError("迁移后比对失败")
    if apply:
        from indexes import configure_indexes

        configure_indexes(db, model_version(target), replace=True)
    return {
        "database": db.name,
        "mode": "rollback" if rollback else "upgrade",
        "apply": apply,
        "changed": changes,
        "model_version": model_version(target),
    }
