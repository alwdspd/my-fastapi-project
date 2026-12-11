import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import AnyHttpUrl, BaseModel, Field, TypeAdapter, field_validator

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent / "data"))
DB_PATH = DATA_DIR / "shorturl.sqlite3"
HTTP_URL = TypeAdapter(AnyHttpUrl)
MISSING_LINK = {404: {"description": "Короткая ссылка не найдена"}}


class ShortenInput(BaseModel):
    url: str = Field(
        examples=["https://example.com/articles?category=python"],
        json_schema_extra={"format": "uri"},
    )

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        value = value.strip()
        if "\\" in value or any(ord(char) < 33 or ord(char) == 127 for char in value):
            raise ValueError("URL содержит недопустимые символы")
        parsed = urlsplit(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Укажите полный HTTP- или HTTPS-адрес")
        HTTP_URL.validate_python(value)
        return value


class LinkInfo(BaseModel):
    short_id: str
    full_url: str


class ShortenedLink(LinkInfo):
    short_url: str


@contextmanager
def database():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS links (
                short_id TEXT PRIMARY KEY NOT NULL,
                full_url TEXT NOT NULL
            )
        """)
    yield


app = FastAPI(title="Short URL API", lifespan=lifespan)


def find_url(short_id: str) -> str:
    with database() as connection:
        row = connection.execute(
            "SELECT full_url FROM links WHERE short_id = ?", (short_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Короткая ссылка не найдена")
    return row[0]


@app.post("/shorten", status_code=status.HTTP_201_CREATED, summary="Сократить ссылку")
def shorten(payload: ShortenInput, request: Request) -> ShortenedLink:
    with database() as connection:
        for _ in range(10):
            short_id = secrets.token_urlsafe(9)
            cursor = connection.execute(
                "INSERT INTO links (short_id, full_url) VALUES (?, ?) "
                "ON CONFLICT(short_id) DO NOTHING",
                (short_id, payload.url),
            )
            if cursor.rowcount == 1:
                return ShortenedLink(
                    short_id=short_id,
                    full_url=payload.url,
                    short_url=str(request.url_for("follow_link", short_id=short_id)),
                )
    raise HTTPException(status_code=503, detail="Повторите попытку сокращения ссылки")


@app.get("/stats/{short_id}", responses=MISSING_LINK, summary="Получить данные ссылки")
def link_stats(short_id: str) -> LinkInfo:
    return LinkInfo(short_id=short_id, full_url=find_url(short_id))


@app.get(
    "/{short_id}",
    response_class=RedirectResponse,
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    responses=MISSING_LINK,
    summary="Перейти по короткой ссылке",
)
def follow_link(short_id: str) -> RedirectResponse:
    return RedirectResponse(url=find_url(short_id))
