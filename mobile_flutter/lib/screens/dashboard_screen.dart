import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class DashboardScreen extends StatefulWidget {
  final ApiClient api;
  final void Function(int tabIndex) onNavigateTab;

  const DashboardScreen({
    super.key,
    required this.api,
    required this.onNavigateTab,
  });

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  Map<String, dynamic>? _data;
  bool _loading = true;
  bool _runningAgents = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = _data == null;
      _error = null;
    });
    try {
      final res = await widget.api.getDashboard();
      if (!mounted) return;
      setState(() => _data = res);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _runAllAgents() async {
    setState(() => _runningAgents = true);
    try {
      await widget.api.runAgent('all');
      if (!mounted) return;
      showSnack(context, 'Agentes atualizados e briefing gerado!');
      await _load();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _runningAgents = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final fin = (_data?['finance'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final counts = (_data?['counts'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final briefing = _data?['latest_briefing'] as Map<String, dynamic>?;
    final recentWa = (_data?['recent_whatsapp'] as List<dynamic>?) ?? <dynamic>[];
    final priorityTasks = (_data?['priority_tasks'] as List<dynamic>?) ?? <dynamic>[];

    final score = int.tryParse((fin['score'] ?? 0).toString()) ?? 0;
    final healthLabel = (fin['health_label'] ?? 'Sem dados').toString();

    return Scaffold(
      appBar: AppBar(
        title: const Text('Monitor Pessoal'),
        actions: [
          IconButton(
            onPressed: _runningAgents ? null : _runAllAgents,
            tooltip: 'Atualizar Agentes',
            icon: _runningAgents
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.sync),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null && _data == null
                ? ListView(
                    padding: const EdgeInsets.all(16),
                    children: [
                      EmptyStateCard(
                        icon: Icons.cloud_off,
                        title: 'Sem conexão com o PC',
                        subtitle: _error!,
                      ),
                    ],
                  )
                : ListView(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 88),
                    children: [
                      Card(
                        child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  const Text(
                                    'Saúde Financeira',
                                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                                  ),
                                  TagBadge(
                                    text: '$score/100 · $healthLabel',
                                    color: scoreColor(score),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 10),
                              LinearProgressIndicator(
                                value: score / 100.0,
                                minHeight: 8,
                                borderRadius: BorderRadius.circular(8),
                                color: scoreColor(score),
                              ),
                              const SizedBox(height: 12),
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  _MiniStat(
                                    label: 'Saldo do mês',
                                    value: formatBrl(fin['balance'] as num?),
                                  ),
                                  _MiniStat(
                                    label: 'Receitas',
                                    value: formatBrl(fin['income_paid'] as num?),
                                  ),
                                  _MiniStat(
                                    label: 'Despesas',
                                    value: formatBrl(fin['expense_paid'] as num?),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 10),
                      GridView.count(
                        crossAxisCount: 2,
                        shrinkWrap: true,
                        physics: const NeverScrollableScrollPhysics(),
                        crossAxisSpacing: 10,
                        mainAxisSpacing: 10,
                        childAspectRatio: 1.55,
                        children: [
                          _KpiCard(
                            icon: Icons.chat_bubble_outline,
                            title: 'WhatsApp',
                            value: '${counts['whatsapp_pending'] ?? 0} pendentes',
                            subtitle: '${counts['whatsapp_high'] ?? 0} urgentes',
                            color: const Color(0xFF10B981),
                            onTap: () => widget.onNavigateTab(1),
                          ),
                          _KpiCard(
                            icon: Icons.mail_outline,
                            title: 'E-mails',
                            value: '${counts['emails_unread'] ?? 0} não lidos',
                            subtitle: '${counts['emails_financial'] ?? 0} financeiros',
                            color: const Color(0xFF38BDF8),
                            onTap: () => widget.onNavigateTab(1),
                          ),
                          _KpiCard(
                            icon: Icons.task_alt,
                            title: 'Agenda',
                            value: '${counts['tasks_today'] ?? 0} hoje',
                            subtitle: '${counts['tasks_overdue'] ?? 0} atrasadas',
                            color: const Color(0xFFF59E0B),
                            onTap: () => widget.onNavigateTab(3),
                          ),
                          _KpiCard(
                            icon: Icons.receipt_long_outlined,
                            title: 'Vencimentos',
                            value: '${counts['bills_attention'] ?? 0} contas',
                            subtitle: 'Atraso ou próx. 7d',
                            color: const Color(0xFFEC4899),
                            onTap: () => widget.onNavigateTab(2),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Card(
                        child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  const Text(
                                    'Resumo do Dia',
                                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                                  ),
                                  if (briefing != null)
                                    Text(
                                      (briefing['ai_provider'] ?? '').toString(),
                                      style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant),
                                    ),
                                ],
                              ),
                              const SizedBox(height: 8),
                              Text(
                                briefing != null
                                    ? (briefing['content_md'] ?? '').toString()
                                    : 'Toque no botão de sincronização acima para rodar seus 6 agentes e gerar seu primeiro briefing.',
                                style: const TextStyle(fontSize: 13.5, height: 1.45),
                              ),
                            ],
                          ),
                        ),
                      ),
                      if (recentWa.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        const Padding(
                          padding: EdgeInsets.symmetric(horizontal: 4),
                          child: Text(
                            'Alertas Recentes do WhatsApp',
                            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                          ),
                        ),
                        const SizedBox(height: 6),
                        ...recentWa.take(3).map((item) {
                          final m = item as Map<String, dynamic>;
                          final urg = (m['urgency'] ?? 'media').toString();
                          return Card(
                            child: ListTile(
                              onTap: () => widget.onNavigateTab(1),
                              leading: CircleAvatar(
                                backgroundColor: urgencyColor(urg).withAlpha(40),
                                child: Icon(Icons.message, color: urgencyColor(urg), size: 18),
                              ),
                              title: Text(
                                (m['sender'] ?? 'Contato').toString(),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                              subtitle: Text(
                                (m['message'] ?? '').toString(),
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                              ),
                              trailing: TagBadge(text: urg, color: urgencyColor(urg)),
                            ),
                          );
                        }),
                      ],
                      if (priorityTasks.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        const Padding(
                          padding: EdgeInsets.symmetric(horizontal: 4),
                          child: Text(
                            'Tarefas Prioritárias',
                            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                          ),
                        ),
                        const SizedBox(height: 6),
                        ...priorityTasks.take(4).map((item) {
                          final t = item as Map<String, dynamic>;
                          return Card(
                            child: ListTile(
                              onTap: () => widget.onNavigateTab(3),
                              leading: Icon(Icons.radio_button_unchecked, color: scheme.primary),
                              title: Text((t['title'] ?? '').toString()),
                              subtitle: Text('Prazo: ${formatBrDate(t['due_date']?.toString())}'),
                            ),
                          );
                        }),
                      ],
                    ],
                  ),
      ),
    );
  }
}

class _MiniStat extends StatelessWidget {
  final String label;
  final String value;

  const _MiniStat({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant)),
        const SizedBox(height: 2),
        Text(value, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
      ],
    );
  }
}

class _KpiCard extends StatelessWidget {
  final IconData icon;
  final String title;
  final String value;
  final String subtitle;
  final Color color;
  final VoidCallback onTap;

  const _KpiCard({
    required this.icon,
    required this.title,
    required this.value,
    required this.subtitle,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: [
                  Icon(icon, size: 18, color: color),
                  const SizedBox(width: 6),
                  Text(title, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                ],
              ),
              Text(value, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
              Text(
                subtitle,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
