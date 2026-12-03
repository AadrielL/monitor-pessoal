import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';
import '../widgets/copilot_widgets.dart';
import '../widgets/finance_charts.dart';

class FinanceScreen extends StatefulWidget {
  final ApiClient api;
  final String scope;

  const FinanceScreen({super.key, required this.api, this.scope = 'personal'});

  @override
  State<FinanceScreen> createState() => _FinanceScreenState();
}

class _FinanceScreenState extends State<FinanceScreen> {
  DateTime _selectedMonth = DateTime(DateTime.now().year, DateTime.now().month, 1);
  Map<String, dynamic>? _summary;
  Map<String, dynamic>? _charts;
  List<dynamic> _transactions = <dynamic>[];
  bool _loading = true;
  bool _importing = false;

  String get _monthParam {
    final m = _selectedMonth.month.toString().padLeft(2, '0');
    return '${_selectedMonth.year}-$m';
  }

  String get _monthLabel {
    final m = _selectedMonth.month.toString().padLeft(2, '0');
    return '$m/${_selectedMonth.year}';
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant FinanceScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.scope != widget.scope) {
      _load();
    }
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final sum = await widget.api.getFinanceSummary(_monthParam, scope: widget.scope);
      final txs = await widget.api.getTransactions(_monthParam, scope: widget.scope);
      final charts = await widget.api.getCharts(scope: widget.scope, date: '$_monthParam-01');
      if (!mounted) return;
      setState(() {
        _summary = sum;
        _charts = charts;
        _transactions = (txs['items'] as List<dynamic>?) ?? <dynamic>[];
      });
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _shiftMonth(int delta) {
    setState(() {
      _selectedMonth = DateTime(_selectedMonth.year, _selectedMonth.month + delta, 1);
    });
    _load();
  }

