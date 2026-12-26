# HTTP API

Windows 和 Linux 本机均使用 `http://127.0.0.1:5002`。Flask 返回 JSON，ObjectId 对外为 24 位十六进制字符串。本机课程联调服务没有身份认证，请勿公开到公网。实现见 [app.py](../code/backend/app.py) 和 [features.py](../code/backend/features.py)。

| 方法及路径 | 返回 |
| --- | --- |
| GET / | service、frontend_issue、endpoints |
| GET /health | MongoDB ping 成功时返回 `{"database":"SocialAppDB","ok":true}` |
| GET /api/nearby | 按距离升序的用户数组 |
| GET /api/posts/search | 命中总数与帖子列表 |
| POST /api/posts/&lt;id&gt;/tags | 追加一个标签，重复提交自动去重 |

## 附近的人

[默认请求](http://127.0.0.1:5002/api/nearby?longitude=116.4074&latitude=39.9042&radius=5000&limit=10) 使用 GeoJSON 的经度、纬度顺序和 $near。参数均可省略。

| 参数 | 默认 | 范围 |
| --- | --- | --- |
| longitude | 116.4074 | -180 到 180 |
| latitude | 39.9042 | -90 到 90 |
| radius | 5000 | 0 到 100000 米 |
| limit | 10 | 整数 1 到 100 |

数组元素包含 _id、username、nickname、gender、age、followers、location 和 distance_m。距离为球面估算值，单位米。旧数据用 username 作为昵称，缺失性别显示“未填写”。范围内无人返回空数组。

## 帖子搜索

[搜索美食](http://127.0.0.1:5002/api/posts/search?q=美食&limit=10) 的 q 默认为美食，长度 1 至 100 个字符，不可全为空白。limit 与附近的人相同。total 是全部命中数，items 为截取的结果，每项含 _id、author_id、content、likes、tags、score。按 textScore 降序，同分按 _id 升序。基准库 total 为 650，默认返回 10 项。无匹配返回 `{"total":0,"items":[]}`。

检索对象为 content，生成数据时已将标签以空格分隔写入正文开头。文本搜索按词匹配，不能保证任意中文子串都有结果。

## 追加标签

请求头 `Content-Type: application/json`，请求体 `{"tag":"旅行"}`。tag 必须为非空白字符串，最长 50 字符。接口仅更新 tags 数组，追加标签不会改写正文。默认服务会写正式库，推荐在 Linux 仓库根目录准备单独的测试服务。

```bash
source .venv/bin/activate
python 08/data/init/01_seed.py --db SocialAppDB_Test
MONGODB_DB=SocialAppDB_Test WEB_HOST=127.0.0.1 WEB_PORT=5012 python 08/code/backend/app.py
```

在另一个 Ubuntu 终端执行下列命令。重复执行 curl 检查去重。结束后回到服务终端按 Ctrl+C。

```bash
ID=$(curl -fsS http://127.0.0.1:5012/api/posts/search | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["_id"])')
curl -sS -X POST "http://127.0.0.1:5012/api/posts/$ID/tags" -H 'Content-Type: application/json' -d '{"tag":"联调测试"}'
```

| 状态 | 含义 |
| --- | --- |
| 200 | 新增标签返回 matched=1、modified=1 和更新后 tags，重复时 modified=0 |
| 400 | 参数越界、ID 格式错误、请求体或标签无效，返回 error |
| 404 | ID 格式正确但帖子不存在，matched=0、modified=0、tags=null |
| 503 | MongoDB 请求失败，返回 error，检查服务日志 |
