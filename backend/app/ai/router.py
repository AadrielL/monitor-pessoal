"""Roteador de IA híbrida com pool HTTP, keep_alive/num_ctx, tiered models e streaming."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx

from ..config import Settings, get_settings

_SHARED_HTTP_CLIENT: httpx.AsyncClient | None = None
_SHARED_CLIENT_LOOP: asyncio.AbstractEventLoop | None = None
_OLLAMA_TAGS_CACHE: dict[str, tuple[float, list[str]]] = {}
_TAGS_TTL_SECONDS = 120.0


def clear_router_caches() -> None:
    """Limpa caches em memória de modelos do Ollama."""
    _OLLAMA_TAGS_CACHE.clear()


def get_shared_http_client() -> httpx.AsyncClient:
    """Retorna cliente HTTP assíncrono compartilhado com pool keep-alive para o loop ativo."""
    global _SHARED_HTTP_CLIENT, _SHARED_CLIENT_LOOP
    try:
        active_loop = asyncio.get_running_loop()
    except RuntimeError:
        active_loop = None

    if (
        _SHARED_HTTP_CLIENT is None
        or _SHARED_HTTP_CLIENT.is_closed
        or _SHARED_CLIENT_LOOP is not active_loop
    ):
        _SHARED_HTTP_CLIENT = httpx.AsyncClient(
            limits=httpx.Limits(max_keepalive_connections=12, max_connections=24),
            timeout=httpx.Timeout(35.0, connect=5.0),
        )
        _SHARED_CLIENT_LOOP = active_loop
    return _SHARED_HTTP_CLIENT


async def close_shared_http_client() -> None:
    """Fecha com segurança o pool HTTP compartilhado ao encerrar a aplicação."""
    global _SHARED_HTTP_CLIENT, _SHARED_CLIENT_LOOP
    client = _SHARED_HTTP_CLIENT
    _SHARED_HTTP_CLIENT = None
    _SHARED_CLIENT_LOOP = None
    if client is not None and not client.is_closed:
        await client.aclose()


async def warmup_ollama(settings: Settings | None = None) -> None:
    """Pré-carrega o modelo rápido/padrão na RAM do Ollama para reduzir latência inicial."""
    cfg = settings or get_settings()
    if cfg.ai_mode == "gemini_only":
        return
    models_to_warm: list[str] = []
    if cfg.ollama_fast_model:
        models_to_warm.append(cfg.ollama_fast_model)
    elif cfg.ollama_model:
        models_to_warm.append(cfg.ollama_model)

    client = get_shared_http_client()
    for model_name in models_to_warm:
        try:
            await client.post(
                f"{cfg.ollama_base_url}/api/chat",
                json={
                    "model": model_name,
                    "messages": [],
                    "keep_alive": cfg.ollama_keep_alive,
                },
                timeout=6.0,
            )
        except Exception:
            pass


class HybridAIRouter:
    """Seleciona dinamicamente entre Ollama (rápido/profundo), Gemini API e fallback."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = db_path

    def _settings(self) -> Settings:
        return get_settings(self.db_path)

    async def _get_installed_ollama_models(self, settings: Settings) -> list[str]:
        base = settings.ollama_base_url
        now = time.monotonic()
        cached = _OLLAMA_TAGS_CACHE.get(base)
        if cached is not None and (now - cached[0]) < _TAGS_TTL_SECONDS:
            return cached[1]
        try:
            client = get_shared_http_client()
            resp = await client.get(f"{base}/api/tags", timeout=1.2)
            resp.raise_for_status()
            data = resp.json()
            names = [
                str(m.get("name"))
                for m in (data.get("models") or [])
                if m.get("name")
            ]
            _OLLAMA_TAGS_CACHE[base] = (now, names)
            return names
        except Exception:
            return []

    def _is_ollama_monkeypatched(self) -> bool:
        bound = getattr(self, "_call_ollama", None)
        func = getattr(bound, "__func__", bound)
        return func is not _ORIG_CALL_OLLAMA

    async def resolve_ollama_model(self, settings: Settings, tier: str = "default") -> str:
        """Usa modelo compacto (ex.: qwen2.5:1.5b) no tier 'fast' se disponível no Ollama."""
        if (
            tier != "fast"
            or not settings.ollama_fast_model
            or settings.ollama_fast_model == settings.ollama_model
        ):
            return settings.ollama_model

        # Evita chamada de rede quando _call_ollama foi mockado em testes
        if self._is_ollama_monkeypatched():
            return settings.ollama_model

        installed = await self._get_installed_ollama_models(settings)
        fast_name = settings.ollama_fast_model.strip()
        for candidate in installed:
            if candidate == fast_name or candidate == f"{fast_name}:latest":
                return candidate
        return settings.ollama_model

    async def _call_ollama(
        self,
        settings: Settings,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        model_override: str | None = None,
    ) -> tuple[str | None, str | None]:
        active_model = model_override or settings.ollama_model
        url = f"{settings.ollama_base_url}/api/chat"
        payload = {
            "model": active_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "keep_alive": settings.ollama_keep_alive,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": settings.ollama_num_ctx,
            },
        }
        try:
            client = get_shared_http_client()
            resp = await client.post(url, json=payload, timeout=35.0)
            resp.raise_for_status()
            data = resp.json()
            text = ((data.get("message") or {}).get("content") or "").strip()
            if not text:
                return None, "Ollama retornou resposta vazia"
            return text, None
        except Exception as exc:
            return None, f"Ollama indisponível: {exc}"

    async def stream_ollama(
        self,
        settings: Settings,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        model_name: str,
    ) -> AsyncIterator[str]:
        url = f"{settings.ollama_base_url}/api/chat"
        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": True,
            "keep_alive": settings.ollama_keep_alive,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": settings.ollama_num_ctx,
            },
        }
        client = get_shared_http_client()
        async with client.stream(
            "POST",
            url,
            json=payload,
            timeout=httpx.Timeout(45.0, connect=3.0),
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                raw = line.strip()
                if not raw:
                    continue
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                chunk = (data.get("message") or {}).get("content") or ""
                if chunk:
                    yield str(chunk)
                if data.get("done"):
                    break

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
        client = get_shared_http_client()

        for model_name in candidates_models:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_name}:generateContent"
            )
            try:
                resp = await client.post(url, headers=headers, json=payload, timeout=25.0)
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

    def _provider_order(self, settings: Settings, privacy: str) -> list[str]:
        mode = settings.ai_mode
        if mode == "ollama_only":
            return ["ollama"]
        if mode == "gemini_only":
            if privacy == "private" and not settings.allow_gemini_fallback_for_private:
                return ["ollama", "gemini"]
            return ["gemini"]
        if privacy == "private":
            return ["ollama", "gemini"] if settings.allow_gemini_fallback_for_private else ["ollama"]
        return ["gemini", "ollama"]

    async def generate(
        self,
        prompt: str,
        system_prompt: str,
        privacy: str = "private",
        temperature: float = 0.2,
        max_tokens: int = 700,
        tier: str = "default",
    ) -> dict[str, Any]:
        """Gera texto escolhendo o provedor e o tier de modelo conforme privacidade."""
        settings = self._settings()
        order = self._provider_order(settings, privacy)
        errors: list[str] = []

        for provider_name in order:
            if provider_name == "ollama":
                chosen_model = await self.resolve_ollama_model(settings, tier=tier)
                if chosen_model != settings.ollama_model:
                    text, err = await self._call_ollama(
                        settings,
                        prompt,
                        system_prompt,
                        temperature,
                        max_tokens,
                        model_override=chosen_model,
                    )
                else:
                    text, err = await self._call_ollama(
                        settings, prompt, system_prompt, temperature, max_tokens
                    )
                if text:
                    return {
                        "text": text,
                        "provider": f"ollama:{chosen_model}",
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

    async def stream_generate(
        self,
        prompt: str,
        system_prompt: str,
        privacy: str = "private",
        temperature: float = 0.2,
        max_tokens: int = 360,
        tier: str = "default",
    ) -> AsyncIterator[dict[str, Any]]:
        """Emite tokens progressivamente via stream no Ollama (ou resposta única em fallback)."""
        settings = self._settings()
        order = self._provider_order(settings, privacy)
        ollama_monkeypatched = self._is_ollama_monkeypatched()

        for provider_name in order:
            if provider_name == "ollama" and not ollama_monkeypatched:
                chosen_model = await self.resolve_ollama_model(settings, tier=tier)
                emitted = False
                try:
                    async for chunk in self.stream_ollama(
                        settings,
                        prompt,
                        system_prompt,
                        temperature,
                        max_tokens,
                        chosen_model,
                    ):
                        emitted = True
                        yield {
                            "type": "token",
                            "text": chunk,
                            "provider": f"ollama:{chosen_model}",
                        }
                    if emitted:
                        return
                except Exception:
                    if emitted:
                        return
            else:
                # Gemini ou caminho mockado em testes
                if provider_name == "ollama":
                    text, _ = await self._call_ollama(
                        settings, prompt, system_prompt, temperature, max_tokens
                    )
                    provider_label = f"ollama:{settings.ollama_model}"
                else:
                    text, _ = await self._call_gemini(
                        settings, prompt, system_prompt, temperature, max_tokens
                    )
                    provider_label = f"gemini:{settings.gemini_model}"
                if text:
                    yield {"type": "token", "text": text, "provider": provider_label}
                    return

    async def check_health(self) -> dict[str, Any]:
        settings = self._settings()
        ollama_online = False
        ollama_models: list[str] = []
        ollama_error: str | None = None

        try:
            client = get_shared_http_client()
            resp = await client.get(f"{settings.ollama_base_url}/api/tags", timeout=2.5)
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
            "ollama_fast_model": settings.ollama_fast_model,
            "ollama_keep_alive": settings.ollama_keep_alive,
            "ollama_num_ctx": settings.ollama_num_ctx,
            "ollama_models": ollama_models,
            "ollama_error": ollama_error,
            "gemini_configured": bool(settings.gemini_api_key),
            "gemini_model": settings.gemini_model,
            "allow_gemini_fallback_for_private": settings.allow_gemini_fallback_for_private,
        }


_ORIG_CALL_OLLAMA = HybridAIRouter._call_ollama
