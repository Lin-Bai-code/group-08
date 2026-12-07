"""
MongoDB连接配置
"""
from pymongo import MongoClient

# 本地MongoDB默认地址
client = MongoClient('mongodb://localhost:27017/')

# 选择数据库
db = client['SocialAppDB']

# 集合（相当于SQL的表）
users = db['users']
posts = db['posts']

def test_connection():
    try:
        client.admin.command('ping')
        print("✅ MongoDB连接成功！")
        print(f"数据库: {db.name}")
        print(f"集合: {users.name}, {posts.name}")
    except Exception as e:
        print(f"❌ 连接失败: {e}")

if __name__ == "__main__":
    test_connection()
