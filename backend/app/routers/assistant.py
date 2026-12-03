"""Rotas do Copiloto ReAct, Aval Financeiro, Propostas (Human-in-the-Loop) e Memória Episódica."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..agents.react_orchestrator import (
    ReActOrchestrator,
    _row_to_proposal,
    execute_proposal,
    reject_proposal,
    tool_simulate_financial_aval,
)
from ..db import get_db
from ..security import get_current_user

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class ReactRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    scope: str = Field(default="personal", pattern="^(personal|couple|all)$")


class ProposalApproveRequest(BaseModel):
    amount: float | None = Field(default=None, gt=0)
    is_estimated: bool | None = None
    estimated_min: float | None = Field(default=None, ge=0)
    estimated_max: float | None = Field(default=None, ge=0)
    description: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = None
    status: str | None = Field(default=None, pattern="^(paid|pending)$")
    due_date: str | None = None
    scope: str | None = Field(default=None, pattern="^(personal|couple)$")
    notes: str | None = None
    mark_paid: bool | None = None


@router.post("/react")
async def run_react_copilot(
    body: ReactRequest,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    orchestrator = ReActOrchestrator()
    return await orchestrator.run(
        text=body.message.strip(),
        user=current_user,
        scope=body.scope,
        background_tasks=background_tasks,
    )


@router.post("/chat/stream")
async def stream_chat_copilot(
    body: ReactRequest,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
) -> StreamingResponse:
    orchestrator = ReActOrchestrator()

    async def event_stream():
        async for evt in orchestrator.stream_run(
            text=body.message.strip(),
            user=current_user,
            scope=body.scope,
            background_tasks=background_tasks,
        ):
            yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
        background=background_tasks,
    )


@router.get("/aval")
def get_financial_aval(
    scope: str = "personal",
    extra_expense: float = 0.0,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    uid = int(current_user["id"])
    eff_scope = scope if scope in {"personal", "couple", "all"} else "personal"
    with get_db() as conn:
        aval = tool_simulate_financial_aval(
            conn,
            uid=uid,
            scope=eff_scope,
            extra_expense=max(0.0, float(extra_expense or 0.0)),
        )
    return {"ok": True, "scope": eff_scope, **aval}


@router.get("/proposals")
def list_proposals(
    status_filter: str = "pending",
    limit: int = 30,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    uid = int(current_user["id"])
    st = status_filter if status_filter in {"pending", "approved", "rejected", "all"} else "pending"
    with get_db() as conn:
        if st == "all":
            rows = conn.execute(
                "SELECT * FROM assistant_proposals WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (uid, min(100, max(1, limit))),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM assistant_proposals WHERE user_id = ? AND status = ? ORDER BY id DESC LIMIT ?",
                (uid, st, min(100, max(1, limit))),
            ).fetchall()
    return {"items": [_row_to_proposal(r) for r in rows]}


@router.post("/proposals/{proposal_id}/approve")
def approve_proposal(
    proposal_id: int,
    body: ProposalApproveRequest | None = None,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    overrides = body.model_dump(exclude_none=True) if body is not None else {}
    try:
        return execute_proposal(
            proposal_id=proposal_id,
            user_id=int(current_user["id"]),
            overrides=overrides,
        )
    except ValueError as exc:
        msg = str(exc)
        code = status.HTTP_404_NOT_FOUND if "não encontrad" in msg.lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=msg) from exc


@router.post("/proposals/{proposal_id}/reject")
def reject_assistant_proposal(
    proposal_id: int,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return reject_proposal(proposal_id=proposal_id, user_id=int(current_user["id"]))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/memories")
def list_memories(
    status_filter: str = "active",
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    uid = int(current_user["id"])
    with get_db() as conn:
        if status_filter == "all":
            rows = conn.execute(
                "SELECT * FROM assistant_memories WHERE user_id = ? ORDER BY id DESC LIMIT 40",
                (uid,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM assistant_memories WHERE user_id = ? AND status = 'active' ORDER BY id DESC LIMIT 40",
                (uid,),
            ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.delete("/memories/{memory_id}")
def delete_memory(
    memory_id: int,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM assistant_memories WHERE id = ? AND user_id = ?",
            (memory_id, int(current_user["id"])),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memória não encontrada.")
    return {"ok": True}
