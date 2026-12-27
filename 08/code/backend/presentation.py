"""Explicit public projections and stable BSON serialization."""
from datetime import datetime, timezone
from bson import ObjectId

USER_FIELDS = ("_id", "username", "nickname", "gender", "age", "followers", "location", "distance_m", "status", "bio")
POST_FIELDS = ("_id", "author_id", "title", "body", "content", "tags", "likes", "created_at", "updated_at", "revision", "score")


def public(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(value, dict):
        return {k: public(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [public(v) for v in value]
    return value


def public_user(row):
    result = {k: row[k] for k in USER_FIELDS if k in row}
    result.setdefault("nickname", row.get("username", ""))
    result.setdefault("gender", "未填写")
    if row.get("status") == "inactive":
        return {"_id": row["_id"], "nickname": "已停用用户", "status": "inactive"}
    return result


def public_post(row):
    return {k: row[k] for k in POST_FIELDS if k in row}
