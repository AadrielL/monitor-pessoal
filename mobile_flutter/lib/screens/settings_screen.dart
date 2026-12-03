import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/api_client.dart';
import '../services/notification_bridge.dart';
import '../services/update_service.dart';
import '../services/voice_bridge.dart';
import '../theme/app_theme.dart';
import '../version.dart';
import '../widgets/common_widgets.dart';
import '../widgets/update_banner.dart';
import 'permissions_setup_screen.dart';

class SettingsScreen extends StatefulWidget {
  final ApiClient api;
  final Map<String, dynamic> currentUser;
  final ThemeMode themeMode;
  final String paletteMode;
  final Future<void> Function(ThemeMode mode) onThemeChanged;
  final Future<void> Function(String mode)? onPaletteChanged;
  final Future<void> Function(String newUrl) onServerUrlChanged;
  final Future<void> Function() onLogout;

  const SettingsScreen({
    super.key,
    required this.api,
    required this.currentUser,
    required this.themeMode,
    this.paletteMode = 'auto',
    required this.onThemeChanged,
    this.onPaletteChanged,
    required this.onServerUrlChanged,
    required this.onLogout,
  });

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> with WidgetsBindingObserver {
  NotificationListenerStatus _listenerStatus = NotificationListenerStatus.empty();
  Map<String, dynamic>? _sysStatus;
  final TextEditingController _webhookTokenCtrl = TextEditingController();
  late final TextEditingController _serverUrlCtrl;
  bool _waEnabled = false;
  bool _bankEnabled = false;
  String _bankScope = 'personal';
  String _aiMode = 'hybrid';
  String _ollamaModel = 'qwen2.5:3b';
  bool _loading = true;
  bool _checkingUpdates = false;
  bool _quickVoiceNotif = false;
  UpdateCheckResult? _lastUpdateCheck;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _serverUrlCtrl = TextEditingController(text: widget.api.cleanBaseUrl);
    _load();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _webhookTokenCtrl.dispose();
    _serverUrlCtrl.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _refreshAndroidListener();
    }
  }

  Future<void> _refreshAndroidListener() async {
    final st = await NotificationBridge.getStatus();
    if (!mounted) return;
    setState(() {
      _listenerStatus = st;
      _waEnabled = st.enabled;
      _bankEnabled = st.bankEnabled;
      _bankScope = st.defaultBankScope == 'couple' ? 'couple' : 'personal';
    });
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final prefs = await SharedPreferences.getInstance();
      _webhookTokenCtrl.text = prefs.getString('webhook_token') ?? '';
      await _refreshAndroidListener();
      final sys = await widget.api.getSystemStatus();
      final serverWebhook = (sys['webhook_token'] ?? '').toString().trim();
      final qNotif = await VoiceBridge.isQuickNotificationEnabled();
      if (_webhookTokenCtrl.text.trim().isEmpty && serverWebhook.isNotEmpty) {
        _webhookTokenCtrl.text = serverWebhook;
        await prefs.setString('webhook_token', serverWebhook);
      }
      final ai = (sys['ai'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      if (!mounted) return;
      setState(() {
        _sysStatus = sys;
        _quickVoiceNotif = qNotif;
        _aiMode = (ai['ai_mode'] ?? 'hybrid').toString();
        _ollamaModel = (ai['ollama_model'] ?? 'qwen2.5:3b').toString();
      });
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _saveListenersConfig() async {
    final token = _webhookTokenCtrl.text.trim();
    if ((_waEnabled || _bankEnabled) && token.isEmpty) {
      showSnack(context, 'Informe o WEBHOOK_TOKEN do arquivo .env do PC.', isError: true);
      return;
    }
    final userSlug = (widget.currentUser['slug'] ?? 'adriel').toString();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('webhook_token', token);
    await prefs.setBool('notif_user_customized', true);
    await NotificationBridge.saveConfig(
      serverUrl: widget.api.cleanBaseUrl,
      webhookToken: token,
      enabled: _waEnabled,
      bankEnabled: _bankEnabled,
      defaultBankScope: _bankScope,
      userSlug: userSlug,
    );
    await _refreshAndroidListener();
    if (!mounted) return;
    showSnack(context, 'Configuração de notificações salva para $userSlug!');
  }

  Future<void> _saveAiSettings() async {
    try {
      await widget.api.updateSystemSettings({
        'ai_mode': _aiMode,
        'ollama_model': _ollamaModel,
      });
      if (!mounted) return;
      showSnack(context, 'Motor de IA atualizado no servidor!');
      await _load();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    }
  }

  Future<void> _checkUpdatesNow() async {
    setState(() => _checkingUpdates = true);
    try {
      final res = await UpdateService.checkForUpdates(widget.api, force: true);
      if (!mounted) return;
      if (res == null) {
        showSnack(
          context,
          'Não foi possível verificar atualizações agora (sem internet).',
          isError: true,
        );
        return;
      }
      setState(() => _lastUpdateCheck = res);
      if (res.appUpdateAvailable) {
        await showUpdateDialog(context, res);
      } else if (res.serverUpdateAvailable) {
        showSnack(
          context,
          'App atualizado (v$kAppVersion), mas o servidor tem v${res.latestVersion} disponível!',
        );
      } else {
        showSnack(context, 'Você já está na versão mais recente (v$kAppVersion)!');
      }
    } finally {
      if (mounted) setState(() => _checkingUpdates = false);
    }
  }

  Future<void> _changePinDialog() async {
    final curCtrl = TextEditingController();
    final newCtrl = TextEditingController();
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Alterar PIN'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: curCtrl,
              keyboardType: TextInputType.number,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'PIN Atual', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: newCtrl,
              keyboardType: TextInputType.number,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Novo PIN (mín. 4)', border: OutlineInputBorder()),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancelar')),
          FilledButton(
            onPressed: () async {
              try {
                await widget.api.changePin(curCtrl.text.trim(), newCtrl.text.trim());
                if (ctx.mounted) Navigator.pop(ctx);
                if (mounted) showSnack(context, 'PIN alterado com sucesso!');
              } catch (e) {
                if (ctx.mounted) showSnack(ctx, e.toString(), isError: true);
              }
            },
            child: const Text('Salvar PIN'),
          ),
        ],
      ),
    );
    curCtrl.dispose();
    newCtrl.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final ai = (_sysStatus?['ai'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final ollamaOnline = ai['ollama_online'] == true;
    final geminiOk = ai['gemini_configured'] == true;
    final imapOk = _sysStatus?['imap_configured'] == true;
    final modelsRaw = (ai['ollama_models'] as List<dynamic>?) ?? <dynamic>[];
    final models = modelsRaw.map((e) => e.toString()).toList();
    if (!models.contains(_ollamaModel)) {
      models.insert(0, _ollamaModel);
    }

    final nick = (widget.currentUser['nickname'] ?? 'Adriel').toString();

    return Scaffold(
      appBar: AppBar(title: const Text('Configurações')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 10, 16, 40),
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            const Text(
                              'Notificações Android',
                              style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                            ),
                            TagBadge(
                              text: _listenerStatus.hasPermission ? 'PERMITIDO' : 'PENDENTE',
                              color: _listenerStatus.hasPermission
                                  ? const Color(0xFF10B981)
                                  : const Color(0xFFF59E0B),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Vinculado ao perfil $nick. Lê notificações de WhatsApp e Bancos (Nubank, Inter, Mercado Pago, etc.) direto do celular.',
                          style: const TextStyle(fontSize: 12.5),
                        ),
                        const SizedBox(height: 10),
                        OutlinedButton.icon(
                          onPressed: () async {
                            await NotificationBridge.openPermissionSettings();
                          },
                          icon: const Icon(Icons.notifications_active_outlined),
                          label: const Text('Abrir Permissão de Notificações'),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: () async {
                            await Navigator.of(context).push(
                              MaterialPageRoute<void>(
                                builder: (ctx) => PermissionsSetupScreen(
                                  autoRequestMicrophone: false,
                                  isRevisit: true,
                                  onFinished: () async {
                                    if (ctx.mounted && Navigator.of(ctx).canPop()) {
                                      Navigator.of(ctx).pop();
                                    }
                                  },
                                ),
                              ),
                            );
                            await _refreshAndroidListener();
                          },
                          icon: const Icon(Icons.verified_user_outlined),
                          label: const Text('Assistente de Permissões do Celular'),
                        ),
                        SwitchListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('Capturar WhatsApp'),
                          value: _waEnabled,
                          onChanged: (v) => setState(() => _waEnabled = v),
                        ),
                        SwitchListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('Contabilizar Nubank / Bancos'),
                          subtitle: const Text('Lança compras e Pix recebidos direto das notificações'),
                          value: _bankEnabled,
                          onChanged: (v) => setState(() => _bankEnabled = v),
                        ),
                        if (_bankEnabled) ...[
                          const Text('Lançamentos automáticos do banco vão para:', style: TextStyle(fontSize: 12.5)),
                          const SizedBox(height: 6),
                          SegmentedButton<String>(
                            segments: const [
                              ButtonSegment(value: 'personal', label: Text('Meu Espaço')),
                              ButtonSegment(value: 'couple', label: Text('Modo Casal')),
                            ],
                            selected: <String>{_bankScope},
                            onSelectionChanged: (s) => setState(() => _bankScope = s.first),
                          ),
                          const SizedBox(height: 10),
                        ],
                        TextField(
                          controller: _webhookTokenCtrl,
                          obscureText: true,
                          decoration: const InputDecoration(
                            labelText: 'WEBHOOK_TOKEN (do backend/.env)',
                            helperText: 'Preenchido automaticamente após o login',
                            border: OutlineInputBorder(),
                          ),
                        ),
                        const SizedBox(height: 10),
                        FilledButton(
                          onPressed: _saveListenersConfig,
                          child: const Text('Salvar Captura de Notificações'),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          'WhatsApp: ${_listenerStatus.forwardedCount} · Bancos: ${_listenerStatus.bankForwardedCount}'
                          '${_listenerStatus.lastBankError.isNotEmpty ? ' · Erro Banco: ${_listenerStatus.lastBankError}' : ''}',
                          style: TextStyle(
                            fontSize: 11.5,
                            color: Theme.of(context).colorScheme.onSurfaceVariant,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Motor de IA Híbrida & Status do PC',
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 8,
                          runSpacing: 6,
                          children: [
                            TagBadge(
                              text: ollamaOnline ? 'Ollama Online' : 'Ollama Offline',
                              color: ollamaOnline ? const Color(0xFF10B981) : const Color(0xFFEF4444),
                            ),
                            TagBadge(
                              text: geminiOk ? 'Gemini Configurado' : 'Sem Chave Gemini',
                              color: geminiOk ? const Color(0xFF38BDF8) : const Color(0xFFF59E0B),
                            ),
                            TagBadge(
                              text: imapOk ? 'IMAP Ativo' : 'IMAP Pendente',
                              color: imapOk ? const Color(0xFF10B981) : const Color(0xFFF59E0B),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        DropdownButtonFormField<String>(
                          value: _aiMode,
                          decoration: const InputDecoration(
                            labelText: 'Modo de Roteamento IA',
                            border: OutlineInputBorder(),
                          ),
                          items: const [
                            DropdownMenuItem(value: 'hybrid', child: Text('Híbrido (Ollama privado + Gemini geral)')),
                            DropdownMenuItem(value: 'ollama_only', child: Text('Somente Ollama Local')),
                            DropdownMenuItem(value: 'gemini_only', child: Text('Preferir Gemini API')),
                          ],
                          onChanged: (v) {
                            if (v != null) setState(() => _aiMode = v);
                          },
                        ),
                        const SizedBox(height: 10),
                        DropdownButtonFormField<String>(
                          value: _ollamaModel,
                          decoration: const InputDecoration(
                            labelText: 'Modelo Ollama',
                            border: OutlineInputBorder(),
                          ),
                          items: models
                              .map((m) => DropdownMenuItem(value: m, child: Text(m)))
                              .toList(),
                          onChanged: (v) {
                            if (v != null) setState(() => _ollamaModel = v);
                          },
                        ),
                        const SizedBox(height: 10),
                        FilledButton(
                          onPressed: _saveAiSettings,
                          child: const Text('Aplicar Modo de IA'),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const Text(
                          'Servidor, Aparência & Acesso',
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 10),
                        TextField(
                          controller: _serverUrlCtrl,
                          decoration: const InputDecoration(
                            labelText: 'URL do Servidor',
                            border: OutlineInputBorder(),
                          ),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton(
                          onPressed: () async {
                            await widget.onServerUrlChanged(_serverUrlCtrl.text.trim());
                            if (!mounted) return;
                            showSnack(context, 'URL do servidor atualizada!');
                          },
                          child: const Text('Atualizar Endereço do Servidor'),
                        ),
                        SwitchListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('Tema Escuro'),
                          value: widget.themeMode == ThemeMode.dark,
                          onChanged: (dark) => widget.onThemeChanged(dark ? ThemeMode.dark : ThemeMode.light),
                        ),
                        SwitchListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('Atalho de Voz na Barra de Notificações'),
                          subtitle: const Text(
                            'Mantém botão silencioso fora do app para abrir já ouvindo em 1 toque (microfone desliga ao minimizar).',
                            style: TextStyle(fontSize: 12),
                          ),
                          value: _quickVoiceNotif,
                          onChanged: (val) async {
                            await VoiceBridge.setQuickNotificationEnabled(val);
                            if (mounted) setState(() => _quickVoiceNotif = val);
                          },
                        ),
                        if (widget.onPaletteChanged != null) ...[
                          const SizedBox(height: 6),
                          const Text(
                            'Paleta de Cores Suaves (Azul, Coral, Verde, Rosa & Branco Pérola)',
                            style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                          ),
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 6,
                            runSpacing: 6,
                            children: paletteChoices
                                .map(
                                  (c) => ChoiceChip(
                                    avatar: CircleAvatar(backgroundColor: c.dotColor, radius: 7),
                                    label: Text(c.label, style: const TextStyle(fontSize: 11.5)),
                                    selected: widget.paletteMode == c.key,
                                    onSelected: (_) => widget.onPaletteChanged?.call(c.key),
                                  ),
                                )
                                .toList(),
                          ),
                          const SizedBox(height: 10),
                        ],
                        OutlinedButton.icon(
                          onPressed: _changePinDialog,
                          icon: const Icon(Icons.pin_outlined),
                          label: const Text('Trocar PIN de Acesso'),
                        ),
                        const SizedBox(height: 8),
                        TextButton.icon(
                          onPressed: widget.onLogout,
                          icon: const Icon(Icons.logout, color: Color(0xFFEF4444)),
                          label: const Text('Trocar Perfil / Sair', style: TextStyle(color: Color(0xFFEF4444))),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const Text(
                          'Versão & Atualizações',
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'App instalado: v$kAppVersion · Servidor: v${_sysStatus?['version'] ?? '...'}',
                          style: const TextStyle(fontSize: 13),
                        ),
                        if (_lastUpdateCheck != null) ...[
                          const SizedBox(height: 4),
                          Text(
                            _lastUpdateCheck!.appUpdateAvailable
                                ? 'Nova versão disponível: v${_lastUpdateCheck!.latestVersion} (${_lastUpdateCheck!.recommendedApkName})'
                                : 'Última Release no GitHub: v${_lastUpdateCheck!.latestVersion} (atualizado)',
                            style: TextStyle(
                              fontSize: 12,
                              color: _lastUpdateCheck!.appUpdateAvailable
                                  ? const Color(0xFF10B981)
                                  : Theme.of(context).colorScheme.onSurfaceVariant,
                            ),
                          ),
                        ],
                        const SizedBox(height: 10),
                        OutlinedButton.icon(
                          onPressed: _checkingUpdates ? null : _checkUpdatesNow,
                          icon: _checkingUpdates
                              ? const SizedBox(
                                  width: 16,
                                  height: 16,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : const Icon(Icons.system_update_outlined),
                          label: Text(
                            _checkingUpdates
                                ? 'Verificando...'
                                : 'Verificar Atualizações Agora',
                          ),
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
