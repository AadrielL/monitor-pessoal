import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/api_client.dart';
import '../services/biometric_bridge.dart';
import '../widgets/common_widgets.dart';

class LoginScreen extends StatefulWidget {
  final ApiClient api;
  final String initialUrl;
  final bool skipNetworkBoot;
  final Future<void> Function(String url, String token, Map<String, dynamic> user) onAuthenticated;

  const LoginScreen({
    super.key,
    required this.api,
    required this.initialUrl,
    this.skipNetworkBoot = false,
    required this.onAuthenticated,
  });

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  late final TextEditingController _urlCtrl;
  final TextEditingController _pinCtrl = TextEditingController();
  bool _testing = false;
  bool _submitting = false;
  bool _bioAvailable = false;
  bool _bioReadyForSelected = false;
  String? _statusMsg;
  bool _statusOk = false;

  List<Map<String, dynamic>> _profiles = <Map<String, dynamic>>[
    {'id': 1, 'slug': 'adriel', 'full_name': 'Adriel Morais', 'nickname': 'Adriel', 'role': 'admin'},
    {'id': 2, 'slug': 'ludmylla', 'full_name': 'Ludmylla Teixeira', 'nickname': 'Ludmylla', 'role': 'partner'},
  ];
  String _selectedSlug = 'adriel';

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(
      text: widget.initialUrl.isNotEmpty
          ? widget.initialUrl
          : 'http://192.168.0.10:8765',
    );
    if (!widget.skipNetworkBoot) {
      _initExtras();
    }
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _pinCtrl.dispose();
    super.dispose();
  }

  Future<void> _initExtras() async {
    final prefs = await SharedPreferences.getInstance();
    final lastSlug = prefs.getString('last_profile_slug');
    if (lastSlug != null && lastSlug.isNotEmpty) {
      _selectedSlug = lastSlug;
    }
    final bioOk = await BiometricBridge.isAvailable();
    if (!mounted) return;
    setState(() => _bioAvailable = bioOk);
    await _refreshBioForSelected();
    await _fetchProfiles();
  }

  Future<void> _refreshBioForSelected() async {
    final prefs = await SharedPreferences.getInstance();
    final enabled = prefs.getBool('bio_enabled_$_selectedSlug') ?? false;
    final tok = prefs.getString('bio_token_$_selectedSlug') ?? '';
    if (!mounted) return;
    setState(() => _bioReadyForSelected = _bioAvailable && enabled && tok.isNotEmpty);
  }

  Future<void> _fetchProfiles() async {
    final url = _urlCtrl.text.trim();
    if (url.isEmpty) return;
    try {
      widget.api.baseUrl = url;
      final res = await widget.api.getProfiles();
      final items = (res['items'] as List<dynamic>?) ?? <dynamic>[];
      if (!mounted || items.isEmpty) return;
      setState(() {
        _profiles = items.map((e) => Map<String, dynamic>.from(e as Map)).toList();
        if (!_profiles.any((p) => p['slug'] == _selectedSlug)) {
          _selectedSlug = _profiles.first['slug'].toString();
        }
      });
      await _refreshBioForSelected();
    } catch (_) {
      // Usa perfis padrão se o servidor ainda não estiver acessível
    }
  }

  Future<void> _testConnection() async {
    final url = _urlCtrl.text.trim();
    if (url.isEmpty) {
      showSnack(context, 'Informe o endereço do servidor.', isError: true);
      return;
    }
    setState(() {
      _testing = true;
      _statusMsg = null;
    });
    try {
      widget.api.baseUrl = url;
      final health = await widget.api.checkHealth();
      if (!mounted) return;
      final ok = health['ok'] == true;
      setState(() {
        _statusOk = ok;
        _statusMsg = ok
            ? 'PC conectado (v${health['version'] ?? ''})!'
            : 'Servidor respondeu de forma inesperada.';
      });
      if (ok) await _fetchProfiles();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _statusOk = false;
        _statusMsg = e.toString();
      });
    } finally {
      if (mounted) setState(() => _testing = false);
    }
  }

  Future<void> _submitPin() async {
    final url = _urlCtrl.text.trim();
    final pin = _pinCtrl.text.trim();
    if (url.isEmpty || pin.isEmpty) {
      showSnack(context, 'Preencha o endereço do servidor e o PIN.', isError: true);
      return;
    }
    setState(() => _submitting = true);
    try {
      widget.api.baseUrl = url;
      final res = await widget.api.login(pin, userSlug: _selectedSlug);
      final token = res['token']?.toString() ?? '';
      final user = Map<String, dynamic>.from((res['user'] as Map?) ?? <String, dynamic>{});
      if (token.isEmpty) {
        throw const ApiException('Token não retornado pelo servidor.');
      }
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('last_profile_slug', _selectedSlug);
      if (prefs.getBool('bio_enabled_$_selectedSlug') == true) {
        await prefs.setString('bio_token_$_selectedSlug', token);
      }
      await widget.onAuthenticated(widget.api.cleanBaseUrl, token, user);
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _submitBiometric() async {
    final prefs = await SharedPreferences.getInstance();
    final savedTok = prefs.getString('bio_token_$_selectedSlug') ?? '';
    if (savedTok.isEmpty) return;

    final selectedProfile = _profiles.firstWhere(
      (p) => p['slug'] == _selectedSlug,
      orElse: () => {'nickname': _selectedSlug},
    );
    final nick = (selectedProfile['nickname'] ?? _selectedSlug).toString();
    final verified = await BiometricBridge.authenticate(
      title: 'Olá, $nick!',
      subtitle: 'Use seu rosto ou digital para entrar',
    );
    if (!verified || !mounted) return;

    setState(() => _submitting = true);
    try {
      widget.api.baseUrl = _urlCtrl.text.trim();
      widget.api.token = savedTok;
      final me = await widget.api.getMe();
      if (me['authenticated'] == true && me['user'] is Map) {
        await prefs.setString('last_profile_slug', _selectedSlug);
        await widget.onAuthenticated(
          widget.api.cleanBaseUrl,
          savedTok,
          Map<String, dynamic>.from(me['user'] as Map),
        );
      } else {
        if (!mounted) return;
        showSnack(context, 'Sessão biométrica expirou. Digite seu PIN para renovar.', isError: true);
      }
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _createProfileDialog() async {
    final nameCtrl = TextEditingController();
    final nickCtrl = TextEditingController();
    final pinCtrl = TextEditingController();
    String scope = 'couple';

    final created = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlgState) => AlertDialog(
          title: const Text('Novo Perfil'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Nome completo', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: nickCtrl,
                  decoration: const InputDecoration(labelText: 'Como prefere ser chamado', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: pinCtrl,
                  keyboardType: TextInputType.number,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'PIN (mín. 4 dígitos)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                DropdownButtonFormField<String>(
                  value: scope,
                  decoration: const InputDecoration(labelText: 'Modo inicial', border: OutlineInputBorder()),
                  items: const [
                    DropdownMenuItem(value: 'couple', child: Text('Em conjunto (Casal)')),
                    DropdownMenuItem(value: 'personal', child: Text('Individual (Separado)')),
                  ],
                  onChanged: (v) {
                    if (v != null) setDlgState(() => scope = v);
                  },
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancelar')),
            FilledButton(
              onPressed: () async {
                if (nameCtrl.text.trim().length < 2 || pinCtrl.text.trim().length < 4) return;
                try {
                  widget.api.baseUrl = _urlCtrl.text.trim();
                  final res = await widget.api.registerProfile({
                    'full_name': nameCtrl.text.trim(),
                    'nickname': nickCtrl.text.trim().isNotEmpty ? nickCtrl.text.trim() : null,
                    'pin': pinCtrl.text.trim(),
                    'default_scope': scope,
                  });
                  if (ctx.mounted) Navigator.pop(ctx, res['user'] as Map<String, dynamic>?);
                } catch (e) {
                  if (ctx.mounted) showSnack(ctx, e.toString(), isError: true);
                }
              },
              child: const Text('Criar'),
            ),
          ],
        ),
      ),
    );
    nameCtrl.dispose();
    nickCtrl.dispose();
    pinCtrl.dispose();

    if (created != null) {
      await _fetchProfiles();
      if (!mounted) return;
      setState(() => _selectedSlug = created['slug'].toString());
      await _refreshBioForSelected();
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Icon(Icons.shield_moon_rounded, size: 52, color: scheme.primary),
                  const SizedBox(height: 10),
                  const Text(
                    'Monitor Pessoal',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Olá! Quem vai usar agora?',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 14),
                  ),
                  const SizedBox(height: 14),
                  Wrap(
                    alignment: WrapAlignment.center,
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      ..._profiles.map((p) {
                        final slug = p['slug'].toString();
                        final nick = (p['nickname'] ?? slug).toString();
                        return ChoiceChip(
                          avatar: const Icon(Icons.person, size: 16),
                          label: Text(nick),
                          selected: _selectedSlug == slug,
                          onSelected: (_) async {
                            setState(() => _selectedSlug = slug);
                            await _refreshBioForSelected();
                          },
                        );
                      }),
                      ActionChip(
                        avatar: const Icon(Icons.person_add_alt_1, size: 16),
                        label: const Text('Novo'),
                        onPressed: _createProfileDialog,
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          TextField(
                            controller: _urlCtrl,
                            keyboardType: TextInputType.url,
                            decoration: const InputDecoration(
                              labelText: 'URL do Servidor',
                              hintText: 'http://192.168.0.10:8765 ou https://seu-dominio',
                              prefixIcon: Icon(Icons.dns_outlined),
                              border: OutlineInputBorder(),
                            ),
                          ),
                          const SizedBox(height: 10),
                          OutlinedButton.icon(
                            onPressed: _testing ? null : _testConnection,
                            icon: _testing
                                ? const SizedBox(
                                    width: 16,
                                    height: 16,
                                    child: CircularProgressIndicator(strokeWidth: 2),
                                  )
                                : const Icon(Icons.wifi_tethering),
                            label: const Text('Testar Conexão'),
                          ),
                          if (_statusMsg != null) ...[
                            const SizedBox(height: 8),
                            Text(
                              _statusMsg!,
                              style: TextStyle(
                                fontSize: 12,
                                color: _statusOk
                                    ? const Color(0xFF10B981)
                                    : const Color(0xFFEF4444),
                              ),
                            ),
                          ],
                          const SizedBox(height: 16),
                          TextField(
                            controller: _pinCtrl,
                            keyboardType: TextInputType.number,
                            obscureText: true,
                            onSubmitted: (_) => _submitPin(),
                            decoration: const InputDecoration(
                              labelText: 'PIN de Acesso',
                              hintText: 'Padrão inicial: 1234',
                              prefixIcon: Icon(Icons.lock_outline),
                              border: OutlineInputBorder(),
                            ),
                          ),
                          const SizedBox(height: 14),
                          FilledButton.icon(
                            onPressed: _submitting ? null : _submitPin,
                            icon: _submitting
                                ? const SizedBox(
                                    width: 16,
                                    height: 16,
                                    child: CircularProgressIndicator(strokeWidth: 2),
                                  )
                                : const Icon(Icons.login),
                            label: const Text('Entrar'),
                          ),
                          if (_bioReadyForSelected) ...[
                            const SizedBox(height: 10),
                            OutlinedButton.icon(
                              onPressed: _submitting ? null : _submitBiometric,
                              icon: const Icon(Icons.fingerprint),
                              label: const Text('Entrar com Digital / Rosto'),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
