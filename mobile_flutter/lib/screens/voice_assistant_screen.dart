import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../services/voice_bridge.dart';
import '../widgets/common_widgets.dart';
import '../widgets/copilot_widgets.dart';

class VoiceAssistantScreen extends StatefulWidget {
  final ApiClient api;
  final String scope;
  final Map<String, dynamic> currentUser;
  final void Function(Map<String, dynamic> action) onAction;

  const VoiceAssistantScreen({
    super.key,
    required this.api,
    required this.scope,
    required this.currentUser,
    required this.onAction,
  });

  @override
  State<VoiceAssistantScreen> createState() => _VoiceAssistantScreenState();
}

class _VoiceAssistantScreenState extends State<VoiceAssistantScreen> {
  final TextEditingController _inputCtrl = TextEditingController();
  final List<Map<String, dynamic>> _turns = <Map<String, dynamic>>[];
  bool _listening = false;
  bool _sending = false;
  bool _speakReplies = true;
  String _liveTranscript = '';

  static const List<String> _chips = [
    'Me dá um aval financeiro',
    'Moto apreendida, débito sem valor',
    'Abrir dashboard mensal',
    'Ativar modo casal',
    'Gastei 35 reais no almoço',
  ];

  @override
  void initState() {
    super.initState();
    final nick = (widget.currentUser['nickname'] ?? 'você').toString();
    _turns.add({
      'role': 'assistant',
      'content': 'Oi, $nick! Toque no microfone para falar comigo, lançar um gasto ou navegar para qualquer tela do app.',
      'provider': 'assistente',
    });

    VoiceBridge.setCallbacks(
      onPartial: (text) {
        if (!mounted) return;
        setState(() => _liveTranscript = text);
      },
      onFinal: (text) {
        if (!mounted) return;
        setState(() {
          _listening = false;
          _liveTranscript = text;
        });
        if (text.trim().isNotEmpty) {
          _sendText(text.trim());
        }
      },
      onError: (err) {
        if (!mounted) return;
        setState(() => _listening = false);
        if (!err.contains('7')) {
          showSnack(context, 'Voz: $err');
        }
      },
      onDone: () {
        if (!mounted) return;
        setState(() => _listening = false);
      },
    );
  }

  @override
  void dispose() {
    VoiceBridge.clearCallbacks();
    VoiceBridge.stopListening();
    VoiceBridge.stopSpeaking();
    _inputCtrl.dispose();
    super.dispose();
  }

  Future<void> _toggleMic() async {
    if (_listening) {
      await VoiceBridge.stopListening();
      if (mounted) setState(() => _listening = false);
      return;
    }
    await VoiceBridge.stopSpeaking();
    setState(() {
      _listening = true;
      _liveTranscript = 'Ouvindo...';
    });
    final started = await VoiceBridge.startListening(locale: 'pt-BR');
    if (!started && mounted) {
      setState(() => _listening = false);
    }
  }

  Future<void> _sendText([String? preset]) async {
    final text = (preset ?? _inputCtrl.text).trim();
    if (text.isEmpty || _sending) return;
    if (preset == null) _inputCtrl.clear();

    setState(() {
      _sending = true;
      _liveTranscript = '';
      _turns.add({'role': 'user', 'content': text});
    });

    try {
      final res = await widget.api.sendVoiceCommand(text: text, scope: widget.scope);
      if (!mounted) return;
      final reply = (res['reply_text'] ?? '').toString();
      final speak = (res['speak_text'] ?? reply).toString();
      final provider = (res['ai_provider'] ?? '').toString();
      final action = (res['action'] as Map<String, dynamic>?) ?? <String, dynamic>{};

      setState(() {
        _turns.add({
          'role': 'assistant',
          'content': reply,
          'provider': provider,
          'thought_steps': res['thought_steps'] ?? <dynamic>[],
          'alerts': res['alerts'] ?? <dynamic>[],
          'proposals': res['proposals'] ?? <dynamic>[],
        });
      });

      if (_speakReplies && speak.isNotEmpty) {
        await VoiceBridge.speak(speak);
      }

      if (action['executed'] == true &&
          (action['type'] == 'navigate' || action['type'] == 'switch_scope')) {
        if (mounted) {
          Navigator.of(context).pop();
          widget.onAction(action);
        }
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
        title: const Text('Assistente de Voz'),
        actions: [
          IconButton(
            tooltip: _speakReplies ? 'Silenciar voz' : 'Ativar resposta falada',
            icon: Icon(_speakReplies ? Icons.volume_up : Icons.volume_off),
            onPressed: () {
              setState(() => _speakReplies = !_speakReplies);
              if (!_speakReplies) VoiceBridge.stopSpeaking();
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
              children: _chips
                  .map(
                    (c) => Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ActionChip(
                        label: Text(c, style: const TextStyle(fontSize: 12)),
                        onPressed: () => _sendText(c),
                      ),
                    ),
                  )
                  .toList(),
            ),
          ),
          Expanded(
            child: ListView.builder(
              padding: const EdgeInsets.all(12),
              itemCount: _turns.length,
              itemBuilder: (context, idx) {
                final t = _turns[idx];
                final isUser = t['role'] == 'user';
                final steps = (t['thought_steps'] as List<dynamic>?) ?? <dynamic>[];
                final alerts = (t['alerts'] as List<dynamic>?) ?? <dynamic>[];
                final proposals = (t['proposals'] as List<dynamic>?) ?? <dynamic>[];
                return Align(
                  alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
                  child: Container(
                    margin: const EdgeInsets.symmetric(vertical: 4),
                    padding: const EdgeInsets.all(12),
                    constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.88),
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
                        Text((t['content'] ?? '').toString()),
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
                              child: Text(
                                '${am['title']}: ${am['detail']}',
                                style: TextStyle(fontSize: 11.5, color: c),
                              ),
                            );
                          }),
                        ],
                        if (!isUser && proposals.isNotEmpty)
                          ...proposals.map(
                            (p) => ProposalApprovalCard(
                              api: widget.api,
                              proposal: Map<String, dynamic>.from(p as Map),
                            ),
                          ),
                        if (!isUser && (t['provider'] ?? '').toString().isNotEmpty) ...[
                          const SizedBox(height: 4),
                          Text(
                            t['provider'].toString(),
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
          if (_liveTranscript.isNotEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
              child: Text(
                _liveTranscript,
                style: TextStyle(fontStyle: FontStyle.italic, color: scheme.primary),
              ),
            ),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 6, 12, 12),
              child: Column(
                children: [
                  FloatingActionButton.large(
                    heroTag: 'voice_mic_btn',
                    backgroundColor: _listening ? const Color(0xFFEF4444) : scheme.primary,
                    foregroundColor: Colors.white,
                    onPressed: _toggleMic,
                    child: Icon(_listening ? Icons.stop : Icons.mic, size: 32),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _inputCtrl,
                          onSubmitted: (_) => _sendText(),
                          decoration: const InputDecoration(
                            hintText: 'Ou digite um comando / pergunta...',
                            border: OutlineInputBorder(),
                            isDense: true,
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(
                        onPressed: _sending ? null : () => _sendText(),
                        child: _sending
                            ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                            : const Icon(Icons.send),
                      ),
                    ],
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
