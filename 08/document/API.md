# HTTP API 与业务约定

## 选择后端与数据集

| 当前环境 | Windows 基地址 | 用途 |
| --- | --- | --- |
| [VirtualBox Ubuntu](后端环境部署.md#start-a) | `http://127.0.0.1:5002` | 集中演示，默认只做读取验证 |
| [WSL2 Ubuntu](后端环境部署.md#start-b) | `http://127.0.0.1:5003` | 按指南配置后的本机开发环境 |
| [临时写入联调](前端构建指引.md#sandbox) | `http://127.0.0.1:5012` | 另起临时进程后可用，停止后数据清空 |

先查 `GET /health` 确认数据库，再查 `GET /` 对照路由。前两套默认服务都使用 `SocialAppDB`，返回同名库不能证明是同一实例。临时联调示例使用独立进程中的 `SocialAppDB_Restore`。下方可点击链接以 VirtualBox 为例，WSL2 需换成 5003。首页 `frontend_issue` 仅为历史分工信息，所有已开放的业务接口均可选用。

实现入口为 [app.py](../code/backend/app.py)，实际路由可用 `GET /` 核对。ObjectId 对外是 24 位十六进制字符串；时间为 UTC ISO 8601 字符串（尾部 `Z`）。GET 参数放在查询串。写请求带 `Content-Type: application/json`，使用 JSON 对象，包含未允许的写入字段会返回 400。

## 身份、权限与停用时点

课程服务使用显式 `operator_id`，没有密码登录、会话或令牌验证。它表示本次操作选择的用户，不能作为真实身份认证；仅用于本机课程联调。前端从用户列表选择当前用户并保留 `_id`，写请求每次传入，不能传用户名代替。创建用户无需 operator_id；其他公开写接口均要求有效操作者。

- 修改资料和坐标只允许本人；发布帖子根据 operator_id 设置 author_id，客户端不能指定作者。
- 编辑、物理删除、增删标签仅允许帖子作者；点赞和取消允许任意正常用户（也可给自己点赞），取消只移除自己的新增赞。
- 用户停用/恢复只有受信任 Linux 本地命令，见[恢复与管理指南](数据库恢复指引.md)。HTTP 不提供删除用户或设置 status 的接口。停用保留历史帖子、点赞集合和用户名占用。
- 每次写操作读取操作者状态。已停用后才完成状态校验的请求返回 403；在停用前已通过状态校验的在途请求可能继续成功。这是明确的并发时点约定，不能把“停用命令返回”视为撤销全部在途请求。发帖、编辑、点赞、标签两种时序已有同步信号测试。
- 用户列表和附近列表排除 inactive。直接读取停用用户返回 `_id`、`nickname: 已停用用户`、`status: inactive`；其历史帖子仍可公开，作者摘要也脱敏为该形式。帖子列表批量获取作者摘要，不附作者精确位置、电话、liked_by、base_likes 等内部字段。

创建用户、更新资料或坐标、发布/编辑/删除帖子和点赞写操作会检查模型。非空库仍有旧模型文档时，这些写操作返回 409。帖子列表、详情和搜索仍能读取 V1。标签功能兼容可识别前缀的 V1 数据，但接入新业务应统一使用 V2。

## 路由总表

| 方法与路径 | 参数/JSON 实参 | 成功结果 |
| --- | --- | --- |
| GET `/` | 无 | service、frontend_issue、完整 endpoints |
| GET `/health` | 无 | `{"database":"SocialAppDB","ok":true}`，MongoDB ping |
| POST `/api/users` | username、longitude、latitude 必填；nickname、gender、age、bio 可选 | 201，公开用户 |
| GET `/api/users` | page=1、limit=10、username 可选（精确匹配） | 200，total、items |
| GET `/api/users/<user_id>` | 路径 ID | 200，公开用户或停用占位 |
| PATCH `/api/users/<user_id>` | operator_id 必填；nickname、gender、age、bio 至少一项 | 200，更新后公开用户 |
| PATCH `/api/users/<user_id>/location` | operator_id、longitude、latitude 必填 | 200，更新后公开用户 |
| GET `/api/nearby` | longitude、latitude、radius、limit（默认见下） | 200，距离升序的用户数组 |
| POST `/api/posts` | operator_id、body 必填；title、tags 可选 | 201，公开帖子与 author |
| GET `/api/posts` | page=1、limit=10、author_id 可选 | 200，total、items |
| GET `/api/posts/<post_id>` | 路径 ID | 200，公开帖子与 author |
| PATCH `/api/posts/<post_id>` | operator_id、revision 必填；title、body、tags 至少一项 | 200，更新后帖子 |
| DELETE `/api/posts/<post_id>` | operator_id 必填 | 200，`{"deleted":1,"post_id":"…"}` |
| POST `/api/posts/<post_id>/likes` | operator_id 必填 | 200，post_id、likes、modified、liked |
| DELETE `/api/posts/<post_id>/likes` | operator_id 必填 | 同上，liked=false |
| GET `/api/posts/search` | q、tag、page=1、limit=10 | 200，total、items；全文时含 score |
| POST `/api/posts/<post_id>/tags` | operator_id 必填；tag 或 tags 二选一 | 200，matched、modified、tags |
| DELETE `/api/posts/<post_id>/tags` | 同上 | 200，删除后的 matched、modified、tags |
| GET `/api/stats/nearby-tags` | longitude、latitude、radius、limit | 200，区域元数据、计数和 topics |
| GET `/api/stats/top-authors` | limit=5 | 200，`[{"_id":"作者ID","count":发帖数}]` |
| GET `/api/stats/hot-posts` | limit=5 | 200，likes>500 的公开帖子数组 |

所有路径 `<user_id>` / `<post_id>` 替换为实际 ObjectId，不能使用用户名。DELETE 接口同样通过 JSON 请求体携带 operator_id。

## 按业务组装请求

以下用 `U` 表示所选用户的 `_id`，`P` 表示帖子 `_id`。将路径和 JSON 中的占位符换成真实 ID。示例给出请求体和界面要读取的字段，响应可能还有其他公开字段。首次联调只需要选择相关模块。

| 业务 | 请求 | JSON 请求体示例 | 成功后如何处理 |
| --- | --- | --- | --- |
| 创建用户 | `POST /api/users` | `{"username":"demo_user_01","nickname":"小林","longitude":116.4074,"latitude":39.9042}` | 保存返回的 `_id`。重复用户名会返回 409 |
| 修改本人 | `PATCH /api/users/U` | `{"operator_id":"U","age":21,"bio":"喜欢摄影"}` | 用完整响应更新个人资料 |
| 保存位置 | `PATCH /api/users/U/location` | `{"operator_id":"U","longitude":116.41,"latitude":39.91}` | 用 `location.coordinates` 回填经纬度 |
| 发布 | `POST /api/posts` | `{"operator_id":"U","title":"周末探店","body":"新开的火锅店","tags":["美食"]}` | 保存 `_id` 为 P，新帖 `revision=0` |
| 局部编辑 | `PATCH /api/posts/P` | `{"operator_id":"U","revision":0,"body":"周末再去一次"}` | 仅当刚读到的版本是 0 才用此值。以返回的 revision 为准 |
| 添加标签 | `POST /api/posts/P/tags` | `{"operator_id":"U","tags":["火锅","摄影"]}` | 读取 `tags` 和 `modified`，变更后重取帖子 |
| 移除标签 | `DELETE /api/posts/P/tags` | `{"operator_id":"U","tag":"摄影"}` | 不存在的标签重复移除也可成功 |
| 点赞、取消 | `POST` 或 `DELETE /api/posts/P/likes` | `{"operator_id":"U"}` | 使用 `likes` 和 `liked` 回显 |
| 删除帖子 | `DELETE /api/posts/P` | `{"operator_id":"U"}` | 确认 `deleted=1` 后关闭详情，刷新列表 |

`PATCH /api/posts/P` 携带 `tags` 时会**整体替换**数组，`[]` 将清空标签。只添加或移除指定项时使用 `/tags` 子资源，不传 revision。帖子 DELETE 也不接收客户端 revision，后端在读取与删除之间检查版本。删除不可撤销。

### 读取响应时区分四种形状

以下 JSON 为字段节选，数字仅用于说明形状。ID 示例为占位文字，不要原样发送。

```json
{
  "total": 83,
  "items": [
    {
      "_id": "P",
      "author_id": "U",
      "author": {"_id": "U", "nickname": "小林"},
      "title": "周末探店",
      "body": "新开的火锅店",
      "tags": ["美食", "火锅"],
      "revision": 2,
      "likes": 3,
      "score": 4.5
    }
  ]
}
```

| 返回形式 | 适用接口 | 页面取值 |
| --- | --- | --- |
| 分页对象 | 用户、帖子列表、搜索 | 遍历 `items`，`total` 表示匹配总量。上例为带关键词搜索 |
| 直接数组 | 附近的人、发帖榜、热门帖 | 直接遍历，数组长度只表示本次返回量。发帖榜 `_id` 是用户 ID，热门帖 `_id` 是帖子 ID |
| 统计对象 | 附近话题 | 读 `user_count`、`post_count` 和 `topics[].tag / post_count` |
| 单个对象 | 用户/帖子详情、写操作、健康检查 | 直接读字段，标签写响应无新版 revision，点赞响应无完整帖子 |

帖子中的 `author` 只提供摘要。历史作者停用时显示占位昵称，缺失时显示“作者不存在”。用户详情页需要按 `author_id` 另取用户，避免假定摘要里有资料或坐标。

## 字段、校验与分页

| 字段 | 约束、默认或含义 |
| --- | --- |
| username | 非空字符串，最长 80；创建时去首尾空格，全库唯一，停用也占用；创建后不能改 |
| nickname、gender | 非空字符串，各最长 80；默认分别为 username、“未填写”；gender 为自由文本 |
| age | JSON 整数 0–150，默认 18；布尔值不当整数 |
| bio | 字符串最长 1000，允许空串，默认空；迁移历史用户可能没有此字段 |
| longitude / latitude | 有限数值，经度 -180–180、纬度 -90–90；GeoJSON 顺序 `[longitude, latitude]` |
| radius | 有限数值，0–100000 米，默认 5000；仅地理查询用 |
| page | 整数 1–100000，默认 1；用于用户列表、帖子列表、搜索 |
| limit | 整数 1–100；列表/搜索/地理默认 10；两个排行默认 5 |
| title | 字符串 0–200，默认空 |
| body | 非空白字符串 1–10000，发布必填 |
| tags | 最多 10 项的字符串数组；每项去首尾空格后非空，每项原输入最长 50；自动去重，默认 [] |
| tag | 单个字符串，最长 50，非空白；搜索时精确匹配；标签写入可用 tags 数组批量传入 |
| q | 非空白字符串，最长 100；行为见搜索说明 |
| revision | JSON 整数 0–9223372036854775806；用最近详情响应的值提交编辑 |
| likes | 服务器维护的总赞数，`base_likes + len(liked_by)`；不接受客户端指定 |
| content | 服务器维护的检索内容，有标签时为排序后的空格分隔标签 + 两个空格 + body，无标签时等于 body；显示优先使用 title/body |

用户列表按 `_id` 升序。帖子列表按 `created_at` 降序、再 `_id` 降序；author_id 为精确作者筛选。返回 `{"total":总命中数,"items":[…]}`，total 不随分页改变。超出末页返回空 items，页码越界返回 400。分页基于 skip/limit，不是快照；并发发布/删除可能使前后页发生移动，刷新时重新取页。

用户公开字段为 `_id, username, nickname, gender, age, followers, location, distance_m, status, bio` 中实际存在者。帖子公开字段为 `_id, author_id, title, body, content, tags, likes, created_at, updated_at, revision, score` 中实际存在者，详情/列表/搜索另有 author 摘要。V1 兼容响应可能没有 title/body/revision；不要在未迁移 V1 上假定这些字段存在。

编辑必须使用最近 revision。正文编辑和实际增删标签都会增加 revision；相同标签重复操作 modified=0 不增加。点赞不增加内容 revision，避免覆盖并发编辑。409 后先重新 GET 展示最新内容，再由用户决定重新提交；不要无限自动覆盖。

## 三项 MongoDB 特色与热门话题

**附近的人 `$near` + 2dsphere**：[默认示例](http://127.0.0.1:5002/api/nearby?longitude=116.4074&latitude=39.9042&radius=5000&limit=10)。默认中心 `(116.4074,39.9042)`，查 5 公里内最近 10 人。返回数组，保留数据库距离顺序；distance_m 是按球面公式估算的米数。radius=0 只可能命中中心位置，没有结果返回 []。地图坐标为模拟数据，不代表真实用户定位。

**加权全文 `$text` / textScore**：[美食](http://127.0.0.1:5002/api/posts/search?q=美食&limit=10)、[精确火锅标签](http://127.0.0.1:5002/api/posts/search?tag=火锅)、[美食且火锅](http://127.0.0.1:5002/api/posts/search?q=美食&tag=火锅&page=1&limit=10)。无 q、无 tag 时默认 q=美食；仅有 tag 时不自动附加美食。传入 `q=` 是非法空白关键词，不能用它表示省略 q。

V2 的 `posts_weighted_text` 权重为 title:10、tags:5、content:1，精确标签另有 tags_1 索引。q 和 tag 同时存在取交集。全文按 textScore 降序、同分 `_id` 升序；纯标签按 created_at 降序、同时间 `_id` 降序。score 是文本相关度而非点赞，不能将字段权重直接当最终分数比例。MongoDB 原生英文默认分词配合空格标签前缀，不是任意中文子串搜索；连写中文、词边界、停用词等会影响命中。

**数组去重 `$addToSet`**：POST 标签使用 `$addToSet/$each`，DELETE 使用 `$pull`；同一条条件更新同步 content、updated_at 和 revision。新增标签立即进入精确标签筛选及全文索引；删除标签也会移除检索前缀，但正文/标题若仍有该词，全文仍可能命中。tags 是唯一标签集合，不存在同一标签重复计数。

请求示意：`{"operator_id":"实际作者ID","tag":"摄影"}` 或 `{"operator_id":"实际作者ID","tags":["摄影","旅行"]}`；tag 与 tags 只能提供一个。首次变更 `matched=1, modified=1`，重复追加/重复删除 `modified=0`；找不到帖子返回 404，非作者返回 403。演示写操作使用隔离入口，不向默认正式服务发送示例写入。

**附近作者热门话题**：[5 公里统计](http://127.0.0.1:5002/api/stats/nearby-tags?longitude=116.4074&latitude=39.9042&radius=5000&limit=10)。第一阶段 `$geoNear` 查半径内全部正常用户，再 `$lookup` 关联他们的全部历史帖子，`$facet` 同时统计用户、帖子和标签。这里 limit 只限制最终话题条数，不能将候选作者截为附近列表的 10 人。

响应含 longitude、latitude、radius_m、user_count、post_count、topics（tag、post_count）、`location_basis: author_current_location`、`time_range: all_history`。按包含该标签的帖子数降序、同数标签名升序。每帖每标签计一次，一帖多标签可给多个话题计数。无候选人或帖子时对应计数为 0、topics=[]。这是“作者当前位置附近的历史话题”，帖子没有发帖地点；没有时段筛选，也不表示实时趋势或附近发布地点。作者移动后历史帖子会随作者进入/离开区域。

发帖榜统计全部帖子，按 count 降序、作者 ID 升序；热门帖筛选严格 `likes > 500`，按 likes 降序、ID 升序，均保留停用作者的公开历史。

## 点赞与历史热度

迁移将原 likes 保留为 base_likes，并置 liked_by=[]；历史赞没有可追溯身份，任何人均不能撤回基数。POST 同一用户第一次新增 `modified=1, liked=true`，再次 POST `modified=0` 且 likes 不变。DELETE 已赞时 `modified=1, liked=false`，再次 DELETE `modified=0`；总数不会减到基数以下。一次条件文档更新同时维护点赞集合与总数，并发不同用户点赞仍各计一次。liked_by 不对外暴露；当前用户是否点赞以写操作响应 liked 为准，详情并未提供个人点赞状态字段。

## 错误与只读联调

| 状态 | 含义与前端处理 |
| --- | --- |
| 200 / 201 | 查询或修改成功 / 创建成功 |
| 400 | JSON 非对象、缺字段、多字段、参数/ID/类型/范围错误；展示 error |
| 403 | 非本人、非作者或操作者已停用；禁止提交 |
| 404 | 用户、帖子或操作者不存在 |
| 409 | 用户名重复、修订冲突、未完成 V2 迁移、无法识别旧前缀等；按 error 重新读取或处理 |
| 503 | MongoDB 异常，返回通用 error；检查 Linux 日志 |

业务错误通常含 `{"error":"只能管理本人发布的帖子","code":"FORBIDDEN"}` 这样的对象，code 为 INVALID_ARGUMENT、FORBIDDEN、NOT_FOUND、CONFLICT 中的一项，普通 ValueError/InvalidId 只有 error，数据库错误也只有 error；前端不能要求所有错误一定有 code。HTTP 方法不支持等 Flask 默认错误可能不是 JSON，需防守处理响应 Content-Type。

Windows PowerShell 只读验收：

```powershell
$base = 'http://127.0.0.1:5002'  # 按 B 版部署时改成 5003
Invoke-RestMethod "$base/health"
Invoke-RestMethod "$base/"
$users = Invoke-RestMethod "$base/api/users?page=1&limit=3"
$users.items
if ($users.items.Count -gt 0) {
    $uid = $users.items[0]._id
    Invoke-RestMethod "$base/api/users/$uid"
    Invoke-RestMethod "$base/api/posts?author_id=$uid&limit=3"
}
$posts = Invoke-RestMethod "$base/api/posts?page=1&limit=3"
if ($posts.items.Count -gt 0) {
    $postId = $posts.items[0]._id
    Invoke-RestMethod "$base/api/posts/$postId"
}
Invoke-RestMethod "$base/api/nearby?radius=5000&limit=10"
$q = [uri]::EscapeDataString('美食')
$tag = [uri]::EscapeDataString('火锅')
Invoke-RestMethod "$base/api/posts/search?q=$q&tag=$tag&page=1&limit=3"
Invoke-RestMethod "$base/api/stats/nearby-tags?radius=5000&limit=10"
Invoke-RestMethod "$base/api/stats/top-authors?limit=5"
Invoke-RestMethod "$base/api/stats/hot-posts?limit=5"
```

V2 交付模拟数据初始为 500 用户、2000 帖子、美食 650、叠加火锅 83；后续正常业务会改变计数。需要实际写入和错误/越权演示，在 Linux 仓库根目录运行 `python 08/code/tests/run_isolated.py --demo business`；该入口拥有独立临时进程并在结束后核对文档快照。完整测试运行 `python 08/code/tests/run_isolated.py`。
