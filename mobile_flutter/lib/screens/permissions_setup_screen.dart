import 'package:flutter/material.dart';

import '../services/permissions_bridge.dart';
import '../widgets/common_widgets.dart';

class PermissionsSetupScreen extends StatefulWidget {
  final bool autoRequestMicrophone;
  final bool isRevisit;
  final Future<void> Function() onFinished;

  const PermissionsSetupScreen({
    super.key,
    this.autoRequestMicrophone = true,
    this.isRevisit = false,
    required this.onFinished,
  });

  @override
  State<PermissionsSetupScreen> createState() => _PermissionsSetupScreenState();
}

class _PermissionsSetupScreenState extends State<PermissionsSetupScreen>
    with WidgetsBindingObserver {
  AppPermissionsStatus _status = AppPermissionsStatus.empty();
  bool _promptedMicOnBoot = false;
  bool _finishing = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _refreshStatus();
    if (widget.autoRequestMicrophone) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _autoPromptMicrophoneOnce());
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _refreshStatus();
    }
  }

  Future<void> _refreshStatus() async {
    final st = await PermissionsBridge.getStatus();
    if (!mounted) return;
    setState(() => _status = st);
  }

  Future<void> _autoPromptMicrophoneOnce() async {
    if (_promptedMicOnBoot) return;
    _promptedMicOnBoot = true;
    final st = await PermissionsBridge.getStatus();
    if (!mounted) return;
    setState(() => _status = st);
    if (!st.microphone) {
      await PermissionsBridge.requestMicrophone();
      await _refreshStatus();
    }
  }

  Future<void> _finish() async {
    if (_finishing) return;
    setState(() => _finishing = true);
    try {
      await widget.onFinished();
    } finally {
      if (mounted) {
        setState(() => _finishing = false);
      }
    }
  }

  Widget _buildPermissionCard({
    required IconData icon,
    required String title,
    required String description,
    required bool granted,
    required String buttonLabel,
    required String grantedLabel,
    required Future<void> Function() onPressed,
    Widget? extraContent,
  }) {
    final scheme = Theme.of(context).colorScheme;
    const okColor = Color(0xFF10B981);
    const pendingColor = Color(0xFFF59E0B);

    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                CircleAvatar(
                  backgroundColor: (granted ? okColor : scheme.primary).withAlpha(32),
                  child: Icon(
                    icon,
                    color: granted ? okColor : scheme.primary,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: const TextStyle(
                          fontSize: 15.5,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: 4),
                      TagBadge(
                        text: granted ? 'LIBERADO' : 'PENDENTE',
                        color: granted ? okColor : pendingColor,
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Text(
              description,
              style: TextStyle(
                fontSize: 13,
                color: scheme.onSurfaceVariant,
              ),
            ),
            if (extraContent != null) ...[
              const SizedBox(height: 8),
              extraContent,
            ],
            const SizedBox(height: 12),
            if (granted)
              OutlinedButton.icon(
                onPressed: null,
                icon: const Icon(Icons.check_circle_outline),
                label: Text(grantedLabel),
              )
            else
              FilledButton.icon(
                onPressed: () async {
                  await onPressed();
                  await _refreshStatus();
                },
                icon: const Icon(Icons.security_rounded),
                label: Text(buttonLabel),
              ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final allOk = _status.allGranted;
    final continueLabel = widget.isRevisit
        ? 'Concluir'
        : (allOk ? 'Tudo pronto! Ir para o Login' : 'Continuar para o Login');

    return Scaffold(
      appBar: widget.isRevisit
          ? AppBar(title: const Text('Permissões do Celular'))
          : null,
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
          children: [
            Card(
              color: scheme.primaryContainer.withAlpha(70),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(
                          Icons.verified_user_rounded,
                          size: 30,
                          color: scheme.primary,
                        ),
                        const SizedBox(width: 10),
                        const Expanded(
                          child: Text(
                            'Permissões do Celular',
                            style: TextStyle(
                              fontSize: 20,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ),
                        TagBadge(
                          text: '${_status.grantedCount}/3 LIBERADAS',
                          color: allOk
                              ? const Color(0xFF10B981)
                              : const Color(0xFF38BDF8),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    const Text(
                      'Libere estes 3 acessos para ativar o Assistente de Voz, capturar notificações do WhatsApp e Nubank/bancos automaticamente e manter tudo privado no seu PC.',
                      style: TextStyle(fontSize: 13.5),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 14),
            _buildPermissionCard(
              icon: Icons.mic_rounded,
              title: 'Microfone (Assistente de Voz)',
              description:
                  'Usado para falar com seu assistente, lançar gastos por voz e navegar pelo app.',
              granted: _status.microphone,
              buttonLabel: 'Permitir Microfone',
              grantedLabel: 'Microfone Liberado',
              onPressed: () async {
                await PermissionsBridge.requestMicrophone();
              },
            ),
            _buildPermissionCard(
              icon: Icons.notifications_active_rounded,
              title: 'Notificações (WhatsApp e Nubank/Bancos)',
              description:
                  'Lê notificações do WhatsApp e contabiliza compras e Pix do Nubank e outros bancos automaticamente.',
              granted: _status.notifications,
              buttonLabel: 'Liberar Notificações',
              grantedLabel: 'Notificações Liberadas',
              onPressed: PermissionsBridge.openNotificationSettings,
              extraContent: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Em Samsung/Redmi (Android 13+): toque em Info do App → menu ⋮ → Permitir configurações restritas.',
                    style: TextStyle(
                      fontSize: 12,
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 4),
                  TextButton.icon(
                    style: TextButton.styleFrom(
                      padding: EdgeInsets.zero,
                      visualDensity: VisualDensity.compact,
                    ),
                    onPressed: () async {
                      await PermissionsBridge.openAppDetailsSettings();
                    },
                    icon: const Icon(Icons.app_settings_alt_outlined, size: 18),
                    label: const Text('Bloqueado no Android 13+? Abrir Info do App'),
                  ),
                ],
              ),
            ),
            _buildPermissionCard(
              icon: Icons.battery_charging_full_rounded,
              title: 'Segundo Plano sem Restrições (Bateria)',
              description:
                  'Evita que Redmi, Samsung ou Moto E7 encerrem a leitura de notificações com a tela desligada.',
              granted: _status.batteryOptimizationIgnored,
              buttonLabel: 'Liberar Segundo Plano',
              grantedLabel: 'Segundo Plano Liberado',
              onPressed: PermissionsBridge.openBatterySettings,
            ),
            const SizedBox(height: 8),
            FilledButton.icon(
              onPressed: _finishing ? null : _finish,
              icon: Icon(
                allOk ? Icons.check_circle_rounded : Icons.arrow_forward_rounded,
              ),
              label: Text(_finishing ? 'Carregando...' : continueLabel),
            ),
            if (!widget.isRevisit && !allOk) ...[
              const SizedBox(height: 10),
              Text(
                'Você também pode liberar ou alterar estas permissões depois em Mais → Configurações.',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 12,
                  color: scheme.onSurfaceVariant,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
