"""Explicit versioned text-index upgrade or journal rollback."""

import sys, json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code/backend"))
from mongo_config import connect, parser, select_database
from indexes import configure_indexes, text_indexes, set_text_definition

if __name__ == "__main__":
    p = parser("显式升级文本索引，保留其他索引")
    p.add_argument("--version", type=int, choices=(1, 2), default=2)
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--confirm-db", required=True)
    p.add_argument("--rollback", action="store_true")
    a = p.parse_args()
    if a.db != a.confirm_db:
        p.error("目标库确认不一致")
    with connect() as c:
        db = select_database(c, a.db)
        if a.rollback:
            record = json.loads(a.journal.read_text(encoding="utf8"))
            if record["database"] != db.name:
                raise ValueError("记录目标不一致")
            set_text_definition(db, record["indexes"][0] if record["indexes"] else None)
        else:
            if a.journal.exists():
                raise ValueError("记录已存在，请使用新路径")
            a.journal.write_text(
                json.dumps(
                    {"database": db.name, "indexes": text_indexes(db)},
                    ensure_ascii=False,
                ),
                encoding="utf8",
            )
            configure_indexes(db, a.version, replace=True)
        print(text_indexes(db))
