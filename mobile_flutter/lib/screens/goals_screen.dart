import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class GoalsScreen extends StatefulWidget {
  final ApiClient api;
  final String defaultScope;

  const GoalsScreen({super.key, required this.api, this.defaultScope = 'couple'});

  @override
  State<GoalsScreen> createState() => _GoalsScreenState();
}

class _GoalsScreenState extends State<GoalsScreen> {
  late String _filterScope;
  List<dynamic> _goals = <dynamic>[];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _filterScope = widget.defaultScope == 'personal' ? 'personal' : 'all';
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final res = await widget.api.getGoals(scope: _filterScope);
      if (!mounted) return;
      setState(() => _goals = (res['items'] as List<dynamic>?) ?? <dynamic>[]);
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openCreateGoal() async {
    final titleCtrl = TextEditingController();
    final amtCtrl = TextEditingController();
    String scope = widget.defaultScope == 'personal' ? 'personal' : 'couple';
    DateTime? targetDate;

    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Novo Objetivo ou Sonho', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                const SizedBox(height: 12),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'couple', label: Text('Sonho do Casal')),
                    ButtonSegment(value: 'personal', label: Text('Objetivo Meu')),
                  ],
                  selected: <String>{scope},
                  onSelectionChanged: (s) => setModalState(() => scope = s.first),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: titleCtrl,
                  decoration: const InputDecoration(labelText: 'Qual é o sonho ou meta?', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: amtCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: const InputDecoration(labelText: 'Valor da meta (R\$)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: () async {
                    final picked = await showDatePicker(
                      context: ctx,
                      initialDate: DateTime.now().add(const Duration(days: 180)),
                      firstDate: DateTime.now(),
                      lastDate: DateTime(2040),
                    );
                    if (picked != null) setModalState(() => targetDate = picked);
                  },
                  icon: const Icon(Icons.event, size: 16),
                  label: Text(
                    targetDate == null
                        ? 'Prazo desejado (opcional)'
                        : 'Prazo: ${targetDate!.day.toString().padLeft(2, '0')}/${targetDate!.month.toString().padLeft(2, '0')}/${targetDate!.year}',
                  ),
                ),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: () async {
                    if (titleCtrl.text.trim().isEmpty) return;
                    final val = double.tryParse(amtCtrl.text.trim().replaceAll(',', '.')) ?? 0.0;
                    String? iso;
                    if (targetDate != null) {
                      iso =
                          '${targetDate!.year}-${targetDate!.month.toString().padLeft(2, '0')}-${targetDate!.day.toString().padLeft(2, '0')}';
                    }
                    await widget.api.createGoal({
                      'title': titleCtrl.text.trim(),
                      'scope': scope,
                      'target_amount': val,
                      'target_date': iso,
                    });
                    if (ctx.mounted) Navigator.pop(ctx, true);
                  },
                  child: const Text('Salvar Sonho'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    titleCtrl.dispose();
    amtCtrl.dispose();
    if (ok == true) await _load();
  }

