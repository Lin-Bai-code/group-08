"""User lifecycle. Deactivation is a local management operation."""
from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError
from business import require_v2_database, operator
from errors import BusinessError, conflict, forbidden, not_found
from validators import fields, text, integer, object_id, coordinates
from presentation import public_user

EDITABLE = ("nickname", "gender", "age", "bio")


def _profile(payload):
    result = {}
    for key, value in payload.items():
        if key == "age":
            result[key] = integer(value, key, 0, 150)
        else:
            result[key] = text(value, key, 1000 if key == "bio" else 80,
                               allow_empty=key == "bio")
    return result


def create_user(db, payload):
    require_v2_database(db)
    fields(payload, ("username", *EDITABLE, "longitude", "latitude"),
           ("username", "longitude", "latitude"))
    name = text(payload["username"], "username", 80).strip()
    profile = _profile({k: payload[k] for k in EDITABLE if k in payload})
    lng, lat, _ = coordinates(payload["longitude"], payload["latitude"])
    # Empty databases can be initialized for V2; nonempty legacy data requires migration.
    from indexes import configure_indexes
    configure_indexes(db, 2, replace=not any(db[c].find_one({}, {"_id": 1}) for c in ("users", "posts")))
    # Database uniqueness covers concurrent creation, including inactive users.
    try:
        db.users.create_index("username", unique=True)
    except DuplicateKeyError:
        raise conflict("现有用户名重复，请先完成数据预检") from None
    now = datetime.now(timezone.utc)
    row = dict(username=name, nickname=name, gender="未填写", age=18, bio="",
               followers=0, status="active", schema_version=2,
               created_at=now, updated_at=now, deactivated_at=None,
               location={"type": "Point", "coordinates": [lng, lat]})
    row.update(profile)
    try:
        row["_id"] = db.users.insert_one(row).inserted_id
    except DuplicateKeyError:
        raise conflict("用户名已存在") from None
    return public_user(row)


def get_user(db, user_id):
    row = db.users.find_one({"_id": object_id(user_id, "user_id")})
    if row is None:
        raise not_found("用户不存在")
    return public_user(row)


def list_users(db, page=1, limit=10, username=None):
    integer(page, "page", 1, 100000)
    integer(limit, "limit", 1, 100)
    query = {"status": {"$ne": "inactive"}}
    if username is not None:
        query["username"] = text(username, "username", 80)
    rows = db.users.find(query).sort("_id", 1).skip((page - 1) * limit).limit(limit)
    return {"total": db.users.count_documents(query), "items": [public_user(r) for r in rows]}


def _self(db, user_id, operator_id):
    require_v2_database(db)
    actor = operator(db, operator_id)
    if actor["_id"] != object_id(user_id, "user_id"):
        raise forbidden("只能修改本人资料")
    return actor


def update_user(db, user_id, operator_id, payload):
    fields(payload, EDITABLE)
    if not payload:
        raise BusinessError("没有需要修改的资料")
    changes = _profile(payload)
    actor = _self(db, user_id, operator_id)
    changes["updated_at"] = datetime.now(timezone.utc)
    db.users.update_one({"_id": actor["_id"]}, {"$set": changes})
    return get_user(db, actor["_id"])


def update_location(db, user_id, operator_id, longitude, latitude):
    lng, lat, _ = coordinates(longitude, latitude)
    actor = _self(db, user_id, operator_id)
    db.users.update_one({"_id": actor["_id"]}, {"$set": {
        "location": {"type": "Point", "coordinates": [lng, lat]},
        "updated_at": datetime.now(timezone.utc)}})
    return get_user(db, actor["_id"])


def set_user_status(db, user_id, active):
    """Trusted local administrator entry. No public HTTP route."""
    require_v2_database(db)
    if type(active) is not bool:
        raise BusinessError("active 必须为布尔值")
    ident = object_id(user_id, "user_id")
    row = db.users.find_one({"_id": ident})
    if row is None:
        raise not_found("用户不存在")
    target = "active" if active else "inactive"
    if row.get("status", "active") != target:
        now = datetime.now(timezone.utc)
        db.users.update_one({"_id": ident}, {"$set": {
            "status": target, "updated_at": now,
            "deactivated_at": None if active else now}})
    return get_user(db, ident)
