"""Nearby authors' historical topics, using their current stored locations."""

from features import CENTER
from validators import coordinates, integer


def nearby_topics(db, longitude=CENTER[0], latitude=CENTER[1], radius=5000, limit=10):
    longitude, latitude, radius = coordinates(longitude, latitude, radius)
    integer(limit, "limit", 1, 100)
    result = list(
        db.users.aggregate(
            [
                {
                    "$geoNear": {
                        "near": {"type": "Point", "coordinates": [longitude, latitude]},
                        "key": "location",
                        "distanceField": "distance_m",
                        "maxDistance": radius,
                        "spherical": True,
                        "query": {"status": {"$ne": "inactive"}},
                    }
                },
                {
                    "$lookup": {
                        "from": "posts",
                        "localField": "_id",
                        "foreignField": "author_id",
                        "pipeline": [{"$project": {"tags": 1}}],
                        "as": "posts",
                    }
                },
                {
                    "$facet": {
                        "users": [{"$count": "count"}],
                        "posts": [{"$unwind": "$posts"}, {"$count": "count"}],
                        "topics": [
                            {"$unwind": "$posts"},
                            {"$project": {"tags": {"$setUnion": ["$posts.tags", []]}}},
                            {"$unwind": "$tags"},
                            {"$group": {"_id": "$tags", "post_count": {"$sum": 1}}},
                            {"$sort": {"post_count": -1, "_id": 1}},
                            {"$limit": limit},
                            {"$project": {"_id": 0, "tag": "$_id", "post_count": 1}},
                        ],
                    }
                },
            ]
        )
    )
    row = result[0] if result else {}

    def count(items):
        return items[0]["count"] if items else 0

    return {
        "longitude": longitude,
        "latitude": latitude,
        "radius_m": radius,
        "user_count": count(row.get("users", [])),
        "post_count": count(row.get("posts", [])),
        "topics": row.get("topics", []),
        "location_basis": "author_current_location",
        "time_range": "all_history",
    }


def top_authors(db, limit=5):
    integer(limit, "limit", 1, 100)
    return list(db.posts.aggregate([
        {"$group": {"_id": "$author_id", "count": {"$sum": 1}}},
        {"$sort": {"count": -1, "_id": 1}}, {"$limit": limit}]))


def hot_posts(db, limit=5):
    integer(limit, "limit", 1, 100)
    from posts import public_posts
    return public_posts(db, db.posts.find({"likes": {"$gt": 500}})
                        .sort([("likes", -1), ("_id", 1)]).limit(limit))
