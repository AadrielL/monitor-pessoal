import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/api_client.dart';
import '../services/update_service.dart';
import '../widgets/common_widgets.dart';
import '../widgets/copilot_widgets.dart';
import '../widgets/finance_charts.dart';
import '../widgets/update_banner.dart';

class DashboardScreen extends StatefulWidget {
  final ApiClient api;
  final String scope;
  final String selectedPeriod;
  final Map<String, dynamic> currentUser;
  final void Function(String period) onPeriodChanged;
  final void Function(String newScope) onScopeChanged;
  final void Function(int tabIndex) onNavigateTab;
  final VoidCallback onOpenGoals;

  const DashboardScreen({
    super.key,
    required this.api,
    required this.scope,
    required this.selectedPeriod,
    required this.currentUser,
    required this.onPeriodChanged,
    required this.onScopeChanged,
    required this.onNavigateTab,
    required this.onOpenGoals,
  });

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  DateTime _refDate = DateTime.now();
  Map<String, dynamic>? _summaryData;
  Map<String, dynamic>? _periodData;
  UpdateCheckResult? _updateInfo;
  bool _loading = true;
  bool _runningAgents = false;
  String? _error;

  String get _refIso {
    final m = _refDate.month.toString().padLeft(2, '0');
    final d = _refDate.day.toString().padLeft(2, '0');
    return '${_refDate.year}-$m-$d';
  }

  String get _cacheKey => 'dash_cache_${widget.scope}_${widget.selectedPeriod}';

  @override
  void initState() {
    super.initState();
    _restoreCache();
    _load();
    _checkAppUpdate();
  }

