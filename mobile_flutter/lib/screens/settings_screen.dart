import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/api_client.dart';
import '../services/notification_bridge.dart';
import '../widgets/common_widgets.dart';

class SettingsScreen extends StatefulWidget {
  final ApiClient api;
  final ThemeMode themeMode;
  final Future<void> Function(ThemeMode mode) onThemeChanged;
  final Future<void> Function(String newUrl) onServerUrlChanged;
  final Future<void> Function() onLogout;

  const SettingsScreen({
    super.key,
    required this.api,
    required this.themeMode,
    required this.onThemeChanged,
    required this.onServerUrlChanged,
    required this.onLogout,
  });

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> with WidgetsBindingObserver {
  NotificationListenerStatus _waStatus = NotificationListenerStatus.empty();
  Map<String, dynamic>? _sysStatus;
  final TextEditingController _webhookTokenCtrl = TextEditingController();
  late final TextEditingController _serverUrlCtrl;
  bool _waEnabled = false;
  String _aiMode = 'hybrid';
  String _ollamaModel = 'qwen2.5:3b';
  bool _loading = true;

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
      _waStatus = st;
      _waEnabled = st.enabled;
    });
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final prefs = await SharedPreferences.getInstance();
      _webhookTokenCtrl.text = prefs.getString('webhook_token') ?? '';
      await _refreshAndroidListener();
      final sys = await widget.api.getSystemStatus();
      final ai = (sys['ai'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      if (!mounted) return;
      setState(() {
        _sysStatus = sys;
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

  Future<void> _saveWhatsAppListener() async {
    final token = _webhookTokenCtrl.text.trim();
    if (_waEnabled && token.isEmpty) {
      showSnack(context, 'Informe o WEBHOOK_TOKEN do arquivo .env do PC.', isError: true);
      return;
    }
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('webhook_token', token);
    await NotificationBridge.saveConfig(
      serverUrl: widget.api.cleanBaseUrl,
      webhookToken: token,
      enabled: _waEnabled,
    );
    await _refreshAndroidListener();
    if (!mounted) return;
    showSnack(context, 'Configuração do leitor de WhatsApp salva no Android!');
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
                              'WhatsApp Nativo (Android)',
                              style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                            ),
                            TagBadge(
                              text: _waStatus.hasPermission ? 'PERMITIDO' : 'PENDENTE',
                              color: _waStatus.hasPermission
                                  ? const Color(0xFF10B981)
                                  : const Color(0xFFF59E0B),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        const Text(
                          'Lê notificações do WhatsApp direto no celular e envia ao PC sem precisar de MacroDroid.',
                          style: TextStyle(fontSize: 12.5),
                        ),
                        const SizedBox(height: 10),
                        OutlinedButton.icon(
                          onPressed: () async {
                            await NotificationBridge.openPermissionSettings();
                          },
                          icon: const Icon(Icons.notifications_active_outlined),
                          label: const Text('Abrir Permissão de Notificações'),
                        ),
                        SwitchListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('Encaminhar notificações ao PC'),
                          value: _waEnabled,
                          onChanged: (v) => setState(() => _waEnabled = v),
                        ),
                        TextField(
                          controller: _webhookTokenCtrl,
                          obscureText: true,
                          decoration: const InputDecoration(
                            labelText: 'WEBHOOK_TOKEN (do backend/.env)',
                            border: OutlineInputBorder(),
                          ),
                        ),
                        const SizedBox(height: 10),
                        FilledButton(
                          onPressed: _saveWhatsAppListener,
                          child: const Text('Salvar Captura WhatsApp'),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          'Enviadas: ${_waStatus.forwardedCount}'
                          '${_waStatus.lastError.isNotEmpty ? ' · Último erro: ${_waStatus.lastError}' : ''}',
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
                        OutlinedButton.icon(
                          onPressed: _changePinDialog,
                          icon: const Icon(Icons.pin_outlined),
                          label: const Text('Trocar PIN de Acesso'),
                        ),
                        const SizedBox(height: 8),
                        TextButton.icon(
                          onPressed: widget.onLogout,
                          icon: const Icon(Icons.logout, color: Color(0xFFEF4444)),
                          label: const Text('Sair da Conta', style: TextStyle(color: Color(0xFFEF4444))),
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
