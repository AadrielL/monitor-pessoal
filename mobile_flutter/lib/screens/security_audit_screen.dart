import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class SecurityAuditScreen extends StatefulWidget {
  final ApiClient api;

  const SecurityAuditScreen({super.key, required this.api});

  @override
  State<SecurityAuditScreen> createState() => _SecurityAuditScreenState();
}

class _SecurityAuditScreenState extends State<SecurityAuditScreen> {
  Map<String, dynamic>? _overview;
  List<dynamic> _logs = <dynamic>[];
  Map<String, dynamic>? _persona;
  String _severity = 'all';
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final ov = await widget.api.getSecurityOverview(hours: 24);
      final lg = await widget.api.getSecurityLogs(severity: _severity, limit: 80);
      final ps = await widget.api.getAssistantPersona();
      if (!mounted) return;
      setState(() {
        _overview = ov;
        _logs = (lg['items'] as List<dynamic>?) ?? <dynamic>[];
        _persona = ps;
      });
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Color _threatColor(String level) {
    switch (level) {
      case 'alerta':
        return const Color(0xFFEF4444);
      case 'elevado':
        return const Color(0xFFF59E0B);
      default:
        return const Color(0xFF10B981);
    }
  }

  Color _sevColor(String sev) {
    switch (sev) {
      case 'critical':
        return const Color(0xFFEF4444);
      case 'warning':
        return const Color(0xFFF59E0B);
      default:
        return const Color(0xFF38BDF8);
    }
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Auditoria & Evolução IA'),
          actions: [
            IconButton(
              onPressed: _load,
              tooltip: 'Atualizar',
              icon: const Icon(Icons.refresh),
            ),
          ],
          bottom: const TabBar(
            tabs: [
              Tab(icon: Icon(Icons.shield_outlined), text: 'Segurança'),
              Tab(icon: Icon(Icons.psychology_outlined), text: 'Evolução IA'),
            ],
          ),
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : TabBarView(
                children: [
                  _buildSecurityTab(context),
                  _buildPersonaTab(context),
                ],
              ),
      ),
    );
  }

  Widget _buildSecurityTab(BuildContext context) {
    final ov = _overview ?? <String, dynamic>{};
    final threat = (ov['threat_level'] ?? 'normal').toString();
    final tColor = _threatColor(threat);

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Proteção do Servidor (24h)', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                      TagBadge(text: threat.toUpperCase(), color: tColor),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      _MiniStat(label: 'Sondas/Invasões', val: '${ov['suspicious_probes_24h'] ?? 0}', color: const Color(0xFFEF4444)),
                      _MiniStat(label: 'PINs Errados', val: '${ov['failed_logins_24h'] ?? 0}', color: const Color(0xFFF59E0B)),
                      _MiniStat(label: 'Webhooks Inválidos', val: '${ov['invalid_webhooks_24h'] ?? 0}', color: const Color(0xFFA855F7)),
                      _MiniStat(label: 'IPs Distintos', val: '${ov['distinct_ips_24h'] ?? 0}', color: const Color(0xFF38BDF8)),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 8),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final pair in const [
                  ('all', 'Todos'),
                  ('critical', 'Críticos'),
                  ('warning', 'Avisos'),
                  ('info', 'Info'),
                ])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(pair.$2),
                      selected: _severity == pair.$1,
                      onSelected: (_) {
                        setState(() => _severity = pair.$1);
                        _load();
                      },
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 8),
          if (_logs.isEmpty)
            const EmptyStateCard(
              icon: Icons.verified_user_outlined,
              title: 'Nenhum evento neste filtro',
              subtitle: 'Todas as requisições, falhas de login e sondas suspeitas ficam registradas aqui.',
            )
          else
            ..._logs.map((raw) {
              final log = Map<String, dynamic>.from(raw as Map);
              final sev = (log['severity'] ?? 'info').toString();
              final sColor = _sevColor(sev);
              return Card(
                child: ListTile(
                  dense: true,
                  leading: CircleAvatar(
                    backgroundColor: sColor.withAlpha(32),
                    child: Icon(
                      sev == 'critical'
                          ? Icons.gpp_bad_outlined
                          : (sev == 'warning' ? Icons.warning_amber_rounded : Icons.info_outline),
                      color: sColor,
                      size: 18,
                    ),
                  ),
                  title: Text(
                    '${log['event_type']} · HTTP ${log['status_code']}',
                    style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                  ),
                  subtitle: Text(
                    'IP: ${log['client_ip']} · ${log['method']} ${log['path']}\n${log['created_at']}',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 11.5),
                  ),
                  trailing: TagBadge(text: sev.toUpperCase(), color: sColor),
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _buildPersonaTab(BuildContext context) {
    final p = _persona ?? <String, dynamic>{};
    final traits = (p['traits'] as List<dynamic>?) ?? <dynamic>[];
    final summaries = (p['summaries'] as List<dynamic>?) ?? <dynamic>[];
    final promptPreview = (p['system_prompt_preview'] ?? '').toString();

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Contexto Evolutivo no Banco (FTS5)', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                  const SizedBox(height: 6),
                  Text(
                    'Traços aprendidos: ${traits.length} · Memórias ativas: ${p['active_memories_count'] ?? 0} · Resumos salvos: ${summaries.length}',
                    style: const TextStyle(fontSize: 12.5),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 10),
          const Text('Características Aprendidas', style: TextStyle(fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          if (traits.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(14),
                child: Text('Converse com o Copiloto para ele aprender seu estilo, rotina e prioridades automaticamente.'),
              ),
            )
          else
            ...traits.map((raw) {
              final tr = Map<String, dynamic>.from(raw as Map);
              final conf = (((tr['confidence'] as num?)?.toDouble() ?? 0.7) * 100).round();
              return Card(
                child: ListTile(
                  title: Text(tr['trait_value'].toString(), style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13.5)),
                  subtitle: Text('${tr['trait_key']} · confiança $conf% · ${tr['evidence_count']} evidência(s)'),
                  trailing: IconButton(
                    icon: const Icon(Icons.delete_outline, size: 19),
                    onPressed: () async {
                      await widget.api.deletePersonaTrait(tr['id'] as int);
                      await _load();
                    },
                  ),
                ),
              );
            }),
          if (summaries.isNotEmpty) ...[
            const SizedBox(height: 12),
            const Text('Resumos de Histórico', style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            ...summaries.map((raw) {
              final s = Map<String, dynamic>.from(raw as Map);
              return Card(
                child: ListTile(
                  title: Text((s['period_label'] ?? '').toString(), style: const TextStyle(fontWeight: FontWeight.w600)),
                  subtitle: Text((s['summary_text'] ?? '').toString()),
                ),
              );
            }),
          ],
          if (promptPreview.isNotEmpty) ...[
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('System Prompt Atual do Copiloto', style: TextStyle(fontWeight: FontWeight.bold)),
                    const SizedBox(height: 6),
                    Text(promptPreview, style: const TextStyle(fontSize: 11.5)),
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _MiniStat extends StatelessWidget {
  final String label;
  final String val;
  final Color color;

  const _MiniStat({required this.label, required this.val, required this.color});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: color.withAlpha(24),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: color.withAlpha(90)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontSize: 11)),
          Text(val, style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: color)),
        ],
      ),
    );
  }
}
