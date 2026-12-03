import 'package:flutter/material.dart';

import '../services/api_client.dart';
import 'common_widgets.dart';

Future<bool> showResolveEstimateDialog(
  BuildContext context,
  ApiClient api,
  Map<String, dynamic> tx,
) async {
  final txId = int.tryParse((tx['id'] ?? '').toString());
  if (txId == null) return false;

  final curAmt = (tx['amount'] as num?)?.toDouble() ?? 0.0;
  final amtCtrl = TextEditingController(
    text: curAmt > 0 ? curAmt.toStringAsFixed(2) : '',
  );
  final notesCtrl = TextEditingController(
    text: (tx['notes'] ?? '').toString(),
  );
  bool markPaid = false;

  final updated = await showDialog<bool>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setDlg) => AlertDialog(
        title: const Text('Atualizar Valor Real'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                (tx['description'] ?? 'Débito estimado').toString(),
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: amtCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(
                  labelText: 'Valor real confirmado (R\$)',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: notesCtrl,
                maxLines: 2,
                decoration: const InputDecoration(
                  labelText: 'Observação (opcional)',
                  border: OutlineInputBorder(),
                ),
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Já realizei o pagamento'),
                value: markPaid,
                onChanged: (v) => setDlg(() => markPaid = v),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () async {
              final clean = amtCtrl.text.trim().replaceAll(',', '.');
              final val = double.tryParse(clean);
              if (val == null || val <= 0) {
                showSnack(ctx, 'Informe um valor válido maior que zero.', isError: true);
                return;
              }
              try {
                await api.resolveEstimatedTransaction(
                  txId,
                  amount: val,
                  markPaid: markPaid,
                  notes: notesCtrl.text.trim(),
                );
                if (ctx.mounted) Navigator.of(ctx).pop(true);
              } catch (e) {
                if (ctx.mounted) showSnack(ctx, e.toString(), isError: true);
              }
            },
            child: const Text('Salvar Valor Real'),
          ),
        ],
      ),
    ),
  );

  amtCtrl.dispose();
  notesCtrl.dispose();
  return updated == true;
}

class EstimatedAlertCard extends StatelessWidget {
  final Map<String, dynamic> tx;
  final VoidCallback onResolve;

  const EstimatedAlertCard({
    super.key,
    required this.tx,
    required this.onResolve,
  });

