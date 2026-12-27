"""Reproducible synthetic social data and guarded initialization (#1)."""
import random
from datetime import datetime, timedelta
from faker import Faker
from indexes import ensure_indexes
from mongo_config import validate_database

N_USERS, N_POSTS, FOOD_POSTS = 500, 2000, 650
TAG_POOL = ["探店", "好吃", "小吃", "火锅", "旅行", "风景", "摄影", "周末",
            "假期", "健身", "跑步", "运动", "瑜伽", "读书", "电影", "音乐",
            "游戏", "工作", "学习", "求职", "毕业"]

def generate_users(fake, n=N_USERS, rng=None):
    rng = rng or random.Random(42)
    users = [{"username": fake.unique.user_name(),
             "age": rng.randint(18, 45), "followers": rng.randint(0, 10000),
             "location": {"type": "Point", "coordinates": [
                 round(rng.uniform(115.8, 116.6), 6),
                 round(rng.uniform(39.7, 40.1), 6)]}}
            for _ in range(n)]
    # Keep the original RNG sequence for coordinates, posts and search hits.
    profile = Faker("zh_CN")
    profile.seed_instance(42)
    for user in users:
        user.update(nickname=profile.name(), gender=profile.random_element(("男", "女")))
    return users

def generate_posts(fake, user_ids, n=N_POSTS, rng=None, food_count=None):
    rng = rng or random.Random(42)
    food_count = min(FOOD_POSTS, n) if food_count is None else food_count
    if not user_ids or not 0 <= food_count <= n:
        raise ValueError("用户列表或美食数量无效")
    selected = set(rng.sample(range(n), food_count))
    posts = []
    for i in range(n):
        tags = rng.sample(TAG_POOL, rng.randint(1, 4))
        if i in selected:
            tags.insert(0, "美食")
        body = fake.text(max_nb_chars=80).replace("美食", "餐饮")
        posts.append({"author_id": rng.choice(user_ids), "tags": tags,
                      "content": " ".join(tags) + "  " + body,
                      "likes": rng.randint(0, 2000),
                      "created_at": datetime(2025, 1, 1) + timedelta(
                          seconds=rng.randint(0, 330*86400))})
    return posts

def seed_database(db, reset=False, confirmation=None, model_version=1):
    validate_database(db.name)
    if model_version not in (1, 2):
        raise ValueError("模型版本必须为 1 或 2")
    counts = {c: db[c].count_documents({}) for c in ("users", "posts")}
    if any(counts.values()) and not reset:
        return {"status": "preserved", "counts": counts}
    if reset and confirmation != db.name:
        raise ValueError("重置必须用 --confirm-db 明确确认目标库名称")
    # Check index conflicts before any document deletion.
    from indexes import configure_indexes
    configure_indexes(db, 1, replace=reset or not any(counts.values()))
    if reset:
        db.users.delete_many({})
        db.posts.delete_many({})
    fake, rng = Faker("zh_CN"), random.Random(42)
    fake.seed_instance(42)
    ids = db.users.insert_many(generate_users(fake, rng=rng)).inserted_ids
    db.posts.insert_many(generate_posts(fake, ids, rng=rng))
    if model_version == 2:
        from migration import migrate_database
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            migrate_database(db, Path(directory) / "seed-migration.json",
                             apply=True, confirmation=db.name)
    configure_indexes(db, model_version, replace=model_version == 2)
    hits = db.posts.count_documents({"$text": {"$search": "美食"}})
    if hits != FOOD_POSTS:
        raise RuntimeError(f"实际全文命中为 {hits}，期望 {FOOD_POSTS}")
    return {"status": "initialized", "counts": {"users": N_USERS, "posts": N_POSTS},
            "food_hits": hits}
