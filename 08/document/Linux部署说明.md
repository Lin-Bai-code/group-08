# Linux 后端部署说明

本项目采用组员独立开发、集中联调。最终在 mongodb-group08 虚拟机验收和答辩，组员也可在自己的 Ubuntu 中复现。MongoDB 与 Python 后端同机运行。

## 1. 获取代码和依赖

已验证 Ubuntu Server 24.04.5 LTS amd64、Python 3.12、MongoDB Community 8.0.40。CPU 需支持 AVX。建议 4 核、6 GiB 内存和 40 GiB 磁盘。其他 Linux 发行版应按照 MongoDB 对应官方安装指南部署。

```bash
git clone https://github.com/Lin-Bai-code/group-08.git
cd group-08
# 若功能分支尚未合入 main，切换到本次交付的分支。
git switch 'issue#1-MongoDB-base-&-tools-camdies'
sudo bash 08/code/deploy/install_mongodb_ubuntu.sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-verified.txt
export MONGODB_URI='mongodb://127.0.0.1:27017/'
export MONGODB_DB=SocialAppDB
```

提交尚未推送时，由交付者提供仓库副本或补丁。以上远程分支命令应在本次提交推送后使用。本机实际项目目录为 /home/neo4j/group-08。

MongoDB 官方安装依据见 [Ubuntu 8.0 文档](https://www.mongodb.com/docs/v8.0/tutorial/install-mongodb-on-ubuntu/)。安装脚本使用官方签名的软件源，不改现有数据库的数据目录或监听地址。首次安装默认本机回环监听，核对 /etc/mongod.conf 中 bindIp 后再使用。

## 2. 首次初始化

```bash
python 08/code/backend/00_create_index.py
python 08/code/backend/01_mongodb_demo.py
python 08/code/backend/02_check_db.py --baseline
python 08/code/backend/01_mongodb_demo.py --demo
```

初始标准为 users 500 条、posts 2000 条、全文搜索美食 650 条。作者 ID 引用有效，三个业务索引同时存在。重复初始化保留现有数据，部分数据也不会自动清空，可用检查脚本查明差异。

只有明确要丢弃当前演示数据时，才执行重置命令。

```bash
python 08/code/backend/01_mongodb_demo.py --reset --confirm-db SocialAppDB
```

初始化随机种子固定，但新建文档的 ObjectId 会变化。需要跨环境保留相同 ID 时，使用 Extended JSON 备份。

## 3. 三库和测试

| 数据库 | 用途 |
|---|---|
| SocialAppDB | 正式演示及 Flask 默认目标 |
| SocialAppDB_Test | 自动化测试，每次可重建 |
| SocialAppDB_Restore | 备份恢复验收 |

```bash
python -m unittest discover -s tests -v
```

测试显式使用测试库及恢复库，不依赖环境变量决定写入目标。请避免在测试同时执行恢复验收，两者都可能重建恢复库。URI 可通过 MONGODB_URI 指向本机的其他端口，库名只接受表内的三个值。

## 4. 启动后端

开发时可运行 Flask，默认监听 Linux 的 5002 端口。

```bash
python 08/code/backend/app.py
```

稳定演示建议使用 Gunicorn。以下命令在仓库根目录执行。

```bash
.venv/bin/gunicorn --chdir 08/code/backend --workers 2 --bind 0.0.0.0:5002 'app:create_app()'
```

仓库提供 systemd 模板。按自己的用户名和仓库绝对路径替换 USER、PROJECT，再安装服务。

```bash
sed -e "s|User=USER|User=$(id -un)|" -e "s|PROJECT|$(pwd)|g" 08/code/deploy/group08.service > /tmp/group08.service
sudo install -m 644 /tmp/group08.service /etc/systemd/system/group08.service
sudo systemctl daemon-reload
sudo systemctl enable --now group08
systemctl status group08 --no-pager
curl -fsS http://127.0.0.1:5002/health
```

本机已部署为 group08 服务，依赖 mongod，均开机自启。更换代码后执行 sudo systemctl restart group08。

| HTTP 请求 | 行为 |
|---|---|
| GET / | 显示本后端与可用接口的 JSON 说明 |
| GET /health | 检查数据库连接及当前库 |
| GET /api/nearby | 默认坐标附近 5000 米内最近 10 人 |
| GET /api/nearby?longitude=116.4074&latitude=39.9042&radius=5000&limit=10 | 参数化查询，附距离米值 |
| GET /api/posts/search?q=美食 | 返回 total、相关度及前 10 条帖子 |
| POST /api/posts/<帖子ObjectId>/tags | JSON 请求体含 tag，返回 matched、modified、tags |

这些接口与 #3 演示共用函数，便于组员接入。#4 完整业务页面尚未随本次交付实现。修改标签会正常写正式库；演示去重函数则在结束后恢复自己的临时改动。

## 5. Windows 访问当前虚拟机

现有 Host-Only 网卡异常，本机采用 NAT 端口转发，均绑定 Windows 127.0.0.1。

- SSH 使用 127.0.0.1:2228。
- 浏览器打开 http://127.0.0.1:5002/health 或 /api/nearby。
- Linux 保持独立系统与 10.0.2.15 地址，MongoDB 仅绑定 Linux 回环地址。
- 其他组员若使用 Host-Only 或桥接，浏览器改为其 Linux IP:5002，并在防火墙允许客户端访问 Web 和 SSH 端口。

Compass 可使用外部 OpenSSH 隧道。将 KEY_FILE 和 USER 替换为自己的密钥路径及 Linux 用户。本机 Linux 用户为 neo4j，密钥在原环境 private 目录，本地管理脚本已配置，密钥不在 Git 中。

```powershell
ssh -N -p 2228 -i KEY_FILE -L 127.0.0.1:27018:127.0.0.1:27017 USER@127.0.0.1
```

保持隧道运行，在 Compass 连接 mongodb://127.0.0.1:27018/?directConnection=true。本机 Compass 版本为 1.55.0。也可在 Compass 的 SSH 选项卡设置同样的 SSH 主机、端口和密钥。

## 6. 常见问题

- 数据库连接失败，先运行 systemctl status mongod，再检查 URI、服务日志和监听端口。
- Web 无响应，检查 systemctl status group08 和 journalctl -u group08 -n 50，然后检查端口转发或 Linux 防火墙。
- 文本索引冲突，先查看 02_check_db.py 结果与 posts 索引，确认冲突定义再人工处理。脚本不会删除其他索引。
- 已有数据不满足基准，检查是否经过 CRUD 联调。保留业务数据时使用普通检查；重建基准需显式重置。
- 测试会重建测试库，恢复验收会覆盖恢复库，均不应用于保存业务数据。
- 虚拟机关机较慢时先观察控制台，等待正常退出。日常使用本机目录中的 Start-VM.cmd、Connect-SSH.cmd、Shutdown-VM.cmd。
- 本机 VirtualBox 在线快照出现不稳定状态错误，避免对运行中副本拍快照。采用应用数据备份，待完全关机再考虑虚拟机快照。
