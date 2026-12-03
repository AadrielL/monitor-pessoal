import 'dart:async';

import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../services/voice_bridge.dart';
import 'common_widgets.dart';
import 'copilot_widgets.dart';

class VoiceAgentDock extends StatefulWidget {
  final ApiClient api;
  final String scope;
  final Map<String, dynamic> currentUser;
  final Future<void> Function(Map<String, dynamic> action) onAction;
  final VoidCallback onDataChanged;

  const VoiceAgentDock({
    super.key,
    required this.api,
    required this.scope,
    required this.currentUser,
    required this.onAction,
    required this.onDataChanged,
  });

  @override
  State<VoiceAgentDock> createState() => _VoiceAgentDockState();
}

class _VoiceAgentDockState extends State<VoiceAgentDock> with WidgetsBindingObserver {
  static const List<String> _quickCommands = [
    'Me dá um aval financeiro',
    'Abrir finanças mensais',
    'Coloca na paleta rosa',
    'Ler mensagens pendentes',
    'Gastei 35 reais no almoço',
    'Parar de ouvir',
  ];

  final List<Map<String, dynamic>> _turns = <Map<String, dynamic>>[];
  final TextEditingController _sheetInputCtrl = TextEditingController();

  bool _handsFree = false;
  bool _listening = false;
  bool _speaking = false;
  bool _sending = false;
  bool _speakReplies = true;
  bool _awaitingConfirmation = false;
  bool _stopAfterSpeak = false;
  bool _appPaused = false;
  bool _quickNotifEnabled = false;
  int _quietRetries = 0;
  String _liveTranscript = '';
  String _statusHint = '';
  Timer? _nextListenTimer;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    final nick = (widget.currentUser['nickname'] ?? 'você').toString();
    _turns.add({
      'role': 'assistant',
      'content': 'Oi, $nick! Toque no microfone ou ative o modo Contínuo para operar o app todo só pela voz.',
      'provider': 'assistente',
    });

    VoiceBridge.registerListener(
      'dock',
      VoiceCallbacks(
        onPartial: (text) {
          if (!mounted) return;
          setState(() => _liveTranscript = text);
        },
        onFinal: (text) {
          if (!mounted) return;
          _nextListenTimer?.cancel();
          setState(() {
            _listening = false;
            _liveTranscript = text;
          });
          if (text.trim().isNotEmpty) {
            _handleVoiceText(text.trim());
          } else {
            _handleSilenceRetry('7');
          }
        },
        onError: (err) {
          if (!mounted) return;
          setState(() => _listening = false);
          if (_handsFree && !_speaking && !_sending && !_appPaused) {
            _handleSilenceRetry(err);
          } else if (!err.contains('7') && !err.contains('6')) {
            showSnack(context, 'Voz: $err');
          }
        },
        onDone: () {
          if (!mounted) return;
          if (_listening) {
            setState(() => _listening = false);
          }
        },
        onSpeakStart: () {
          if (!mounted) return;
          setState(() => _speaking = true);
        },
        onSpeakDone: _onSpeechFinished,
        onPermissionGranted: () {
          if (!mounted) return;
          setState(() {
            _listening = true;
            _liveTranscript = 'Ouvindo...';
          });
        },
        onExternalVoiceTrigger: _onExternalTrigger,
      ),
    );

