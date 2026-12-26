"""Small #3 integration API. The group's full frontend remains in Issue #4."""
import json
import os
from bson import ObjectId
from bson.errors import InvalidId
from flask import Flask, jsonify, request
from pymongo.errors import PyMongoError
from mongo_config import connect, select_database
from features import nearby_users, search_posts, add_tag

def public(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, dict):
        return {k: public(v) for k, v in value.items()}
    if isinstance(value, list):
        return [public(v) for v in value]
    return value

def create_app(database=None):
    app = Flask(__name__)
    db = database if database is not None else select_database(connect())

    @app.get("/")
    def info():
        return jsonify(service="group-08 Linux backend", frontend_issue=4,
                       endpoints=["GET /health", "GET /api/nearby",
                                  "GET /api/posts/search?q=美食",
                                  "POST /api/posts/<id>/tags"])

    @app.get("/health")
    def health():
        db.client.admin.command("ping")
        return jsonify(ok=True, database=db.name)

    @app.get("/api/nearby")
    def nearby():
        rows = nearby_users(db, request.args.get("longitude", 116.4074),
            request.args.get("latitude", 39.9042), request.args.get("radius", 5000),
            int(request.args.get("limit", 10)))
        return jsonify(public(rows))

    @app.get("/api/posts/search")
    def search():
        return jsonify(public(search_posts(db, request.args.get("q", "美食"),
                                    int(request.args.get("limit", 10)))))

    @app.post("/api/posts/<post_id>/tags")
    def tag(post_id):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise ValueError("需要 JSON 对象")
        result = add_tag(db, post_id, body.get("tag"))
        return jsonify(public(result)), 200 if result["matched"] else 404

    @app.errorhandler(ValueError)
    @app.errorhandler(InvalidId)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(PyMongoError)
    def unavailable(error):
        app.logger.error("MongoDB request failed: %s", type(error).__name__)
        return jsonify(error="数据库请求失败，请检查后端日志"), 503

    return app

if __name__ == "__main__":
    create_app().run(host=os.getenv("WEB_HOST", "0.0.0.0"),
                     port=int(os.getenv("WEB_PORT", "5002")), debug=False)
