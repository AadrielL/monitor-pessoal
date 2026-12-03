"""Orquestrador Central: coordena os 5 agentes, gera Briefing Diário e responde Chat IA."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from ..ai.router import HybridAIRouter
from ..db import get_db, utc_now_iso
from .email_agent import EmailAgent
from .finance_agent import FinanceAgent, compute_financial_health
from .interests_agent import InterestsAgent
from .tasks_agent import TasksCalendarAgent, build_agenda_snapshot
from .whatsapp_agent import WhatsAppAgent

PRIVATE_CHAT_KEYWORDS = (
    "dinheiro",
    "saldo",
    "gasto",
    "gastei",
    "despesa",
    "receita",
    "orcamento",
    "orçamento",
    "pix",
    "boleto",
    "fatura",
    "conta",
    "score",
    "whatsapp",
    "zap",
    "mensagem",
    "email",
    "e-mail",
    "tarefa",
    "agenda",
    "evento",
    "meu",
    "minha",
    "minhas",
    "meus",
)


class OrchestratorAgent:
    def __init__(self) -> None:
        self.email_agent = EmailAgent()
        self.whatsapp_agent = WhatsAppAgent()
        self.finance_agent = FinanceAgent()
        self.tasks_agent = TasksCalendarAgent()
        self.interests_agent = InterestsAgent()

    def _build_snapshot(
        self,
        db_path: str | Path | None,
        user_id: int = 1,
        scope: str = "all",
    ) -> dict[str, Any]:
        with get_db(db_path) as conn:
            fin = compute_financial_health(conn, user_id=user_id, scope=scope)
            user_row = conn.execute(
                "SELECT full_name, nickname, occupation, is_student, study_course, daily_routine FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            goals_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT title, target_amount, current_amount, scope FROM goals WHERE status = 'active' ORDER BY id DESC LIMIT 4"
                ).fetchall()
            ]
            wa_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT id, sender, group_name, message, urgency, needs_reply, received_at
                    FROM whatsapp_notifications
                    WHERE user_id = ? AND is_resolved = 0
                    ORDER BY CASE urgency WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, id DESC
                    LIMIT 6
                    """,
                    (user_id,),
                ).fetchall()
            ]
            email_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT id, sender, subject, priority, has_financial_data, received_at
                    FROM emails
                    WHERE is_read = 0
                    ORDER BY CASE priority WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, id DESC
                    LIMIT 6
                    """
                ).fetchall()
            ]
            interest_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT i.id, i.title, i.topic, i.url, s.name AS source_name
                    FROM interest_items i
                    JOIN interest_sources s ON s.id = i.source_id
                    ORDER BY i.id DESC
                    LIMIT 6
                    """
                ).fetchall()
            ]

        agenda = build_agenda_snapshot(db_path, user_id=user_id, scope=scope)
        return {
            "user": dict(user_row) if user_row else {"nickname": "Adriel"},
            "goals": goals_rows,
            "finance": fin,
            "whatsapp_pending": wa_rows,
            "emails_unread": email_rows,
            "agenda": agenda,
            "interests_recent": interest_rows,
        }

    def _deterministic_briefing(self, snap: dict[str, Any], agent_reports: dict[str, Any] | None = None) -> str:
        fin = snap["finance"]
        wa = snap["whatsapp_pending"]
        em = snap["emails_unread"]
        ag = snap["agenda"]
        ints = snap["interests_recent"]

        lines = [
            f"### Resumo do Dia ({dt.date.today().strftime('%d/%m/%Y')})",
            "",
            f"- **Saúde Financeira:** Score **{fin['score']}/100** ({fin['health_label']}) · Saldo do mês **R$ {fin['balance']:.2f}** · Atrasadas: {fin['overdue_count']} · Vencendo em 7 dias: {fin['due_7d_count']}.",
            f"- **WhatsApp:** {len(wa)} notificação(ões) pendente(s)" + (f" (destaque: {wa[0]['sender']} — {wa[0]['message'][:60]})" if wa else "."),
            f"- **E-mails:** {len(em)} não lido(s) recente(s)" + (f" (destaque: {em[0]['subject'][:65]})" if em else "."),
            f"- **Agenda:** {len(ag['today_tasks'])} tarefa(s) para hoje, {len(ag['overdue_tasks'])} atrasada(s) e {len(ag['upcoming_events'])} evento(s) próximos.",
            f"- **Programações & Tech:** {len(ints)} destaque(s) recentes salvos no radar.",
        ]
        if ag["overdue_tasks"] or ag["today_tasks"]:
            top = (ag["overdue_tasks"] + ag["today_tasks"])[:3]
            lines.append("")
            lines.append("**Foco imediato:** " + " · ".join(t["title"] for t in top))
        return "\n".join(lines)

    async def generate_briefing(
        self,
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
        agent_reports: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        router = ai_router or HybridAIRouter(db_path)
        snap = self._build_snapshot(db_path)
        fallback_md = self._deterministic_briefing(snap, agent_reports)

        # Mantém privacidade: usa privacy="private" porque contém dados financeiros e mensagens pessoais
        prompt = (
            "Com base no panorama abaixo, escreva um briefing diário curto em Markdown (máximo 8 linhas) "
            "para o usuário ler no celular:\n\n" + fallback_md
        )
        ai_res = await router.generate(
            prompt=prompt,
            system_prompt="Você é o orquestrador de agentes pessoais. Seja claro, organizado e direto em PT-BR.",
            privacy="private",
            max_tokens=320,
        )
        content_md = ai_res["text"] or fallback_md
        provider = ai_res["provider"]
        now = utc_now_iso()
        today_iso = dt.date.today().isoformat()

        with get_db(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO briefings (briefing_date, period, content_md, ai_provider, created_at)
                VALUES (?, 'daily', ?, ?, ?)
                """,
                (today_iso, content_md, provider, now),
            )
            briefing_id = cur.lastrowid

        return {
            "id": briefing_id,
            "briefing_date": today_iso,
            "content_md": content_md,
            "ai_provider": provider,
            "created_at": now,
        }

    async def run_all(
        self,
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
        include_network_sync: bool = True,
    ) -> dict[str, Any]:
        router = ai_router or HybridAIRouter(db_path)
        reports: dict[str, Any] = {}

        if include_network_sync:
            reports["email"] = await self.email_agent.execute(db_path, router)
            reports["interests"] = await self.interests_agent.execute(db_path, router)

        reports["whatsapp"] = await self.whatsapp_agent.execute(db_path, router)
        reports["finance"] = await self.finance_agent.execute(db_path, router)
        reports["tasks"] = await self.tasks_agent.execute(db_path, router)

        briefing = await self.generate_briefing(db_path, router, reports)
        return {"agents": reports, "briefing": briefing}

    async def run_single(
        self,
        agent_name: str,
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        router = ai_router or HybridAIRouter(db_path)
        key = agent_name.lower().strip()
        if key == "all":
            return await self.run_all(db_path, router, include_network_sync=True)
        if key == "briefing":
            return {"briefing": await self.generate_briefing(db_path, router)}

        mapping = {
            "email": self.email_agent,
            "whatsapp": self.whatsapp_agent,
            "finance": self.finance_agent,
            "tasks": self.tasks_agent,
            "interests": self.interests_agent,
        }
        agent = mapping.get(key)
        if not agent:
            raise ValueError(f"Agente desconhecido: {agent_name}")
        return await agent.execute(db_path, router, context)

    def _deterministic_chat_fallback(self, question: str, snap: dict[str, Any]) -> str:
        low = question.lower()
        fin = snap["finance"]
        ag = snap["agenda"]
        wa = snap["whatsapp_pending"]
        em = snap["emails_unread"]
        ints = snap["interests_recent"]

        parts: list[str] = []
        if any(k in low for k in ("financ", "saldo", "dinheiro", "boleto", "fatura", "gast", "score", "pix", "orcamento", "orçamento")):
            parts.append(
                f"Finanças ({fin['month']}): Score {fin['score']}/100 ({fin['health_label']}). "
                f"Receitas R$ {fin['income_paid']:.2f}, Despesas R$ {fin['expense_paid']:.2f}, Saldo R$ {fin['balance']:.2f}."
            )
            if fin["overdue_bills"]:
                parts.append(
                    "Contas em atraso: "
                    + ", ".join(f"{b['description']} (R$ {b['amount']:.2f})" for b in fin["overdue_bills"][:3])
                )
            elif fin["upcoming_7d_bills"]:
                parts.append(
                    "Vencendo nos próximos 7 dias: "
                    + ", ".join(f"{b['description']} ({b['due_date']}, R$ {b['amount']:.2f})" for b in fin["upcoming_7d_bills"][:3])
                )
            else:
                parts.append("Nenhum boleto vencendo nos próximos 7 dias.")

        if any(k in low for k in ("whatsapp", "zap", "mensag", "notific")):
            if wa:
                parts.append(
                    f"WhatsApp: {len(wa)} pendente(s). Principais: "
                    + "; ".join(f"{m['sender']}: {m['message'][:60]}" for m in wa[:3])
                )
            else:
                parts.append("WhatsApp: nenhuma notificação pendente.")

        if any(k in low for k in ("email", "e-mail", "correio")):
            if em:
                parts.append(
                    f"E-mails não lidos ({len(em)}): "
                    + "; ".join(f"{e['subject'][:55]}" for e in em[:3])
                )
            else:
                parts.append("E-mails: nenhum não lido pendente no momento.")

        if any(k in low for k in ("tarefa", "agenda", "hoje", "evento", "data", "fazer")):
            today_list = ag["overdue_tasks"] + ag["today_tasks"]
            if today_list:
                parts.append("Tarefas prioritárias: " + "; ".join(t["title"] for t in today_list[:4]))
            else:
                parts.append("Nenhuma tarefa vencendo hoje ou atrasada.")
            if ag["upcoming_events"]:
                parts.append(
                    "Próximos eventos: "
                    + "; ".join(f"{ev['title']} ({ev['next_occurrence']})" for ev in ag["upcoming_events"][:3])
                )

        if any(k in low for k in ("program", "tech", "notic", "novidad", "rss", "interesse")):
            if ints:
                parts.append(
                    "Destaques recentes: " + "; ".join(f"{it['title']} ({it['source_name']})" for it in ints[:3])
                )
            else:
                parts.append("Ainda não há novidades salvas nas fontes de interesse.")

        if not parts:
            parts.append(
                f"Panorama atual: Score financeiro {fin['score']}/100 (saldo R$ {fin['balance']:.2f}), "
                f"{len(wa)} msg(s) de WhatsApp pendentes, {len(em)} e-mail(s) não lidos e "
                f"{len(ag['today_tasks']) + len(ag['overdue_tasks'])} tarefa(s) prioritárias."
            )
        return "\n".join(parts)

    async def answer_chat(
        self,
        question: str,
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
        user_id: int = 1,
        scope: str = "all",
    ) -> dict[str, Any]:
        router = ai_router or HybridAIRouter(db_path)
        snap = self._build_snapshot(db_path, user_id=user_id, scope=scope)

        low = question.lower()
        privacy = "private" if any(k in low for k in PRIVATE_CHAT_KEYWORDS) else "general"

        fin = snap["finance"]
        ag = snap["agenda"]
        user_info = snap.get("user") or {}
        nickname = user_info.get("nickname") or "usuário"
        context_block = (
            f"USUÁRIO: {nickname} | Trabalho: {user_info.get('occupation') or '-'} | "
            f"Estudos: {user_info.get('study_course') or '-'}.\n"
            f"FINANÇAS ({fin['month']}): Score {fin['score']}/100 ({fin['health_label']}), "
            f"Receitas R$ {fin['income_paid']:.2f}, Despesas R$ {fin['expense_paid']:.2f}, "
            f"Saldo R$ {fin['balance']:.2f}, Atrasadas {fin['overdue_count']}, Vencendo 7d {fin['due_7d_count']}.\n"
            f"SONHOS/OBJETIVOS: {[(g['title'], g['current_amount'], g['target_amount']) for g in snap.get('goals', [])]}\n"
            f"WHATSAPP PENDENTES: {[(w['sender'], w['urgency'], w['message'][:80]) for w in snap['whatsapp_pending'][:5]]}\n"
            f"EMAILS NÃO LIDOS: {[(e['sender'][:35], e['subject'][:60], e['priority']) for e in snap['emails_unread'][:5]]}\n"
            f"TAREFAS HOJE/ATRASADAS: {[t['title'] for t in (ag['overdue_tasks'] + ag['today_tasks'])[:6]]}\n"
            f"EVENTOS PRÓXIMOS: {[(ev['title'], ev['next_occurrence']) for ev in ag['upcoming_events'][:4]]}\n"
            f"INTERESSES RECENTES: {[(i['title'][:60], i['topic']) for i in snap['interests_recent'][:5]]}"
        )

        ai_res = await router.generate(
            prompt=f"Contexto atualizado do usuário:\n{context_block}\n\nPergunta do usuário: {question}",
            system_prompt=(
                f"Você é o assistente pessoal de {nickname} no Monitor Pessoal. Responda em PT-BR com precisão, "
                "usando apenas os dados reais do contexto fornecido e orientando ações práticas."
            ),
            privacy=privacy,
            max_tokens=450,
        )

        answer = ai_res["text"] or self._deterministic_chat_fallback(question, snap)
        provider = ai_res["provider"]
        now = utc_now_iso()
        eff_scope = scope if scope in {"personal", "couple"} else "personal"

        with get_db(db_path) as conn:
            conn.execute(
                "INSERT INTO chat_messages (user_id, scope, role, content, ai_provider, created_at) VALUES (?, ?, 'user', ?, 'user', ?)",
                (user_id, eff_scope, question, now),
            )
            cur = conn.execute(
                "INSERT INTO chat_messages (user_id, scope, role, content, ai_provider, created_at) VALUES (?, ?, 'assistant', ?, ?, ?)",
                (user_id, eff_scope, answer, provider, now),
            )
            msg_id = cur.lastrowid

        return {
            "id": msg_id,
            "role": "assistant",
            "content": answer,
            "ai_provider": provider,
            "privacy_route": privacy,
            "created_at": now,
        }
