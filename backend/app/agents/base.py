"""Classe base com registro automático de execuções em agent_runs."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from ..ai.router import HybridAIRouter
from ..db import get_db, utc_now_iso


class BaseAgent(ABC):
    name: str = "base"
    display_name: str = "Agente Base"
    description: str = ""
    privacy: str = "private"

    @abstractmethod
    async def run(
        self,
        db_path: str | Path | None,
        ai_router: HybridAIRouter,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Executa a rotina do agente e retorna resumo estruturado."""

    async def execute(
        self,
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        router = ai_router or HybridAIRouter(db_path)
        started_at = utc_now_iso()
        status = "ok"
        ai_provider = "local-rules"
        items_processed = 0
        summary = ""
        details: dict[str, Any] = {}

        try:
            result = await self.run(db_path, router, context or {})
            status = str(result.get("status", "ok"))
            ai_provider = str(result.get("ai_provider", "local-rules"))
            items_processed = int(result.get("items_processed", 0))
            summary = str(result.get("summary", ""))
            details = dict(result.get("details") or {})
        except Exception as exc:
            status = "error"
            summary = f"Falha no agente {self.display_name}: {exc}"
            details = {"error": str(exc)}

        finished_at = utc_now_iso()
        with get_db(db_path) as conn:
            conn.execute(
                """
                INSERT INTO agent_runs
                    (agent_name, status, ai_provider, items_processed, summary, details_json, started_at, finished_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.name,
                    status,
                    ai_provider,
                    items_processed,
                    summary[:1000],
                    json.dumps(details, ensure_ascii=False),
                    started_at,
                    finished_at,
                ),
            )

        return {
            "agent": self.name,
            "display_name": self.display_name,
            "status": status,
            "ai_provider": ai_provider,
            "items_processed": items_processed,
            "summary": summary,
            "details": details,
            "started_at": started_at,
            "finished_at": finished_at,
        }
