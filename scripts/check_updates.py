#!/usr/bin/env python3
"""Verifica se há novas versões do Monitor Pessoal no GitHub Releases e atualiza o WSL2."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO = "AadrielL/monitor-pessoal"
SEMVER_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


def parse_semver(version: str | None) -> tuple[int, int, int]:
    """Extrai tupla (major, minor, patch) de strings como 'v0.4.1' ou '0.4.1+8'."""
    if not version:
        return (0, 0, 0)
    match = SEMVER_RE.search(version.strip())
    if not match:
        return (0, 0, 0)
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def is_newer_version(latest: str | None, current: str | None) -> bool:
    """Retorna True se latest > current pela comparação SemVer."""
    return parse_semver(latest) > parse_semver(current)


def read_local_version() -> str:
    ver_file = ROOT / "VERSION"
    if not ver_file.exists():
        return "0.0.0"
    return ver_file.read_text(encoding="utf-8").strip()


def extract_apk_assets(raw_assets: list[dict]) -> dict[str, dict[str, object]]:
    """Mapeia os APKs da Release por arquitetura (arm64, armv7, universal)."""
    mapped: dict[str, dict[str, object]] = {}
    for asset in raw_assets or []:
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


def fetch_latest_release(repo: str, token: str = "") -> dict:
    """Consulta a API pública do GitHub Releases para o repositório informado."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "MonitorPessoal-Updater/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    tag = str(data.get("tag_name") or "").strip()
    parsed = parse_semver(tag)
    latest_ver = f"{parsed[0]}.{parsed[1]}.{parsed[2]}" if parsed != (0, 0, 0) else tag.lstrip("vV")
    notes = str(data.get("body") or "").strip()
    if len(notes) > 1200:
        notes = notes[:1197].rstrip() + "..."

    return {
        "repo": repo,
        "tag": tag or f"v{latest_ver}",
        "latest_version": latest_ver,
        "release_url": str(data.get("html_url") or f"https://github.com/{repo}/releases/latest"),
        "published_at": str(data.get("published_at") or ""),
        "release_notes": notes,
        "assets": extract_apk_assets(data.get("assets") or []),
    }


def _run_cmd(cmd: list[str], cwd: Path | None = None) -> int:
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None)
    return proc.returncode


def apply_wsl_update() -> int:
    """Baixa commits de origin/main e reconstrói o container Docker no Ubuntu WSL2."""
    print("\n[1/2] Baixando novidades do GitHub (git pull --ff-only origin main)...")
    if _run_cmd(["git", "-C", str(ROOT), "fetch", "--tags", "origin"]) != 0:
        print("[ERRO] Falha ao executar git fetch origin.", file=sys.stderr)
        return 1
    if _run_cmd(["git", "-C", str(ROOT), "pull", "--ff-only", "origin", "main"]) != 0:
        print(
            "[ERRO] Não foi possível atualizar via fast-forward. "
            "Verifique alterações locais com 'git status'.",
            file=sys.stderr,
        )
        return 1

    print("\n[2/2] Reconstruindo servidor no Ubuntu WSL2...")
    if platform.system().lower().startswith("win"):
        rc = _run_cmd(
            [
                "wsl",
                "-d",
                "Ubuntu",
                "bash",
                "-lc",
                "cd '/mnt/c/meus projetos/monitor-pessoal' && bash scripts/subir-wsl.sh",
            ]
        )
    else:
        rc = _run_cmd(["bash", str(ROOT / "scripts" / "subir-wsl.sh")], cwd=ROOT)
    return rc


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verifica atualizações do Monitor Pessoal (app e servidor).",
    )
    parser.add_argument(
        "--repo",
        default=os.getenv("GITHUB_REPO", DEFAULT_REPO),
        help=f"Repositório GitHub (padrão: {DEFAULT_REPO}).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Imprime resultado em JSON.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Não imprime saída humana; retorna código 10 se houver atualização.",
    )
    parser.add_argument(
        "--apply-wsl",
        action="store_true",
        help="Se houver versão nova (ou com --force), faz git pull e atualiza o container WSL2.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Força --apply-wsl mesmo se a versão local já for igual ou maior.",
    )
    args = parser.parse_args()

    local_ver = read_local_version()
    token = os.getenv("GITHUB_TOKEN", "").strip()

    try:
        rel = fetch_latest_release(args.repo, token=token)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        err_payload = {
            "ok": False,
            "local_version": local_ver,
            "error": str(exc),
        }
        if args.json:
            print(json.dumps(err_payload, ensure_ascii=False, indent=2))
        elif not args.quiet:
            print(f"[ERRO] Não foi possível consultar {args.repo} no GitHub: {exc}", file=sys.stderr)
        return 1

    update_available = is_newer_version(rel["latest_version"], local_ver)
    payload = {
        "ok": True,
        "local_version": local_ver,
        "update_available": update_available,
        **rel,
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif not args.quiet:
        print("====================================================================")
        print("  Monitor Pessoal - Verificador de Atualizações")
        print("====================================================================")
        print(f"  Repositório : {rel['repo']}")
        print(f"  Versão local: v{local_ver}")
        print(f"  Última tag  : {rel['tag']} (v{rel['latest_version']})")
        print(f"  Release URL : {rel['release_url']}")
        if update_available:
            print("\n  [NOVA VERSÃO DISPONÍVEL!]")
        else:
            print("\n  [OK] Você já está na versão mais recente.")

        assets = rel.get("assets") or {}
        if assets:
            print("\n  APKs para baixar no celular:")
            if "arm64" in assets:
                print(f"   - Redmi / Samsung (arm64-v8a) : {assets['arm64']['url']}")
            if "armv7" in assets:
                print(f"   - Moto E7 (armeabi-v7a)       : {assets['armv7']['url']}")
            if "universal" in assets:
                print(f"   - Universal                   : {assets['universal']['url']}")

        notes = rel.get("release_notes") or ""
        if notes:
            print("\n  Notas da versão:")
            for line in notes.splitlines()[:12]:
                print(f"    {line}")
        print("====================================================================")

    if args.apply_wsl:
        if update_available or args.force:
            return apply_wsl_update()
        if not args.quiet and not args.json:
            print("[INFO] Servidor local já está atualizado. Use --force para reconstruir mesmo assim.")
        return 0

    if args.quiet:
        return 10 if update_available else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
