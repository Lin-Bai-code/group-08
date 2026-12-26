# 基于 MongoDB 的社交应用系统

数据库课程设计第 08 组。Linux 同机运行 MongoDB Community 与 Python/Flask 后端，Windows 浏览器展示业务，Compass 通过 SSH 隧道管理数据库。组员独立开发，最终集中部署到 mongodb-group08 虚拟机。

## 当前交付

- #1 环境搭建、users/posts 模型、500 用户与 2000 帖子、三个业务索引、Extended JSON 备份恢复。
- #3 附近的人、帖子文本搜索、标签追加的共享实现、修复与回归测试。
- 初始美食全文检索命中 650 条，随机分布。
- 正式库 SocialAppDB、测试库 SocialAppDB_Test、恢复库 SocialAppDB_Restore 隔离。
- Flask JSON 集成接口可运行。#4 完整前端页面待负责组员集成。

## Linux 快速运行

先安装 MongoDB Community 8.0，并启动 mongod。安装方法及 Windows 访问见 [Linux 部署说明](08/document/Linux部署说明.md)。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python 08/code/backend/00_create_index.py
python 08/code/backend/01_mongodb_demo.py
python 08/code/backend/02_check_db.py --baseline
python -m unittest discover -s tests -v
python 08/code/backend/app.py
```

本机已配置 systemd group08 服务，默认端口 5002，运行手动 Flask 前应先停止该服务以免端口冲突。浏览器可读取 /health、/api/nearby、/api/posts/search?q=美食。POST /api/posts/<id>/tags 接收 JSON 对象，含 tag 字段。

MONGODB_URI 默认 mongodb://127.0.0.1:27017/，MONGODB_DB 默认 SocialAppDB。测试显式选用隔离库，不会切换到正式库。

## 目录

| 路径 | 内容 |
|---|---|
| 08/code/backend | 配置、模型、索引、查询、检查、备份恢复和 Flask API |
| 08/code/deploy | Ubuntu 安装脚本与 systemd 模板 |
| 08/code/frontend | #4 前端交付位置 |
| 08/data/backup | 一份可恢复的初始模拟数据及清单 |
| 08/document | 部署、数据验收、环境和测试记录 |
| tests | CRUD、特色查询、数据生命周期测试 |

## 数据维护

普通初始化保留已有数据。显式重置会清空当前库的用户和帖子，需同时指定 --reset --confirm-db SocialAppDB。备份前暂停写入，还原只允许写 SocialAppDB_Restore。详见 [数据库验收与备份恢复](08/document/数据库验收与备份恢复.md)。

## 协作

沿用 Issue 认领、独立分支、PR 审核流程。请从功能分支提交，由另一位组员审核后合入 main。部署、联调与答辩材料由负责集成的成员汇总。私钥、账号密码和虚拟磁盘不提交仓库。
