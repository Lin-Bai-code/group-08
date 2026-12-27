# 第 08 组 · MongoDB 社交应用

Windows 前端 / 浏览器 → VirtualBox NAT → Ubuntu Flask / Gunicorn → 同机 MongoDB。后端已提供用户资料、帖子、点赞、检索和区域分析 JSON 接口；[#4](https://github.com/Lin-Bai-code/group-08/issues/4) 自行选择 1–2 个业务接入页面。

## 从这里开始

| 目的 | 入口 |
| --- | --- |
| 从零安装 VirtualBox、Ubuntu、MongoDB、Python，配置 NAT 与服务 | [后端环境部署](08/document/后端环境部署.md) |
| 首次向空库导入交付 V2 数据，或生成模拟数据 | [数据库文件导入](08/document/数据库文件导入.md) |
| 停写备份、V1 原样恢复、V2 预检迁移与日志回退 | [数据库恢复指引](08/document/数据库恢复指引.md) |
| 全部接口、字段、operator_id、权限、分页与错误 | [API](08/document/API.md) |
| Windows 前端与 Linux 后端联调、演示与验收 | [前端构建指引](08/document/前端构建指引.md) |

## 项目结构

| 路径 | 职责 |
| --- | --- |
| [08/data/init](08/data/init) | 索引、模拟数据、只读检查、空库导入、显式模型/索引迁移 |
| [08/data/backup](08/data/backup) | 保留 V1，并交付 V2 的 users、posts、manifest 完整文件组 |
| [08/code/backend](08/code/backend) | 业务模块、HTTP API、特色命令、备份恢复与本地管理 |
| [08/code/frontend](08/code/frontend) | #4 预留目录，当前没有已交付业务页面 |
| [08/code/deploy](08/code/deploy) | Ubuntu 安装、systemd 模板、隔离升级与回退演练 |
| [08/code/tests](08/code/tests) | 基线、模型、业务 API、并发、双版本恢复和隔离演示 |
| [08/code/benchmarks](08/code/benchmarks) | 独立临时 MongoDB 的索引对照与执行计划输出 |
| [运行依赖](08/code/requirements.txt) · [验证版本](08/code/requirements-verified.txt) | 开发范围与 Ubuntu 验证快照 |
| [08/document](08/document) | 本 README 索引的五份指南 |

## 已部署环境快速检查

启动虚拟机后，在 Windows 打开 [健康检查](http://127.0.0.1:5002/health)、[附近的人](http://127.0.0.1:5002/api/nearby)、[美食搜索](http://127.0.0.1:5002/api/posts/search?q=美食)、[附近热门话题](http://127.0.0.1:5002/api/stats/nearby-tags)。这些链接只读。

Linux 仓库根目录的日常启动与检查：

```bash
sudo systemctl start mongod group08
source .venv/bin/activate
python 08/data/init/02_check_db.py
```

隔离验收和写入业务演示会自行创建临时 mongod，结束后清理；日常启动不必重新导入。

```bash
python 08/code/tests/run_isolated.py
python 08/code/tests/run_isolated.py --demo business
```

`SocialAppDB` 为正式库，`SocialAppDB_Test`、`SocialAppDB_Restore` 是逻辑用途名称；同一实例上的测试库仍可能存放他人结果，优先使用上述独立进程入口。完整运行条件、特色命令、性能复现及结果边界见五份指南。
