@app.get("/weather/{city}")
async def weather(city: str):
    cache_key = f"weather:{OWNER}:{city.strip().lower()}"
    cached = await app.state.redis.get(cache_key)
    if cached is not None:
        result = json.loads(cached)
        result["source"] = "cache"
        return result

    result = await fetch_weather(city)
    if "error" in result:
        return result

    result["source"] = "api"
    await app.state.redis.setex(
        cache_key,
        CACHE_TTL,
        json.dumps(result, ensure_ascii=False),
    )
    return result


@app.get("/cache/stats")
async def cache_stats():
    prefix = f"weather:{OWNER}:"
    cities = [
        key[len(prefix):]
        async for key in app.state.redis.scan_iter(match=prefix + "*")
    ]
    return {
        "owner": OWNER,
        "ttl_seconds": CACHE_TTL,
        "cached_count": len(cities),
        "cached_cities": sorted(cities),
    }
