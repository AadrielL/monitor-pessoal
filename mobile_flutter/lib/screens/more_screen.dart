import 'package:flutter/material.dart';

import '../services/api_client.dart';
import 'agents_screen.dart';
import 'chat_screen.dart';
import 'goals_screen.dart';
import 'interests_screen.dart';
import 'profile_screen.dart';
import 'security_audit_screen.dart';
import 'settings_screen.dart';

class MoreScreen extends StatelessWidget {
  final ApiClient api;
  final Map<String, dynamic> currentUser;
  final String scope;
  final ThemeMode themeMode;
  final String paletteMode;
  final Future<void> Function(ThemeMode mode) onThemeChanged;
  final Future<void> Function(String mode)? onPaletteChanged;
  final Future<void> Function(String newUrl) onServerUrlChanged;
  final Future<void> Function(Map<String, dynamic> updated) onUserUpdated;
  final VoidCallback onOpenOnboarding;
  final VoidCallback onOpenVoice;
  final Future<void> Function() onLogout;

  const MoreScreen({
    super.key,
    required this.api,
    required this.currentUser,
    required this.scope,
    required this.themeMode,
    this.paletteMode = 'auto',
    required this.onThemeChanged,
    this.onPaletteChanged,
    required this.onServerUrlChanged,
    required this.onUserUpdated,
    required this.onOpenOnboarding,
    required this.onOpenVoice,
    required this.onLogout,
  });

  @override
  Widget build(BuildContext context) {
    final nick = (currentUser['nickname'] ?? 'Adriel').toString();
    return Scaffold(
      appBar: AppBar(title: const Text('Mais Recursos')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 88),
        children: [
          Card(
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFF581C87),
                child: Icon(Icons.flag_outlined, color: Color(0xFFE9D5FF)),
              ),
              title: const Text('Objetivos & Sonhos'),
              subtitle: const Text('Metas pessoais e do casal com aportes e sugestões'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => GoalsScreen(api: api, defaultScope: scope),
                ),
              ),
            ),
          ),
          Card(
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFF0F766E),
                child: Icon(Icons.mic, color: Color(0xFF99F6E4)),
              ),
              title: const Text('Assistente de Voz'),
              subtitle: const Text('Falar comandos, lançar gastos e navegar no app'),
              trailing: const Icon(Icons.chevron_right),
              onTap: onOpenVoice,
            ),
          ),
          Card(
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFF064E3B),
                child: Icon(Icons.explore, color: Color(0xFF6EE7B7)),
              ),
              title: const Text('Programações & Tech'),
              subtitle: const Text('Eventos, RSS e sites monitorados por palavras-chave'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => InterestsScreen(api: api)),
              ),
            ),
          ),
          Card(
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFF1E3A8A),
                child: Icon(Icons.auto_awesome, color: Color(0xFF93C5FD)),
              ),
              title: const Text('Chat com Assistente IA'),
              subtitle: const Text('Pergunte sobre finanças, WhatsApp, e-mails e agenda'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => ChatScreen(api: api, scope: scope)),
              ),
            ),
          ),
          Card(
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFF3B0764),
                child: Icon(Icons.smart_toy_outlined, color: Color(0xFFD8B4FE)),
              ),
              title: const Text('Meus Agentes'),
              subtitle: const Text('Executar agentes individualmente e ver histórico'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => AgentsScreen(api: api)),
              ),
            ),
          ),
          Card(
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFF831843),
                child: Icon(Icons.person_outline, color: Color(0xFFFBCFE8)),
              ),
              title: Text('Perfil & Biometria ($nick)'),
              subtitle: const Text('Trabalho, estudos, rotina e desbloqueio facial/digital'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => ProfileScreen(
                    api: api,
                    currentUser: currentUser,
                    onUserUpdated: onUserUpdated,
                    onOpenOnboarding: () {
                      Navigator.of(context).pop();
                      onOpenOnboarding();
                    },
                  ),
                ),
              ),
            ),
          ),
          Card(
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFF0F766E),
                child: Icon(Icons.shield_outlined, color: Color(0xFFCCFBF1)),
              ),
              title: const Text('Segurança, Auditoria & Evolução IA'),
              subtitle: const Text('Logs de acesso, alertas de invasão e perfil evolutivo'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => SecurityAuditScreen(api: api)),
              ),
            ),
          ),
          Card(
            child: ListTile(
              leading: const CircleAvatar(
                backgroundColor: Color(0xFF334155),
                child: Icon(Icons.settings_outlined, color: Colors.white),
              ),
              title: const Text('Configurações, Cores, WhatsApp & Nubank'),
              subtitle: const Text('Paleta 5 cores suaves, notificações, IA híbrida e PIN'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SettingsScreen(
                    api: api,
                    currentUser: currentUser,
                    themeMode: themeMode,
                    paletteMode: paletteMode,
                    onThemeChanged: onThemeChanged,
                    onPaletteChanged: onPaletteChanged,
                    onServerUrlChanged: onServerUrlChanged,
                    onLogout: onLogout,
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
