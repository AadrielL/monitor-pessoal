#!/usr/bin/env python3
"""Arquiva mensagens e logs antigos (> N dias) para Parquet (ou JSONL.gz) e compacta o SQLite."""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "backend" / "data" / "monitor.db"
DEFAULT_OUT = ROOT / "backend" / "data" / "archives"


def _write_archive(table: str, rows: list[dict], out_dir: Path, stamp: str) -> tuple[Path, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        import pyarrow as pa  # type: ignore
        import pyarrow.parquet as pq  # type: ignore

        target = out_dir / f"{table}_{stamp}.parquet"
        arrow_tbl = pa.Table.from_pylist(rows)
        pq.write_table(arrow_tbl, target, compression="zstd")
        return target, "parquet-zstd"
    except ImportError:
        target = out_dir / f"{table}_{stamp}.jsonl.gz"
        with gzip.open(target, "wt", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return target, "jsonl-gzip"


def run_archive(db_path: Path, out_dir: Path, days: int, apply: bool) -> dict:
    if not db_path.exists():
        return {"ok": False, "error": f"Banco não encontrado em {db_path}", "candidates": {}}

    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=max(1, days))).isoformat(timespec="seconds")
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")

    conn = sqlite3.connect(str(db_path), timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        tables = {
            r["name"]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')").fetchall()
        }
        candidates: dict[str, list[dict]] = {}
        for tbl in ("chat_messages", "security_audit_logs"):
            if tbl not in tables:
                candidates[tbl] = []
                continue
            rows = conn.execute(
                f"SELECT * FROM {tbl} WHERE created_at < ? ORDER BY id ASC",
                (cutoff,),
            ).fetchall()
            candidates[tbl] = [dict(r) for r in rows]

        summary = {
            "ok": True,
            "mode": "apply" if apply else "dry-run",
            "db_path": str(db_path),
            "cutoff_iso": cutoff,
            "candidates": {k: len(v) for k, v in candidates.items()},
            "archived_files": [],
        }

        if not apply:
            return summary

        total_archived = 0
        for tbl, rows in candidates.items():
            if not rows:
                continue
            archive_file, fmt = _write_archive(tbl, rows, out_dir, stamp)
            summary["archived_files"].append({"table": tbl, "rows": len(rows), "format": fmt, "path": str(archive_file)})
            conn.execute(f"DELETE FROM {tbl} WHERE created_at < ?", (cutoff,))
            total_archived += len(rows)

        if "chat_messages" in candidates and candidates["chat_messages"] and "chat_messages_fts" in tables:
            conn.execute("DELETE FROM chat_messages_fts")
            conn.execute(
                "INSERT INTO chat_messages_fts (content, user_id, msg_id) "
                "SELECT SUBSTR(content, 1, 2000), user_id, id FROM chat_messages"
            )

        conn.commit()
        if total_archived > 0:
            conn.execute("PRAGMA optimize;")
            conn.execute("VACUUM;")
        return summary
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Arquiva dados frios (> N dias) do Monitor Pessoal para Parquet ou JSONL.gz."
    )
    parser.add_argument("--days", type=int, default=90, help="Idade mínima em dias (padrão: 90).")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho para o monitor.db.")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="Pasta de saída dos arquivos.")
    parser.add_argument("--apply", action="store_true", help="Efetiva arquivamento, limpeza e VACUUM (sem esta flag, roda apenas dry-run).")
    parser.add_argument("--json", action="store_true", help="Imprime saída em JSON.")
    args = parser.parse_args()

    res = run_archive(Path(args.db), Path(args.out), args.days, args.apply)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("====================================================================")
        print(f"  Monitor Pessoal - Arquivamento Frio ({res.get('mode', 'dry-run')})")
        print("====================================================================")
        if not res.get("ok"):
            print(f"  [AVISO] {res.get('error')}")
            return 0
        print(f"  Banco   : {res['db_path']}")
        print(f"  Corte   : anterior a {res['cutoff_iso']} ({args.days} dias)")
        for tbl, count in (res.get("candidates") or {}).items():
            print(f"  - {tbl}: {count} registro(s) elegível(is)")
        for info in res.get("archived_files") or []:
            print(f"  [ARQUIVADO] {info['table']} ({info['rows']} linhas, {info['format']}) -> {info['path']}")
        if not args.apply:
            print("\n  [DRY-RUN] Nada foi apagado. Use --apply para arquivar e executar VACUUM.")
        print("====================================================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
