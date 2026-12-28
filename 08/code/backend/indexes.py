"""Version-aware indexes. Only explicit operations replace managed text indexes."""

from schema import model_version

WEIGHTS = {1: {"content": 1}, 2: {"title": 10, "tags": 5, "content": 1}}
TEXT_NAMES = {1: "content_text", 2: "posts_weighted_text"}


def text_indexes(db):
    if "posts" not in db.list_collection_names():
        return []
    return [dict(index) for index in db.posts.list_indexes() if "weights" in index]


def database_version(db):
    data = {
        col: list(db[col].find({}, {"schema_version": 1})) for col in ("users", "posts")
    }
    if not any(data.values()):
        existing = text_indexes(db)
        if existing:
            for version, weights in WEIGHTS.items():
                if dict(existing[0]["weights"]) == weights:
                    return version
    return model_version(data)


def _matches(index, version):
    return (
        dict(index.get("weights", {})) == WEIGHTS[version]
        and list(dict(index["key"]).items()) == [("_fts", "text"), ("_ftsx", 1)]
        and index.get("default_language", "english") == "english"
        and index.get("language_override", "language") == "language"
    )


def _managed(index):
    return any(index["name"] == TEXT_NAMES[v] and _matches(index, v) for v in WEIGHTS)


def set_text_definition(db, definition):
    """Explicit restore of a previously recorded definition, with local recovery."""
    original = text_indexes(db)
    try:
        for index in original:
            db.posts.drop_index(index["name"])
        if definition:
            options = {
                key: value
                for key, value in definition.items()
                if key
                in (
                    "name",
                    "weights",
                    "default_language",
                    "language_override",
                    "textIndexVersion",
                )
            }
            db.posts.create_index(
                [(key, "text") for key in definition["weights"]], **options
            )
    except Exception:
        for index in text_indexes(db):
            db.posts.drop_index(index["name"])
        for index in original:
            options = {
                key: value
                for key, value in index.items()
                if key
                in (
                    "name",
                    "weights",
                    "default_language",
                    "language_override",
                    "textIndexVersion",
                )
            }
            # Preserve the original key, including possible non-text compound fields.
            keys = []
            for key, kind in index["key"].items():
                if key == "_fts":
                    keys.extend((field, "text") for field in index["weights"])
                elif key != "_ftsx":
                    keys.append((key, kind))
            db.posts.create_index(keys, **options)
        raise


def configure_indexes(db, version, replace=False):
    weights = WEIGHTS[version]
    current = text_indexes(db)
    if current and not _matches(current[0], version):
        if not replace:
            raise ValueError("文本索引版本不同，请执行显式索引升级")
        if not _managed(current[0]):
            raise ValueError("未知文本索引定义，拒绝自动替换，请人工核对")
        set_text_definition(db, {"name": TEXT_NAMES[version], "weights": weights})
    elif not current:
        db.posts.create_index(
            [(field, "text") for field in weights],
            weights=weights,
            name=TEXT_NAMES[version],
        )
    result = [
        db.users.create_index([("location", "2dsphere")]),
        db.posts.create_index("author_id"),
    ]
    if version == 2:
        result.append(db.posts.create_index("tags"))
    return result


def ensure_indexes(db, version=None):
    return configure_indexes(db, database_version(db) if version is None else version)


def verify_indexes(db):
    version = database_version(db)
    users = db.users.index_information()
    posts = db.posts.index_information()
    return {
        "users.location": any(
            list(index["key"]) == [("location", "2dsphere")] for index in users.values()
        ),
        "posts.author_id": any(
            list(index["key"]) == [("author_id", 1)] for index in posts.values()
        ),
        "posts.content": any(_matches(index, version) for index in posts.values()),
        **(
            {
                "posts.tags": any(
                    list(index["key"]) == [("tags", 1)] for index in posts.values()
                )
            }
            if version == 2
            else {}
        ),
    }
