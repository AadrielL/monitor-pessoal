"""Agente Assistente de Voz: entende comandos em PT-BR, navega no app e conversa com contexto."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from pathlib import Path
from typing import Any

from ..ai.router import HybridAIRouter
from ..db import get_db, utc_now_iso
from ..services.importers import infer_category, parse_br_amount
from .finance_agent import compute_financial_health
from .orchestrator import PRIVATE_CHAT_KEYWORDS
from .tasks_agent import build_agenda_snapshot


def _norm(text: str) -> str:
    n = unicodedata.normalize("NFKD", (text or "").strip().lower())
    n = "".join(ch for ch in n if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", n).strip()


def _clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"[#*`_>]+", "", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class VoiceAssistantAgent:
    """Agente conversacional que conhece o usuário, executa ações e orienta navegação no app."""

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

    def _try_create_transaction(
        self,
        raw_text: str,
        norm_text: str,
        uid: int,
        default_scope: str,
        db_path: str | Path | None,
    ) -> dict[str, Any] | None:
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

        scope_label = "Casal" if tx_scope == "couple" else "Pessoal"
        tipo_label = "receita" if tx_type == "income" else "despesa"
        return {
            "type": "create_transaction",
            "route": "finance",
            "params": {"scope": tx_scope},
            "executed": True,
            "item": dict(row),
            "reply": f"Registrei a {tipo_label} de R$ {amt:.2f} em {desc} ({category} · {scope_label}).",
        }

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

    async def process_command(
        self,
        text: str,
        user: dict[str, Any],
        scope: str = "personal",
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
    ) -> dict[str, Any]:
        uid = int(user["id"])
        nickname = str(user.get("nickname") or user.get("full_name") or "você")
        eff_scope = scope if scope in {"personal", "couple"} else "personal"
        norm_text = _norm(text)
        now_iso = utc_now_iso()

        # 1. Tenta intenções determinísticas instantâneas
        action = (
            self._detect_navigation_or_scope(norm_text)
            or self._try_create_transaction(text, norm_text, uid, eff_scope, db_path)
            or self._try_create_task(text, norm_text, uid, eff_scope, db_path)
            or self._try_create_goal(text, norm_text, uid, eff_scope, db_path)
            or self._try_update_profile_by_voice(text, norm_text, uid, db_path)
        )

        if action is not None:
            reply = str(action["reply"])
            provider = "local-rules"
            privacy_route = "private"
        else:
            # 2. Conversa inteligente com perfil + contexto financeiro/sonhos/agenda
            router = ai_router or HybridAIRouter(db_path)
            with get_db(db_path) as conn:
                fin = compute_financial_health(conn, user_id=uid, scope=eff_scope)
                goals = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT title, target_amount, current_amount, scope FROM goals WHERE status = 'active' ORDER BY id DESC LIMIT 4"
                    ).fetchall()
                ]
            agenda = build_agenda_snapshot(db_path, user_id=uid, scope=eff_scope)

            privacy_route = (
                "private"
                if any(k in norm_text for k in PRIVATE_CHAT_KEYWORDS) or "sonho" in norm_text or "objetivo" in norm_text
                else "general"
            )
            profile_line = (
                f"Usuário ativo: {user.get('full_name')} (chamar de {nickname}). "
                f"Trabalho: {user.get('occupation') or 'não informado'}. "
                f"Estuda: {'Sim (' + str(user.get('study_course') or '') + ')' if user.get('is_student') else 'Não'}. "
                f"Rotina: {user.get('daily_routine') or 'não informada'}. "
                f"Modo visualizado: {'Casal (conjunto)' if eff_scope == 'couple' else 'Individual'}."
            )
            ctx_txt = (
                f"{profile_line}\n"
                f"Finanças ({eff_scope}, {fin['month']}): Score {fin['score']}/100, Receitas R$ {fin['income_paid']:.2f}, "
                f"Despesas R$ {fin['expense_paid']:.2f}, Saldo R$ {fin['balance']:.2f}.\n"
                f"Objetivos/Sonhos ativos: {[(g['title'], g['current_amount'], g['target_amount']) for g in goals]}.\n"
                f"Tarefas hoje/atrasadas: {[t['title'] for t in (agenda['overdue_tasks'] + agenda['today_tasks'])[:5]]}."
            )

            ai_res = await router.generate(
                prompt=f"{ctx_txt}\n\nFala do usuário ({nickname}): {text}",
                system_prompt=(
                    f"Você é o assistente pessoal de voz de {nickname}. Fale sempre em PT-BR natural, "
                    "curto e acolhedor, chamando a pessoa pelo nome quando apropriado e usando apenas dados reais."
                ),
                privacy=privacy_route,
                max_tokens=360,
            )
            provider = ai_res["provider"]
            if ai_res["text"]:
                reply = ai_res["text"]
            else:
                scope_lbl = "do casal" if eff_scope == "couple" else "seu espaço pessoal"
                reply = (
                    f"Oi, {nickname}! No resumo {scope_lbl}, o saldo do mês está em R$ {fin['balance']:.2f} "
                    f"(despesas de R$ {fin['expense_paid']:.2f} e score {fin['score']}/100). "
                    f"Você tem {len(agenda['today_tasks'])} tarefa(s) para hoje e {len(goals)} objetivo(s) ativo(s). "
                    "Se quiser, diga 'abrir dashboard semanal', 'modo casal' ou 'gastei 30 reais no almoço'."
                )
            action = {"type": "none", "route": None, "params": {}, "executed": False}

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
            "user_nickname": nickname,
            "action": action,
        }
