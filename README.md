# 基于 MongoDB 的社交应用系统

本项目为《数据库系统原理》课程作业二（NoSQL 数据库应用）。项目以社交应用为场景，使用文档数据库 MongoDB 完成了一个可运行的小型社交系统，包含用户信息、朋友圈帖子与“附近的人”三类数据。项目使用了 Flask 搭建 Web 客户端，并提供完整的数据模型设计、索引优化与特色查询演示。

## 📂 项目目录结构

所有项目核心文件存放在 08 组号文件夹下：
- 08/data/：存放数据库建索引脚本、数据导出脚本以及 Extended JSON 备份数据。
- 08/code/：存放前后端编程脚本（包含数据生成演示、数据库检查、Flask 客户端及连接配置）。
- 08/document/：存放项目最终设计与实现报告。
- 08/小组成员自我评价得分.txt：存放组员的自我评价与贡献说明。

## 🚀 快速开始

### 1. 环境准备
- 启动 MongoDB 服务（默认监听 127.0.0.1:27017）。
- 安装 Python 依赖：
  pip install pymongo faker flask

### 2. 运行步骤
按以下顺序在终端执行脚本：
- 步骤 1：建集合与三个索引
  python 08/data/00_create_index.py
- 步骤 2：生成数据并演示 CRUD 与特色功能
  python 08/code/01_mongodb_demo.py
- 步骤 3：核对文档数与索引清单
  python 08/code/02_check_db.py
- 步骤 4：启动 Web 客户端
  python 08/code/app.py
  （启动后访问 http://127.0.0.1:5000 体验）

## 🤝 团队协作规范

1. 任务认领：所有功能模块已在 Issues 页面按 area 标签分类（如 area: code-backend），组员在 Issue 右侧将自己设为 Assignee 即视为认领。
2. 分支开发：禁止直接向 main 分支提交代码。认领任务后，请拉取如 feature/backend-crud 的独立分支进行开发。
3. 合并请求：完成开发后发起 Pull Request，需至少一名其他组员审核后合并至 main 分支。
