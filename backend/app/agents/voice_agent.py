"""Agente Assistente de Voz Contínuo: opera o app inteiro, lê/confirma propostas e conversa."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from pathlib import Path
from typing import Any

from ..ai.router import HybridAIRouter
from ..db import get_db, utc_now_iso
from ..services.importers import infer_category, parse_br_amount
from ..services.updates import check_for_updates
from ..version import APP_VERSION
from .orchestrator import OrchestratorAgent
from .react_orchestrator import (
    ReActOrchestrator,
    execute_proposal,
    reject_proposal,
    tool_propose_contribute_goal,
    tool_propose_create_transaction,
)


def _norm(text: str) -> str:
    n = unicodedata.normalize("NFKD", (text or "").strip().lower())
    n = "".join(ch for ch in n if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", n).strip()


def _clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"[#*`_>]+", "", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class VoiceAssistantAgent:
    """Agente conversacional mãos-livres com controle do app, confirmação falada e ReAct."""

    def _detect_stop_handsfree(self, norm_text: str) -> dict[str, Any] | None:
        clean = re.sub(r"[,.;:!?]+", " ", norm_text).strip()
        clean = re.sub(r"\s+", " ", clean)
        stop_phrases = (
            "parar de ouvir",
            "encerrar conversa",
            "pausar conversa",
            "pode parar",
            "modo silencio",
            "silencio",
            "ate logo",
            "encerrar voz",
            "desligar voz",
        )
        if clean in stop_phrases or any(p in clean for p in stop_phrases[:5]):
            return {
                "type": "stop_handsfree",
                "route": None,
                "params": {},
                "executed": True,
                "reply": "Combinado! Pausei a escuta contínua. Quando quiser voltar a conversar, toque no microfone.",
            }
        return None

    def _try_resolve_pending_proposal(
        self,
        norm_text: str,
        uid: int,
        db_path: str | Path | None,
    ) -> dict[str, Any] | None:
        clean = re.sub(r"(?<!\d)[,.;:!?]+|[,.;:!?]+(?!\d)", " ", norm_text).strip()
        clean = re.sub(r"\s+", " ", clean)

        confirm_exact = {
            "sim",
            "confirma",
            "confirmar",
            "pode confirmar",
            "pode gravar",
            "pode salvar",
            "isso mesmo",
            "aprovar",
            "aprova",
            "confirmado",
            "sim pode confirmar",
            "sim pode gravar",
            "manda ver",
        }
        confirm_with_val = re.fullmatch(
            r"(?:sim|confirma|confirmar|aprova|aprovar|pode\s+confirmar|pode\s+gravar)"
            r"(?:\s+(?:pode\s+confirmar|pode\s+gravar|com|para|em|no\s+valor\s+de|pago|ja\s+pago|paguei))*"
            r"(?:\s+(?:r\$\s*)?(\d+(?:[.,]\d{1,2})?))?(?:\s*reais?)?"
            r"(?:\s+(?:pago|ja\s+pago|paguei|quitado))?",
            clean,
        )
        reject_exact = {
            "nao",
            "cancela",
            "cancelar",
            "descarta",
            "descartar",
            "rejeitar",
            "rejeita",
            "nao grava",
            "deixa quieto",
            "esquece",
            "nao confirma",
        }

        is_confirm = clean in confirm_exact or confirm_with_val is not None
        is_reject = clean in reject_exact or any(
            clean.startswith(pref) for pref in ("cancela ", "cancelar ", "descarta ", "nao confirma", "rejeita ")
        )
        if not is_confirm and not is_reject:
            return None

        with get_db(db_path) as conn:
            pending_rows = conn.execute(
                "SELECT * FROM assistant_proposals WHERE user_id = ? AND status = 'pending' ORDER BY id DESC LIMIT 4",
                (uid,),
            ).fetchall()
        if not pending_rows:
            return None

        top = dict(pending_rows[0])
        remaining = max(0, len(pending_rows) - 1)

        if is_reject:
            reject_proposal(proposal_id=int(top["id"]), user_id=uid, db_path=db_path)
            return {
                "type": "reject_proposal",
                "route": None,
                "params": {"proposal_id": int(top["id"])},
                "executed": True,
                "reply": f"Tudo bem, cancelei '{top['title']}' e nada foi gravado.",
            }

        overrides: dict[str, Any] = {}
        if confirm_with_val and confirm_with_val.group(1):
            parsed = parse_br_amount(confirm_with_val.group(1))
            if parsed and parsed > 0:
                overrides["amount"] = round(parsed, 2)
        if any(w in clean for w in ("pago", "paguei", "quitado")):
            overrides["mark_paid"] = True
            overrides["status"] = "paid"

        res = execute_proposal(
            proposal_id=int(top["id"]),
            user_id=uid,
            overrides=overrides,
            db_path=db_path,
        )
        act_type = str(top.get("action_type") or "")
        route = "agenda" if act_type == "create_task" else ("goals" if act_type == "contribute_goal" else "finance")
        extra_msg = f" Ainda resta {remaining} proposta pendente." if remaining == 1 else (
            f" Ainda restam {remaining} propostas pendentes." if remaining > 1 else ""
        )
        return {
            "type": "approve_proposal",
            "route": route,
            "params": {"proposal_id": int(top["id"]), "scope": top.get("scope", "personal")},
            "executed": True,
            "item": res.get("item"),
            "reply": f"Confirmado! Gravei '{top['title']}'.{extra_msg}",
        }

    def _detect_appearance_command(self, norm_text: str) -> dict[str, Any] | None:
        if any(k in norm_text for k in ("tema escuro", "modo escuro", "modo noturno")):
            return {
                "type": "set_theme",
                "route": None,
                "params": {"theme_mode": "dark"},
                "executed": True,
                "reply": "Ativei o tema escuro.",
            }
        if any(k in norm_text for k in ("tema claro", "modo claro", "modo diurno")):
            return {
                "type": "set_theme",
                "route": None,
                "params": {"theme_mode": "light"},
                "executed": True,
                "reply": "Ativei o tema claro.",
            }

        has_palette_trigger = any(
            k in norm_text for k in ("paleta", "cor", "cores", "tema", "visual", "aparencia", "coloca no")
        )
        if not has_palette_trigger:
            return None

        palettes = [
            (("azul",), "azul", "Azul Sereno"),
            (("verde",), "verde", "Verde Suave"),
            (("rosa",), "rosa", "Rosa Blush"),
            (("vermelh", "coral"), "coral", "Coral Suave"),
            (("branc", "perola"), "branco", "Branco Pérola"),
            (("automatic", "transicao", "mudar sozinh", "altern"), "auto", "Transição automática"),
        ]
        for kws, key, label in palettes:
            if any(kw in norm_text for kw in kws):
                return {
                    "type": "set_theme",
                    "route": None,
                    "params": {"palette": key},
                    "executed": True,
                    "reply": f"Mudei a paleta de cores do app para {label}.",
                }
        return None

    def _detect_navigation_or_scope(self, norm_text: str) -> dict[str, Any] | None:
        if any(k in norm_text for k in ("modo casal", "modo namorados", "usar em conjunto", "ver nos dois", "espaco do casal")):
            return {
                "type": "switch_scope",
                "route": "dashboard",
                "params": {"scope": "couple"},
                "executed": True,
                "reply": "Pronto! Mudei para o modo Casal (você e sua parceira juntos).",
            }
        if any(k in norm_text for k in ("modo individual", "modo separado", "meu espaco", "so o meu")):
            return {
                "type": "switch_scope",
                "route": "dashboard",
                "params": {"scope": "personal"},
                "executed": True,
                "reply": "Certo! Alterei para o seu espaço individual.",
            }

        nav_triggers = (
            "abrir",
            "abre",
            "ir para",
            "vai para",
            "mostrar",
            "mostra",
            "ver",
            "entrar em",
            "dashboard",
            "resumo",
            "painel",
            "tela",
        )
        wants_nav = any(t in norm_text for t in nav_triggers)

        if "dashboard diario" in norm_text or "resumo de hoje" in norm_text or "painel diario" in norm_text:
            return {
                "type": "navigate",
                "route": "dashboard",
                "params": {"period": "daily"},
                "executed": True,
                "reply": "Abrindo o dashboard diário com os lançamentos de hoje.",
            }
        if "dashboard semanal" in norm_text or "resumo da semana" in norm_text or "painel semanal" in norm_text:
            return {
                "type": "navigate",
                "route": "dashboard",
                "params": {"period": "weekly"},
                "executed": True,
                "reply": "Abrindo o dashboard semanal com o gráfico dos últimos 7 dias.",
            }
        if "dashboard mensal" in norm_text or "resumo do mes" in norm_text or "painel mensal" in norm_text:
            return {
                "type": "navigate",
                "route": "dashboard",
                "params": {"period": "monthly"},
                "executed": True,
                "reply": "Abrindo o dashboard mensal com o histórico dia a dia do mês.",
            }

        if wants_nav:
            route_map = [
                (("chat", "copiloto", "conversa escrita"), "chat", "Abrindo o chat do Copiloto Financeiro."),
                (("seguranca", "auditoria", "invasao", "logs"), "security", "Abrindo a tela de Segurança e Evolução da IA."),
                (("sonhos", "objetivos", "metas"), "goals", "Abrindo a tela de Objetivos e Sonhos."),
                (("financas", "gastos", "extrato", "nubank"), "finance", "Abrindo suas Finanças."),
                (("mensagens", "whatsapp", "emails", "e-mails"), "inbox", "Abrindo Mensagens e E-mails."),
                (("agenda", "tarefas", "datas", "eventos"), "agenda", "Abrindo Tarefas e Datas."),
                (("programacoes", "noticias", "tecnologia", "interesses"), "interests", "Abrindo Programações e Tecnologia."),
                (("agentes",), "agents", "Abrindo o painel de Agentes."),
                (("perfil", "rotina", "onboarding"), "profile", "Abrindo seu Perfil e Rotina."),
                (("configuracoes", "config", "biometria", "reconhecimento facial"), "settings", "Abrindo as Configurações."),
                (("hoje", "inicio", "home"), "dashboard", "Voltando para a tela Hoje."),
            ]
            for keywords, route, msg in route_map:
                if any(kw in norm_text for kw in keywords):
                    return {
                        "type": "navigate",
                        "route": route,
                        "params": {},
                        "executed": True,
                        "reply": msg,
                    }
        return None

    async def _try_system_or_inbox_command(
        self,
        norm_text: str,
        uid: int,
        db_path: str | Path | None,
    ) -> dict[str, Any] | None:
        if any(
            k in norm_text
            for k in (
                "ler mensagens",
                "mensagens pendentes",
                "o que tem no whatsapp",
                "resumo do whatsapp",
                "ler whatsapp",
                "ler emails",
                "emails nao lidos",
            )
        ):
            with get_db(db_path) as conn:
                wa_rows = conn.execute(
                    """
                    SELECT sender, message, urgency
                    FROM whatsapp_notifications
                    WHERE user_id = ? AND is_resolved = 0
                    ORDER BY CASE urgency WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, id DESC
                    LIMIT 3
                    """,
                    (uid,),
                ).fetchall()
                em_rows = conn.execute(
                    """
                    SELECT sender, subject
                    FROM emails
                    WHERE user_id = ? AND is_read = 0
                    ORDER BY id DESC LIMIT 2
                    """,
                    (uid,),
                ).fetchall()
            parts: list[str] = []
            if wa_rows:
                items_txt = "; ".join(f"{r['sender']} disse: {str(r['message'])[:65]}" for r in wa_rows)
                parts.append(f"No WhatsApp há {len(wa_rows)} recado(s): {items_txt}.")
            if em_rows:
                em_txt = "; ".join(f"{r['sender']} sobre {r['subject']}" for r in em_rows)
                parts.append(f"E-mails não lidos: {em_txt}.")
            reply = " ".join(parts) if parts else "Sua caixa está em dia, sem mensagens do WhatsApp ou e-mails pendentes."
            return {
                "type": "read_inbox",
                "route": "inbox",
                "params": {},
                "executed": True,
                "reply": reply,
            }

        m_done = re.search(
            r"^(?:concluir|finalizar|marcar\s+como\s+(?:feita|concluida)|terminei(?:\s+a)?|ja\s+fiz(?:\s+a)?)\s+(?:a\s+)?(?:tarefa\s+)?(.+)$",
            norm_text,
        )
        if m_done or norm_text in {"concluir tarefa", "finalizar tarefa", "concluir ultima tarefa"}:
            query_frag = m_done.group(1).strip(" .,!") if m_done else ""
            now_iso = utc_now_iso()
            with get_db(db_path) as conn:
                open_tasks = conn.execute(
                    "SELECT * FROM tasks WHERE user_id = ? AND status != 'done' ORDER BY id DESC LIMIT 20",
                    (uid,),
                ).fetchall()
                if not open_tasks:
                    return {
                        "type": "complete_task",
                        "route": "agenda",
                        "params": {},
                        "executed": False,
                        "reply": "Você não tem nenhuma tarefa pendente para concluir agora.",
                    }
                chosen = open_tasks[0]
                if query_frag:
                    frag_tokens = {w for w in query_frag.split() if len(w) > 2}
                    best_score = -1
                    for row in open_tasks:
                        title_norm = _norm(str(row["title"]))
                        score = sum(1 for tok in frag_tokens if tok in title_norm)
                        if score > best_score:
                            best_score = score
                            chosen = row
                conn.execute(
                    "UPDATE tasks SET status = 'done', completed_at = ? WHERE id = ?",
                    (now_iso, chosen["id"]),
                )
                updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (chosen["id"],)).fetchone()
            return {
                "type": "complete_task",
                "route": "agenda",
                "params": {"task_id": int(chosen["id"])},
                "executed": True,
                "item": dict(updated),
                "reply": f"Boa! Marquei a tarefa '{chosen['title']}' como concluída.",
            }

        if any(k in norm_text for k in ("sincronizar agentes", "rodar agentes", "atualizar agentes", "gerar briefing")):
            await OrchestratorAgent().run_all(include_network_sync=False)
            return {
                "type": "sync_agents",
                "route": "dashboard",
                "params": {},
                "executed": True,
                "reply": "Sincronizei todos os agentes locais e atualizei seu painel.",
            }

        if any(k in norm_text for k in ("verificar atualizacao", "verificar atualizacoes", "tem versao nova", "atualizar app")):
            upd = await check_for_updates(client_version=APP_VERSION)
            latest = upd.get("latest_version") or APP_VERSION
            has_new = bool(upd.get("server_update_available"))
            reply = (
                f"Existe uma versão nova no GitHub: v{latest}! Abri as configurações para atualizar."
                if has_new
                else f"Você já está na versão mais recente (v{APP_VERSION})."
            )
            return {
                "type": "check_updates",
                "route": "settings",
                "params": {"update_available": has_new, "latest_version": latest},
                "executed": True,
                "reply": reply,
            }

        return None

    def _try_contribute_goal(
        self,
        norm_text: str,
        uid: int,
        default_scope: str,
        db_path: str | Path | None,
        require_confirmation: bool = False,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
        m = re.search(
            r"(?:guardar|colocar|aportar|depositar|adicionar)\s+(?:r\$\s*)?(\d+(?:[.,]\d{1,2})?)\s*(?:reais?)?\s+(?:no\s+sonho|na\s+meta|no\s+objetivo|em)\s+(.+)",
            norm_text,
        )
        if not m:
            return None
        amt = parse_br_amount(m.group(1))
        if not amt or amt <= 0:
            return None
        target_hint = m.group(2).strip(" .,!")
        tokens = {w for w in target_hint.split() if len(w) > 2}

        with get_db(db_path) as conn:
            goals = conn.execute(
                "SELECT * FROM goals WHERE status = 'active' AND (user_id = ? OR scope = 'couple') ORDER BY id DESC LIMIT 20",
                (uid,),
            ).fetchall()
            if not goals:
                return None
            chosen = goals[0]
            best_score = -1
            for g in goals:
                title_norm = _norm(str(g["title"]))
                score = sum(1 for tok in tokens if tok in title_norm)
                if score > best_score:
                    best_score = score
                    chosen = g

            if require_confirmation:
                prop = tool_propose_contribute_goal(
                    conn,
                    uid,
                    str(chosen["scope"] or default_scope),
                    dict(chosen),
                    amt,
                    note="Aporte solicitado por voz",
                )
                return (
                    {
                        "type": "propose_goal_contribution",
                        "route": "goals",
                        "params": {"goal_id": int(chosen["id"]), "awaiting_confirmation": True},
                        "executed": False,
                        "reply": (
                            f"Preparei o aporte de R$ {amt:.2f} na meta '{chosen['title']}'. "
                            "Diga 'sim' para confirmar ou 'cancela' para descartar."
                        ),
                    },
                    [prop],
                )

            now_iso = utc_now_iso()
            today_iso = dt.date.today().isoformat()
            conn.execute(
                "UPDATE goals SET current_amount = ROUND(current_amount + ?, 2), updated_at = ? WHERE id = ?",
                (round(amt, 2), now_iso, chosen["id"]),
            )
            conn.execute(
                "INSERT INTO goal_contributions (goal_id, user_id, amount, note, date, created_at) VALUES (?, ?, ?, 'Aporte por voz', ?, ?)",
                (chosen["id"], uid, round(amt, 2), today_iso, now_iso),
            )
            updated = conn.execute("SELECT * FROM goals WHERE id = ?", (chosen["id"],)).fetchone()

        return (
            {
                "type": "contribute_goal",
                "route": "goals",
                "params": {"goal_id": int(chosen["id"])},
                "executed": True,
                "item": dict(updated),
                "reply": f"Aporte de R$ {amt:.2f} registrado na meta '{chosen['title']}'!",
            },
            [],
        )

    def _try_create_transaction(
        self,
        raw_text: str,
        norm_text: str,
        uid: int,
        default_scope: str,
        db_path: str | Path | None,
        require_confirmation: bool = False,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
        m = re.search(
            r"\b(gastei|paguei|comprei|recebi|ganhei)\b.*?(?:r\$\s*)?(\d+(?:[.,]\d{1,2})?)(?:\s*reais?)?(.*)",
            norm_text,
        )
        if not m:
            return None

        verb = m.group(1)
        amt = parse_br_amount(m.group(2))
        if not amt or amt <= 0:
            return None

        tx_type = "income" if verb in {"recebi", "ganhei"} else "expense"
        tx_scope = "couple" if any(k in norm_text for k in ("casal", "juntos", "nos dois")) else default_scope

        tail = (m.group(3) or "").strip()
        tail = re.sub(r"\b(pro casal|para o casal|do casal|juntos|para nos dois|no meu espaco)\b", "", tail).strip()
        tail = re.sub(r"^(no|na|em|com|de|para)\s+", "", tail).strip(" .,!")
        desc = tail.capitalize() if tail else ("Receita por voz" if tx_type == "income" else "Gasto por voz")
        category = infer_category(desc, tx_type)
        today_iso = dt.date.today().isoformat()
        now_iso = utc_now_iso()
        scope_label = "Casal" if tx_scope == "couple" else "Pessoal"
        tipo_label = "receita" if tx_type == "income" else "despesa"

        if require_confirmation:
            tx_payload = {
                "type": tx_type,
                "amount": round(amt, 2),
                "description": desc[:150],
                "category": category,
                "date": today_iso,
                "due_date": None,
                "status": "paid",
                "notes": f"Lançado por comando de voz: {raw_text[:120]}",
                "is_estimated": False,
            }
            with get_db(db_path) as conn:
                prop = tool_propose_create_transaction(
                    conn,
                    uid,
                    tx_scope,
                    tx_payload,
                    title=f"Registrar {tipo_label}: {desc[:60]} (R$ {amt:.2f})",
                    summary=f"{category} · {scope_label} · Aguardando confirmação por voz.",
                )
            return (
                {
                    "type": "propose_transaction",
                    "route": "finance",
                    "params": {"scope": tx_scope, "awaiting_confirmation": True},
                    "executed": False,
                    "reply": (
                        f"Preparei a {tipo_label} de R$ {amt:.2f} em {desc} ({category}, {scope_label}). "
                        "Diga 'sim' para confirmar ou 'cancela' para descartar."
                    ),
                },
                [prop],
            )

        with get_db(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO transactions
                    (user_id, scope, type, amount, description, category, date, status, source, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'paid', 'voice_agent', 'Lançado por comando de voz', ?)
                """,
                (uid, tx_scope, tx_type, round(amt, 2), desc[:150], category, today_iso, now_iso),
            )
            row = conn.execute("SELECT * FROM transactions WHERE id = ?", (cur.lastrowid,)).fetchone()

        return (
            {
                "type": "create_transaction",
                "route": "finance",
                "params": {"scope": tx_scope},
                "executed": True,
                "item": dict(row),
                "reply": f"Registrei a {tipo_label} de R$ {amt:.2f} em {desc} ({category} · {scope_label}).",
            },
            [],
        )

    def _try_create_task(
        self,
        raw_text: str,
        norm_text: str,
        uid: int,
        default_scope: str,
        db_path: str | Path | None,
    ) -> dict[str, Any] | None:
        m = re.search(
            r"^(?:anota(?:r)?\s+tarefa|criar\s+tarefa|nova\s+tarefa|me\s+lembra(?:r)?\s+de|lembrar\s+de)\s+(.+)$",
            norm_text,
        )
        if not m:
            return None

        title_raw = m.group(1).strip(" .,!")
        due_date: str | None = dt.date.today().isoformat()
        if "amanha" in title_raw:
            due_date = (dt.date.today() + dt.timedelta(days=1)).isoformat()
            title_raw = re.sub(r"\b(?:para\s+)?amanha\b", "", title_raw).strip()
        elif "hoje" in title_raw:
            title_raw = re.sub(r"\b(?:para\s+)?hoje\b", "", title_raw).strip()

        t_scope = "couple" if any(k in title_raw for k in ("casal", "juntos")) else default_scope
        title_clean = re.sub(r"\b(pro casal|para o casal|juntos)\b", "", title_raw).strip(" .,!")
        if not title_clean:
            title_clean = "Nova tarefa"

        now_iso = utc_now_iso()
        with get_db(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO tasks
                    (user_id, scope, title, description, due_date, priority, category, status, source, created_at)
                VALUES (?, ?, ?, 'Criada por comando de voz', ?, 'media', 'pessoal', 'todo', 'voice_agent', ?)
                """,
                (uid, t_scope, title_clean.capitalize()[:180], due_date, now_iso),
            )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()

        return {
            "type": "create_task",
            "route": "agenda",
            "params": {"scope": t_scope},
            "executed": True,
            "item": dict(row),
            "reply": f"Tarefa anotada: '{title_clean.capitalize()}' para {due_date}.",
        }

    def _try_create_goal(
        self,
        raw_text: str,
        norm_text: str,
        uid: int,
        default_scope: str,
        db_path: str | Path | None,
    ) -> dict[str, Any] | None:
        m = re.search(
            r"^(?:novo\s+sonho|criar\s+sonho|novo\s+objetivo|criar\s+objetivo|nova\s+meta)\s+(.+)$",
            norm_text,
        )
        if not m:
            return None

        rest = m.group(1).strip()
        target_amount = 0.0
        amt_m = re.search(r"(?:meta|valor|de|r\$)\s*(\d+(?:[.,]\d{1,2})?)\s*(?:reais)?", rest)
        if amt_m:
            target_amount = parse_br_amount(amt_m.group(1)) or 0.0
            rest = (rest[: amt_m.start()] + rest[amt_m.end() :]).strip()

        g_scope = "couple" if any(k in norm_text for k in ("casal", "juntos", "nos dois")) else default_scope
        title_clean = re.sub(r"\b(pro casal|para o casal|do casal|juntos)\b", "", rest).strip(" .,!")
        if not title_clean:
            title_clean = "Novo objetivo"

        now_iso = utc_now_iso()
        with get_db(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO goals
                    (user_id, scope, title, description, category, target_amount, current_amount,
                     priority, status, created_at, updated_at)
                VALUES (?, ?, ?, 'Criado por comando de voz', 'sonho', ?, 0, 'alta', 'active', ?, ?)
                """,
                (uid, g_scope, title_clean.capitalize()[:160], round(target_amount, 2), now_iso, now_iso),
            )
            row = conn.execute("SELECT * FROM goals WHERE id = ?", (cur.lastrowid,)).fetchone()

        return {
            "type": "create_goal",
            "route": "goals",
            "params": {"scope": g_scope},
            "executed": True,
            "item": dict(row),
            "reply": f"Sonho registrado: '{title_clean.capitalize()}'"
            + (f" com meta de R$ {target_amount:.2f}." if target_amount > 0 else "."),
        }

    def _try_update_profile_by_voice(
        self,
        raw_text: str,
        norm_text: str,
        uid: int,
        db_path: str | Path | None,
    ) -> dict[str, Any] | None:
        m_work = re.search(r"^(?:eu\s+trabalho\s+(?:como|com|na|no|em)|meu\s+trabalho\s+[eé])\s+(.+)$", norm_text)
        if m_work:
            occ = m_work.group(1).strip(" .,!")[:120]
            with get_db(db_path) as conn:
                conn.execute(
                    "UPDATE users SET occupation = ?, updated_at = ? WHERE id = ?",
                    (occ.capitalize(), utc_now_iso(), uid),
                )
            return {
                "type": "update_profile",
                "route": "profile",
                "params": {},
                "executed": True,
                "reply": f"Legal! Atualizei seu trabalho no perfil para: {occ}.",
            }

        m_study = re.search(r"^(?:eu\s+estudo|estou\s+estudando|fa[cç]o\s+faculdade\s+de)\s+(.+)$", norm_text)
        if m_study:
            course = m_study.group(1).strip(" .,!")[:120]
            with get_db(db_path) as conn:
                conn.execute(
                    "UPDATE users SET is_student = 1, study_course = ?, updated_at = ? WHERE id = ?",
                    (course.capitalize(), utc_now_iso(), uid),
                )
            return {
                "type": "update_profile",
                "route": "profile",
                "params": {},
                "executed": True,
                "reply": f"Anotado! Registrei seus estudos em {course}.",
            }
        return None

    def _should_delegate_to_react(self, norm_text: str) -> bool:
        return any(
            k in norm_text
            for k in (
                "apreendid",
                "apreensao",
                "guincho",
                "patio",
                "debito",
                "divida",
                "estim",
                "nao sei",
                "atualiz",
                "valor real",
                "ficou em",
                "aval",
                "posso gastar",
                "posso comprar",
            )
        )

    async def process_command(
        self,
        text: str,
        user: dict[str, Any],
        scope: str = "personal",
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
        background_tasks: Any = None,
        require_confirmation: bool = False,
    ) -> dict[str, Any]:
        uid = int(user["id"])
        nickname = str(user.get("nickname") or user.get("full_name") or "você")
        eff_scope = scope if scope in {"personal", "couple"} else "personal"
        norm_text = _norm(text)
        now_iso = utc_now_iso()

        action: dict[str, Any] | None = None
        proposals: list[dict[str, Any]] = []

        # 1. Pausa hands-free / confirmação ou cancelamento por voz de propostas pendentes
        action = self._detect_stop_handsfree(norm_text) or self._try_resolve_pending_proposal(
            norm_text, uid, db_path
        )

        # 2. Aparência / navegação / inbox / tarefas / sistema (execução imediata sem gravar dinheiro)
        if action is None:
            action = (
                self._detect_appearance_command(norm_text)
                or self._detect_navigation_or_scope(norm_text)
                or await self._try_system_or_inbox_command(norm_text, uid, db_path)
            )

        # 3. Movimentação financeira ou metas/tarefas por voz (respeitando require_confirmation para dinheiro)
        if action is None and not self._should_delegate_to_react(norm_text):
            contrib_res = self._try_contribute_goal(
                norm_text, uid, eff_scope, db_path, require_confirmation=require_confirmation
            )
            if contrib_res is not None:
                action, proposals = contrib_res

        if action is None and not self._should_delegate_to_react(norm_text):
            tx_res = self._try_create_transaction(
                text, norm_text, uid, eff_scope, db_path, require_confirmation=require_confirmation
            )
            if tx_res is not None:
                action, proposals = tx_res

        if action is None and not self._should_delegate_to_react(norm_text):
            action = (
                self._try_create_task(text, norm_text, uid, eff_scope, db_path)
                or self._try_create_goal(text, norm_text, uid, eff_scope, db_path)
                or self._try_update_profile_by_voice(text, norm_text, uid, db_path)
            )

        if action is not None:
            reply = str(action["reply"])
            provider = "local-rules"
            privacy_route = "private"
            with get_db(db_path) as conn:
                conn.execute(
                    "INSERT INTO chat_messages (user_id, scope, role, content, ai_provider, created_at) VALUES (?, ?, 'user', ?, 'voice', ?)",
                    (uid, eff_scope, text, now_iso),
                )
                conn.execute(
                    "INSERT INTO chat_messages (user_id, scope, role, content, ai_provider, created_at) VALUES (?, ?, 'assistant', ?, ?, ?)",
                    (uid, eff_scope, reply, provider, now_iso),
                )
            return {
                "ok": True,
                "reply_text": reply,
                "speak_text": _clean_for_speech(reply),
                "ai_provider": provider,
                "privacy_route": privacy_route,
                "model_tier": "deterministic",
                "latency_ms": 1,
                "user_nickname": nickname,
                "thought_steps": [],
                "alerts": [],
                "proposals": proposals,
                "aval": None,
                "action": action,
            }

        # 4. Delega perguntas compostas, aval e débitos estimados para o Orquestrador ReAct
        react_res = await ReActOrchestrator().run(
            text=text,
            user=user,
            scope=eff_scope,
            db_path=db_path,
            ai_router=ai_router,
            background_tasks=background_tasks,
            is_voice=True,
        )
        reply_txt = str(react_res["reply_text"])
        speak_txt = str(react_res["speak_text"])
        react_action = dict(react_res["action"] or {})
        if react_res["proposals"]:
            params = dict(react_action.get("params") or {})
            params["awaiting_confirmation"] = True
            react_action["params"] = params
            if "diga" not in _norm(speak_txt) and "confirma" not in _norm(speak_txt[-90:]):
                cue = " Diga 'sim' para confirmar ou 'cancela' para descartar."
                reply_txt = f"{reply_txt}{cue}"
                speak_txt = _clean_for_speech(reply_txt)

        return {
            "ok": True,
            "reply_text": reply_txt,
            "speak_text": speak_txt,
            "ai_provider": react_res["ai_provider"],
            "privacy_route": react_res["privacy_route"],
            "model_tier": react_res.get("model_tier", "fast"),
            "latency_ms": react_res.get("latency_ms", 0),
            "user_nickname": nickname,
            "thought_steps": react_res["thought_steps"],
            "alerts": react_res["alerts"],
            "proposals": react_res["proposals"],
            "aval": react_res["aval"],
            "action": react_action,
        }
