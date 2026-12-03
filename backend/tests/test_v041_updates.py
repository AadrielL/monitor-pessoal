"""Testes da v0.4.1: Verificação de atualizações, comparação SemVer e seleção de APK por ABI."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import updates as updates_service
from app.version import APP_VERSION


@pytest.fixture()
def client_v041(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    updates_service.clear_update_cache()
    db_file = tmp_path / "test_v041.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APP_ACCESS_PIN", "1234")
    monkeypatch.setenv("PARTNER_DEFAULT_PIN", "1234")
    monkeypatch.setenv("APP_SECRET_KEY", "test-v041-secret")
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with TestClient(app) as tc:
        yield tc
    updates_service.clear_update_cache()


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"user_slug": "adriel", "pin": "1234"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_semver_and_abi_apk_selection() -> None:
    assert updates_service.is_newer_version("0.4.1", "0.4.0") is True
    assert updates_service.is_newer_version("0.10.0", "0.4.9") is True
    assert updates_service.is_newer_version("v0.4.1", "0.4.0") is True
    assert updates_service.is_newer_version("0.4.0", "0.4.0") is False
    assert updates_service.is_newer_version("0.3.9", "0.4.0") is False

    assets = updates_service.extract_apk_assets(
        [
            {
                "name": "monitor-pessoal-redmi-arm64-v8a.apk",
                "browser_download_url": "https://example.com/arm64.apk",
                "size": 100,
            },
            {
                "name": "monitor-pessoal-moto-e7-armeabi-v7a.apk",
                "browser_download_url": "https://example.com/armv7.apk",
                "size": 90,
            },
            {
                "name": "monitor-pessoal-universal.apk",
                "browser_download_url": "https://example.com/universal.apk",
                "size": 150,
            },
        ]
    )

    name_redmi, url_redmi = updates_service.pick_apk_for_abi(
        assets, "arm64-v8a,armeabi-v7a", "https://example.com/release"
    )
    assert name_redmi == "monitor-pessoal-redmi-arm64-v8a.apk"
    assert url_redmi == "https://example.com/arm64.apk"

    name_moto, url_moto = updates_service.pick_apk_for_abi(
        assets, "armeabi-v7a", "https://example.com/release"
    )
    assert name_moto == "monitor-pessoal-moto-e7-armeabi-v7a.apk"
    assert url_moto == "https://example.com/armv7.apk"

    name_univ, url_univ = updates_service.pick_apk_for_abi(
        assets, "x86_64", "https://example.com/release"
    )
    assert name_univ == "monitor-pessoal-universal.apk"
    assert url_univ == "https://example.com/universal.apk"


def test_updates_endpoint_requires_auth_and_detects_new_release(
    client_v041: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unauth = client_v041.get("/api/system/updates")
    assert unauth.status_code == 401

    async def fake_release(repo: str, token: str = "", force: bool = False) -> dict:
        return {
            "tag": "v9.9.9",
            "version": "9.9.9",
            "release_url": f"https://github.com/{repo}/releases/tag/v9.9.9",
            "release_notes": "Melhorias de atualização automática.",
            "published_at": "2026-12-03T18:00:00Z",
            "assets": updates_service.extract_apk_assets(
                [
                    {
                        "name": "monitor-pessoal-redmi-arm64-v8a.apk",
                        "browser_download_url": "https://github.com/releases/arm64.apk",
                        "size": 1000,
                    },
                    {
                        "name": "monitor-pessoal-moto-e7-armeabi-v7a.apk",
                        "browser_download_url": "https://github.com/releases/armv7.apk",
                        "size": 900,
                    },
                    {
                        "name": "monitor-pessoal-universal.apk",
                        "browser_download_url": "https://github.com/releases/universal.apk",
                        "size": 1400,
                    },
                ]
            ),
        }

    monkeypatch.setattr(updates_service, "fetch_latest_github_release", fake_release)
    headers = _auth_headers(client_v041)

    res_moto = client_v041.get(
        "/api/system/updates?client_version=0.4.0&abi=armeabi-v7a",
        headers=headers,
    )
    assert res_moto.status_code == 200
    body_moto = res_moto.json()
    assert body_moto["source"] == "github"
    assert body_moto["latest_version"] == "9.9.9"
    assert body_moto["app_update_available"] is True
    assert body_moto["server_update_available"] is True
    assert body_moto["recommended_apk_name"] == "monitor-pessoal-moto-e7-armeabi-v7a.apk"

    res_redmi = client_v041.get(
        "/api/system/updates?client_version=0.4.0&abi=arm64-v8a,armeabi-v7a",
        headers=headers,
    )
    assert res_redmi.status_code == 200
    assert res_redmi.json()["recommended_apk_name"] == "monitor-pessoal-redmi-arm64-v8a.apk"


def test_updates_endpoint_offline_fallback(
    client_v041: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def offline_release(repo: str, token: str = "", force: bool = False) -> None:
        return None

    monkeypatch.setattr(updates_service, "fetch_latest_github_release", offline_release)
    headers = _auth_headers(client_v041)

    resp = client_v041.get("/api/system/updates?client_version=0.1.0", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["source"] == "local_fallback"
    assert body["latest_version"] == APP_VERSION
    assert body["app_update_available"] is True
    assert body["server_update_available"] is False
