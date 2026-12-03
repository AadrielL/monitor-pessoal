"""Motor de System Prompt Evolutivo + Recuperação de Contexto FTS5 e Traços de Persona."""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import unicodedata
from typing import Any

from ..db import utc_now_iso


def _norm(text: str) -> str:
    n = unicodedata.normalize("NFKD", (text or "").strip().lower())
    n = "".join(ch for ch in n if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", n).strip()


def index_chat_message_fts(conn: sqlite3.Connection, msg_id: int, user_id: int, content: str) -> None:
    try:
        conn.execute(
            "INSERT INTO chat_messages_fts (content, user_id, msg_id) VALUES (?, ?, ?)",
            ((content or "")[:2000], int(user_id), int(msg_id)),
        )
    except sqlite3.Error:
        pass


def index_memory_fts(conn: sqlite3.Connection, mem_id: int, user_id: int, content: str) -> None:
    try:
        conn.execute(
            "INSERT INTO memories_fts (content, user_id, mem_id) VALUES (?, ?, ?)",
            ((content or "")[:1000], int(user_id), int(mem_id)),
        )
    except sqlite3.Error:
        pass


def _fts_terms(query: str) -> list[str]:
    cleaned = re.findall(r"[a-zA-Z0-9]+", _norm(query))
    return [t for t in cleaned if len(t) >= 3][:6]


def search_chat_context(
    conn: sqlite3.Connection,
    user_id: int,
    query: str,
    limit: int = 4,
) -> list[dict[str, Any]]:
    terms = _fts_terms(query)
    if not terms:
        rows = conn.execute(
            """
            SELECT id, role, content, intent, created_at
            FROM chat_messages
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]

    fts_query = " OR ".join(f'"{t}"' for t in terms)
    try:
        rows = conn.execute(
            """
            SELECT cm.id, cm.role, cm.content, cm.intent, cm.created_at
            FROM chat_messages_fts f
            JOIN chat_messages cm ON cm.id = f.msg_id
            WHERE f.user_id = ? AND chat_messages_fts MATCH ?
            ORDER BY bm25(chat_messages_fts) ASC, cm.id DESC
            LIMIT ?
            """,
            (user_id, fts_query, limit),
        ).fetchall()
        if rows:
            return [dict(r) for r in reversed(rows)]
    except sqlite3.Error:
        pass

    like_pattern = f"%{terms[0]}%"
    rows = conn.execute(
        """
        SELECT id, role, content, intent, created_at
        FROM chat_messages
        WHERE user_id = ? AND LOWER(content) LIKE ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (user_id, like_pattern, limit),
    ).fetchall()
    return [dict(r) for r in reversed(rows)]


def _upsert_persona_trait(
    conn: sqlite3.Connection,
    user_id: int,
    trait_key: str,
    trait_value: str,
    source: str = "conversation",
) -> None:
    now = utc_now_iso()
    existing = conn.execute(
        "SELECT id, trait_value, confidence, evidence_count FROM user_persona_traits WHERE user_id = ? AND trait_key = ?",
        (user_id, trait_key),
    ).fetchone()
    if existing:
        same_val = str(existing["trait_value"]) == trait_value
        new_count = int(existing["evidence_count"]) + 1 if same_val else 1
        base_conf = float(existing["confidence"]) if same_val else 0.72
        new_conf = min(0.98, round(base_conf + 0.06, 2))
        conn.execute(
            """
            UPDATE user_persona_traits
            SET trait_value = ?, confidence = ?, evidence_count = ?, source = ?, updated_at = ?
            WHERE id = ?
            """,
            (trait_value, new_conf, new_count, source, now, existing["id"]),
        )
    else:
        conn.execute(
            """
            INSERT INTO user_persona_traits
                (user_id, trait_key, trait_value, confidence, evidence_count, source, updated_at)
            VALUES (?, ?, ?, 0.75, 1, ?, ?)
            """,
            (user_id, trait_key, trait_value, source, now),
        )


def evolve_user_persona(
    conn: sqlite3.Connection,
    user_id: int,
    text: str,
    scope: str = "personal",
) -> list[dict[str, Any]]:
    norm = _norm(text)

    if any(k in norm for k in ("moto", "motocicleta", "cg", "titan", "biz")):
        _upsert_persona_trait(conn, user_id, "transporte_ativo", "Possui/utiliza motocicleta")
    elif any(k in norm for k in ("carro", "automovel", "veiculo")):
        _upsert_persona_trait(conn, user_id, "transporte_ativo", "Possui/utiliza automóvel")

    if any(k in norm for k in ("apreendid", "guincho", "patio")):
        _upsert_persona_trait(conn, user_id, "situacao_atual", "Lidando com regularização/apreensão de veículo")
    elif any(k in norm for k in ("faculdade", "prova", "estudo", "estudando", "arquitetura")):
        _upsert_persona_trait(conn, user_id, "situacao_atual", "Conciliando rotina com estudos/faculdade")

    if any(k in norm for k in ("debito", "divida", "parcela", "atraso", "renegoci")):
        _upsert_persona_trait(conn, user_id, "foco_financeiro", "Prioridade em quitar débitos e organizar imprevistos")
    elif any(k in norm for k in ("sonho", "viagem", "meta", "poupar", "economizar", "reserva")):
        _upsert_persona_trait(conn, user_id, "foco_financeiro", "Foco em poupança e realização de sonhos/metas")

    if any(k in norm for k in ("detalh", "explica melhor", "passo a passo", "complet")):
        _upsert_persona_trait(conn, user_id, "estilo_resposta", "Prefere explicações detalhadas e passo a passo")
    elif any(k in norm for k in ("resum", "curt", "diret", "rapid", "objetiv")):
        _upsert_persona_trait(conn, user_id, "estilo_resposta", "Prefere respostas curtas e diretas")

    if scope == "couple" or any(k in norm for k in ("namorada", "casal", "juntos", "ludmylla", "adriel")):
        _upsert_persona_trait(conn, user_id, "modo_preferido", "Planejamento financeiro conjunto em casal")

    rows = conn.execute(
        """
        SELECT id, trait_key, trait_value, confidence, evidence_count, updated_at
        FROM user_persona_traits
        WHERE user_id = ?
        ORDER BY confidence DESC, updated_at DESC
        """,
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def maybe_roll_conversation_summary(
    conn: sqlite3.Connection,
    user_id: int,
    scope: str = "personal",
) -> dict[str, Any] | None:
    total_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM chat_messages WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    total_msgs = int(total_row["cnt"]) if total_row else 0
    if total_msgs < 12:
        return None

    last_sum = conn.execute(
        "SELECT message_count FROM conversation_summaries WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    prev_cnt = int(last_sum["message_count"]) if last_sum else 0
    if total_msgs - prev_cnt < 12:
        return None

    recent_user_msgs = conn.execute(
        """
        SELECT content, intent
        FROM chat_messages
        WHERE user_id = ? AND role = 'user'
        ORDER BY id DESC
        LIMIT 8
        """,
        (user_id,),
    ).fetchall()
    topics = [str(r["intent"] or "conversa") for r in recent_user_msgs if r["intent"]]
    unique_topics = list(dict.fromkeys(topics))[:5]
    snippets = [str(r["content"]).strip()[:65] for r in reversed(recent_user_msgs[-4:])]
    summary_txt = f"Assuntos recentes ({dt.date.today().isoformat()}): " + " | ".join(snippets)

    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO conversation_summaries
            (user_id, scope, period_label, summary_text, topics_json, message_count, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            scope if scope in {"personal", "couple"} else "personal",
            dt.date.today().strftime("%Y-%m"),
            summary_txt[:500],
            json.dumps(unique_topics, ensure_ascii=False),
            total_msgs,
            now,
        ),
    )
    row = conn.execute("SELECT * FROM conversation_summaries WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row) if row else None


def build_adaptive_system_prompt(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    scope: str = "personal",
    agent_role: str = "copilot",
    query: str = "",
) -> str:
    uid = int(user["id"])
    nickname = str(user.get("nickname") or user.get("full_name") or "você")
    occupation = str(user.get("occupation") or "não informado")
    study_info = (
        f"Sim ({user.get('study_course')})" if user.get("is_student") and user.get("study_course") else "Não informado"
    )
    routine = str(user.get("daily_routine") or "não informada")

    traits = conn.execute(
        """
        SELECT trait_key, trait_value, confidence
        FROM user_persona_traits
        WHERE user_id = ?
        ORDER BY confidence DESC, evidence_count DESC
        LIMIT 6
        """,
        (uid,),
    ).fetchall()
    traits_str = (
        "; ".join(f"{r['trait_key']}: {r['trait_value']} (conf. {float(r['confidence']):.0%})" for r in traits)
        if traits
        else "Aprendendo preferências em andamento"
    )

    memories = conn.execute(
        """
        SELECT topic, content
        FROM assistant_memories
        WHERE user_id = ? AND status = 'active'
        ORDER BY CASE importance WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, id DESC
        LIMIT 5
        """,
        (uid,),
    ).fetchall()
    memories_str = "; ".join(f"[{m['topic']}] {m['content']}" for m in memories) if memories else "Nenhuma pendência ativa"

    last_summary = conn.execute(
        "SELECT summary_text FROM conversation_summaries WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (uid,),
    ).fetchone()
    ctx_hits = search_chat_context(conn, uid, query, limit=3) if query else []
    ctx_str = " | ".join(f"{h['role']}: {str(h['content'])[:90]}" for h in ctx_hits)

    lines = [
        f"1) PAPEL & PERFIL ({agent_role}): Você é o copiloto pessoal de {nickname} ({'Modo Casal' if scope == 'couple' else 'Espaço Individual'}).",
        f"   Perfil fixo: Trabalho={occupation} | Estudos={study_info} | Rotina={routine}.",
        f"   Características aprendidas (evolutivas): {traits_str}.",
        f"2) CONTEXTO RECUPERADO: Memórias ativas=[{memories_str}].",
    ]
    if last_summary:
        lines.append(f"   Resumo de histórico recente: {last_summary['summary_text']}")
    if ctx_str:
        lines.append(f"   Trechos relevantes anteriores (FTS5): {ctx_str}")
    lines.extend(
        [
            "3) PROTOCOLO ANTI-ALUCINAÇÃO: Cite APENAS números reais vindos das ferramentas Python. Nunca invente valores.",
            "   Estruture quando útil em: Fatos atuais, Alertas Amarelos (se houver estimativas) e Próximo Passo sugerido.",
            "4) APROVAÇÃO HUMANA & TOM SAUDÁVEL: Responda em PT-BR acolhedor, direto e construtivo (3 a 6 frases). "
            "Nunca grave alterações financeiras sem confirmação humana nos cartões de proposta e sempre lembre débitos em amarelo pendentes.",
        ]
    )
    return "\n".join(lines)