  Future<void> _restoreCache() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_cacheKey);
      if (raw == null || raw.isEmpty || !mounted) return;
      final decoded = jsonDecode(raw);
      if (decoded is! Map) return;
      final sum = decoded['summary'];
      final per = decoded['period'];
      if (sum is Map && per is Map && _periodData == null && mounted) {
        setState(() {
          _summaryData = Map<String, dynamic>.from(sum);
          _periodData = Map<String, dynamic>.from(per);
          _loading = false;
        });
      }
    } catch (_) {
      // Cache local opcional: ignora erros
    }
  }

  Future<void> _checkAppUpdate() async {
    try {
      final res = await UpdateService.checkForUpdates(widget.api, force: false);
      if (!mounted || res == null || !res.shouldShowBanner) return;
      setState(() => _updateInfo = res);
    } catch (_) {
      // Verificação silenciosa: não interrompe o painel se estiver offline
    }
  }

  @override
  void didUpdateWidget(covariant DashboardScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.scope != widget.scope || oldWidget.selectedPeriod != widget.selectedPeriod) {
      setState(() {
        _summaryData = null;
        _periodData = null;
      });
      _restoreCache();
      _load();
    }
  }

  Future<void> _load() async {
    setState(() {
      _loading = _periodData == null;
      _error = null;
    });
    try {
      final results = await Future.wait<Map<String, dynamic>>([
        widget.api.getDashboard(scope: widget.scope),
        widget.api.getPeriodDashboard(
          period: widget.selectedPeriod,
          date: _refIso,
          scope: widget.scope,
        ),
      ]);
      final sum = results[0];
      final per = results[1];
      if (!mounted) return;
      setState(() {
        _summaryData = sum;
        _periodData = per;
      });
      try {
        final prefs = await SharedPreferences.getInstance();
        await prefs.setString(_cacheKey, jsonEncode({'summary': sum, 'period': per}));
      } catch (_) {
        // Ignora falha ao gravar cache local
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _shiftDate(int dir) {
    setState(() {
      if (widget.selectedPeriod == 'daily') {
        _refDate = _refDate.add(Duration(days: dir));
      } else if (widget.selectedPeriod == 'weekly') {
        _refDate = _refDate.add(Duration(days: dir * 7));
      } else {
        _refDate = DateTime(_refDate.year, _refDate.month + dir, 1);
      }
    });
    _load();
  }

  Future<void> _runAllAgents() async {
    setState(() => _runningAgents = true);
    try {
      await widget.api.runAgent('all');
      if (!mounted) return;
      showSnack(context, 'Agentes sincronizados e briefing atualizado!');
      await _load();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _runningAgents = false);
    }
  }

  Future<void> _openCheckinDialog(Map<String, dynamic>? existing) async {
    String mood = (existing?['mood'] ?? 'bem').toString();
    int energy = int.tryParse((existing?['energy'] ?? 4).toString()) ?? 4;
    final notesCtrl = TextEditingController(
      text: (existing?['essential_notes'] ?? '').toString(),
    );
    final highCtrl = TextEditingController(
      text: (existing?['highlights'] ?? '').toString(),
    );

    const moods = ['otimo', 'bem', 'focado', 'cansado', 'estressado'];

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlgState) => AlertDialog(
          title: Text('Check-in de ${formatBrDate(_refIso)}'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Como você está hoje?', style: TextStyle(fontSize: 13)),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: moods
                      .map(
                        (m) => ChoiceChip(
                          label: Text(m),
                          selected: mood == m,
                          onSelected: (_) => setDlgState(() => mood = m),
                        ),
                      )
                      .toList(),
                ),
                const SizedBox(height: 10),
                Text('Energia: $energy / 5', style: const TextStyle(fontSize: 13)),
                Slider(
                  value: energy.toDouble(),
                  min: 1,
                  max: 5,
                  divisions: 4,
                  onChanged: (v) => setDlgState(() => energy = v.round()),
                ),
                TextField(
                  controller: highCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Destaque do dia',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: notesCtrl,
                  maxLines: 2,
                  decoration: const InputDecoration(
                    labelText: 'Notas essenciais',
                    border: OutlineInputBorder(),
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
            FilledButton(
              onPressed: () async {
                await widget.api.saveCheckin({
                  'date': _refIso,
                  'mood': mood,
                  'energy': energy,
                  'highlights': highCtrl.text.trim(),
                  'essential_notes': notesCtrl.text.trim(),
                });
                if (ctx.mounted) Navigator.pop(ctx, true);
              },
              child: const Text('Salvar'),
            ),
          ],
        ),
      ),
    );
    notesCtrl.dispose();
    highCtrl.dispose();
    if (saved == true) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final nickname = (widget.currentUser['nickname'] ?? 'Adriel').toString();
    final isCouple = widget.scope == 'couple';
    final counts = (_summaryData?['counts'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final estimatedItems = (_summaryData?['estimated_items'] as List<dynamic>?) ?? <dynamic>[];
    final pendingProposals = (_summaryData?['pending_proposals'] as List<dynamic>?) ?? <dynamic>[];

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Olá, $nickname', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
            Text(
              isCouple ? 'Modo Casal (em conjunto)' : 'Meu Espaço (individual)',
              style: TextStyle(fontSize: 11, color: Theme.of(context).colorScheme.primary),
            ),
          ],
        ),
        actions: [
          ActionChip(
            avatar: Icon(isCouple ? Icons.favorite : Icons.person, size: 15),
            label: Text(isCouple ? 'Casal' : 'Só Meu', style: const TextStyle(fontSize: 12)),
            onPressed: () => widget.onScopeChanged(isCouple ? 'personal' : 'couple'),
          ),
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
            : _error != null && _periodData == null
                ? ListView(
                    padding: const EdgeInsets.all(16),
                    children: [
                      if (_updateInfo != null && _updateInfo!.shouldShowBanner)
                        UpdateAvailableBanner(
                          result: _updateInfo!,
                          onDismiss: () async {
                            final ver = _updateInfo!.latestVersion;
                            await UpdateService.dismissVersion(ver);
                            if (mounted) setState(() => _updateInfo = null);
                          },
                        ),
                      EmptyStateCard(
                        icon: Icons.cloud_off,
                        title: 'Sem conexão com o servidor',
                        subtitle: _error!,
                      ),
                    ],
                  )
                : ListView(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 92),
                    children: [
                      if (_updateInfo != null && _updateInfo!.shouldShowBanner)
                        UpdateAvailableBanner(
                          result: _updateInfo!,
                          onDismiss: () async {
                            final ver = _updateInfo!.latestVersion;
                            await UpdateService.dismissVersion(ver);
                            if (mounted) setState(() => _updateInfo = null);
                          },
                        ),
                      SegmentedButton<String>(
                        segments: const [
                          ButtonSegment(value: 'daily', label: Text('Diário')),
                          ButtonSegment(value: 'weekly', label: Text('Semanal')),
                          ButtonSegment(value: 'monthly', label: Text('Mensal')),
                        ],
                        selected: <String>{widget.selectedPeriod},
                        onSelectionChanged: (sel) => widget.onPeriodChanged(sel.first),
                      ),
                      const SizedBox(height: 8),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          IconButton(onPressed: () => _shiftDate(-1), icon: const Icon(Icons.chevron_left)),
                          Text(_periodTitleLabel(), style: const TextStyle(fontWeight: FontWeight.bold)),
                          IconButton(onPressed: () => _shiftDate(1), icon: const Icon(Icons.chevron_right)),
                        ],
                      ),
                      Align(
                        alignment: Alignment.centerRight,
                        child: TextButton.icon(
                          onPressed: () async {
                            final changed = await showAvalResultSheet(
                              context,
                              widget.api,
                              scope: widget.scope,
                            );
                            if (changed) await _load();
                          },
                          icon: const Icon(Icons.verified_outlined, size: 18),
                          label: const Text('Pedir Aval Financeiro'),
                        ),
                      ),
                      if (estimatedItems.isNotEmpty) ...[
                        const Text(
                          'Atenção — Débitos Estimados (Atualizar Valor Real)',
                          style: TextStyle(fontWeight: FontWeight.bold, color: Color(0xFFF59E0B)),
                        ),
                        const SizedBox(height: 6),
                        ...estimatedItems.map((raw) {
                          final tx = Map<String, dynamic>.from(raw as Map);
                          return EstimatedAlertCard(
                            tx: tx,
                            onResolve: () async {
                              final ok = await showResolveEstimateDialog(context, widget.api, tx);
                              if (ok) await _load();
                            },
                          );
                        }),
                        const SizedBox(height: 8),
                      ],
                      if (pendingProposals.isNotEmpty) ...[
                        const Text(
                          'Propostas do Copiloto (Aguardando Sua Confirmação)',
                          style: TextStyle(fontWeight: FontWeight.bold),
                        ),
                        ...pendingProposals.map((raw) {
                          final p = Map<String, dynamic>.from(raw as Map);
                          return ProposalApprovalCard(
                            api: widget.api,
                            proposal: p,
                            onResolved: _load,
                          );
                        }),
                        const SizedBox(height: 8),
                      ],
                      if (widget.selectedPeriod == 'daily') ..._buildDailyView(),
                      if (widget.selectedPeriod == 'weekly') ..._buildWeeklyView(),
                      if (widget.selectedPeriod == 'monthly') ..._buildMonthlyView(),
                      const SizedBox(height: 10),
                      GridView.count(
                        crossAxisCount: 2,
                        shrinkWrap: true,
                        physics: const NeverScrollableScrollPhysics(),
                        crossAxisSpacing: 8,
                        mainAxisSpacing: 8,
                        childAspectRatio: 1.75,
                        children: [
                          _QuickNavCard(
                            icon: Icons.chat_bubble_outline,
                            title: 'WhatsApp',
                            value: '${counts['whatsapp_pending'] ?? 0} pendentes',
                            color: const Color(0xFF10B981),
                            onTap: () => widget.onNavigateTab(1),
                          ),
                          _QuickNavCard(
                            icon: Icons.flag_outlined,
                            title: 'Sonhos & Metas',
                            value: 'Ver objetivos',
                            color: const Color(0xFFA855F7),
                            onTap: widget.onOpenGoals,
                          ),
                          _QuickNavCard(
                            icon: Icons.task_alt,
                            title: 'Agenda',
                            value: '${counts['tasks_today'] ?? 0} hoje · ${counts['tasks_overdue'] ?? 0} atraso',
                            color: const Color(0xFFF59E0B),
                            onTap: () => widget.onNavigateTab(3),
                          ),
                          _QuickNavCard(
                            icon: Icons.receipt_long_outlined,
                            title: 'Contas / Nubank',
                            value: '${counts['bills_attention'] ?? 0} vencimentos',
                            color: const Color(0xFF38BDF8),
                            onTap: () => widget.onNavigateTab(2),
                          ),
                        ],
                      ),
                    ],
                  ),
      ),
    );
  }

  String _periodTitleLabel() {
    if (widget.selectedPeriod == 'daily') {
      return 'Dia ${formatBrDate(_refIso)}';
    }
    if (widget.selectedPeriod == 'weekly') {
      final ws = (_periodData?['week_start'] ?? _refIso).toString();
      final we = (_periodData?['week_end'] ?? _refIso).toString();
      return '${formatBrDate(ws)} — ${formatBrDate(we)}';
    }
    return 'Mês ${_refDate.month.toString().padLeft(2, '0')}/${_refDate.year}';
  }

  List<Widget> _buildDailyView() {
    final totals = (_periodData?['totals'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final txs = (_periodData?['transactions'] as List<dynamic>?) ?? <dynamic>[];
    final tasks = (_periodData?['tasks'] as List<dynamic>?) ?? <dynamic>[];
    final events = (_periodData?['events'] as List<dynamic>?) ?? <dynamic>[];
    final checkin = _periodData?['checkin'] as Map<String, dynamic>?;

    return [
      Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              _StatCell('Entradas', formatBrl(totals['income'] as num?), const Color(0xFF10B981)),
              _StatCell('Saídas', formatBrl(totals['expense'] as num?), const Color(0xFFEF4444)),
              _StatCell('Saldo Dia', formatBrl(totals['balance'] as num?), const Color(0xFF38BDF8)),
            ],
          ),
        ),
      ),
      Card(
        child: ListTile(
          leading: const Icon(Icons.mood, color: Color(0xFFF59E0B)),
          title: Text(
            checkin != null
                ? 'Check-in: ${checkin['mood']} (energia ${checkin['energy']}/5)'
                : 'Registrar Check-in do Dia',
          ),
          subtitle: Text(
            checkin != null && (checkin['highlights'] ?? '').toString().isNotEmpty
                ? checkin['highlights'].toString()
                : 'Toque para anotar como está sendo o seu dia',
          ),
          trailing: const Icon(Icons.edit_outlined),
          onTap: () => _openCheckinDialog(checkin),
        ),
      ),
      if (txs.isNotEmpty) ...[
        const SizedBox(height: 8),
        const Text('Lançamentos deste dia', style: TextStyle(fontWeight: FontWeight.w600)),
        ...txs.map((raw) => _TxHistoryTile(tx: raw as Map<String, dynamic>, showAuthor: widget.scope == 'couple')),
      ] else
        const Card(
          child: Padding(
            padding: EdgeInsets.all(14),
            child: Text('Nenhum lançamento financeiro nesta data.'),
          ),
        ),
      if (tasks.isNotEmpty || events.isNotEmpty) ...[
        const SizedBox(height: 8),
        const Text('Tarefas & Datas deste dia', style: TextStyle(fontWeight: FontWeight.w600)),
        ...tasks.map((raw) {
          final t = raw as Map<String, dynamic>;
          return Card(
            child: ListTile(
              dense: true,
              leading: Icon(t['status'] == 'done' ? Icons.check_circle : Icons.radio_button_unchecked, size: 18),
              title: Text(t['title'].toString()),
            ),
          );
        }),
        ...events.map((raw) {
          final e = raw as Map<String, dynamic>;
          return Card(
            child: ListTile(
              dense: true,
              leading: const Icon(Icons.event, size: 18, color: Color(0xFF38BDF8)),
              title: Text(e['title'].toString()),
            ),
          );
        }),
      ],
    ];
  }

  List<Widget> _buildWeeklyView() {
    final totals = (_periodData?['totals'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final days = (_periodData?['days'] as List<dynamic>?) ?? <dynamic>[];
    final groups = (_periodData?['daily_groups'] as List<dynamic>?) ?? <dynamic>[];

    double maxVal = 1.0;
    for (final d in days) {
      final m = d as Map<String, dynamic>;
      maxVal = math.max(maxVal, (m['expense'] as num?)?.toDouble() ?? 0.0);
      maxVal = math.max(maxVal, (m['income'] as num?)?.toDouble() ?? 0.0);
    }

    return [
      Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  _StatCell('Entradas', formatBrl(totals['income'] as num?), const Color(0xFF10B981)),
                  _StatCell('Saídas', formatBrl(totals['expense'] as num?), const Color(0xFFEF4444)),
                  _StatCell('Média/dia', formatBrl(totals['daily_avg_expense'] as num?), const Color(0xFFF59E0B)),
                ],
              ),
              const SizedBox(height: 14),
              SizedBox(
                height: 112,
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: days.map((raw) {
                    final d = raw as Map<String, dynamic>;
                    final exp = (d['expense'] as num?)?.toDouble() ?? 0.0;
                    final inc = (d['income'] as num?)?.toDouble() ?? 0.0;
                    final expH = ((exp / maxVal) * 70).clamp(4.0, 70.0);
                    final incH = ((inc / maxVal) * 70).clamp(4.0, 70.0);
                    return Expanded(
                      child: InkWell(
                        onTap: () {
                          final parsed = DateTime.tryParse(d['date'].toString());
                          if (parsed != null) {
                            setState(() => _refDate = parsed);
                            widget.onPeriodChanged('daily');
                          }
                        },
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.end,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              crossAxisAlignment: CrossAxisAlignment.end,
                              children: [
                                Container(
                                  width: 8,
                                  height: inc > 0 ? incH : 3,
                                  decoration: BoxDecoration(
                                    color: const Color(0xFF10B981),
                                    borderRadius: BorderRadius.circular(3),
                                  ),
                                ),
                                const SizedBox(width: 3),
                                Container(
                                  width: 8,
                                  height: exp > 0 ? expH : 3,
                                  decoration: BoxDecoration(
                                    color: const Color(0xFFEF4444),
                                    borderRadius: BorderRadius.circular(3),
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text((d['label'] ?? '').toString(), style: const TextStyle(fontSize: 11)),
                          ],
                        ),
                      ),
                    );
                  }).toList(),
                ),
              ),
            ],
          ),
        ),
      ),
      if (groups.isEmpty)
        const Card(
          child: Padding(
            padding: EdgeInsets.all(14),
            child: Text('Nenhum movimento registrado nesta semana.'),
          ),
        )
      else ...[
        const SizedBox(height: 6),
        const Text('Histórico da Semana (toque no dia para abrir)', style: TextStyle(fontWeight: FontWeight.w600)),
        ...groups.map((raw) {
          final g = raw as Map<String, dynamic>;
          final dTxs = (g['transactions'] as List<dynamic>?) ?? <dynamic>[];
          return Card(
            child: ExpansionTile(
              title: Text('${g['label']} · ${formatBrDate(g['date']?.toString())}'),
              subtitle: Text('Saídas: ${formatBrl(g['expense'] as num?)} · Entradas: ${formatBrl(g['income'] as num?)}'),
              children: dTxs
                  .map((t) => _TxHistoryTile(tx: t as Map<String, dynamic>, showAuthor: widget.scope == 'couple', embedded: true))
                  .toList(),
            ),
          );
        }),
      ],
    ];
  }

  List<Widget> _buildMonthlyView() {
    final fin = (_periodData?['finance_health'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final prev = (_periodData?['prev_month'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final charts = (_periodData?['charts'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final commitment = (charts['commitment_breakdown'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final catBreakdown = (charts['category_breakdown'] as List<dynamic>?) ?? <dynamic>[];
    final monthlyTrend = (charts['monthly_trend'] as List<dynamic>?) ?? <dynamic>[];
    final dailyCumulative = (charts['daily_cumulative'] as List<dynamic>?) ?? <dynamic>[];
    final history = (_periodData?['daily_history'] as List<dynamic>?) ?? <dynamic>[];
    final goals = (_periodData?['goals_summary'] as List<dynamic>?) ?? <dynamic>[];
    final briefing = _summaryData?['latest_briefing'] as Map<String, dynamic>?;
    final score = int.tryParse((fin['score'] ?? 0).toString()) ?? 0;
    final delta = (prev['expense_delta_pct'] as num?)?.toDouble() ?? 0.0;

    return [
      Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Text('Saúde Financeira do Mês', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                  TagBadge(text: '$score/100 · ${fin['health_label'] ?? ''}', color: scoreColor(score)),
                ],
              ),
              const SizedBox(height: 8),
              LinearProgressIndicator(
                value: score / 100.0,
                minHeight: 7,
                borderRadius: BorderRadius.circular(8),
                color: scoreColor(score),
              ),
              const SizedBox(height: 10),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  _StatCell('Receitas', formatBrl(fin['income_paid'] as num?), const Color(0xFF10B981)),
                  _StatCell('Despesas', formatBrl(fin['expense_paid'] as num?), const Color(0xFFEF4444)),
                  _StatCell('Saldo', formatBrl(fin['balance'] as num?), const Color(0xFF38BDF8)),
                ],
              ),
              if (delta != 0) ...[
                const SizedBox(height: 8),
                Text(
                  'Comparativo mês anterior: ${delta > 0 ? '+' : ''}${delta.toStringAsFixed(1)}% nas despesas',
                  style: TextStyle(fontSize: 11.5, color: Theme.of(context).colorScheme.onSurfaceVariant),
                ),
              ],
            ],
          ),
        ),
      ),
      if (commitment.isNotEmpty) CommitmentGaugeBar(commitment: commitment),
      CategoryDonutChart(categories: catBreakdown),
      CashflowSixMonthChart(monthlyTrend: monthlyTrend),
      MonthlyBurnLineChart(dailyCumulative: dailyCumulative),
      if (goals.isNotEmpty) ...[
        const SizedBox(height: 6),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Sonhos & Objetivos Ativos', style: TextStyle(fontWeight: FontWeight.w600)),
                    TextButton(onPressed: widget.onOpenGoals, child: const Text('Ver todos')),
                  ],
                ),
                ...goals.take(3).map((raw) {
                  final g = raw as Map<String, dynamic>;
                  final pct = ((g['progress_pct'] as num?)?.toDouble() ?? 0.0) / 100.0;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(g['title'].toString(), style: const TextStyle(fontSize: 13)),
                            Text('${g['progress_pct']}%', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                          ],
                        ),
                        const SizedBox(height: 4),
                        LinearProgressIndicator(value: pct.clamp(0.0, 1.0), minHeight: 5, borderRadius: BorderRadius.circular(5)),
                      ],
                    ),
                  );
                }),
              ],
            ),
          ),
        ),
      ],
      if (history.isNotEmpty) ...[
        const SizedBox(height: 6),
        const Text('Histórico Dia a Dia do Mês (toque para abrir o dia)', style: TextStyle(fontWeight: FontWeight.w600)),
        ...history.map((raw) {
          final h = raw as Map<String, dynamic>;
          return Card(
            child: ListTile(
              onTap: () {
                final parsed = DateTime.tryParse(h['date'].toString());
                if (parsed != null) {
                  setState(() => _refDate = parsed);
                  widget.onPeriodChanged('daily');
                }
              },
              title: Text(formatBrDate(h['date']?.toString()), style: const TextStyle(fontWeight: FontWeight.w600)),
              subtitle: Text('${h['tx_count'] ?? 0} lançamento(s) · Saldo ${formatBrl(h['balance'] as num?)}'),
              trailing: Text(
                '-${formatBrl(h['expense'] as num?)}',
                style: const TextStyle(color: Color(0xFFEF4444), fontWeight: FontWeight.w600),
              ),
            ),
          );
        }),
      ],
      if (briefing != null) ...[
        const SizedBox(height: 6),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Briefing dos Agentes', style: TextStyle(fontWeight: FontWeight.w600)),
                const SizedBox(height: 6),
                Text((briefing['content_md'] ?? '').toString(), style: const TextStyle(fontSize: 13)),
              ],
            ),
          ),
        ),
      ],
    ];
  }
}

