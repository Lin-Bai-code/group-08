"""Shared, non-destructive index definitions."""
INDEX_SPEC = (("users", "location", "2dsphere"),
              ("posts", "content", "text"), ("posts", "author_id", 1))

def ensure_indexes(db):
    return [db[col].create_index([(field, kind)])
            for col, field, kind in INDEX_SPEC]

def verify_indexes(db):
    result = {}
    for col, field, kind in INDEX_SPEC:
        found = False
        if col in db.list_collection_names():
            for idx in db[col].list_indexes():
                if kind == "text":
                    found |= idx.get("weights", {}).get(field) == 1
                else:
                    found |= list(idx["key"].items()) == [(field, kind)]
        result[f"{col}.{field}"] = bool(found)
    return result
