from app.services.read_cache import BoundedTTLCache


def test_read_cache_is_bounded_and_returns_isolated_values():
    cache = BoundedTTLCache(max_entries=1, ttl_seconds=30)
    cache.set("first", {"items": [1]})

    retrieved = cache.get("first")
    retrieved["items"].append(2)
    assert cache.get("first") == {"items": [1]}

    cache.set("second", {"items": [3]})
    assert cache.get("first") is None
    assert cache.get("second") == {"items": [3]}
