import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/api_client.dart';
import '../services/biometric_bridge.dart';
import '../widgets/common_widgets.dart';

class ProfileScreen extends StatefulWidget {
  final ApiClient api;
  final Map<String, dynamic> currentUser;
  final Future<void> Function(Map<String, dynamic> updated) onUserUpdated;
  final VoidCallback onOpenOnboarding;

  const ProfileScreen({
    super.key,
    required this.api,
    required this.currentUser,
    required this.onUserUpdated,
    required this.onOpenOnboarding,
  });

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  late final TextEditingController _nameCtrl;
  late final TextEditingController _nickCtrl;
  late final TextEditingController _occCtrl;
  late final TextEditingController _courseCtrl;
  late final TextEditingController _routineCtrl;
  late final TextEditingController _fixedCtrl;
  bool _isStudent = false;
  bool _sharePartner = true;
  bool _bioAvailable = false;
  bool _bioEnabled = false;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final u = widget.currentUser;
    _nameCtrl = TextEditingController(text: (u['full_name'] ?? '').toString());
    _nickCtrl = TextEditingController(text: (u['nickname'] ?? '').toString());
    _occCtrl = TextEditingController(text: (u['occupation'] ?? '').toString());
    _courseCtrl = TextEditingController(text: (u['study_course'] ?? '').toString());
    _routineCtrl = TextEditingController(text: (u['daily_routine'] ?? '').toString());
    _fixedCtrl = TextEditingController(text: (u['fixed_expenses_summary'] ?? '').toString());
    _isStudent = (u['is_student'] ?? 0) == 1;
    _sharePartner = (u['share_finance_with_partner'] ?? 1) == 1;
    _loadBio();
  }

  Future<void> _loadBio() async {
    final avail = await BiometricBridge.isAvailable();
    final prefs = await SharedPreferences.getInstance();
    final slug = (widget.currentUser['slug'] ?? 'adriel').toString();
    final enabled = prefs.getBool('bio_enabled_$slug') ?? false;
    if (!mounted) return;
    setState(() {
      _bioAvailable = avail;
      _bioEnabled = enabled;
    });
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _nickCtrl.dispose();
    _occCtrl.dispose();
    _courseCtrl.dispose();
    _routineCtrl.dispose();
    _fixedCtrl.dispose();
    super.dispose();
  }

  Future<void> _toggleBiometric(bool value) async {
    final slug = (widget.currentUser['slug'] ?? 'adriel').toString();
    final prefs = await SharedPreferences.getInstance();
    if (value) {
      final ok = await BiometricBridge.authenticate(
        title: 'Ativar Desbloqueio Rápido',
        subtitle: 'Confirme com seu rosto ou digital',
      );
      if (!ok) return;
      final tok = widget.api.token ?? '';
      await prefs.setBool('bio_enabled_$slug', true);
      if (tok.isNotEmpty) {
        await prefs.setString('bio_token_$slug', tok);
      }
      if (!mounted) return;
      setState(() => _bioEnabled = true);
      showSnack(context, 'Biometria / Reconhecimento Facial ativado neste celular!');
    } else {
      await prefs.setBool('bio_enabled_$slug', false);
      await prefs.remove('bio_token_$slug');
      if (!mounted) return;
      setState(() => _bioEnabled = false);
      showSnack(context, 'Desbloqueio biométrico desativado.');
    }
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    try {
      final res = await widget.api.updateProfile({
        'full_name': _nameCtrl.text.trim(),
        'nickname': _nickCtrl.text.trim(),
        'occupation': _occCtrl.text.trim(),
        'is_student': _isStudent ? 1 : 0,
        'study_course': _courseCtrl.text.trim(),
        'daily_routine': _routineCtrl.text.trim(),
        'fixed_expenses_summary': _fixedCtrl.text.trim(),
        'share_finance_with_partner': _sharePartner ? 1 : 0,
      });
      final updated = Map<String, dynamic>.from((res['user'] as Map?) ?? widget.currentUser);
      await widget.onUserUpdated(updated);
      if (!mounted) return;
      showSnack(context, 'Perfil atualizado!');
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Meu Perfil & Rotina'),
        actions: [
          TextButton(
            onPressed: widget.onOpenOnboarding,
            child: const Text('Assistente'),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 40),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text('Dados Pessoais & Rotina', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _nameCtrl,
                    decoration: const InputDecoration(labelText: 'Nome completo', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _nickCtrl,
                    decoration: const InputDecoration(labelText: 'Apelido', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _occCtrl,
                    decoration: const InputDecoration(labelText: 'Trabalho / Profissão', border: OutlineInputBorder()),
                  ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Estuda atualmente'),
                    value: _isStudent,
                    onChanged: (v) => setState(() => _isStudent = v),
                  ),
                  if (_isStudent) ...[
                    TextField(
                      controller: _courseCtrl,
                      decoration: const InputDecoration(labelText: 'Curso', border: OutlineInputBorder()),
                    ),
                    const SizedBox(height: 10),
                  ],
                  TextField(
                    controller: _routineCtrl,
                    maxLines: 2,
                    decoration: const InputDecoration(labelText: 'Rotina essencial', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _fixedCtrl,
                    maxLines: 2,
                    decoration: const InputDecoration(labelText: 'Principais gastos fixos', border: OutlineInputBorder()),
                  ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Compartilhar finanças no Modo Casal'),
                    value: _sharePartner,
                    onChanged: (v) => setState(() => _sharePartner = v),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    onPressed: _saving ? null : _save,
                    child: Text(_saving ? 'Salvando...' : 'Salvar Perfil'),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 10),
          Card(
            child: SwitchListTile(
              title: const Text('Desbloqueio por Rosto / Digital'),
              subtitle: Text(
                _bioAvailable
                    ? 'Permite entrar rápido no app neste celular sem digitar PIN'
                    : 'Biometria indisponível ou não configurada neste aparelho',
              ),
              value: _bioEnabled,
              onChanged: _bioAvailable ? _toggleBiometric : null,
            ),
          ),
        ],
      ),
    );
  }
}
