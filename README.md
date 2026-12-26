# 第 08 组 · MongoDB 社交应用

Windows 浏览器 → VirtualBox NAT → Ubuntu 上的 Flask / Gunicorn → 同机 MongoDB。当前提供 JSON 接口和数据库演示脚本，业务页面由 [#4](https://github.com/Lin-Bai-code/group-08/issues/4) 接入。

## 从这里开始

| 目的 | 入口 |
| --- | --- |
| 首次安装，或从 Windows 把当前代码迁到 Linux | [后端环境部署](08/document/后端环境部署.md) |
| 用随仓库文件初始化空库，或生成模拟数据 | [数据库文件导入](08/document/数据库文件导入.md) |
| 导出数据、验证备份、演练恢复 | [数据库恢复指引](08/document/数据库恢复指引.md) |
| 查看请求参数、响应和错误处理 | [API](08/document/API.md) |
| 接入首页和帖子搜索页 | [前端构建指引](08/document/前端构建指引.md) |

## 项目结构

| 路径 | 职责 |
| --- | --- |
| [08/data/init](08/data/init) | 建索引、生成数据、检查数据库、从文件导入 |
| [08/data/backup](08/data/backup) | 按版本存放 users、posts 与 manifest |
| [08/code/backend](08/code/backend) | 数据模型、数据库操作、演示、备份恢复实现及 HTTP 服务 |
| [08/code/frontend](08/code/frontend) | 预留的前端目录 |
| [08/code/deploy](08/code/deploy) | Ubuntu 安装脚本和 systemd 服务模板 |
| [08/code/tests](08/code/tests) | CRUD、特色功能、备份恢复及隔离验收 |
| [运行依赖](08/code/requirements.txt) · [已验证版本](08/code/requirements-verified.txt) | 开发及复现环境 |
| [08/document](08/document) | 部署、导入、恢复、接口与前端指引 |

## 已部署环境

启动虚拟机后，从 Windows 打开 [健康检查](http://127.0.0.1:5002/health)、[附近的人](http://127.0.0.1:5002/api/nearby) 或 [搜索美食](http://127.0.0.1:5002/api/posts/search?q=美食)。若服务已停止，在 Linux 仓库根目录运行以下命令。

```bash
sudo systemctl start mongod group08
source .venv/bin/activate
python 08/data/init/02_check_db.py
python 08/code/tests/run_isolated.py
```

测试使用独立临时 MongoDB 进程。日常启动无需重新导入数据。
