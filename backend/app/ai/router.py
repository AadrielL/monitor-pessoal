"""Roteador de IA híbrida: Ollama local para privacidade + Gemini API para sínteses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from ..config import Settings, get_settings


class HybridAIRouter:
    """Seleciona dinamicamente entre Ollama local, Gemini API e fallback determinístico."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = db_path

    def _settings(self) -> Settings:
        return get_settings(self.db_path)

    async def _call_ollama(
        self,
        settings: Settings,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> tuple[str | None, str | None]:
        url = f"{settings.ollama_base_url}/api/chat"
        payload = {
            "model": settings.ollama_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        try:
            async with httpx.AsyncClient(timeout=35.0) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
            text = ((data.get("message") or {}).get("content") or "").strip()
            if not text:
                return None, "Ollama retornou resposta vazia"
            return text, None
        except Exception as exc:
            return None, f"Ollama indisponível: {exc}"

    async def _call_gemini(
        self,
        settings: Settings,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> tuple[str | None, str | None]:
        if not settings.gemini_api_key:
            return None, "GEMINI_API_KEY não configurada"

        candidates_models: list[str] = []
        for candidate in (settings.gemini_model, "gemini-3.5-flash", "gemini-3.5-flash-lite"):
            if candidate and candidate not in candidates_models:
                candidates_models.append(candidate)

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": settings.gemini_api_key,
        }
        last_error: str | None = None

        async with httpx.AsyncClient(timeout=25.0) as client:
            for model_name in candidates_models:
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model_name}:generateContent"
                )
                try:
                    resp = await client.post(url, headers=headers, json=payload)
                    if resp.status_code in {429, 503, 404}:
                        last_error = f"{model_name}: HTTP {resp.status_code}"
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        last_error = f"{model_name}: sem candidatos"
                        continue
                    parts = ((candidates[0].get("content") or {}).get("parts") or [])
                    text = "".join(str(p.get("text", "")) for p in parts).strip()
                    if not text:
                        last_error = f"{model_name}: texto vazio"
                        continue
                    return text, None
                except Exception as exc:
                    last_error = f"{model_name}: {exc}"

        return None, f"Gemini indisponível: {last_error or 'erro desconhecido'}"

    async def generate(
        self,
        prompt: str,
        system_prompt: str,
        privacy: str = "private",
        temperature: float = 0.2,
        max_tokens: int = 700,
    ) -> dict[str, Any]:
        """Gera texto escolhendo o provedor conforme modo de IA e privacidade."""
        settings = self._settings()
        mode = settings.ai_mode
        errors: list[str] = []

        if mode == "ollama_only":
            order = ["ollama"]
        elif mode == "gemini_only":
            if privacy == "private" and not settings.allow_gemini_fallback_for_private:
                order = ["ollama", "gemini"]
            else:
                order = ["gemini"]
        else:  # hybrid
            if privacy == "private":
                order = ["ollama", "gemini"] if settings.allow_gemini_fallback_for_private else ["ollama"]
            else:
                order = ["gemini", "ollama"]

        for provider_name in order:
            if provider_name == "ollama":
                text, err = await self._call_ollama(
                    settings, prompt, system_prompt, temperature, max_tokens
                )
                if text:
                    return {
                        "text": text,
                        "provider": f"ollama:{settings.ollama_model}",
                        "error": None,
                    }
                if err:
                    errors.append(err)
            elif provider_name == "gemini":
                text, err = await self._call_gemini(
                    settings, prompt, system_prompt, temperature, max_tokens
                )
                if text:
                    return {
                        "text": text,
                        "provider": f"gemini:{settings.gemini_model}",
                        "error": None,
                    }
                if err:
                    errors.append(err)

        return {
            "text": None,
            "provider": "local-rules",
            "error": "; ".join(errors) if errors else "Nenhum provedor ativo",
        }

    async def check_health(self) -> dict[str, Any]:
        settings = self._settings()
        ollama_online = False
        ollama_models: list[str] = []
        ollama_error: str | None = None

        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(f"{settings.ollama_base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                ollama_online = True
                ollama_models = [
                    str(m.get("name"))
                    for m in (data.get("models") or [])
                    if m.get("name")
                ]
        except Exception as exc:
            ollama_error = str(exc)

        return {
            "ai_mode": settings.ai_mode,
            "ollama_online": ollama_online,
            "ollama_base_url": settings.ollama_base_url,
            "ollama_model": settings.ollama_model,
            "ollama_models": ollama_models,
            "ollama_error": ollama_error,
            "gemini_configured": bool(settings.gemini_api_key),
            "gemini_model": settings.gemini_model,
            "allow_gemini_fallback_for_private": settings.allow_gemini_fallback_for_private,
        }