    _initQuickFeatures();
  }

  Future<void> _initQuickFeatures() async {
    final enabled = await VoiceBridge.isQuickNotificationEnabled();
    final triggered = await VoiceBridge.consumeQuickVoiceTrigger();
    if (!mounted) return;
    setState(() => _quickNotifEnabled = enabled);
    if (triggered) {
      await _startHandsFreeSession();
    }
  }

  Future<void> _onExternalTrigger() async {
    await VoiceBridge.consumeQuickVoiceTrigger();
    if (mounted) {
      await _startHandsFreeSession();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _nextListenTimer?.cancel();
    VoiceBridge.unregisterListener('dock');
    _sheetInputCtrl.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused || state == AppLifecycleState.detached) {
      _appPaused = true;
      _nextListenTimer?.cancel();
      VoiceBridge.stopListening();
      VoiceBridge.stopSpeaking();
      if (mounted) {
        setState(() {
          _listening = false;
          _speaking = false;
          _handsFree = false;
          _statusHint = 'Microfone pausado ao minimizar o app.';
        });
      }
    } else if (state == AppLifecycleState.resumed) {
      _appPaused = false;
      _checkResumeTrigger();
    }
  }

  Future<void> _checkResumeTrigger() async {
    final notifEnabled = await VoiceBridge.isQuickNotificationEnabled();
    final triggered = await VoiceBridge.consumeQuickVoiceTrigger();
    if (!mounted) return;
    setState(() => _quickNotifEnabled = notifEnabled);
    if (triggered) {
      await _startHandsFreeSession();
    }
  }

  void _handleSilenceRetry(String err) {
    final isTimeout = err.contains('6') || err.contains('7');
    if (_handsFree && !_speaking && !_sending && !_appPaused && isTimeout && _quietRetries < 2) {
      _quietRetries++;
      setState(() => _statusHint = 'Aguardando fala ($_quietRetries/2)...');
      _nextListenTimer?.cancel();
      _nextListenTimer = Timer(const Duration(milliseconds: 450), () {
        if (mounted && _handsFree && !_listening && !_sending && !_speaking && !_appPaused) {
          _listenNextTurn();
        }
      });
      return;
    }
    if (_handsFree) {
      setState(() {
        _handsFree = false;
        _statusHint = 'Escuta pausada por silêncio — toque no microfone para retomar.';
      });
    }
  }

  Future<void> _startHandsFreeSession() async {
    _nextListenTimer?.cancel();
    await VoiceBridge.stopSpeaking();
    if (!mounted) return;
    setState(() {
      _handsFree = true;
      _quietRetries = 0;
      _stopAfterSpeak = false;
      _statusHint = 'Modo contínuo ativo';
    });
    await _listenNextTurn();
  }

  Future<void> _toggleMic() async {
    if (_speaking) {
      await VoiceBridge.stopSpeaking();
      if (!mounted) return;
      setState(() => _speaking = false);
      if (_handsFree) {
        await _listenNextTurn();
      }
      return;
    }
    if (_listening) {
      await VoiceBridge.stopListening();
      if (!mounted) return;
      setState(() {
        _listening = false;
        _handsFree = false;
        _statusHint = 'Microfone pausado.';
      });
      return;
    }
    await _listenNextTurn();
  }

  Future<void> _listenNextTurn() async {
    if (_appPaused || _sending) return;
    await VoiceBridge.stopSpeaking();
    if (!mounted) return;
    setState(() {
      _listening = true;
      _liveTranscript = 'Ouvindo...';
      _statusHint = _handsFree ? 'Conversa contínua ativa' : 'Ouvindo comando...';
    });
    final started = await VoiceBridge.startListening(locale: 'pt-BR');
    if (!started && mounted) {
      setState(() => _listening = false);
    }
  }

  void _onSpeechFinished() {
    if (!mounted) return;
    setState(() => _speaking = false);
    if (_stopAfterSpeak) {
      _stopAfterSpeak = false;
      setState(() {
        _handsFree = false;
        _statusHint = 'Conversa contínua pausada.';
      });
      return;
    }
    if (_handsFree && !_listening && !_sending && !_appPaused) {
      _nextListenTimer?.cancel();
      _nextListenTimer = Timer(const Duration(milliseconds: 350), () {
        if (mounted && _handsFree && !_listening && !_sending && !_speaking && !_appPaused) {
          _listenNextTurn();
        }
      });
    }
  }

  Future<void> _handleVoiceText(String text) async {
    if (text.isEmpty || _sending) return;
    _nextListenTimer?.cancel();
    setState(() {
      _sending = true;
      _quietRetries = 0;
      _liveTranscript = '';
      _statusHint = 'Executando...';
      _turns.add({'role': 'user', 'content': text});
    });

    try {
      final res = await widget.api.sendVoiceCommand(
        text: text,
        scope: widget.scope,
        requireConfirmation: true,
      );
      if (!mounted) return;

      final reply = (res['reply_text'] ?? '').toString();
      final speakTxt = (res['speak_text'] ?? reply).toString();
      final provider = (res['ai_provider'] ?? '').toString();
      final action = (res['action'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      final proposals = (res['proposals'] as List<dynamic>?) ?? <dynamic>[];
      final actionType = (action['type'] ?? '').toString();
      final actionParams = (action['params'] as Map<String, dynamic>?) ?? <String, dynamic>{};

      final isStop = actionType == 'stop_handsfree';
      final isConfirmOutcome = actionType == 'approve_proposal' || actionType == 'reject_proposal';
      final awaitingConf = !isConfirmOutcome &&
          (actionParams['awaiting_confirmation'] == true || proposals.isNotEmpty);

      const mutatingActions = {
        'approve_proposal',
        'reject_proposal',
        'complete_task',
        'create_task',
        'create_transaction',
        'contribute_goal',
        'create_goal',
        'sync_agents',
        'update_profile',
      };

      setState(() {
        _sending = false;
        _awaitingConfirmation = awaitingConf;
        _stopAfterSpeak = isStop;
        _statusHint = awaitingConf
            ? 'Diga "Sim" para confirmar ou "Cancela"'
            : (reply.isNotEmpty ? reply : _statusHint);
        _turns.add({
          'role': 'assistant',
          'content': reply,
          'provider': provider,
          'thought_steps': res['thought_steps'] ?? <dynamic>[],
          'alerts': res['alerts'] ?? <dynamic>[],
          'proposals': proposals,
        });
      });

      if (mutatingActions.contains(actionType) || action['executed'] == true) {
        if (mutatingActions.contains(actionType)) {
          widget.onDataChanged();
        }
        await widget.onAction(action);
      }

      if (!mounted) return;
      if (_speakReplies && speakTxt.isNotEmpty) {
        setState(() => _speaking = true);
        final startedTts = await VoiceBridge.speak(speakTxt);
        if (!startedTts && mounted) {
          _onSpeechFinished();
        }
      } else {
        _onSpeechFinished();
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _sending = false;
        _statusHint = 'Falha ao enviar comando.';
      });
      showSnack(context, e.toString(), isError: true);
    }
  }

  void _openVoiceSheet() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheetState) {
          final scheme = Theme.of(ctx).colorScheme;
          return SafeArea(
            child: Padding(
              padding: EdgeInsets.only(
                left: 16,
                right: 16,
                top: 12,
                bottom: MediaQuery.of(ctx).viewInsets.bottom + 14,
              ),
              child: SizedBox(
                height: MediaQuery.of(ctx).size.height * 0.68,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        Icon(Icons.record_voice_over, color: scheme.primary),
                        const SizedBox(width: 8),
                        const Expanded(
                          child: Text(
                            'Agente de Voz Contínuo',
                            style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                          ),
                        ),
                        IconButton(
                          tooltip: _speakReplies ? 'Silenciar voz' : 'Ativar voz',
                          icon: Icon(_speakReplies ? Icons.volume_up : Icons.volume_off),
                          onPressed: () {
                            setState(() => _speakReplies = !_speakReplies);
                            setSheetState(() {});
                            if (!_speakReplies) VoiceBridge.stopSpeaking();
                          },
                        ),
                      ],
                    ),
                    SwitchListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Atalho na Barra de Notificações'),
                      subtitle: const Text(
                        'Mantém atalho fora do app; microfone desliga ao minimizar.',
                        style: TextStyle(fontSize: 11.5),
                      ),
                      value: _quickNotifEnabled,
                      onChanged: (val) async {
                        await VoiceBridge.setQuickNotificationEnabled(val);
                        if (!mounted || !ctx.mounted) return;
                        setState(() => _quickNotifEnabled = val);
                        setSheetState(() {});
                      },
                    ),
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: _quickCommands
                            .map(
                              (c) => Padding(
                                padding: const EdgeInsets.only(right: 6),
                                child: ActionChip(
                                  label: Text(c, style: const TextStyle(fontSize: 11.5)),
                                  onPressed: () {
                                    Navigator.of(ctx).pop();
                                    _handleVoiceText(c);
                                  },
                                ),
                              ),
                            )
                            .toList(),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Expanded(
                      child: ListView.builder(
                        itemCount: _turns.length,
                        itemBuilder: (context, idx) {
                          final t = _turns[idx];
                          final isUser = t['role'] == 'user';
                          final proposals = (t['proposals'] as List<dynamic>?) ?? <dynamic>[];
                          return Align(
                            alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
                            child: Container(
                              margin: const EdgeInsets.symmetric(vertical: 4),
                              padding: const EdgeInsets.all(10),
                              constraints: BoxConstraints(maxWidth: MediaQuery.of(ctx).size.width * 0.84),
                              decoration: BoxDecoration(
                                color: isUser ? scheme.primaryContainer : scheme.surfaceContainerHighest,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text((t['content'] ?? '').toString(), style: const TextStyle(fontSize: 13)),
                                  if (!isUser && proposals.isNotEmpty) ...[
                                    const SizedBox(height: 6),
                                    ...proposals.map(
                                      (p) => ProposalApprovalCard(
                                        api: widget.api,
                                        proposal: Map<String, dynamic>.from(p as Map),
                                        onResolved: widget.onDataChanged,
                                      ),
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          );
                        },
                      ),
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: _sheetInputCtrl,
                            decoration: const InputDecoration(
                              hintText: 'Enviar comando ou frase...',
                              border: OutlineInputBorder(),
                              isDense: true,
                            ),
                            onSubmitted: (val) {
                              final txt = val.trim();
                              if (txt.isEmpty) return;
                              _sheetInputCtrl.clear();
                              Navigator.of(ctx).pop();
                              _handleVoiceText(txt);
                            },
                          ),
                        ),
                        const SizedBox(width: 8),
                        FilledButton(
                          onPressed: _sending
                              ? null
                              : () {
                                  final txt = _sheetInputCtrl.text.trim();
                                  if (txt.isEmpty) return;
                                  _sheetInputCtrl.clear();
                                  Navigator.of(ctx).pop();
                                  _handleVoiceText(txt);
                                },
                          child: const Icon(Icons.send, size: 18),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final active = _handsFree || _listening || _speaking || _sending || _awaitingConfirmation;
    final lastAssistant = _turns.lastWhere(
      (t) => t['role'] == 'assistant',
      orElse: () => <String, dynamic>{'content': ''},
    );

    final bgColor = _awaitingConfirmation
        ? const Color(0xFFF59E0B).withAlpha(28)
        : (active ? scheme.primaryContainer.withAlpha(190) : scheme.surfaceContainerHigh);
    final borderColor = _awaitingConfirmation
        ? const Color(0xFFF59E0B).withAlpha(140)
        : (active ? scheme.primary.withAlpha(130) : scheme.outlineVariant.withAlpha(110));

    String titleLine = 'Agente de Voz';
    if (_listening) {
      titleLine = _liveTranscript.isNotEmpty ? _liveTranscript : 'Ouvindo você...';
    } else if (_sending) {
      titleLine = 'Processando comando...';
    } else if (_speaking) {
      titleLine = (lastAssistant['content'] ?? 'Respondendo...').toString();
    } else if (_awaitingConfirmation) {
      titleLine = 'Confirme: diga "Sim" ou "Cancela"';
    } else if (_handsFree) {
      titleLine = 'Modo Contínuo ativo';
    } else if (_statusHint.isNotEmpty) {
      titleLine = _statusHint;
    }

    return Container(
      margin: const EdgeInsets.fromLTRB(10, 4, 10, 4),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: borderColor),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              InkWell(
                borderRadius: BorderRadius.circular(20),
                onTap: _toggleMic,
                child: CircleAvatar(
                  radius: 17,
                  backgroundColor: _listening
                      ? const Color(0xFFEF4444)
                      : (_speaking ? const Color(0xFF10B981) : scheme.primary),
                  foregroundColor: Colors.white,
                  child: _sending
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                        )
                      : Icon(
                          _listening
                              ? Icons.stop
                              : (_speaking ? Icons.graphic_eq : Icons.mic),
                          size: 18,
                        ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: GestureDetector(
                  onTap: _openVoiceSheet,
                  child: Text(
                    titleLine,
                    maxLines: active ? 2 : 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                  ),
                ),
              ),
              const SizedBox(width: 4),
              FilterChip(
                label: Text(
                  _handsFree ? 'Contínuo ON' : 'Contínuo',
                  style: const TextStyle(fontSize: 11),
                ),
                selected: _handsFree,
                visualDensity: VisualDensity.compact,
                materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                onSelected: (val) async {
                  if (val) {
                    await _startHandsFreeSession();
                  } else {
                    _nextListenTimer?.cancel();
                    await VoiceBridge.stopListening();
                    await VoiceBridge.stopSpeaking();
                    if (mounted) {
                      setState(() {
                        _handsFree = false;
                        _listening = false;
                        _speaking = false;
                        _statusHint = '';
                      });
                    }
                  }
                },
              ),
              IconButton(
                visualDensity: VisualDensity.compact,
                tooltip: 'Histórico e configurações de voz',
                onPressed: _openVoiceSheet,
                icon: const Icon(Icons.forum_outlined, size: 19),
              ),
            ],
          ),
          if (_awaitingConfirmation) ...[
            const SizedBox(height: 4),
            Row(
              children: [
                Expanded(
                  child: FilledButton.tonalIcon(
                    style: FilledButton.styleFrom(
                      visualDensity: VisualDensity.compact,
                      backgroundColor: const Color(0xFF10B981).withAlpha(40),
                    ),
                    onPressed: _sending ? null : () => _handleVoiceText('Sim, pode confirmar'),
                    icon: const Icon(Icons.check, size: 16),
                    label: const Text('Sim, confirmar', style: TextStyle(fontSize: 12)),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                    onPressed: _sending ? null : () => _handleVoiceText('Cancela'),
                    icon: const Icon(Icons.close, size: 16),
                    label: const Text('Cancelar', style: TextStyle(fontSize: 12)),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
