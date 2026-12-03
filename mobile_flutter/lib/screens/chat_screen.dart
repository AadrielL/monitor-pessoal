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
      ];
    });
    _scrollToBottom();

    try {
      final res = await widget.api.sendChatMessage(text, scope: widget.scope);
      final reply = res['reply'] as Map<String, dynamic>?;
      if (!mounted) return;
      if (reply != null) {
        setState(() => _messages = [..._messages, reply]);
        _scrollToBottom();
      }
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _sending = false);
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
                                  Text((msg['content'] ?? '').toString()),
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
                                    Text(
                                      'Motor: $provider',
                                      style: TextStyle(fontSize: 10, color: scheme.onSurfaceVariant),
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
