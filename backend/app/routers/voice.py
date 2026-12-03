"""Rotas de Comando de Voz e Transcrição Multimodal opcional."""

from __future__ import annotations

import base64

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from ..agents.voice_agent import VoiceAssistantAgent
from ..config import get_settings
from ..security import get_current_user

router = APIRouter(prefix="/api", tags=["voice"])


class VoiceCommandRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    scope: str = Field(default="personal", pattern="^(personal|couple)$")
    require_confirmation: bool = False


@router.post("/assistant/voice-command")
async def handle_voice_command(
    body: VoiceCommandRequest,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
) -> dict:
    agent = VoiceAssistantAgent()
    return await agent.process_command(
        text=body.text.strip(),
        user=current_user,
        scope=body.scope,
        background_tasks=background_tasks,
        require_confirmation=body.require_confirmation,
    )


@router.post("/voice/transcribe")
async def transcribe_audio_file(
    file: UploadFile = File(...),
    _: dict = Depends(get_current_user),
) -> dict:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GEMINI_API_KEY não configurada no servidor. Use a transcrição nativa do Android no app.",
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Áudio vazio.")

    mime = file.content_type or "audio/mp4"
    b64 = base64.b64encode(audio_bytes).decode("ascii")
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": "Transcreva fielmente em português do Brasil o áudio a seguir, sem comentários extras."},
                    {"inlineData": {"mimeType": mime, "data": b64}},
                ],
            }
        ]
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": settings.gemini_api_key,
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        transcript = "".join(str(p.get("text", "")) for p in parts).strip()
        return {"ok": True, "text": transcript, "provider": f"gemini:{settings.gemini_model}"}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Falha ao transcrever áudio no Gemini: {exc}",
        ) from exc
