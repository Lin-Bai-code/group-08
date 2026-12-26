"""MongoDB configuration. URI credentials belong in the environment."""
import argparse
import os
from pymongo import MongoClient

DEMO_DB = "SocialAppDB"
TEST_DB = "SocialAppDB_Test"
RESTORE_DB = "SocialAppDB_Restore"
DATABASES = (DEMO_DB, TEST_DB, RESTORE_DB)

def validate_database(name):
    if name not in DATABASES:
        raise ValueError("数据库必须为 " + ", ".join(DATABASES))
    return name

def connect():
    return MongoClient(os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017/"),
                       serverSelectionTimeoutMS=5000)

def select_database(client, name=None):
    return client[validate_database(name if name is not None else
                                   os.getenv("MONGODB_DB", DEMO_DB))]

def require_target(name, expected):
    if name != expected:
        raise ValueError("此操作只允许目标库 " + expected)

def parser(description):
    result = argparse.ArgumentParser(description=description)
    result.add_argument("--db", choices=DATABASES,
                        default=os.getenv("MONGODB_DB", DEMO_DB))
    return result

# Compatibility for the existing #2 backend. Tests choose their DB explicitly.
client = connect()
db = select_database(client)
users, posts = db.users, db.posts

if __name__ == "__main__":
    print(client.admin.command("ping"))
    print("database:", db.name)
