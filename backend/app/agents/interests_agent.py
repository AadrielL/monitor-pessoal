"""Agente de Programações & Tecnologia: coleta RSS e páginas web monitoradas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from ..ai.router import HybridAIRouter
from ..db import get_db, utc_now_iso
from ..services.feeds import check_web_watch, fetch_rss_items, parse_keywords
from .base import BaseAgent


class InterestsAgent(BaseAgent):
    name = "interests"
    display_name = "Agente de Programações & Tech"
    description = "Atualiza feeds RSS e sites de eventos, cultura e notícias de programação."
    privacy = "general"

    async def run(
        self,
        db_path: str | Path | None,
        ai_router: HybridAIRouter,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx = context or {}
        http_client: httpx.AsyncClient | None = ctx.get("http_client")

        with get_db(db_path) as conn:
            sources = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM interest_sources WHERE enabled = 1 ORDER BY id ASC"
                ).fetchall()
            ]

        if not sources:
            return {
                "status": "ok",
                "ai_provider": "local-rules",
                "items_processed": 0,
                "summary": "Nenhuma fonte ativa cadastrada.",
                "details": {"sources": 0, "new_items": 0},
            }

        new_items = 0
        checked_sources = 0
        source_errors: list[str] = []
        now = utc_now_iso()

        for src in sources:
            keywords = parse_keywords(src.get("keywords"))
            try:
                if src["source_type"] == "rss":
                    collected = await fetch_rss_items(
                        url=src["url"],
                        source_name=src["name"],
                        topic=src["topic"],
                        keywords=keywords,
                        client=http_client,
                    )
                    new_hash = src.get("last_hash")
                else:
                    watch_res = await check_web_watch(
                        url=src["url"],
                        source_name=src["name"],
                        topic=src["topic"],
                        keywords=keywords,
                        previous_hash=src.get("last_hash"),
                        client=http_client,
                    )
                    collected = watch_res["items"]
                    new_hash = watch_res["new_hash"]

                checked_sources += 1
                with get_db(db_path) as conn:
                    conn.execute(
                        "UPDATE interest_sources SET last_hash = ?, last_checked_at = ? WHERE id = ?",
                        (new_hash, now, src["id"]),
                    )
                    for item in collected:
                        cur = conn.execute(
                            """
                            INSERT OR IGNORE INTO interest_items
                                (source_id, title, url, summary, topic, published_at,
                                 matched_keywords, is_saved, is_read, fingerprint, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                            """,
                            (
                                src["id"],
                                item["title"],
                                item["url"],
                                item["summary"],
                                item["topic"],
                                item["published_at"],
                                item["matched_keywords"],
                                item["fingerprint"],
                                now,
                            ),
                        )
                        if cur.rowcount > 0:
                            new_items += 1
            except Exception as exc:
                source_errors.append(f"{src['name']}: {exc}")

        with get_db(db_path) as conn:
            recent = conn.execute(
                """
                SELECT i.title, i.topic, s.name AS source_name, i.matched_keywords
                FROM interest_items i
                JOIN interest_sources s ON s.id = i.source_id
                ORDER BY i.id DESC
                LIMIT 8
                """
            ).fetchall()

        ai_provider = "local-rules"
        highlights = ""
        if recent and not ctx.get("skip_ai"):
            items_txt = "\n".join(
                f"- [{r['topic']}] {r['title']} ({r['source_name']})" for r in recent
            )
            ai_res = await ai_router.generate(
                prompt=(
                    "Resuma em até 3 destaques curtos em PT-BR as novidades de programação/tech "
                    "e programações de interesse abaixo:\n\n" + items_txt
                ),
                system_prompt="Você é um curador técnico conciso.",
                privacy="general",
                max_tokens=240,
            )
            ai_provider = ai_res["provider"]
            if ai_res["text"]:
                highlights = ai_res["text"]

        status = "warning" if source_errors and checked_sources == 0 else "ok"
        summary = (
            f"{checked_sources}/{len(sources)} fonte(s) atualizada(s), {new_items} novidade(s)."
        )
        if highlights:
            summary = f"{summary}\n{highlights}"
        elif source_errors:
            summary += f" Avisos: {len(source_errors)} fonte(s) falharam."

        return {
            "status": status,
            "ai_provider": ai_provider,
            "items_processed": new_items,
            "summary": summary,
            "details": {
                "checked_sources": checked_sources,
                "total_sources": len(sources),
                "new_items": new_items,
                "errors": source_errors,
            },
        }
