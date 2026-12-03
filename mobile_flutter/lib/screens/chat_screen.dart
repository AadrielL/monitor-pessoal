import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class ChatScreen extends StatefulWidget {
  final ApiClient api;

  const ChatScreen({super.key, required this.api});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final TextEditingController _inputCtrl = TextEditingController();
  final ScrollController _scrollCtrl = ScrollController();
  List<dynamic> _messages = <dynamic>[];
  bool _loading = true;
  bool _sending = false;

  static const List<String> _quickPrompts = [
    'Como estão minhas finanças?',
    'Tem boleto vencendo?',
    'Resumo do WhatsApp',
    'Quais minhas tarefas de hoje?',
    'Novidades de programação',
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
      if (!mounted) return;
      setState(() => _messages = (res['items'] as List<dynamic>?) ?? <dynamic>[]);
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
      final res = await widget.api.sendChatMessage(text);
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
        title: const Text('Assistente IA Híbrida'),
        actions: [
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
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _messages.isEmpty
                    ? const Center(
                        child: Padding(
                          padding: EdgeInsets.all(24),
                          child: EmptyStateCard(
                            icon: Icons.auto_awesome,
                            title: 'Converse com seus Agentes',
                            subtitle: 'Dados pessoais vão para o Ollama local; perguntas gerais usam Gemini/Ollama.',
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
                          return Align(
                            alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
                            child: Container(
                              margin: const EdgeInsets.symmetric(vertical: 4),
                              padding: const EdgeInsets.all(12),
                              constraints: BoxConstraints(
                                maxWidth: MediaQuery.of(context).size.width * 0.82,
                              ),
                              decoration: BoxDecoration(
                                color: isUser ? scheme.primaryContainer : scheme.surfaceContainerHighest,
                                borderRadius: BorderRadius.circular(14),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text((msg['content'] ?? '').toString()),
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