  Future<void> _openContribute(Map<String, dynamic> goal) async {
    final amtCtrl = TextEditingController();
    final noteCtrl = TextEditingController();
    bool createTx = true;

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlgState) => AlertDialog(
          title: Text('Aportar em ${goal['title']}'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: amtCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Valor do aporte (R\$)', border: OutlineInputBorder()),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: noteCtrl,
                decoration: const InputDecoration(labelText: 'Observação (opcional)', border: OutlineInputBorder()),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Registrar também nas despesas'),
                value: createTx,
                onChanged: (v) => setDlgState(() => createTx = v == true),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
            FilledButton(
              onPressed: () async {
                final val = double.tryParse(amtCtrl.text.trim().replaceAll(',', '.'));
                if (val == null || val <= 0) return;
                await widget.api.contributeGoal(goal['id'] as int, {
                  'amount': val,
                  'note': noteCtrl.text.trim(),
                  'create_transaction': createTx,
                });
                if (ctx.mounted) Navigator.pop(ctx, true);
              },
              child: const Text('Confirmar'),
            ),
          ],
        ),
      ),
    );
    amtCtrl.dispose();
    noteCtrl.dispose();
    if (ok == true) await _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Objetivos & Sonhos'),
        actions: [
          IconButton(
            onPressed: _openCreateGoal,
            icon: const Icon(Icons.add_circle_outline),
            tooltip: 'Novo sonho',
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 6),
            child: SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'all', label: Text('Todos')),
                ButtonSegment(value: 'couple', label: Text('Casal')),
                ButtonSegment(value: 'personal', label: Text('Meus')),
              ],
              selected: <String>{_filterScope},
              onSelectionChanged: (s) {
                setState(() => _filterScope = s.first);
                _load();
              },
            ),
          ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: _load,
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _goals.isEmpty
                      ? ListView(
                          padding: const EdgeInsets.all(16),
                          children: const [
                            EmptyStateCard(
                              icon: Icons.star_outline,
                              title: 'Nenhum objetivo ou sonho ainda',
                              subtitle: 'Toque no + acima para registrar metas pessoais ou do casal!',
                            ),
                          ],
                        )
                      : ListView.builder(
                          padding: const EdgeInsets.fromLTRB(16, 4, 16, 40),
                          itemCount: _goals.length,
                          itemBuilder: (context, idx) {
                            final g = _goals[idx] as Map<String, dynamic>;
                            final id = g['id'] as int;
                            final isCouple = g['scope'] == 'couple';
                            final pct = (g['progress_pct'] as num?)?.toDouble() ?? 0.0;
                            final suggested = (g['suggested_monthly_saving'] as num?)?.toDouble() ?? 0.0;

                            return Card(
                              child: Padding(
                                padding: const EdgeInsets.all(14),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      children: [
                                        Expanded(
                                          child: Text(
                                            g['title'].toString(),
                                            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                                          ),
                                        ),
                                        TagBadge(
                                          text: isCouple ? 'CASAL' : 'PESSOAL',
                                          color: isCouple ? const Color(0xFFEC4899) : const Color(0xFF38BDF8),
                                        ),
                                      ],
                                    ),
                                    const SizedBox(height: 8),
                                    LinearProgressIndicator(
                                      value: (pct / 100.0).clamp(0.0, 1.0),
                                      minHeight: 7,
                                      borderRadius: BorderRadius.circular(8),
                                    ),
                                    const SizedBox(height: 8),
                                    Row(
                                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                      children: [
                                        Text('${formatBrl(g['current_amount'] as num?)} / ${formatBrl(g['target_amount'] as num?)}'),
                                        Text('${pct.toStringAsFixed(0)}%', style: const TextStyle(fontWeight: FontWeight.bold)),
                                      ],
                                    ),
                                    if (suggested > 0) ...[
                                      const SizedBox(height: 4),
                                      Text(
                                        'Sugestão mensal: ${formatBrl(suggested)} (prazo ${formatBrDate(g['target_date']?.toString())})',
                                        style: TextStyle(fontSize: 12, color: Theme.of(context).colorScheme.onSurfaceVariant),
                                      ),
                                    ],
                                    const SizedBox(height: 8),
                                    Row(
                                      mainAxisAlignment: MainAxisAlignment.end,
                                      children: [
                                        IconButton(
                                          icon: const Icon(Icons.delete_outline, size: 18),
                                          onPressed: () async {
                                            await widget.api.deleteGoal(id);
                                            await _load();
                                          },
                                        ),
                                        const SizedBox(width: 4),
                                        FilledButton.icon(
                                          onPressed: () => _openContribute(g),
                                          icon: const Icon(Icons.savings_outlined, size: 17),
                                          label: const Text('Aportar'),
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                            );
                          },
                        ),
            ),
          ),
        ],
      ),
    );
  }
}
