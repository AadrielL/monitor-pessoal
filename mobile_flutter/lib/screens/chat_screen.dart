import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';
import '../widgets/copilot_widgets.dart';

class ChatScreen extends StatefulWidget {
  final ApiClient api;
  final String scope;

  const ChatScreen({super.key, required this.api, this.scope = 'personal'});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final TextEditingController _inputCtrl = TextEditingController();
  final ScrollController _scrollCtrl = ScrollController();
  List<dynamic> _messages = <dynamic>[];
  List<dynamic> _openProposals = <dynamic>[];
  bool _loading = true;
  bool _sending = false;

  static const List<String> _quickPrompts = [
    'Me dá um aval financeiro',
    'Hoje minha moto foi apreendida e tenho um débito sem valor exato',
    'O que está estimado para atualizar?',
    'Posso gastar 200 reais hoje?',
    'Resumo do mês e metas',
  ];

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _inputCtrl.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final res = await widget.api.getChatHistory();
      final propsRes = await widget.api.getProposals();
      if (!mounted) return;
      setState(() {
        _messages = (res['items'] as List<dynamic>?) ?? <dynamic>[];
        _openProposals = (propsRes['items'] as List<dynamic>?) ?? <dynamic>[];
      });
      _scrollToBottom();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 220),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _send([String? preset]) async {
    final text = (preset ?? _inputCtrl.text).trim();
    if (text.isEmpty || _sending) return;
    if (preset == null) _inputCtrl.clear();

    setState(() {
      _sending = true;
      _messages = [
        ..._messages,
        {'role': 'user', 'content': text, 'ai_provider': 'user'},
        {
          'role': 'assistant',
          'content': '',
          'ai_provider': 'conectando...',
          'streaming': true,
          'thought_steps': <dynamic>[],
          'alerts': <dynamic>[],
          'proposals': <dynamic>[],
        },
      ];
    });
    final assistantIdx = _messages.length - 1;
    _scrollToBottom();

    final buffer = StringBuffer();
    var receivedDone = false;

    try {
      await for (final evt in widget.api.streamChatMessage(text, scope: widget.scope)) {
        if (!mounted || assistantIdx >= _messages.length) break;
        final type = (evt['type'] ?? '').toString();
        if (type == 'meta') {
          setState(() {
            final next = List<dynamic>.from(_messages);
            final cur = Map<String, dynamic>.from(next[assistantIdx] as Map);
            cur['thought_steps'] = evt['thought_steps'] ?? <dynamic>[];
            cur['alerts'] = evt['alerts'] ?? <dynamic>[];
            cur['proposals'] = evt['proposals'] ?? <dynamic>[];
            cur['aval'] = evt['aval'];
            cur['model_tier'] = (evt['model_tier'] ?? '').toString();
            cur['ai_provider'] = cur['model_tier'] == 'deterministic' ? 'fast-rules' : 'gerando...';
            next[assistantIdx] = cur;
            _messages = next;
          });
          _scrollToBottom();
        } else if (type == 'token') {
          final piece = (evt['text'] ?? '').toString();
          if (piece.isEmpty) continue;
          buffer.write(piece);
          setState(() {
            final next = List<dynamic>.from(_messages);
            final cur = Map<String, dynamic>.from(next[assistantIdx] as Map);
            cur['content'] = buffer.toString();
            final prov = (evt['provider'] ?? '').toString();
            if (prov.isNotEmpty) cur['ai_provider'] = prov;
            next[assistantIdx] = cur;
            _messages = next;
          });
          _scrollToBottom();
        } else if (type == 'done') {
          receivedDone = true;
          final replyRaw = evt['reply'];
          if (replyRaw is Map) {
            final finalReply = Map<String, dynamic>.from(replyRaw);
            finalReply['streaming'] = false;
            setState(() {
              final next = List<dynamic>.from(_messages);
              next[assistantIdx] = finalReply;
              _messages = next;
            });
            _scrollToBottom();
          }
        }
      }

      if (!receivedDone && buffer.isEmpty && mounted && assistantIdx < _messages.length) {
        final res = await widget.api.sendChatMessage(text, scope: widget.scope);
        final reply = res['reply'] as Map<String, dynamic>?;
        if (!mounted) return;
        if (reply != null && assistantIdx < _messages.length) {
          setState(() {
            final next = List<dynamic>.from(_messages);
            next[assistantIdx] = reply;
            _messages = next;
          });
          _scrollToBottom();
        }
      }
    } catch (_) {
      if (buffer.isEmpty && mounted) {
        try {
          final res = await widget.api.sendChatMessage(text, scope: widget.scope);
          final reply = res['reply'] as Map<String, dynamic>?;
          if (!mounted) return;
          if (reply != null && assistantIdx < _messages.length) {
            setState(() {
              final next = List<dynamic>.from(_messages);
              next[assistantIdx] = reply;
              _messages = next;
            });
            _scrollToBottom();
          }
        } catch (fallbackErr) {
          if (!mounted) return;
          if (assistantIdx < _messages.length) {
            setState(() {
              final next = List<dynamic>.from(_messages);
              next.removeAt(assistantIdx);
              _messages = next;
            });
          }
          showSnack(context, fallbackErr.toString(), isError: true);
        }
      }
    } finally {
      if (mounted && assistantIdx < _messages.length) {
        final cur = Map<String, dynamic>.from(_messages[assistantIdx] as Map);
        if (cur['streaming'] == true) {
          cur['streaming'] = false;
          final next = List<dynamic>.from(_messages);
          next[assistantIdx] = cur;
          setState(() {
            _messages = next;
            _sending = false;
          });
        } else {
          setState(() => _sending = false);
        }
      } else if (mounted) {
        setState(() => _sending = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Copiloto Financeiro ReAct'),
        actions: [
          IconButton(
            tooltip: 'Pedir Aval Financeiro',
            icon: const Icon(Icons.verified_outlined),
            onPressed: () async {
              final changed = await showAvalResultSheet(
                context,
                widget.api,
                scope: widget.scope,
              );
              if (changed) await _load();
            },
          ),
          IconButton(
            tooltip: 'Limpar conversa',
            icon: const Icon(Icons.delete_sweep_outlined),
            onPressed: () async {
              await widget.api.clearChatHistory();
              await _load();
            },
          ),
        ],
      ),
      body: Column(
        children: [
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: Row(
              children: _quickPrompts
                  .map(
                    (p) => Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ActionChip(
                        label: Text(p, style: const TextStyle(fontSize: 12)),
                        onPressed: () => _send(p),
                      ),
                    ),
                  )
                  .toList(),
            ),
          ),
          if (_openProposals.isNotEmpty)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
              color: const Color(0xFFF59E0B).withAlpha(20),
              child: Row(
                children: [
                  const Icon(Icons.pending_actions, size: 16, color: Color(0xFFF59E0B)),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      '${_openProposals.length} proposta(s) aguardando sua confirmação no painel Hoje.',
                      style: const TextStyle(fontSize: 12),
                    ),
                  ),
                ],
              ),
            ),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _messages.isEmpty
                    ? const Center(
                        child: Padding(
                          padding: EdgeInsets.all(24),
                          child: EmptyStateCard(
                            icon: Icons.auto_awesome,
                            title: 'Copiloto Financeiro ReAct',
                            subtitle: 'Conte gastos, peça um aval, anote débitos sem valor exato (ficam em amarelo) ou atualize quando souber o valor real.',
                          ),
                        ),
                      )
                    : ListView.builder(
                        controller: _scrollCtrl,
                        padding: const EdgeInsets.all(12),
                        itemCount: _messages.length,
                        itemBuilder: (context, idx) {
                          final msg = _messages[idx] as Map<String, dynamic>;
                          final isUser = msg['role'] == 'user';
                          final provider = (msg['ai_provider'] ?? '').toString();
                          final steps = (msg['thought_steps'] as List<dynamic>?) ?? <dynamic>[];
                          final alerts = (msg['alerts'] as List<dynamic>?) ?? <dynamic>[];
                          final proposals = (msg['proposals'] as List<dynamic>?) ?? <dynamic>[];

                          return Align(
                            alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
                            child: Container(
                              margin: const EdgeInsets.symmetric(vertical: 4),
                              padding: const EdgeInsets.all(12),
                              constraints: BoxConstraints(
                                maxWidth: MediaQuery.of(context).size.width * 0.88,
                              ),
                              decoration: BoxDecoration(
                                color: isUser ? scheme.primaryContainer : scheme.surfaceContainerHighest,
                                borderRadius: BorderRadius.circular(14),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  if (!isUser && steps.isNotEmpty) ...[
                                    Wrap(
                                      spacing: 6,
                                      runSpacing: 4,
                                      children: steps.map((s) {
                                        final sm = Map<String, dynamic>.from(s as Map);
                                        return TagBadge(
                                          text: '✓ ${sm['label'] ?? sm['tool']}',
                                          color: const Color(0xFF38BDF8),
                                        );
                                      }).toList(),
                                    ),
                                    const SizedBox(height: 8),
                                  ],
                                  Text(
                                    (msg['streaming'] == true && (msg['content'] ?? '').toString().isEmpty)
                                        ? 'Analisando seus dados e escrevendo...'
                                        : (msg['content'] ?? '').toString(),
                                    style: TextStyle(
                                      fontStyle: (msg['streaming'] == true && (msg['content'] ?? '').toString().isEmpty)
                                          ? FontStyle.italic
                                          : FontStyle.normal,
                                    ),
                                  ),
                                  if (!isUser && alerts.isNotEmpty) ...[
                                    const SizedBox(height: 8),
                                    ...alerts.map((a) {
                                      final am = Map<String, dynamic>.from(a as Map);
                                      final isDanger = am['level'] == 'danger';
                                      final c = isDanger ? const Color(0xFFEF4444) : const Color(0xFFF59E0B);
                                      return Container(
                                        margin: const EdgeInsets.only(bottom: 6),
                                        padding: const EdgeInsets.all(8),
                                        decoration: BoxDecoration(
                                          color: c.withAlpha(24),
                                          borderRadius: BorderRadius.circular(10),
                                          border: Border.all(color: c.withAlpha(120)),
                                        ),
                                        child: Column(
                                          crossAxisAlignment: CrossAxisAlignment.start,
                                          children: [
                                            Text(
                                              (am['title'] ?? '').toString(),
                                              style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: c),
                                            ),
                                            Text(
                                              (am['detail'] ?? '').toString(),
                                              style: const TextStyle(fontSize: 11.5),
                                            ),
                                          ],
                                        ),
                                      );
                                    }),
                                  ],
                                  if (!isUser && proposals.isNotEmpty)
                                    ...proposals.map(
                                      (p) => ProposalApprovalCard(
                                        api: widget.api,
                                        proposal: Map<String, dynamic>.from(p as Map),
                                        onResolved: () async {
                                          final propsRes = await widget.api.getProposals();
                                          if (!mounted) return;
                                          setState(() {
                                            _openProposals = (propsRes['items'] as List<dynamic>?) ?? <dynamic>[];
                                          });
                                        },
                                      ),
                                    ),
                                  if (!isUser && provider.isNotEmpty) ...[
                                    const SizedBox(height: 6),
                                    Builder(
                                      builder: (_) {
                                        final latMs = int.tryParse((msg['latency_ms'] ?? 0).toString()) ?? 0;
                                        final latLbl = formatLatencyLabel(latMs);
                                        final tier = (msg['model_tier'] ?? '').toString();
                                        final parts = <String>['Motor: $provider'];
                                        if (tier.isNotEmpty) parts.add(tier);
                                        if (latLbl.isNotEmpty) parts.add(latLbl);
                                        return Text(
                                          parts.join(' · '),
                                          style: TextStyle(fontSize: 10, color: scheme.onSurfaceVariant),
                                        );
                                      },
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          );
                        },
                      ),
          ),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 6, 12, 10),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _inputCtrl,
                      onSubmitted: (_) => _send(),
                      decoration: const InputDecoration(
                        hintText: 'Pergunte algo aos seus agentes...',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  FilledButton(
                    onPressed: _sending ? null : () => _send(),
                    child: _sending
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.send),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
