"""Rotas de Programações, Eventos e Notícias de Programação/Tech."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..agents.interests_agent import InterestsAgent
from ..db import get_db, utc_now_iso
from ..security import verify_session

router = APIRouter(prefix="/api/interests", tags=["interests"])


class SourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=5, max_length=400)
    source_type: str = Field(default="rss", pattern="^(rss|web_watch)$")
    topic: str = Field(default="programacao", max_length=60)
    keywords: str = ""
    enabled: int = Field(default=1, ge=0, le=1)


class SourceUpdate(BaseModel):
    name: str | None = None
    topic: str | None = None
    keywords: str | None = None
    enabled: int | None = Field(default=None, ge=0, le=1)


class ItemUpdate(BaseModel):
    is_saved: int | None = Field(default=None, ge=0, le=1)
    is_read: int | None = Field(default=None, ge=0, le=1)


@router.get("/sources")
def list_sources(_: str = Depends(verify_session)) -> dict:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM interest_sources ORDER BY id ASC").fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/sources", status_code=status.HTTP_201_CREATED)
def create_source(body: SourceCreate, _: str = Depends(verify_session)) -> dict:
    now = utc_now_iso()
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM interest_sources WHERE url = ?", (body.url.strip(),)
        ).fetchone()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="URL já cadastrada.")

        cur = conn.execute(
            """
            INSERT INTO interest_sources
                (name, url, source_type, topic, keywords, enabled, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                body.name.strip(),
                body.url.strip(),
                body.source_type,
                body.topic.strip().lower() or "programacao",
                body.keywords.strip(),
                body.enabled,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM interest_sources WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"item": dict(row)}


@router.patch("/sources/{source_id}")
def update_source(
    source_id: int,
    body: SourceUpdate,
    _: str = Depends(verify_session),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in ("name", "topic", "keywords", "enabled"):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            params.append(val)
    if not fields:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nada para atualizar.")

    params.append(source_id)
    with get_db() as conn:
        cur = conn.execute(f"UPDATE interest_sources SET {', '.join(fields)} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fonte não encontrada.")
        row = conn.execute("SELECT * FROM interest_sources WHERE id = ?", (source_id,)).fetchone()
    return {"item": dict(row)}


@router.delete("/sources/{source_id}")
def delete_source(source_id: int, _: str = Depends(verify_session)) -> dict:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM interest_sources WHERE id = ?", (source_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fonte não encontrada.")
    return {"ok": True}


@router.get("/items")
def list_interest_items(
    topic: str | None = None,
    saved: str | None = None,
    limit: int = 50,
    _: str = Depends(verify_session),
) -> dict:
    clauses: list[str] = []
    params: list[Any] = []

    if topic and topic != "all":
        clauses.append("i.topic = ?")
        params.append(topic)
    if saved == "1":
        clauses.append("i.is_saved = 1")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(min(150, max(1, limit)))

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT i.*, s.name AS source_name
            FROM interest_items i
            JOIN interest_sources s ON s.id = i.source_id
            {where_sql}
            ORDER BY i.is_saved DESC, i.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.patch("/items/{item_id}")
def update_interest_item(
    item_id: int,
    body: ItemUpdate,
    _: str = Depends(verify_session),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    if body.is_saved is not None:
        fields.append("is_saved = ?")
        params.append(body.is_saved)
    if body.is_read is not None:
        fields.append("is_read = ?")
        params.append(body.is_read)

    if not fields:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nada para atualizar.")
    params.append(item_id)

    with get_db() as conn:
        cur = conn.execute(f"UPDATE interest_items SET {', '.join(fields)} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item não encontrado.")
        row = conn.execute(
            """
            SELECT i.*, s.name AS source_name
            FROM interest_items i
            JOIN interest_sources s ON s.id = i.source_id
            WHERE i.id = ?
            """,
            (item_id,),
        ).fetchone()
    return {"item": dict(row)}


@router.post("/sync")
async def sync_interests(_: str = Depends(verify_session)) -> dict:
    report = await InterestsAgent().execute()
    return {"ok": report["status"] != "error", "report": report}
