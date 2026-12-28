"""Read-only model and index inspection."""
from indexes import verify_indexes

def check_database(db, baseline=False):
    users, posts = list(db.users.find()), list(db.posts.find())
    from schema import validate_documents, model_version
    data = {"users": users, "posts": posts}
    try:
        errors = validate_documents(data)
        version = model_version(data)
    except (ValueError, TypeError, KeyError) as error:
        errors, version = [str(error)], None
    indexes = verify_indexes(db)
    if not all(indexes.values()):
        errors.append("缺少必需索引")
    hits = db.posts.count_documents({"$text": {"$search": "美食"}}) if indexes["posts.content"] else None
    if baseline and (len(users), len(posts), hits) != (500, 2000, 650):
        errors.append("基准数据必须为 500 用户、2000 帖、650 命中")
    return {"database": db.name, "users": len(users), "posts": len(posts),
            "model_version": version, "food_hits": hits, "indexes": indexes, "errors": errors, "ok": not errors}
