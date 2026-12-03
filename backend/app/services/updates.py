"""Serviço de verificação de atualizações via GitHub Releases (com cache e fallback offline)."""

from __future__ import annotations

import re
import time
from typing import Any

import httpx

from ..config import get_settings
from ..db import utc_now_iso
from ..version import APP_VERSION

CACHE_TTL_SECONDS = 600
_SEMVER_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
_RELEASE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def clear_update_cache() -> None:
    """Limpa o cache em memória de releases (útil em testes ou refresh forçado)."""
    _RELEASE_CACHE.clear()


def parse_semver(version: str | None) -> tuple[int, int, int]:
    """Extrai (major, minor, patch) de strings como 'v0.4.1' ou '0.4.1+8'."""
    if not version:
        return (0, 0, 0)
    match = _SEMVER_RE.search(version.strip())
    if not match:
        return (0, 0, 0)
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def is_newer_version(latest: str | None, current: str | None) -> bool:
    """Retorna True se latest for estritamente maior que current pela ordem SemVer."""
    return parse_semver(latest) > parse_semver(current)


def extract_apk_assets(raw_assets: list[dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
    """Mapeia os APKs anexados na Release do GitHub por arquitetura (arm64, armv7, universal)."""
    mapped: dict[str, dict[str, Any]] = {}
    for asset in raw_assets or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").strip()
        url = str(asset.get("browser_download_url") or "").strip()
        if not name.lower().endswith(".apk") or not url:
            continue
        info = {
            "name": name,
            "url": url,
            "size": int(asset.get("size") or 0),
        }
        lower = name.lower()
        if "arm64-v8a" in lower:
            mapped["arm64"] = info
        elif "armeabi-v7a" in lower:
            mapped["armv7"] = info
        elif "universal" in lower:
            mapped["universal"] = info
    return mapped


def pick_apk_for_abi(
    assets: dict[str, dict[str, Any]],
    abi: str | None,
    fallback_url: str,
) -> tuple[str, str]:
    """Seleciona o APK ideal para as ABIs do aparelho (arm64-v8a, armeabi-v7a ou universal)."""
    tokens = [tok.strip().lower() for tok in (abi or "").split(",") if tok.strip()]
    for tok in tokens:
        if "arm64-v8a" in tok and assets.get("arm64"):
            item = assets["arm64"]
            return str(item["name"]), str(item["url"])
    for tok in tokens:
        if "armeabi-v7a" in tok and assets.get("armv7"):
            item = assets["armv7"]
            return str(item["name"]), str(item["url"])
    if assets.get("universal"):
        item = assets["universal"]
        return str(item["name"]), str(item["url"])
    for key in ("arm64", "armv7"):
        if assets.get(key):
            item = assets[key]
            return str(item["name"]), str(item["url"])
    return "Página da Release (GitHub)", fallback_url


async def fetch_latest_github_release(
    repo: str,
    token: str = "",
    force: bool = False,
) -> dict[str, Any] | None:
    """Consulta a última Release publicada no GitHub com cache de 10 minutos e fallback seguro."""
    clean_repo = (repo or "").strip()
    if not clean_repo or "/" not in clean_repo:
        return None

    now = time.monotonic()
    if not force and clean_repo in _RELEASE_CACHE:
        cached_at, cached_data = _RELEASE_CACHE[clean_repo]
        if (now - cached_at) < CACHE_TTL_SECONDS:
            return cached_data

    url = f"https://api.github.com/repos/{clean_repo}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"MonitorPessoal/{APP_VERSION}",
    }
    if token.strip():
        headers["Authorization"] = f"Bearer {token.strip()}"

    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code != 200:
            return None
        data = resp.json()
    except (httpx.HTTPError, ValueError, TypeError):
        return None

    tag = str(data.get("tag_name") or "").strip()
    parsed = parse_semver(tag)
    version = f"{parsed[0]}.{parsed[1]}.{parsed[2]}" if parsed != (0, 0, 0) else tag.lstrip("vV")
    if not version:
        return None

    body = str(data.get("body") or "").strip()
    if len(body) > 1200:
        body = body[:1197].rstrip() + "..."

    normalized = {
        "tag": tag or f"v{version}",
        "version": version,
        "release_url": str(
            data.get("html_url") or f"https://github.com/{clean_repo}/releases/latest"
        ),
        "release_notes": body,
        "published_at": str(data.get("published_at") or "").strip() or None,
        "assets": extract_apk_assets(data.get("assets")),
    }
    _RELEASE_CACHE[clean_repo] = (now, normalized)
    return normalized


async def check_for_updates(
    client_version: str | None = None,
    abi: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Compara versões do servidor e do app cliente com a última Release no GitHub."""
    settings = get_settings()
    fallback_url = f"https://github.com/{settings.github_repo}/releases/latest"

    release = await fetch_latest_github_release(
        settings.github_repo,
        token=settings.github_token,
        force=force,
    )

    if release is not None:
        gh_ver = str(release["version"])
        latest_version = gh_ver if is_newer_version(gh_ver, APP_VERSION) else APP_VERSION
        assets: dict[str, dict[str, Any]] = release.get("assets") or {}
        release_url = str(release.get("release_url") or fallback_url)
        release_notes = str(release.get("release_notes") or "")
        published_at = release.get("published_at")
        source = "github"
    else:
        latest_version = APP_VERSION
        assets = {}
        release_url = fallback_url
        release_notes = ""
        published_at = None
        source = "local_fallback"

    clean_client = (client_version or "").strip() or None
    server_update_available = is_newer_version(latest_version, APP_VERSION)
    app_update_available = bool(clean_client) and is_newer_version(latest_version, clean_client)
    recommended_apk_name, recommended_apk_url = pick_apk_for_abi(assets, abi, release_url)

    return {
        "ok": True,
        "repo": settings.github_repo,
        "source": source,
        "checked_at": utc_now_iso(),
        "current_server_version": APP_VERSION,
        "client_version": clean_client,
        "latest_version": latest_version,
        "app_update_available": app_update_available,
        "server_update_available": server_update_available,
        "recommended_apk_name": recommended_apk_name,
        "recommended_apk_url": recommended_apk_url,
        "release_url": release_url,
        "release_notes": release_notes,
        "published_at": published_at,
        "assets": assets,
    }
