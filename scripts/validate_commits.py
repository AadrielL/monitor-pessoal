"""Validador oficial de mensagens de commit e consistência de versão.

Pode ser usado:
1. Em arquivo de mensagem: python scripts/validate_commits.py --msg-file .git/COMMIT_EDITMSG
2. No histórico Git:       python scripts/validate_commits.py --range HEAD~5..HEAD
3. Para todo o histórico:  python scripts/validate_commits.py --all-history
4. Para checar versões:    python scripts/validate_commits.py --check-versions
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ALLOWED_TYPES = (
    "feat",
    "fix",
    "docs",
    "refactor",
    "style",
    "test",
    "chore",
    "build",
    "ci",
    "perf",
)

HEADER_RE = re.compile(
    rf"^({'|'.join(ALLOWED_TYPES)})\(([a-z0-9][a-z0-9_-]*)\):\s+(.+)$"
)
WHY_RE = re.compile(r"(?im)^por\s+qu[eê]:\s*\S+")
HOW_RE = re.compile(r"(?im)^como:\s*\S+")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


def validate_commit_message(message: str) -> list[str]:
    """Valida uma mensagem de commit e retorna uma lista de erros encontrados."""
    lines = [
        line.rstrip()
        for line in message.splitlines()
        if not line.lstrip().startswith("#")
    ]
    while lines and not lines[0].strip():
        lines.pop(0)

    if not lines:
        return ["Mensagem de commit vazia."]

    header = lines[0].strip()
    if header.startswith("Merge ") or header.startswith("Revert "):
        return []

    errors: list[str] = []
    match = HEADER_RE.match(header)
    if not match:
        errors.append(
            "Cabeçalho inválido. Use '<tipo>(<escopo>): <resumo>' "
            f"com tipo em {ALLOWED_TYPES} e escopo em minúsculas."
        )
    else:
        summary = match.group(3).strip()
        if len(summary) < 5:
            errors.append("O resumo do commit deve ter pelo menos 5 caracteres.")
        if len(header) > 90:
            errors.append("O cabeçalho do commit excede 90 caracteres.")

    body = "\n".join(lines[1:])
    if not WHY_RE.search(body):
        errors.append("Falta a seção obrigatória 'Por que: <motivação>' no corpo do commit.")
    if not HOW_RE.search(body):
        errors.append("Falta a seção obrigatória 'Como: <como foi feito>' no corpo do commit.")

    return errors


def check_version_sync() -> list[str]:
    """Verifica se VERSION, backend/app/version.py, pubspec.yaml e lib/version.dart coincidem."""
    errors: list[str] = []
    version_file = ROOT / "VERSION"
    if not version_file.exists():
        return ["Arquivo VERSION não encontrado na raiz."]

    root_version = version_file.read_text(encoding="utf-8").strip()
    if not SEMVER_RE.match(root_version):
        errors.append(f"VERSION inválido: '{root_version}' (esperado MAJOR.MINOR.PATCH).")
        return errors

    backend_version_file = ROOT / "backend" / "app" / "version.py"
    if backend_version_file.exists():
        content = backend_version_file.read_text(encoding="utf-8")
        m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', content)
        if not m:
            errors.append("APP_VERSION não encontrado em backend/app/version.py.")
        elif m.group(1) != root_version:
            errors.append(
                f"Versão dessincronizada em backend/app/version.py: "
                f"'{m.group(1)}' != '{root_version}'."
            )

    pubspec_file = ROOT / "mobile_flutter" / "pubspec.yaml"
    if pubspec_file.exists():
        content = pubspec_file.read_text(encoding="utf-8")
        m = re.search(r"(?m)^version:\s*([0-9]+\.[0-9]+\.[0-9]+)(?:\+\d+)?\s*$", content)
        if not m:
            errors.append("Campo version inválido ou ausente em mobile_flutter/pubspec.yaml.")
        elif m.group(1) != root_version:
            errors.append(
                f"Versão dessincronizada em mobile_flutter/pubspec.yaml: "
                f"'{m.group(1)}' != '{root_version}'."
            )

    flutter_ver_file = ROOT / "mobile_flutter" / "lib" / "version.dart"
    if flutter_ver_file.exists():
        content = flutter_ver_file.read_text(encoding="utf-8")
        m = re.search(r"const\s+String\s+kAppVersion\s*=\s*'([^']+)'", content)
        if not m:
            errors.append("kAppVersion não encontrado em mobile_flutter/lib/version.dart.")
        elif m.group(1) != root_version:
            errors.append(
                f"Versão dessincronizada em mobile_flutter/lib/version.dart: "
                f"'{m.group(1)}' != '{root_version}'."
            )

    return errors


def _get_git_commits(rev_range: str | None, all_history: bool) -> list[tuple[str, str]]:
    cmd = ["git", "-C", str(ROOT), "log", "--format=%H%x1f%B%x1e"]
    if all_history:
        pass
    elif rev_range:
        cmd.append(rev_range)
    else:
        cmd.extend(["-n", "1"])

    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "Falha ao ler git log")

    commits: list[tuple[str, str]] = []
    for raw_entry in res.stdout.split("\x1e"):
        entry = raw_entry.strip()
        if not entry or "\x1f" not in entry:
            continue
        sha, body = entry.split("\x1f", 1)
        commits.append((sha.strip(), body.strip()))
    return commits


def main() -> int:
    parser = argparse.ArgumentParser(description="Valida commits e versões do Monitor Pessoal.")
    parser.add_argument("--msg-file", help="Caminho para arquivo contendo a mensagem de commit.")
    parser.add_argument("--range", help="Faixa de commits Git (ex.: HEAD~5..HEAD).")
    parser.add_argument("--all-history", action="store_true", help="Valida todos os commits da branch atual.")
    parser.add_argument("--check-versions", action="store_true", help="Valida sincronia de VERSION com backend e Flutter.")
    args = parser.parse_args()

    exit_code = 0

    if args.msg_file:
        msg = Path(args.msg_file).read_text(encoding="utf-8", errors="replace")
        errs = validate_commit_message(msg)
        if errs:
            print("ERRO na mensagem de commit:")
            for err in errs:
                print(f"  - {err}")
            return 1
        print("Mensagem de commit válida.")

    if args.range or args.all_history:
        try:
            commits = _get_git_commits(args.range, args.all_history)
        except RuntimeError as exc:
            print(f"ERRO ao inspecionar commits: {exc}")
            return 1
        for sha, msg in commits:
            errs = validate_commit_message(msg)
            if errs:
                exit_code = 1
                print(f"Commit inválido {sha[:8]}:")
                for err in errs:
                    print(f"  - {err}")
        if exit_code == 0:
            print(f"Todos os {len(commits)} commits validados com sucesso.")

    if args.check_versions:
        ver_errs = check_version_sync()
        if ver_errs:
            exit_code = 1
            print("ERRO de sincronização de versão:")
            for err in ver_errs:
                print(f"  - {err}")
        else:
            print("Versões sincronizadas corretamente.")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