  @override
  Widget build(BuildContext context) {
    const amber = Color(0xFFF59E0B);
    final minV = (tx['estimated_min'] as num?)?.toDouble();
    final maxV = (tx['estimated_max'] as num?)?.toDouble();
    final reason = (tx['needs_update_reason'] ?? '').toString();
    final faixa = (minV != null && maxV != null)
        ? 'Faixa estimada: ${formatBrl(minV)} – ${formatBrl(maxV)}'
        : 'Valor provisório aguardando confirmação real';

    return Card(
      color: amber.withAlpha(24),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: amber.withAlpha(140)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.warning_amber_rounded, color: amber, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    (tx['description'] ?? 'Débito estimado').toString(),
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13.5),
                  ),
                ),
                const TagBadge(text: 'ESTIMADO · ATUALIZAR', color: amber),
              ],
            ),
            const SizedBox(height: 6),
            Text(
              'Provisório: ${formatBrl(tx['amount'] as num?)} · $faixa',
              style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500),
            ),
            if (reason.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(
                reason,
                style: TextStyle(fontSize: 12, color: Theme.of(context).colorScheme.onSurfaceVariant),
              ),
            ],
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerRight,
              child: FilledButton.tonalIcon(
                onPressed: onResolve,
                icon: const Icon(Icons.edit_note, size: 18),
                label: const Text('Informar Valor Real'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class ProposalApprovalCard extends StatefulWidget {
  final ApiClient api;
  final Map<String, dynamic> proposal;
  final VoidCallback? onResolved;

  const ProposalApprovalCard({
    super.key,
    required this.api,
    required this.proposal,
    this.onResolved,
  });

  @override
  State<ProposalApprovalCard> createState() => _ProposalApprovalCardState();
}

class _ProposalApprovalCardState extends State<ProposalApprovalCard> {
  late final TextEditingController _amountCtrl;
  late bool _isEstimated;
  late String _status;
  bool _busy = false;

  Map<String, dynamic> get _payload =>
      (widget.proposal['payload'] as Map<String, dynamic>?) ?? <String, dynamic>{};

  String get _actionType => (widget.proposal['action_type'] ?? '').toString();

  bool get _hasAmountField =>
      _actionType == 'create_transaction' || _actionType == 'resolve_estimate';

  @override
  void initState() {
    super.initState();
    _status = (widget.proposal['status'] ?? 'pending').toString();
    _isEstimated = _payload['is_estimated'] == true;
    final rawAmt = (_payload['amount'] as num?)?.toDouble() ?? 0.0;
    _amountCtrl = TextEditingController(text: rawAmt > 0 ? rawAmt.toStringAsFixed(2) : '');
  }

  @override
  void dispose() {
    _amountCtrl.dispose();
    super.dispose();
  }

  Future<void> _approve() async {
    if (_busy || _status != 'pending') return;
    final id = int.tryParse((widget.proposal['id'] ?? '').toString());
    if (id == null) return;

    final overrides = <String, dynamic>{};
    if (_hasAmountField) {
      final parsed = double.tryParse(_amountCtrl.text.trim().replaceAll(',', '.'));
      if (parsed == null || parsed <= 0) {
        showSnack(context, 'Informe um valor válido antes de confirmar.', isError: true);
        return;
      }
      overrides['amount'] = parsed;
      if (_actionType == 'create_transaction') {
        overrides['is_estimated'] = _isEstimated;
      }
    }

    setState(() => _busy = true);
    try {
      await widget.api.approveProposal(id, overrides);
      if (!mounted) return;
      setState(() => _status = 'approved');
      showSnack(context, 'Ação confirmada e salva!');
      widget.onResolved?.call();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _reject() async {
    if (_busy || _status != 'pending') return;
    final id = int.tryParse((widget.proposal['id'] ?? '').toString());
    if (id == null) return;
    setState(() => _busy = true);
    try {
      await widget.api.rejectProposal(id);
      if (!mounted) return;
      setState(() => _status = 'rejected');
      showSnack(context, 'Proposta descartada.');
      widget.onResolved?.call();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final pending = _status == 'pending';
    final badgeColor = _status == 'approved'
        ? const Color(0xFF10B981)
        : (_status == 'rejected'
            ? const Color(0xFF64748B)
            : (_isEstimated ? const Color(0xFFF59E0B) : scheme.primary));
    final badgeText = _status == 'approved'
        ? 'CONFIRMADO'
        : (_status == 'rejected' ? 'RECUSADO' : 'AGUARDANDO APROVAÇÃO');

    return Card(
      margin: const EdgeInsets.only(top: 8, bottom: 4),
      color: pending && _isEstimated
          ? const Color(0xFFF59E0B).withAlpha(22)
          : scheme.surfaceContainerHigh,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: badgeColor.withAlpha(110)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.handshake_outlined, size: 18, color: badgeColor),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    (widget.proposal['title'] ?? 'Proposta do Assistente').toString(),
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13.5),
                  ),
                ),
                TagBadge(text: badgeText, color: badgeColor),
              ],
            ),
            if ((widget.proposal['summary'] ?? '').toString().isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(
                widget.proposal['summary'].toString(),
                style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
              ),
            ],
            if (pending && _hasAmountField) ...[
              const SizedBox(height: 10),
              TextField(
                controller: _amountCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(
                  isDense: true,
                  labelText: 'Valor (R\$) — edite se já souber',
                  border: OutlineInputBorder(),
                ),
              ),
              if (_actionType == 'create_transaction')
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  title: const Text('Manter em amarelo como valor estimado', style: TextStyle(fontSize: 12.5)),
                  value: _isEstimated,
                  onChanged: (v) => setState(() => _isEstimated = v),
                ),
            ],
            if (pending) ...[
              const SizedBox(height: 8),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: _busy ? null : _reject,
                    child: const Text('Recusar'),
                  ),
                  const SizedBox(width: 8),
                  FilledButton.icon(
                    onPressed: _busy ? null : _approve,
                    icon: const Icon(Icons.check, size: 17),
                    label: Text(_busy ? 'Salvando...' : 'Confirmar'),
                  ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

Future<bool> showAvalResultSheet(
  BuildContext context,
  ApiClient api, {
  required String scope,
}) async {
  bool changed = false;
  final extraCtrl = TextEditingController();
  Map<String, dynamic>? aval = await api.getAval(scope: scope, extraExpense: 0);
  if (!context.mounted) {
    extraCtrl.dispose();
    return false;
  }

  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setSheet) {
        final data = aval ?? <String, dynamic>{};
        final verdict = (data['verdict'] ?? 'amarelo').toString();
        final verdictColor = verdict == 'verde'
            ? const Color(0xFF10B981)
            : (verdict == 'vermelho' ? const Color(0xFFEF4444) : const Color(0xFFF59E0B));
        final estItems = (data['estimated_items'] as List<dynamic>?) ?? <dynamic>[];
        final suggestions = (data['suggestions'] as List<dynamic>?) ?? <dynamic>[];

        return Padding(
          padding: EdgeInsets.fromLTRB(
            16,
            16,
            16,
            MediaQuery.of(ctx).viewInsets.bottom + 20,
          ),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Aval Financeiro', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                    TagBadge(text: verdict.toUpperCase(), color: verdictColor),
                  ],
                ),
                const SizedBox(height: 6),
                Text((data['verdict_label'] ?? '').toString(), style: TextStyle(color: verdictColor, fontWeight: FontWeight.w600)),
                const SizedBox(height: 12),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            const Text('Saldo atual no mês'),
                            Text(formatBrl(data['current_balance'] as num?), style: const TextStyle(fontWeight: FontWeight.bold)),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            const Text('Saldo previsto (após pendências/simulação)'),
                            Text(
                              formatBrl(data['projected_after_extra'] as num?),
                              style: TextStyle(fontWeight: FontWeight.bold, color: verdictColor),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: extraCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(
                          isDense: true,
                          labelText: 'Simular novo gasto (R\$)',
                          border: OutlineInputBorder(),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    FilledButton.tonal(
                      onPressed: () async {
                        final extra = double.tryParse(extraCtrl.text.trim().replaceAll(',', '.')) ?? 0.0;
                        final fresh = await api.getAval(scope: scope, extraExpense: extra);
                        if (ctx.mounted) setSheet(() => aval = fresh);
                      },
                      child: const Text('Simular'),
                    ),
                  ],
                ),
                if (estItems.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  const Text('Débitos Estimados em Amarelo (Atualizar Valor Real)', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 6),
                  ...estItems.map((raw) {
                    final tx = Map<String, dynamic>.from(raw as Map);
                    return EstimatedAlertCard(
                      tx: tx,
                      onResolve: () async {
                        final ok = await showResolveEstimateDialog(ctx, api, tx);
                        if (ok) {
                          changed = true;
                          final extra = double.tryParse(extraCtrl.text.trim().replaceAll(',', '.')) ?? 0.0;
                          final fresh = await api.getAval(scope: scope, extraExpense: extra);
                          if (ctx.mounted) setSheet(() => aval = fresh);
                        }
                      },
                    );
                  }),
                ],
                if (suggestions.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  const Text('Recomendações do Agente', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 4),
                  ...suggestions.map(
                    (s) => Padding(
                      padding: const EdgeInsets.only(bottom: 4),
                      child: Text('• $s', style: const TextStyle(fontSize: 13)),
                    ),
                  ),
                ],
              ],
            ),
          ),
        );
      },
    ),
  );

  extraCtrl.dispose();
  return changed;
}
