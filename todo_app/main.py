import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path as ApiPath, Response, status
from pydantic import BaseModel, StringConstraints

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent / "data"))
DB_PATH = DATA_DIR / "todo.sqlite3"

ItemId = Annotated[int, ApiPath(ge=1, le=2**63 - 1)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
MISSING_ITEM = {404: {"description": "Задача не найдена"}}


class ItemInput(BaseModel):
    title: Title
    description: str | None = None
    completed: bool = False


class Item(ItemInput):
    id: int


@contextmanager
def database():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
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
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1))
            )
        """)
    yield


app = FastAPI(title="ToDo API", lifespan=lifespan)


def find_item(row: sqlite3.Row | None) -> Item:
    if row is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return Item(**row)


@app.post("/items", status_code=status.HTTP_201_CREATED, summary="Создать задачу")
def create_item(item: ItemInput) -> Item:
    with database() as connection:
        row = connection.execute(
            """
            INSERT INTO items (title, description, completed)
            VALUES (?, ?, ?)
            RETURNING id, title, description, completed
            """,
            (item.title, item.description, item.completed),
        ).fetchone()
    return Item(**row)


@app.get("/items", summary="Получить список задач")
def list_items() -> list[Item]:
    with database() as connection:
        rows = connection.execute(
            "SELECT id, title, description, completed FROM items ORDER BY id"
        ).fetchall()
    return [Item(**row) for row in rows]


@app.get("/items/{item_id}", responses=MISSING_ITEM, summary="Получить задачу")
def get_item(item_id: ItemId) -> Item:
    with database() as connection:
        row = connection.execute(
            "SELECT id, title, description, completed FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
    return find_item(row)


@app.put("/items/{item_id}", responses=MISSING_ITEM, summary="Заменить задачу")
def update_item(item_id: ItemId, item: ItemInput) -> Item:
    with database() as connection:
        row = connection.execute(
            """
            UPDATE items SET title = ?, description = ?, completed = ?
            WHERE id = ?
            RETURNING id, title, description, completed
            """,
            (item.title, item.description, item.completed, item_id),
        ).fetchone()
    return find_item(row)


@app.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=MISSING_ITEM,
    summary="Удалить задачу",
)
def delete_item(item_id: ItemId) -> Response:
    with database() as connection:
        deleted = connection.execute(
            "DELETE FROM items WHERE id = ?", (item_id,)
        ).rowcount
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
