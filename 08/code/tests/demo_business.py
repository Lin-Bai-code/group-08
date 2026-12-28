"""A complete HTTP business demonstration for an owned disposable database."""
from bson import ObjectId
from app import create_app
from backup_restore import snapshot


def demonstrate(db):
    before = snapshot(db)
    browser = create_app(db).test_client()
    users, post = [], None

    def checked(response, status=200):
        if response.status_code != status:
            raise RuntimeError(str(response.json))
        return response.json

    try:
        for name in ("author", "visitor"):
            row = checked(browser.post("/api/users", json={
                "username": "demo_" + name + str(ObjectId()),
                "longitude": 116.4074, "latitude": 39.9042}), 201)
            users.append(row["_id"])
        actor, visitor = users
        post = checked(browser.post("/api/posts", json={"operator_id": actor,
            "title": "美食探店", "body": "一次完整的朋友圈业务演示", "tags": ["美食"]}), 201)["_id"]
        path = f"/api/posts/{post}"
        checked(browser.post(path + "/tags", json={"tag": "摄影"}), 400)
        checked(browser.post(path + "/tags", json={"operator_id": visitor, "tag": "摄影"}), 403)
        first = checked(browser.post(path + "/tags", json={"operator_id": actor, "tag": "摄影"}))
        second = checked(browser.post(path + "/tags", json={"operator_id": actor, "tag": "摄影"}))
        if (first["modified"], second["modified"]) != (1, 0):
            raise RuntimeError("去重演示失败")
        result = checked(browser.get("/api/posts/search?tag=摄影"))
        if post not in [p["_id"] for p in result["items"]]:
            raise RuntimeError("新增标签未参与检索")
        for method, expected in (("POST", 1), ("POST", 0), ("DELETE", 1), ("DELETE", 0)):
            row = checked(browser.open(path + "/likes", method=method, json={"operator_id": visitor}))
            if row["modified"] != expected:
                raise RuntimeError("点赞重复请求失败")
        checked(browser.delete(path + "/tags", json={"operator_id": actor, "tag": "摄影"}))
        detail = checked(browser.get(path))
        checked(browser.patch(path, json={"operator_id": actor, "revision": detail["revision"],
                                         "body": "演示编辑后的正文"}))
        checked(browser.delete(path, json={"operator_id": actor}))
        checked(browser.get(path), 404)
        post = None
        print("[业务演示] 缺失身份400、越权403、标签首次1/重复0、筛选命中、点赞取消去重、编辑删除通过")
    finally:
        if post:
            db.posts.delete_one({"_id": ObjectId(post)})
        if users:
            db.users.delete_many({"_id": {"$in": [ObjectId(i) for i in users]}})
    if snapshot(db) != before:
        raise RuntimeError("演示结束数据未恢复")
    print("[业务演示] 临时文档已清理，数据库文档快照未变")
