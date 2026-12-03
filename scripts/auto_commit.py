"""Esteira automatizada de versionamento, documentação e commit do Monitor Pessoal.

Responsável por:
1. Validar que arquivos sensíveis (.env, *.db) não estejam expostos para commit.
2. Rodar testes automatizados do backend quando arquivos Python forem modificados.
3. Inferir escopo a partir dos arquivos modificados quando não informado.
4. Atualizar versão SemVer em VERSION, backend/app/version.py e mobile_flutter/pubspec.yaml.
5. Atualizar CHANGELOG.md e docs/historico/REGISTRO_MUDANCAS.md com O quê, Por quê e Como.
6. Executar git add -A, commit padronizado (validado pelo hook), tag e push opcionais.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from validate_commits import ALLOWED_TYPES, validate_commit_message

ROOT = Path(__file__).resolve().parent.parent

TYPE_TO_CHANGELOG_SECTION = {
    "feat": "Adicionado",
    "fix": "Corrigido",
    "docs": "Documentação",
    "refactor": "Refatorado",
    "style": "Interface e Estilo",
    "test": "Testes",
    "chore": "Manutenção e Governança",
    "build": "Build e Dependências",
    "ci": "Infraestrutura e CI",
    "perf": "Desempenho",
}

FORBIDDEN_PATH_PATTERNS = (
    re.compile(r"(^|/)\.env$"),
    re.compile(r"(^|/)backend/\.env$"),
    re.compile(r"\.db($|-wal$|-shm$)"),
)


def run_cmd(cmd: list[str], cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8")
    if check and res.returncode != 0:
        raise RuntimeError(
            f"Comando falhou ({' '.join(cmd)}):\n{res.stdout}\n{res.stderr}".strip()
        )
    return res


def get_changed_files() -> list[str]:
    res = run_cmd(["git", "status", "--porcelain", "-uall"])
    files: list[str] = []
    for line in res.stdout.splitlines():
        if not line.strip():
            continue
        raw_path = line[3:].strip()
        if " -> " in raw_path:
            raw_path = raw_path.split(" -> ", 1)[1].strip()
        raw_path = raw_path.strip('"').replace("\\", "/")
        if raw_path:
            files.append(raw_path)
    return sorted(set(files))


def infer_scope(files: list[str]) -> str:
    if not files:
        return "geral"
    buckets: set[str] = set()
    for path in files:
        if path.startswith("backend/"):
            buckets.add("backend")
        elif path.startswith("mobile_flutter/"):
            buckets.add("flutter")
        elif path.startswith("deploy/"):
            buckets.add("deploy")
        elif path.startswith(".github/"):
            buckets.add("ci")
        elif path.startswith(".githooks/") or path.startswith("scripts/") or path in {"VERSION", "CHANGELOG.md", ".gitignore"}:
            buckets.add("governanca")
        elif path.startswith("docs/") or path == "README.md":
            buckets.add("docs")
        else:
            buckets.add("geral")

    if len(buckets) == 1:
        return next(iter(buckets))
    if buckets <= {"governanca", "docs"}:
        return "governanca"
    if "backend" in buckets and "flutter" in buckets:
        return "fullstack"
    if "deploy" in buckets and "ci" in buckets:
        return "deploy"
    return "geral"


def check_forbidden_files(files: list[str]) -> None:
    blocked = [f for f in files if any(p.search(f) for p in FORBIDDEN_PATH_PATTERNS)]
    if blocked:
        raise RuntimeError(
            "Abortando commit: arquivos sensíveis ou bancos locais detectados no git status: "
            + ", ".join(blocked)
        )


def read_current_version() -> str:
    return (ROOT / "VERSION").read_text(encoding="utf-8").strip()


def bump_semver(current: str, bump: str) -> str:
    if bump == "none":
        return current
    major, minor, patch = (int(x) for x in current.split("."))
    if bump == "major":
        return f"{major + 1}.0.0"
    if bump == "minor":
        return f"{major}.{minor + 1}.0"
    if bump == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"Bump inválido: {bump}")


def sync_version_files(new_version: str, bump_applied: bool) -> list[str]:
    touched: list[str] = []
    version_path = ROOT / "VERSION"
    if version_path.read_text(encoding="utf-8").strip() != new_version:
        version_path.write_text(f"{new_version}\n", encoding="utf-8")
        touched.append("VERSION")

    backend_ver = ROOT / "backend" / "app" / "version.py"
    if backend_ver.exists():
        content = backend_ver.read_text(encoding="utf-8")
        updated = re.sub(
            r'APP_VERSION\s*=\s*"[^"]+"',
            f'APP_VERSION = "{new_version}"',
            content,
        )
        if updated != content:
            backend_ver.write_text(updated, encoding="utf-8")
            touched.append("backend/app/version.py")

    pubspec = ROOT / "mobile_flutter" / "pubspec.yaml"
    if pubspec.exists():
        content = pubspec.read_text(encoding="utf-8")
        m = re.search(r"(?m)^version:\s*([0-9]+\.[0-9]+\.[0-9]+)(?:\+(\d+))?\s*$", content)
        if m:
            old_ver = m.group(1)
            old_build = int(m.group(2) or "1")
            new_build = old_build + 1 if bump_applied else old_build
            if old_ver != new_version or new_build != old_build:
                updated = re.sub(
                    r"(?m)^version:\s*[0-9]+\.[0-9]+\.[0-9]+(?:\+\d+)?\s*$",
                    f"version: {new_version}+{new_build}",
                    content,
                    count=1,
                )
                pubspec.write_text(updated, encoding="utf-8")
                touched.append("mobile_flutter/pubspec.yaml")

    flutter_ver = ROOT / "mobile_flutter" / "lib" / "version.dart"
    if flutter_ver.exists():
        content = flutter_ver.read_text(encoding="utf-8")
        updated = re.sub(
            r"const\s+String\s+kAppVersion\s*=\s*'[^']+'",
            f"const String kAppVersion = '{new_version}'",
            content,
        )
        if updated != content:
            flutter_ver.write_text(updated, encoding="utf-8")
            touched.append("mobile_flutter/lib/version.dart")
    return touched


def update_changelog(
    version: str,
    commit_type: str,
    scope: str,
    summary: str,
    why: str,
    bump_applied: bool,
) -> None:
    changelog_path = ROOT / "CHANGELOG.md"
    if not changelog_path.exists():
        return

    today = dt.datetime.now().strftime("%Y-%m-%d")
    section_title = TYPE_TO_CHANGELOG_SECTION.get(commit_type, "Alterado")
    entry_line = f"- **{scope}**: {summary} — *{why}*"

    content = changelog_path.read_text(encoding="utf-8")
    target_heading = f"## [{version}] - {today}" if bump_applied else f"## [{version}]"

    # Se bump foi aplicado, cria nova seção logo abaixo de [Não Lançado]
    if bump_applied and f"## [{version}]" not in content:
        unreleased_marker = "## [Não Lançado]"
        new_block = (
            f"{unreleased_marker}\n\n"
            f"## [{version}] - {today}\n\n"
            f"### {section_title}\n"
            f"{entry_line}\n"
        )
        if unreleased_marker in content:
            content = content.replace(unreleased_marker, new_block, 1)
        else:
            content += f"\n{new_block}"
        changelog_path.write_text(content, encoding="utf-8")
        return

    # Caso contrário, insere na versão existente (ou [Não Lançado])
    lines = content.splitlines()
    target_idx = None
    for idx, line in enumerate(lines):
        if line.startswith(f"## [{version}]"):
            target_idx = idx
            break
    if target_idx is None:
        for idx, line in enumerate(lines):
            if line.startswith("## [Não Lançado]"):
                target_idx = idx
                break

    if target_idx is None:
        lines.extend(["", f"## [{version}] - {today}", "", f"### {section_title}", entry_line])
        changelog_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        return

    # Limite da seção da versão atual
    end_idx = len(lines)
    for idx in range(target_idx + 1, len(lines)):
        if lines[idx].startswith("## ["):
            end_idx = idx
            break

    sec_header = f"### {section_title}"
    sec_idx = None
    for idx in range(target_idx + 1, end_idx):
        if lines[idx].strip() == sec_header:
            sec_idx = idx
            break

    if entry_line in lines[target_idx:end_idx]:
        return

    if sec_idx is not None:
        insert_at = sec_idx + 1
        while insert_at < end_idx and lines[insert_at].startswith("- "):
            insert_at += 1
        lines.insert(insert_at, entry_line)
    else:
        insert_at = target_idx + 1
        while insert_at < end_idx and not lines[insert_at].strip():
            insert_at += 1
        lines.insert(insert_at, "")
        lines.insert(insert_at + 1, sec_header)
        lines.insert(insert_at + 2, entry_line)

    changelog_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def update_change_register(
    version: str,
    commit_type: str,
    scope: str,
    summary: str,
    why: str,
    how: str,
    impact: str,
    files: list[str],
) -> None:
    reg_path = ROOT / "docs" / "historico" / "REGISTRO_MUDANCAS.md"
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    if not reg_path.exists():
        reg_path.write_text(
            "# Registro Histórico de Mudanças\n\n---\n",
            encoding="utf-8",
        )

    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    shown_files = [
        f for f in files if f not in {"CHANGELOG.md", "docs/historico/REGISTRO_MUDANCAS.md"}
    ]
    if not shown_files:
        shown_files = files
    files_md = "\n".join(f"  - `{f}`" for f in shown_files[:25])
    if len(shown_files) > 25:
        files_md += f"\n  - *... e mais {len(shown_files) - 25} arquivo(s)*"

    block = (
        f"\n## [{now_str}] `v{version}` — `{commit_type}({scope}): {summary}`\n\n"
        f"- **Por quê:** {why}\n"
        f"- **Como foi feito:** {how}\n"
        f"- **Impacto / Verificação:** {impact}\n"
        f"- **Arquivos ({len(shown_files)}):**\n{files_md}\n\n"
        f"---\n"
    )
    existing = reg_path.read_text(encoding="utf-8").rstrip() + "\n"
    reg_path.write_text(existing + block, encoding="utf-8")


def run_pre_commit_checks(files: list[str]) -> str:
    py_changed = any(f.startswith("backend/") and f.endswith(".py") for f in files)
    venv_python = ROOT / "backend" / ".venv" / "Scripts" / "python.exe"
    tests_dir = ROOT / "backend" / "tests"
    if py_changed and venv_python.exists() and tests_dir.exists() and any(tests_dir.glob("test_*.py")):
        print("[esteira] Alterações Python detectadas — executando pytest no backend...")
        res = run_cmd([str(venv_python), "-m", "pytest", str(tests_dir), "-q"], check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Pytest falhou! Corrija antes de commitar:\n{res.stdout}\n{res.stderr}")
        last_line = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
        return f"pytest backend passou ({last_line[-1] if last_line else 'ok'})"
    return "checagem de arquivos e governança aprovada"


def prompt_if_missing(args: argparse.Namespace, inferred_scope: str) -> None:
    if not args.type:
        print(f"Tipos válidos: {', '.join(ALLOWED_TYPES)}")
        args.type = input("Tipo do commit [feat]: ").strip().lower() or "feat"
    if not args.scope:
        args.scope = input(f"Escopo [{inferred_scope}]: ").strip().lower() or inferred_scope
    if not args.summary:
        args.summary = input("Resumo curto (O quê): ").strip()
    if not args.why:
        args.why = input("Por que (motivação): ").strip()
    if not args.how:
        args.how = input("Como foi feito: ").strip()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Esteira automatizada de commit, versionamento e documentação."
    )
    parser.add_argument("--type", "-t", choices=ALLOWED_TYPES, help="Tipo do commit.")
    parser.add_argument("--scope", "-s", help="Escopo do commit (ex.: backend, flutter, docs).")
    parser.add_argument("--summary", "-m", help="Resumo curto imperativo.")
    parser.add_argument("--why", "-w", help="Por que esta alteração foi feita.")
    parser.add_argument("--how", "-o", help="Como a alteração foi implementada.")
    parser.add_argument("--impact", "-i", help="Impacto e verificações executadas.")
    parser.add_argument(
        "--bump",
        choices=["none", "patch", "minor", "major"],
        default="none",
        help="Incremento SemVer opcional.",
    )
    parser.add_argument("--tag", action="store_true", help="Cria tag anotada vX.Y.Z após o commit.")
    parser.add_argument("--push", action="store_true", help="Executa git push (e tags) após commit.")
    parser.add_argument("--skip-checks", action="store_true", help="Pula testes automáticos pré-commit.")
    parser.add_argument("--dry-run", action="store_true", help="Simula sem gravar arquivos nem commitar.")
    parser.add_argument("--interactive", action="store_true", help="Solicita campos faltantes no terminal.")
    args = parser.parse_args()

    changed = get_changed_files()
    if not changed:
        print("[esteira] Nenhuma alteração pendente no repositório.")
        return 0

    check_forbidden_files(changed)
    inferred = infer_scope(changed)

    if args.interactive:
        prompt_if_missing(args, inferred)
    else:
        if not args.scope:
            args.scope = inferred
        missing = [
            name
            for name, val in (
                ("--type", args.type),
                ("--summary", args.summary),
                ("--why", args.why),
                ("--how", args.how),
            )
            if not val
        ]
        if missing:
            print("ERRO: argumentos obrigatórios ausentes:", ", ".join(missing))
            print("Use --interactive ou informe --type, --summary, --why e --how.")
            return 1

    args.scope = re.sub(r"[^a-z0-9_-]", "-", args.scope.lower()).strip("-") or "geral"
    args.summary = args.summary.strip().rstrip(".")

    check_summary = "checagens puladas (--skip-checks)"
    if not args.skip_checks:
        check_summary = run_pre_commit_checks(changed)

    impact_text = args.impact.strip() if args.impact else f"{len(changed)} arquivo(s) | {check_summary}"

    current_ver = read_current_version()
    new_ver = bump_semver(current_ver, args.bump)
    bump_applied = args.bump != "none"

    commit_msg = (
        f"{args.type}({args.scope}): {args.summary}\n\n"
        f"Por que: {args.why.strip()}\n"
        f"Como: {args.how.strip()}\n"
        f"Impacto: {impact_text} (v{new_ver})\n"
    )

    msg_errors = validate_commit_message(commit_msg)
    if msg_errors:
        print("ERRO: mensagem gerada inválida:")
        for e in msg_errors:
            print(" -", e)
        return 1

    if args.dry_run:
        print("=== DRY RUN ===")
        print(f"Versão: {current_ver} -> {new_ver}")
        print(f"Arquivos ({len(changed)}): {', '.join(changed[:10])}")
        print("\nMensagem:\n" + commit_msg)
        return 0

    sync_version_files(new_ver, bump_applied)
    update_changelog(new_ver, args.type, args.scope, args.summary, args.why.strip(), bump_applied)
    update_change_register(
        new_ver,
        args.type,
        args.scope,
        args.summary,
        args.why.strip(),
        args.how.strip(),
        impact_text,
        changed,
    )

    run_cmd(["git", "add", "-A"])

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as tmp:
        tmp.write(commit_msg)
        tmp_path = Path(tmp.name)

    try:
        res = run_cmd(["git", "commit", "-F", str(tmp_path)])
        print(res.stdout.strip())
    finally:
        tmp_path.unlink(missing_ok=True)

    if args.tag:
        tag_name = f"v{new_ver}"
        run_cmd(["git", "tag", "-a", tag_name, "-m", f"Release {tag_name}: {args.summary}"])
        print(f"[esteira] Tag criada: {tag_name}")

    if args.push:
        run_cmd(["git", "push"])
        if args.tag:
            run_cmd(["git", "push", "--tags"])
        print("[esteira] Push concluído.")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[esteira] ERRO: {exc}")
        sys.exit(1)
