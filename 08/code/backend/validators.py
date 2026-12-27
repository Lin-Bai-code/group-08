"""Input validation. Public write paths accept explicit fields only."""
import math
from bson import ObjectId
from bson.errors import InvalidId
from errors import BusinessError


def object_id(value, name="id"):
    if isinstance(value, ObjectId):
        return value
    if not isinstance(value, str):
        raise BusinessError(name + " 必须为 ObjectId 字符串")
    try:
        return ObjectId(value)
    except InvalidId:
        raise BusinessError(name + " 格式错误") from None


def text(value, name, maximum, *, allow_empty=False):
    if not isinstance(value, str) or len(value) > maximum or (not allow_empty and not value.strip()):
        raise BusinessError(f"{name} 长度必须为 {'0' if allow_empty else '1'} 至 {maximum}")
    return value


def integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise BusinessError(f"{name} 必须为 {minimum} 至 {maximum} 的整数")
    return value


def coordinates(longitude, latitude, radius=5000):
    try:
        if any(isinstance(v, bool) for v in (longitude, latitude, radius)):
            raise ValueError
        longitude, latitude, radius = map(float, (longitude, latitude, radius))
    except (TypeError, ValueError, OverflowError):
        raise BusinessError("经纬度和半径必须为数值") from None
    if not all(map(math.isfinite, (longitude, latitude, radius))):
        raise BusinessError("经纬度和半径必须是有限数值")
    if not (-180 <= longitude <= 180 and -90 <= latitude <= 90 and 0 <= radius <= 100000):
        raise BusinessError("经纬度或半径超出范围（半径 0 至 100000 米）")
    return longitude, latitude, radius


def fields(payload, allowed, required=()):
    if not isinstance(payload, dict):
        raise BusinessError("需要 JSON 对象")
    if set(payload) - set(allowed):
        raise BusinessError("包含不允许修改的字段")
    if set(required) - set(payload):
        raise BusinessError("缺少必填字段")
    return payload


def tags(values, maximum=10):
    if not isinstance(values, list) or len(values) > maximum:
        raise BusinessError(f"tags 必须为最多 {maximum} 项的数组")
    result = []
    for value in values:
        value = text(value, "tag", 50).strip()
        if value not in result:
            result.append(value)
    return result
