"""Version-aware document validation shared by checks, backup and migration."""
import math
from datetime import datetime
from bson import ObjectId


def render_content(body, tags):
    return (" ".join(sorted(tags)) + "  " if tags else "") + body


def model_version(data):
    versions = {row.get("schema_version", 1) for rows in data.values() for row in rows}
    if not versions:
        return 1
    if len(versions) != 1 or not versions <= {1, 2}:
        raise ValueError("模型版本混合或不支持，请完成显式迁移")
    return versions.pop()


def validate_documents(data, version=None):
    actual = model_version(data)
    version = actual if version is None else version
    if version not in (1, 2) or (any(data.values()) and actual != version):
        raise ValueError("清单和文档模型版本不一致")
    errors = []
    ids = {u.get("_id") for u in data["users"]}
    for col, rows in data.items():
        if len({r.get("_id") for r in rows}) != len(rows):
            errors.append("重复 _id: " + col)
    for u in data["users"]:
        loc = u.get("location", {})
        xy = loc.get("coordinates", []) if isinstance(loc, dict) else []
        valid = (isinstance(u.get("_id"), ObjectId) and isinstance(u.get("username"), str)
                 and type(u.get("age")) is int and type(u.get("followers")) is int
                 and isinstance(loc, dict) and loc.get("type") == "Point"
                 and isinstance(xy, list) and len(xy) == 2
                 and all(type(n) in (int, float) and math.isfinite(n) for n in xy)
                 and -180 <= xy[0] <= 180 and -90 <= xy[1] <= 90)
        if version == 2:
            valid = valid and (u.get("status") in ("active", "inactive")
                and isinstance(u.get("nickname"), str) and isinstance(u.get("gender"), str)
                and isinstance(u.get("updated_at"), datetime)
                and (u.get("deactivated_at") is None or isinstance(u["deactivated_at"], datetime)))
        if not valid:
            errors.append("非法用户 " + str(u.get("_id")))
    for p in data["posts"]:
        tags = p.get("tags")
        valid = (isinstance(p.get("_id"), ObjectId) and isinstance(p.get("author_id"), ObjectId)
                 and p["author_id"] in ids and isinstance(p.get("content"), str)
                 and type(p.get("likes")) is int and p["likes"] >= 0
                 and isinstance(tags, list) and all(isinstance(t, str) for t in tags)
                 and isinstance(p.get("created_at"), datetime))
        if version == 2:
            liked = p.get("liked_by")
            valid = valid and (isinstance(p.get("title"), str) and isinstance(p.get("body"), str)
                and p["content"] == render_content(p["body"], tags)
                and len(set(tags)) == len(tags)
                and all(t.strip() == t and t for t in tags)
                and type(p.get("base_likes")) is int and p["base_likes"] >= 0
                and isinstance(liked, list) and all(isinstance(i, ObjectId) and i in ids for i in liked)
                and len(set(liked)) == len(liked)
                and p["likes"] == p["base_likes"] + len(liked)
                and type(p.get("revision")) is int and p["revision"] >= 0
                and isinstance(p.get("updated_at"), datetime))
        if not valid:
            errors.append("非法帖子 " + str(p.get("_id")))
    return errors
