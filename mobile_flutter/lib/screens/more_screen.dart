import 'package:flutter/material.dart';

import '../services/api_client.dart';
import 'agents_screen.dart';
import 'chat_screen.dart';
import 'interests_screen.dart';
import 'settings_screen.dart';

class MoreScreen extends StatelessWidget {
  final ApiClient api;
  final ThemeMode themeMode;
  final Future<void> Function(ThemeMode mode) onThemeChanged;
  final Future<void> Function(String newUrl) onServerUrlChanged;
  final Future<void> Function() onLogout;

  const MoreScreen({
    super.key,
    required this.api,
    required this.themeMode,
    required this.onThemeChanged,
    required this.onServerUrlChanged,
    required this.onLogout,
  });

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mais Recursos')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 88),
        children: [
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
                MaterialPageRoute<void>(builder: (_) => ChatScreen(api: api)),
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
                backgroundColor: Color(0xFF334155),
                child: Icon(Icons.settings_outlined, color: Colors.white),
              ),
              title: const Text('Configurações & WhatsApp Nativo'),
              subtitle: const Text('Permissão de notificações, IA híbrida, servidor e PIN'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SettingsScreen(
                    api: api,
                    themeMode: themeMode,
                    onThemeChanged: onThemeChanged,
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