class _StatCell extends StatelessWidget {
  final String label;
  final String val;
  final Color color;

  const _StatCell(this.label, this.val, this.color);

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(fontSize: 11, color: Theme.of(context).colorScheme.onSurfaceVariant)),
        const SizedBox(height: 2),
        Text(val, style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: color)),
      ],
    );
  }
}

class _TxHistoryTile extends StatelessWidget {
  final Map<String, dynamic> tx;
  final bool showAuthor;
  final bool embedded;

  const _TxHistoryTile({
    required this.tx,
    required this.showAuthor,
    this.embedded = false,
  });

  @override
  Widget build(BuildContext context) {
    final isInc = tx['type'] == 'income';
    final isBank = tx['source'] == 'bank_notification';
    final author = (tx['author_name'] ?? '').toString();
    final tile = ListTile(
      dense: true,
      leading: Icon(
        isInc ? Icons.arrow_downward : Icons.arrow_upward,
        size: 18,
        color: isInc ? const Color(0xFF10B981) : const Color(0xFFEF4444),
      ),
      title: Text((tx['description'] ?? '').toString(), maxLines: 1, overflow: TextOverflow.ellipsis),
      subtitle: Text(
        '${tx['category']}${isBank ? ' · Auto Banco' : ''}${showAuthor && author.isNotEmpty ? ' · $author' : ''}',
        style: const TextStyle(fontSize: 11.5),
      ),
      trailing: Text(
        formatBrl(tx['amount'] as num?),
        style: TextStyle(
          fontWeight: FontWeight.bold,
          color: isInc ? const Color(0xFF10B981) : null,
        ),
      ),
    );
    return embedded ? tile : Card(child: tile);
  }
}

class _QuickNavCard extends StatelessWidget {
  final IconData icon;
  final String title;
  final String value;
  final Color color;
  final VoidCallback onTap;

  const _QuickNavCard({
    required this.icon,
    required this.title,
    required this.value,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(10),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: [
                  Icon(icon, size: 17, color: color),
                  const SizedBox(width: 6),
                  Text(title, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                ],
              ),
              Text(value, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.bold)),
            ],
          ),
        ),
      ),
    );
  }
}
