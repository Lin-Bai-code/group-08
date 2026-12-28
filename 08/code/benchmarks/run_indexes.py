"""Reproducible index experiments. Always owns a disposable local MongoDB."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import platform
import random
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from bson import ObjectId, json_util
from disposable_mongo import disposable_mongo


def verify(actual, expected):
    if actual != expected:
        raise RuntimeError("查询返回结果不一致")


def measure(db, collection, query, sort, limit, hint, repeats):
    command = {"find": collection.name, "filter": query, "sort": dict(sort),
               "projection": {"_id": 1}, "hint": hint}
    if limit:
        command["limit"] = limit

    def run():
        cursor = collection.find(query, {"_id": 1}).sort(sort).hint(hint)
        if limit:
            cursor = cursor.limit(limit)
        return [row["_id"] for row in cursor]

    expected = run()
    for _ in range(3):
        verify(run(), expected)
    timings = []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        verify(run(), expected)
        timings.append((time.perf_counter_ns() - start) / 1e6)
    explain = db.command("explain", command, verbosity="executionStats")
    stats = explain["executionStats"]
    return {"ids": expected, "client_ms": timings,
            "median_client_ms": statistics.median(timings),
            "execution_ms": stats["executionTimeMillis"],
            "docs_examined": stats["totalDocsExamined"],
            "keys_examined": stats["totalKeysExamined"],
            "returned": stats["nReturned"], "explain": explain}


def pair(db, name, query, sort, limit, before_hint, after_keys, repeats):
    before = measure(db, db.posts, query, sort, limit, before_hint, repeats)
    index = db.posts.create_index(after_keys, name="experiment_" + name)
    after = measure(db, db.posts, query, sort, limit, index, repeats)
    verify(before["ids"], after["ids"])
    samples = {"before": [], "after": []}
    for round_number in range(repeats):
        order = [("before", before_hint), ("after", index)]
        if round_number % 2:
            order.reverse()
        for label, selected_hint in order:
            start = time.perf_counter_ns()
            cursor = db.posts.find(query, {"_id": 1}).sort(sort).hint(selected_hint)
            if limit:
                cursor = cursor.limit(limit)
            actual = [row["_id"] for row in cursor]
            elapsed = (time.perf_counter_ns() - start) / 1e6
            verify(actual, before["ids"])
            samples[label].append(elapsed)
    for label, result in (("before", before), ("after", after)):
        result["client_ms"] = samples[label]
        result["median_client_ms"] = statistics.median(samples[label])
    ids = before.pop("ids")
    after.pop("ids")
    result = {"scenario": name, "same_result_ids": True,
              "result_digest": hashlib.sha256(str(ids).encode()).hexdigest(),
              "before": before, "after": after,
              "index_bytes": db.command("collStats", "posts")["indexSizes"].get(index)}
    db.posts.drop_index(index)
    return result


def seed(db, n):
    rng = random.Random(42)
    count = max(500, n // 4)
    ids = [ObjectId() for _ in range(count)]
    db.users.insert_many([{"_id": ident, "location": {"type": "Point", "coordinates": [
        rng.uniform(115.8, 116.6), rng.uniform(39.7, 40.1)]}}
        for ident in ids])
    start = datetime(2025, 1, 1)
    for offset in range(0, n, 2000):
        rows = []
        for i in range(offset, min(offset + 2000, n)):
            tags = rng.sample(["美食", "火锅", "摄影", "旅行", "运动", "学习"], 2)
            rows.append({"author_id": ids[rng.randrange(count)],
                         "title": "生活记录", "tags": tags,
                         "content": " ".join(tags) + "  daily social post",
                         "likes": rng.randrange(2001),
                         "created_at": start + timedelta(seconds=i)})
        db.posts.insert_many(rows)
    sample = db.posts.find_one({}, {"author_id": 1})
    if sample is None:
        raise RuntimeError("实验作者没有帖子")
    return sample["author_id"]


def experiment(db, n, repeats):
    author = seed(db, n)
    scenarios = [
        pair(db, "author", {"author_id": author}, [("_id", 1)], 0,
             {"$natural": 1}, [("author_id", 1)], repeats),
        pair(db, "tag", {"tags": "火锅"}, [("_id", 1)], 0,
             {"$natural": 1}, [("tags", 1)], repeats),
    ]
    db.posts.create_index("author_id")
    scenarios.append(pair(db, "author_time", {"author_id": author},
                          [("created_at", -1), ("_id", -1)], 10, "author_id_1",
                          [("author_id", 1), ("created_at", -1), ("_id", -1)], repeats))
    scenarios.append(pair(db, "hot", {"likes": {"$gt": 500}},
                          [("likes", -1), ("_id", 1)], 5, {"$natural": 1},
                          [("likes", -1), ("_id", 1)], repeats))
    # Controlled text fixtures avoid interpreting field-length differences as weights.
    texts = db.text_samples
    texts.insert_many([
        {"title": "美食", "content": "日常", "tags": ["生活"]},
        {"title": "记录", "content": "美食  日常", "tags": ["美食"]},
        {"title": "记录", "content": "美食", "tags": ["生活"]},
        {"title": "记录", "content": "日常", "tags": ["生活"]},
    ])
    text_results = []
    for weights in ({"title": 1, "content": 1, "tags": 1},
                    {"title": 10, "content": 1, "tags": 5}):
        if text_results:
            texts.drop_index("weighted")
        texts.create_index([(key, "text") for key in weights],
                           weights=weights, name="weighted")
        rows = list(texts.find({"$text": {"$search": "美食"}},
                              {"score": {"$meta": "textScore"}})
                    .sort([("score", {"$meta": "textScore"}), ("_id", 1)]))
        explanation = db.command("explain", {"find": texts.name,
            "filter": {"$text": {"$search": "美食"}},
            "projection": {"score": {"$meta": "textScore"}},
            "sort": {"score": {"$meta": "textScore"}, "_id": 1}},
            verbosity="executionStats")
        timings = []
        for i in range(3 + repeats):
            start = time.perf_counter_ns()
            actual = list(texts.find({"$text": {"$search": "美食"}},
                              {"score": {"$meta": "textScore"}})
                        .sort([("score", {"$meta": "textScore"}), ("_id", 1)]))
            elapsed = (time.perf_counter_ns() - start) / 1e6
            verify(actual, rows)
            if i >= 3:
                timings.append(elapsed)
        text_results.append({"weights": weights, "rows": rows, "explain": explanation,
                             "client_ms": timings, "median_client_ms": statistics.median(timings)})
    verify({r["_id"] for r in text_results[0]["rows"]}, {
        r["_id"] for r in text_results[1]["rows"]})
    db.users.create_index([("location", "2dsphere")])
    geo = []
    for radius in (1000, 3000, 5000, 10000):
        query = {"location": {"$near": {"$geometry": {"type": "Point",
                 "coordinates": [116.4074, 39.9042]}, "$maxDistance": radius}}}
        times = []
        for _ in range(3):
            rows = list(db.users.find(query).limit(10))
        for _ in range(repeats):
            t = time.perf_counter_ns()
            actual = list(db.users.find(query).limit(10))
            verify([r["_id"] for r in actual], [r["_id"] for r in rows])
            times.append((time.perf_counter_ns() - t) / 1e6)
        explanation = db.command("explain", {"find": "users", "filter": query, "limit": 10},
                                 verbosity="executionStats")
        geo.append({"radius_m": radius, "count": len(rows), "client_ms": times,
                    "median_client_ms": statistics.median(times), "explain": explanation})
    return {"posts": n, "users": db.users.count_documents({}), "comparisons": scenarios,
            "text_weight_effect": text_results, "geo_radius": geo,
            "collection_stats": db.command("collStats", "posts")}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--posts", type=int, nargs="+", default=[2000])
    p.add_argument("--repeats", type=int, default=10)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if any(n < 2000 or n > 100000 for n in args.posts) or not 10 <= args.repeats <= 100:
        p.error("posts 需为 2000 至 100000，repeats 需为 10 至 100")
    args.output.mkdir(parents=True, exist_ok=True)
    summary = []
    for n in args.posts:
        with disposable_mongo() as (client, _):
            report = {"at": datetime.now(timezone.utc).isoformat(), "seed": 42,
                      "python": platform.python_version(), "mongodb": client.server_info()["version"],
                      "platform": platform.platform(), "warmups": 3, "repeats": args.repeats,
                      "cache": "warm; paired hints alternate order; one isolated instance per size",
                      "result": experiment(client["SocialAppDB_Test"], n, args.repeats)}
            path = args.output / ("indexes-" + str(n) + ".json")
            path.write_text(json_util.dumps(report, json_options=json_util.CANONICAL_JSON_OPTIONS,
                                           ensure_ascii=False, indent=2), encoding="utf8")
            for row in report["result"]["comparisons"]:
                item = {"posts": n, "scenario": row["scenario"],
                        "before_docs": row["before"]["docs_examined"],
                        "after_docs": row["after"]["docs_examined"],
                        "before_ms": row["before"]["median_client_ms"],
                        "after_ms": row["after"]["median_client_ms"],
                        "index_bytes": row["index_bytes"], "same_result_ids": row["same_result_ids"]}
                summary.append(item)
                print(json.dumps(item), flush=True)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print("All disposable instances closed; reports:", args.output, flush=True)


if __name__ == "__main__":
    main()