  Future<void> _importFile() async {
    try {
      final picked = await FilePicker.platform.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['csv', 'xlsx', 'ofx', 'qfx'],
        withData: true,
      );
      if (picked == null || picked.files.isEmpty) return;

      final file = picked.files.first;
      List<int>? bytes = file.bytes;
      if (bytes == null && file.path != null) {
        bytes = await File(file.path!).readAsBytes();
      }
      if (bytes == null) {
        if (!mounted) return;
        showSnack(context, 'Não foi possível ler o arquivo selecionado.', isError: true);
        return;
      }

      setState(() => _importing = true);
      final res = await widget.api.importFinanceBytes(
        filename: file.name,
        bytes: bytes,
        scope: widget.scope,
      );
      if (!mounted) return;
      showSnack(
        context,
        'Importado: ${res['imported']} novos · ${res['skipped_duplicates']} duplicados ignorados',
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _importing = false);
    }
  }

  Future<void> _openBankNotifications() async {
    try {
      final res = await widget.api.getBankNotifications();
      final items = (res['items'] as List<dynamic>?) ?? <dynamic>[];
      if (!mounted) return;
      await showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        builder: (ctx) => Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
          child: SizedBox(
            height: 420,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Notificações Nubank / Bancos', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    TextButton.icon(
                      onPressed: () async {
                        await widget.api.testBankNotification(scope: widget.scope);
                        if (ctx.mounted) Navigator.pop(ctx);
                        await _load();
                      },
                      icon: const Icon(Icons.science_outlined, size: 17),
                      label: const Text('Simular Nubank'),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Expanded(
                  child: items.isEmpty
                      ? const Center(child: Text('Nenhuma notificação bancária capturada ainda.'))
                      : ListView.builder(
                          itemCount: items.length,
                          itemBuilder: (_, i) {
                            final it = items[i] as Map<String, dynamic>;
                            final st = (it['status'] ?? '').toString();
                            return ListTile(
                              dense: true,
                              title: Text('${it['bank_name']} · ${it['title']}'),
                              subtitle: Text((it['message'] ?? '').toString(), maxLines: 2, overflow: TextOverflow.ellipsis),
                              trailing: TagBadge(
                                text: st,
                                color: st == 'recorded' ? const Color(0xFF10B981) : const Color(0xFF64748B),
                              ),
                            );
                          },
                        ),
                ),
              ],
            ),
          ),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    }
  }

  Future<void> _openAddSheet() async {
    String type = 'expense';
    String status = 'paid';
    String txScope = widget.scope;
    String category = 'Alimentação';
    bool isEstimated = false;
    final amountCtrl = TextEditingController();
    final descCtrl = TextEditingController();
    final minCtrl = TextEditingController();
    final maxCtrl = TextEditingController();
    final reasonCtrl = TextEditingController();
    DateTime txDate = DateTime.now();

    const categories = [
      'Alimentação',
      'Moradia',
      'Transporte',
      'Saúde',
      'Assinaturas',
      'Lazer',
      'Passeios & Lazer',
      'Educação',
      'Salário/Renda',
      'Transferência/Pix',
      'Compras',
      'Outros',
    ];

    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, setModalState) {
            return Padding(
              padding: EdgeInsets.fromLTRB(
                16,
                16,
                16,
                MediaQuery.of(ctx).viewInsets.bottom + 16,
              ),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text(
                      'Novo Lançamento',
                      style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 12),
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(value: 'expense', label: Text('Despesa')),
                        ButtonSegment(value: 'income', label: Text('Receita')),
                      ],
                      selected: <String>{type},
                      onSelectionChanged: (s) {
                        setModalState(() {
                          type = s.first;
                          if (type == 'income') category = 'Salário/Renda';
                        });
                      },
                    ),
                    const SizedBox(height: 10),
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(value: 'personal', label: Text('Pessoal')),
                        ButtonSegment(value: 'couple', label: Text('Casal')),
                      ],
                      selected: <String>{txScope},
                      onSelectionChanged: (s) => setModalState(() => txScope = s.first),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: amountCtrl,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: InputDecoration(
                        labelText: isEstimated ? 'Estimativa inicial (R\$ — opcional)' : 'Valor (R\$)',
                        border: const OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: descCtrl,
                      decoration: const InputDecoration(
                        labelText: 'Descrição',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String>(
                      value: category,
                      decoration: const InputDecoration(
                        labelText: 'Categoria',
                        border: OutlineInputBorder(),
                      ),
                      items: categories
                          .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                          .toList(),
                      onChanged: (v) {
                        if (v != null) setModalState(() => category = v);
                      },
                    ),
                    if (type == 'expense') ...[
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Valor estimado (amarelo — atualizar depois)'),
                        subtitle: const Text('Cria alerta para confirmar quando souber o valor real'),
                        value: isEstimated,
                        onChanged: (v) {
                          setModalState(() {
                            isEstimated = v;
                            if (v) status = 'pending';
                          });
                        },
                      ),
                      if (isEstimated) ...[
                        Row(
                          children: [
                            Expanded(
                              child: TextField(
                                controller: minCtrl,
                                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                decoration: const InputDecoration(
                                  isDense: true,
                                  labelText: 'Mín estimado (R\$)',
                                  border: OutlineInputBorder(),
                                ),
                              ),
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: TextField(
                                controller: maxCtrl,
                                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                decoration: const InputDecoration(
                                  isDense: true,
                                  labelText: 'Máx estimado (R\$)',
                                  border: OutlineInputBorder(),
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        TextField(
                          controller: reasonCtrl,
                          decoration: const InputDecoration(
                            isDense: true,
                            labelText: 'Motivo / o que falta confirmar',
                            border: OutlineInputBorder(),
                          ),
                        ),
                      ],
                    ],
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(
                          child: ChoiceChip(
                            label: const Text('Pago / Recebido'),
                            selected: status == 'paid',
                            onSelected: isEstimated ? null : (_) => setModalState(() => status = 'paid'),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: ChoiceChip(
                            label: const Text('Pendente / Boleto'),
                            selected: status == 'pending',
                            onSelected: (_) => setModalState(() => status = 'pending'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    OutlinedButton.icon(
                      onPressed: () async {
                        final picked = await showDatePicker(
                          context: ctx,
                          initialDate: txDate,
                          firstDate: DateTime(2020),
                          lastDate: DateTime(2035),
                        );
                        if (picked != null) setModalState(() => txDate = picked);
                      },
                      icon: const Icon(Icons.calendar_today, size: 16),
                      label: Text(
                        'Data: ${txDate.day.toString().padLeft(2, '0')}/${txDate.month.toString().padLeft(2, '0')}/${txDate.year}',
                      ),
                    ),
                    const SizedBox(height: 12),
                    FilledButton(
                      onPressed: () async {
                        final cleanAmt = amountCtrl.text.trim().replaceAll(',', '.');
                        final parsedAmt = double.tryParse(cleanAmt);
                        final minVal = double.tryParse(minCtrl.text.trim().replaceAll(',', '.'));
                        final maxVal = double.tryParse(maxCtrl.text.trim().replaceAll(',', '.'));
                        if (descCtrl.text.trim().isEmpty || (!isEstimated && (parsedAmt == null || parsedAmt <= 0))) {
                          showSnack(ctx, 'Informe valor válido e descrição.', isError: true);
                          return;
                        }
                        final iso =
                            '${txDate.year}-${txDate.month.toString().padLeft(2, '0')}-${txDate.day.toString().padLeft(2, '0')}';
                        await widget.api.createTransaction({
                          'type': type,
                          'scope': txScope,
                          'amount': parsedAmt ?? 0.0,
                          'description': descCtrl.text.trim(),
                          'category': category,
                          'date': iso,
                          'due_date': status == 'pending' || isEstimated ? iso : null,
                          'status': isEstimated ? 'pending' : status,
                          'is_estimated': isEstimated,
                          'estimated_min': minVal,
                          'estimated_max': maxVal,
                          'needs_update_reason': reasonCtrl.text.trim(),
                        });
                        if (ctx.mounted) Navigator.of(ctx).pop(true);
                      },
                      child: const Text('Salvar Lançamento'),
                    ),
                  ],
                ),
              ),
            );
          },
        );
      },
    );

    amountCtrl.dispose();
    descCtrl.dispose();
    minCtrl.dispose();
    maxCtrl.dispose();
    reasonCtrl.dispose();
    if (saved == true) await _load();
  }

  Future<void> _editBudget(String category, num currentLimit) async {
    final ctrl = TextEditingController(text: currentLimit.toStringAsFixed(0));
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Orçamento (${widget.scope == 'couple' ? 'Casal' : 'Pessoal'}): $category'),
        content: TextField(
          controller: ctrl,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(
            labelText: 'Limite mensal (R\$)',
            border: OutlineInputBorder(),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
          FilledButton(
            onPressed: () async {
              final val = double.tryParse(ctrl.text.trim().replaceAll(',', '.'));
              if (val == null || val < 0) return;
              await widget.api.upsertBudget(category, val, scope: widget.scope);
              if (ctx.mounted) Navigator.pop(ctx, true);
            },
            child: const Text('Salvar'),
          ),
        ],
      ),
    );
    ctrl.dispose();
    if (ok == true) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final sum = _summary ?? <String, dynamic>{};
    final charts = _charts ?? <String, dynamic>{};
    final commitment = (charts['commitment_breakdown'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final catBreakdown = (charts['category_breakdown'] as List<dynamic>?) ?? <dynamic>[];
    final estimatedItems = (sum['estimated_items'] as List<dynamic>?) ?? <dynamic>[];
    final score = int.tryParse((sum['score'] ?? 0).toString()) ?? 0;
    final cats = (sum['categories'] as List<dynamic>?) ?? <dynamic>[];
    final isCouple = widget.scope == 'couple';

    return Scaffold(
      appBar: AppBar(
        title: Text(isCouple ? 'Finanças (Casal)' : 'Finanças (Pessoal)'),
        actions: [
          IconButton(
            onPressed: _openBankNotifications,
            tooltip: 'Notificações Nubank / Bancos',
            icon: const Icon(Icons.account_balance_outlined),
          ),
          IconButton(
            onPressed: _importing ? null : _importFile,
            tooltip: 'Importar CSV, Excel ou OFX',
            icon: _importing
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.upload_file),
          ),
          IconButton(
            onPressed: _openAddSheet,
            tooltip: 'Novo lançamento',
            icon: const Icon(Icons.add_circle_outline),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 88),
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      IconButton(onPressed: () => _shiftMonth(-1), icon: const Icon(Icons.chevron_left)),
                      Text(_monthLabel, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                      IconButton(onPressed: () => _shiftMonth(1), icon: const Icon(Icons.chevron_right)),
                    ],
                  ),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                'Score: $score/100',
                                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                              ),
                              TagBadge(
                                text: (sum['health_label'] ?? '').toString(),
                                color: scoreColor(score),
                              ),
                            ],
                          ),
                          const SizedBox(height: 10),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              _MetricCol(label: 'Receitas', val: formatBrl(sum['income_paid'] as num?), color: const Color(0xFF10B981)),
                              _MetricCol(label: 'Despesas', val: formatBrl(sum['expense_paid'] as num?), color: const Color(0xFFEF4444)),
                              _MetricCol(label: 'Saldo', val: formatBrl(sum['balance'] as num?), color: const Color(0xFF38BDF8)),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: FilledButton.icon(
                          onPressed: _openAddSheet,
                          icon: const Icon(Icons.add),
                          label: const Text('Lançar'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: _importing ? null : _importFile,
                          icon: const Icon(Icons.file_open),
                          label: const Text('CSV / XLSX / OFX'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  if (commitment.isNotEmpty) CommitmentGaugeBar(commitment: commitment),
                  if (catBreakdown.isNotEmpty) CategoryDonutChart(categories: catBreakdown),
                  if (estimatedItems.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    const Text(
                      'Débitos Estimados — Atualizar Valor Real',
                      style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.bold, color: Color(0xFFF59E0B)),
                    ),
                    const SizedBox(height: 6),
                    ...estimatedItems.map((raw) {
                      final est = Map<String, dynamic>.from(raw as Map);
                      return EstimatedAlertCard(
                        tx: est,
                        onResolve: () async {
                          final ok = await showResolveEstimateDialog(context, widget.api, est);
                          if (ok) await _load();
                        },
                      );
                    }),
                  ],
                  if (cats.isNotEmpty) ...[
                    const SizedBox(height: 14),
                    const Text(
                      'Orçamento por Categoria (toque para editar limite)',
                      style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 6),
                    ...cats.map((raw) {
                      final c = raw as Map<String, dynamic>;
                      final spent = (c['spent'] as num?)?.toDouble() ?? 0.0;
                      final limit = (c['limit'] as num?)?.toDouble() ?? 0.0;
                      final over = c['over_budget'] == true;
                      final ratio = limit > 0 ? (spent / limit).clamp(0.0, 1.0) : 0.0;

                      return Card(
                        child: InkWell(
                          onTap: () => _editBudget(c['category'].toString(), limit),
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: [
                                    Text(c['category'].toString(), style: const TextStyle(fontWeight: FontWeight.w600)),
                                    Text(
                                      limit > 0
                                          ? '${formatBrl(spent)} / ${formatBrl(limit)}'
                                          : formatBrl(spent),
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: over ? const Color(0xFFEF4444) : null,
                                      ),
                                    ),
                                  ],
                                ),
                                if (limit > 0) ...[
                                  const SizedBox(height: 6),
                                  LinearProgressIndicator(
                                    value: ratio,
                                    minHeight: 6,
                                    borderRadius: BorderRadius.circular(6),
                                    color: over ? const Color(0xFFEF4444) : const Color(0xFF10B981),
                                  ),
                                ],
                              ],
                            ),
                          ),
                        ),
                      );
                    }),
                  ],
                  const SizedBox(height: 14),
                  const Text(
                    'Lançamentos do Mês',
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 6),
                  if (_transactions.isEmpty)
                    const EmptyStateCard(
                      icon: Icons.account_balance_wallet_outlined,
                      title: 'Nenhum lançamento neste mês',
                      subtitle: 'Use Lançar, importe sua planilha/OFX ou ative o leitor automático do Nubank.',
                    )
                  else
                    ..._transactions.map((raw) {
                      final tx = raw as Map<String, dynamic>;
                      final id = tx['id'] as int;
                      final isIncome = tx['type'] == 'income';
                      final isPending = tx['status'] == 'pending';
                      final isEstimated = tx['is_estimated'] == 1 || tx['is_estimated'] == true;
                      final isBank = tx['source'] == 'bank_notification';
                      final author = (tx['author_name'] ?? '').toString();
                      const amber = Color(0xFFF59E0B);

                      return Card(
                        shape: isEstimated
                            ? RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(12),
                                side: BorderSide(color: amber.withAlpha(150)),
                              )
                            : null,
                        color: isEstimated ? amber.withAlpha(20) : null,
                        child: ListTile(
                          leading: CircleAvatar(
                            backgroundColor: (isEstimated
                                    ? amber
                                    : (isIncome ? const Color(0xFF10B981) : const Color(0xFFEF4444)))
                                .withAlpha(36),
                            child: Icon(
                              isEstimated
                                  ? Icons.warning_amber_rounded
                                  : (isIncome ? Icons.arrow_downward : Icons.arrow_upward),
                              color: isEstimated
                                  ? amber
                                  : (isIncome ? const Color(0xFF10B981) : const Color(0xFFEF4444)),
                              size: 18,
                            ),
                          ),
                          title: Text(tx['description'].toString(), maxLines: 1, overflow: TextOverflow.ellipsis),
                          subtitle: Text(
                            '${tx['category']} · ${formatBrDate(tx['date']?.toString())}'
                            '${isEstimated ? ' · ESTIMADO (atualizar)' : ''}'
                            '${isBank ? ' · Auto Banco' : ''}'
                            '${isCouple && author.isNotEmpty ? ' · $author' : ''}'
                            '${isPending && !isEstimated ? ' · Pendente' : ''}',
                          ),
                          trailing: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                formatBrl(tx['amount'] as num?),
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  color: isEstimated ? amber : (isIncome ? const Color(0xFF10B981) : null),
                                ),
                              ),
                              PopupMenuButton<String>(
                                onSelected: (action) async {
                                  if (action == 'resolve_est') {
                                    final ok = await showResolveEstimateDialog(context, widget.api, tx);
                                    if (ok) await _load();
                                  } else if (action == 'pay') {
                                    await widget.api.updateTransaction(id, {'status': 'paid', 'is_estimated': false});
                                    await _load();
                                  } else if (action == 'delete') {
                                    await widget.api.deleteTransaction(id);
                                    await _load();
                                  }
                                },
                                itemBuilder: (_) => [
                                  if (isEstimated)
                                    const PopupMenuItem(value: 'resolve_est', child: Text('Informar valor real')),
                                  if (isPending)
                                    const PopupMenuItem(value: 'pay', child: Text('Marcar como pago')),
                                  const PopupMenuItem(value: 'delete', child: Text('Excluir')),
                                ],
                              ),
                            ],
                          ),
                        ),
                      );
                    }),
                ],
              ),
      ),
    );
  }
}

class _MetricCol extends StatelessWidget {
  final String label;
  final String val;
  final Color color;

  const _MetricCol({required this.label, required this.val, required this.color});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(fontSize: 11, color: Theme.of(context).colorScheme.onSurfaceVariant)),
        const SizedBox(height: 2),
        Text(val, style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: color)),
      ],
    );
  }
}
