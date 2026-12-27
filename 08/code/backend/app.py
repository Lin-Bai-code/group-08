"""Small #3 integration API. The group's full frontend remains in Issue #4."""
import os
from bson.errors import InvalidId
from flask import Flask, jsonify, request
from pymongo.errors import PyMongoError
from mongo_config import connect, select_database
from features import nearby_users, search_posts, add_tag, remove_tag
from errors import BusinessError
from presentation import public
import users
import posts
from analytics import nearby_topics, top_authors, hot_posts
from validators import fields

def create_app(database=None):
    app = Flask(__name__)
    db = database if database is not None else select_database(connect())

    @app.get("/")
    def info():
        return jsonify(service="group-08 Linux backend", frontend_issue=4,
                       endpoints=sorted(
                           f"{method} {rule.rule}" for rule in app.url_map.iter_rules()
                           if rule.endpoint != "static" for method in rule.methods
                           if method not in ("HEAD", "OPTIONS")))

    @app.get("/api/stats/top-authors")
    def authors_rank():
        return jsonify(public(top_authors(db, int(request.args.get("limit", 5)))))

    @app.get("/api/stats/hot-posts")
    def hot_rank():
        return jsonify(public(hot_posts(db, int(request.args.get("limit", 5)))))

    @app.get("/health")
    def health():
        db.client.admin.command("ping")
        return jsonify(ok=True, database=db.name)

    @app.post("/api/users")
    def create_user():
        return jsonify(public(users.create_user(db, request.get_json(silent=True)))), 201

    @app.get("/api/users")
    def list_users():
        return jsonify(public(users.list_users(db, int(request.args.get("page", 1)),
            int(request.args.get("limit", 10)), request.args.get("username"))))

    @app.get("/api/users/<user_id>")
    def get_user(user_id):
        return jsonify(public(users.get_user(db, user_id)))

    @app.patch("/api/users/<user_id>")
    def update_user(user_id):
        body = request.get_json(silent=True)
        fields(body, ("operator_id", *users.EDITABLE), ("operator_id",))
        return jsonify(public(users.update_user(db, user_id, body["operator_id"],
            {k: v for k, v in body.items() if k != "operator_id"})))

    @app.patch("/api/users/<user_id>/location")
    def update_location(user_id):
        body = request.get_json(silent=True)
        fields(body, ("operator_id", "longitude", "latitude"),
               ("operator_id", "longitude", "latitude"))
        return jsonify(public(users.update_location(db, user_id, body["operator_id"],
            body["longitude"], body["latitude"])))

    @app.get("/api/nearby")
    def nearby():
        rows = nearby_users(db, request.args.get("longitude", 116.4074),
            request.args.get("latitude", 39.9042), request.args.get("radius", 5000),
            int(request.args.get("limit", 10)))
        return jsonify(public(rows))

    @app.get("/api/stats/nearby-tags")
    def nearby_tags():
        result = nearby_topics(db, request.args.get("longitude", 116.4074),
            request.args.get("latitude", 39.9042), request.args.get("radius", 5000),
            int(request.args.get("limit", 10)))
        return jsonify(result)

    @app.post("/api/posts")
    def create_post():
        body = request.get_json(silent=True)
        fields(body, ("operator_id", *posts.EDITABLE), ("operator_id", "body"))
        return jsonify(public(posts.create_post(db, body["operator_id"],
            {k: v for k, v in body.items() if k != "operator_id"}))), 201

    @app.get("/api/posts")
    def list_posts():
        return jsonify(public(posts.list_posts(db, int(request.args.get("page", 1)),
            int(request.args.get("limit", 10)), request.args.get("author_id"))))

    @app.get("/api/posts/<post_id>")
    def get_post(post_id):
        return jsonify(public(posts.get_post(db, post_id)))

    @app.patch("/api/posts/<post_id>")
    def update_post(post_id):
        body = request.get_json(silent=True)
        fields(body, ("operator_id", "revision", *posts.EDITABLE), ("operator_id", "revision"))
        return jsonify(public(posts.update_post(db, post_id, body["operator_id"],
            {k: v for k, v in body.items() if k not in ("operator_id", "revision")},
            body["revision"])))

    @app.delete("/api/posts/<post_id>")
    def delete_post(post_id):
        body = request.get_json(silent=True)
        fields(body, ("operator_id",), ("operator_id",))
        return jsonify(public(posts.delete_post(db, post_id, body["operator_id"])))

    @app.route("/api/posts/<post_id>/likes", methods=["POST", "DELETE"])
    def like(post_id):
        body = request.get_json(silent=True)
        fields(body, ("operator_id",), ("operator_id",))
        return jsonify(public(posts.set_liked(db, post_id, body["operator_id"],
                                             request.method == "POST")))

    @app.get("/api/posts/search")
    def search():
        keyword = request.args.get("q") if "tag" in request.args or "q" in request.args else "美食"
        return jsonify(public(search_posts(db, keyword, int(request.args.get("limit", 10)),
            request.args.get("tag"), int(request.args.get("page", 1)))))

    @app.route("/api/posts/<post_id>/tags", methods=["POST", "DELETE"])
    def tag(post_id):
        body = request.get_json(silent=True)
        fields(body, ("operator_id", "tag", "tags"), ("operator_id",))
        if ("tag" in body) == ("tags" in body):
            raise ValueError("需提供 tag 或 tags 其中一项")
        operation = add_tag if request.method == "POST" else remove_tag
        return jsonify(public(operation(db, post_id, body.get("tag", body.get("tags")), body["operator_id"])))

    @app.errorhandler(BusinessError)
    def business_error(error):
        return jsonify(error=str(error), code=error.code), error.status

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
