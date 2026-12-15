import socket
from datetime import datetime, timezone
import json
from redis.asyncio import Redis
from redis.exceptions import RedisError
from contextlib import asynccontextmanager
import asyncpg
from fastapi import HTTPException

from fastapi import FastAPI
from pydantic import BaseModel
import os
import httpx

CACHE_TTL = int(os.getenv("CACHE_TTL", "120"))
if CACHE_TTL <= 0:
    raise ValueError("CACHE_TTL must be positive")

@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set")
    pool = await asyncpg.create_pool(
        dsn=database_url,
        min_size=1,
        max_size=5,
        timeout=5,
        command_timeout=5,
    )
    try:
        async with pool.acquire(timeout=5) as connection:
            await connection.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id BIGSERIAL PRIMARY KEY,
                    owner TEXT NOT NULL,
                    text TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        app.state.db_pool = pool
        async with Redis.from_url(
            os.environ["REDIS_URL"],
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
        ) as redis_client:
            await redis_client.ping()
            app.state.redis = redis_client
            yield
    finally:
        await pool.close()


app = FastAPI(title="Personal Assistant", lifespan=lifespan)

OWNER = os.getenv("APP_OWNER", "anonymous")
SECRET_KEY = os.getenv("APP_SECRET", "default_secret")


class Note(BaseModel):
    text: str




@app.get("/")
async def root():
    return {
        "message": f"👋 Привет, {OWNER}! ЛР6: обновление через CI/CD.",
        "service": "personal-assistant",
        "hostname": socket.gethostname(),
        "server_time": datetime.now(timezone.utc).isoformat(),
        "version": "1.0",
        "endpoints": ["/me", "/notes", "/weather/{city}", "/secret/{key}"],
    }


@app.get("/health")
async def health():
    try:
        async with app.state.db_pool.acquire(timeout=5) as connection:
            await connection.fetchval("SELECT 1")
        await app.state.redis.ping()
    except (asyncpg.PostgresError, RedisError, OSError, TimeoutError) as error:
        raise HTTPException(status_code=503, detail="Database or cache unavailable") from error
    return {"status": "healthy", "owner": OWNER, "database": "connected", "redis": True, "hostname": socket.gethostname(), "server_time": datetime.now(timezone.utc).isoformat()}


@app.get("/me")
async def me():
    return {
        "owner": OWNER,
        "secret_prefix": SECRET_KEY[:6]
        if SECRET_KEY != "default_secret"
        else "NOT_SET",
    }


@app.get("/secret/{key}")
async def secret(key: str):
    """Secret endpoint - checking environment variables"""
    if key == SECRET_KEY:
        return {
            "flag": f"LAB2_SUCCESS_{OWNER.upper()}",
            "message": "The secret key is correct!",
        }
    return {
        "error": "The secret key is incorrect",
        "hint": "Check the APP_SECRET environment variable",
    }


WEATHER_CODES: dict[int, str] = {
    0: "☀️ Ясно", 1: "🌤 Малооблачно", 2: "⛅ Переменная облачность",
    3: "☁️ Пасмурно", 45: "🌫 Туман", 48: "🌫 Изморозь",
    51: "🌦 Лёгкая морось", 53: "🌦 Морось", 55: "🌧 Сильная морось",
    61: "🌧 Небольшой дождь", 63: "🌧 Дождь", 65: "🌧 Сильный дождь",
    71: "🌨 Небольшой снег", 73: "🌨 Снег", 75: "❄️ Сильный снег",
    80: "🌦 Ливень", 81: "🌧 Сильный ливень", 82: "⛈ Штормовой ливень",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Сильная гроза с градом",
}


async def fetch_weather(city: str):
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            geo_resp = await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "ru"},
            )
            geo_data = geo_resp.json()

            if not geo_data.get("results"):
                return {"error": f"City «{city}» not found"}

            location = geo_data["results"][0]
            lat = location["latitude"]
            lon = location["longitude"]
            city_name = location.get("name", city)
            country = location.get("country", "")

            weather_resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
                },
            )
            weather_data = weather_resp.json()["current"]

            code = weather_data.get("weather_code", -1)

            return {
                "city": city_name,
                "country": country,
                "coordinates": {"lat": lat, "lon": lon},
                "temperature_c": weather_data["temperature_2m"],
                "humidity_pct": weather_data["relative_humidity_2m"],
                "wind_km_h": weather_data["wind_speed_10m"],
                "condition": WEATHER_CODES.get(code, f"Code {code}"),
            }
    except Exception as e:
        return {"error": f"Failed to get weather: {type(e).__name__}: {e}"}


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



@app.post("/notes")
async def create_note(note: Note):
    async with app.state.db_pool.acquire(timeout=5) as connection:
        async with connection.transaction():
            note_id = await connection.fetchval(
                "INSERT INTO notes (owner, text) VALUES ($1, $2) RETURNING id",
                OWNER,
                note.text,
            )
            total = await connection.fetchval(
                "SELECT COUNT(*) FROM notes WHERE owner = $1", OWNER
            )
    return {"status": "saved", "note_id": note_id, "total": total}


@app.get("/notes")
async def list_notes():
    async with app.state.db_pool.acquire(timeout=5) as connection:
        rows = await connection.fetch(
            "SELECT text FROM notes WHERE owner = $1 ORDER BY id", OWNER
        )
    texts = [row["text"] for row in rows]
    return {"notes": texts, "count": len(texts)}

