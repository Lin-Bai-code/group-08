# 08/code/frontend/app.py
# Flask 页面服务：只通过 HTTP 调用后端 API，不直接连接 MongoDB。
import math
import os

import requests
from flask import Flask, render_template, request

app = Flask(__name__)

# VirtualBox 常用 5002，WSL2 常用 5003，写入联调常用 5012
API_BASE = os.environ.get("GROUP08_API", "http://127.0.0.1:5002").rstrip("/")
TIMEOUT = 5


class ApiError(Exception):
    pass


def api_get(path, params=None):
    """调用后端 GET 接口，统一处理连接失败和 HTTP 错误。"""
    try:
        resp = requests.get(API_BASE + path, params=params, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise ApiError("无法连接后端服务，请检查 GROUP08_API 和端口转发") from exc

    try:
        data = resp.json()
    except ValueError as exc:
        raise ApiError(f"后端返回的不是 JSON（HTTP {resp.status_code}）") from exc

    if resp.status_code >= 400:
        msg = data.get("error") or data.get("message") or f"后端返回 HTTP {resp.status_code}"
        raise ApiError(msg)

    return data


def parse_number(name, default, label, minimum=None, maximum=None):
    raw = request.values.get(name, "")
    raw = "" if raw is None else str(raw).strip()
    if raw == "":
        return default

    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{label}必须是数字")

    if not math.isfinite(value):
        raise ValueError(f"{label}必须是有限数字")
    if minimum is not None and value < minimum:
        raise ValueError(f"{label}不能小于 {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{label}不能大于 {maximum}")
    return value


@app.route("/", methods=["GET", "POST"])
def index():
    lng, lat, radius = 116.4074, 39.9042, 5000.0
    users = []
    error = None

    try:
        lng = parse_number("lng", lng, "经度", -180, 180)
        lat = parse_number("lat", lat, "纬度", -90, 90)
        radius = parse_number("radius", radius, "半径", 0, 100000)

        users = api_get("/api/nearby", {
            "longitude": lng,
            "latitude": lat,
            "radius": radius,
            "limit": 10,
        })
        if not isinstance(users, list):
            raise ApiError("后端 /api/nearby 返回格式异常")
    except ValueError as exc:
        error = str(exc)
    except ApiError as exc:
        error = str(exc)

    return render_template(
        "nearby.html",
        lng=lng,
        lat=lat,
        radius=radius,
        users=users,
        error=error,
    )


@app.route("/search")
def search():
    q = (request.args.get("q") or "").strip()
    tag = (request.args.get("tag") or "").strip()
    searched = bool(q or tag)

    if not searched:
        return render_template(
            "search.html",
            q="",
            tag="",
            searched=False,
            total=0,
            posts=[],
            error=None,
        )

    params = {"page": 1, "limit": 10}
    # 空值不要传空字符串，直接省略参数，避免后端返回 400。
    if q:
        params["q"] = q
    if tag:
        params["tag"] = tag

    total = 0
    posts = []
    error = None

    try:
        data = api_get("/api/posts/search", params)
        if not isinstance(data, dict):
            raise ApiError("后端 /api/posts/search 返回格式异常")
        total = data.get("total", 0)
        posts = data.get("items", [])
    except ApiError as exc:
        error = str(exc)

    return render_template(
        "search.html",
        q=q,
        tag=tag,
        searched=True,
        total=total,
        posts=posts,
        error=error,
    )


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("FRONTEND_PORT", "5000")),
        debug=False,
        use_reloader=False,
    )