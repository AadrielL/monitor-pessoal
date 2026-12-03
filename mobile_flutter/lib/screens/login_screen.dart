import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class LoginScreen extends StatefulWidget {
  final ApiClient api;
  final String initialUrl;
  final Future<void> Function(String url, String token) onAuthenticated;

  const LoginScreen({
    super.key,
    required this.api,
    required this.initialUrl,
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
  String? _statusMsg;
  bool _statusOk = false;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(
      text: widget.initialUrl.isNotEmpty
          ? widget.initialUrl
          : 'http://192.168.0.10:8765',
    );
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _pinCtrl.dispose();
    super.dispose();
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
      setState(() {
        _statusOk = health['ok'] == true;
        _statusMsg = _statusOk
            ? 'PC conectado (v${health['version'] ?? ''})!'
            : 'Servidor respondeu de forma inesperada.';
      });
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

  Future<void> _submit() async {
    final url = _urlCtrl.text.trim();
    final pin = _pinCtrl.text.trim();
    if (url.isEmpty || pin.isEmpty) {
      showSnack(context, 'Preencha o endereço do servidor e o PIN.', isError: true);
      return;
    }
    setState(() => _submitting = true);
    try {
      widget.api.baseUrl = url;
      final res = await widget.api.login(pin);
      final token = res['token']?.toString() ?? '';
      if (token.isEmpty) {
        throw const ApiException('Token não retornado pelo servidor.');
      }
      await widget.onAuthenticated(widget.api.cleanBaseUrl, token);
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _submitting = false);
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
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Icon(Icons.shield_moon_rounded, size: 56, color: scheme.primary),
                  const SizedBox(height: 12),
                  const Text(
                    'Monitor Pessoal',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Conecte ao servidor do seu PC (Wi-Fi de casa ou VPS Hostinger)',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 13),
                  ),
                  const SizedBox(height: 24),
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
                            onSubmitted: (_) => _submit(),
                            decoration: const InputDecoration(
                              labelText: 'PIN de Acesso',
                              hintText: 'Padrão inicial: 1234',
                              prefixIcon: Icon(Icons.lock_outline),
                              border: OutlineInputBorder(),
                            ),
                          ),
                          const SizedBox(height: 16),
                          FilledButton.icon(
                            onPressed: _submitting ? null : _submit,
                            icon: _submitting
                                ? const SizedBox(
                                    width: 16,
                                    height: 16,
                                    child: CircularProgressIndicator(strokeWidth: 2),
                                  )
                                : const Icon(Icons.login),
                            label: const Text('Entrar'),
                          ),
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
