import 'package:flutter/material.dart';

import '../services/api_client.dart';
import 'agenda_screen.dart';
import 'chat_screen.dart';
import 'dashboard_screen.dart';
import 'finance_screen.dart';
import 'inbox_screen.dart';
import 'more_screen.dart';

class HomeShell extends StatefulWidget {
  final ApiClient api;
  final ThemeMode themeMode;
  final Future<void> Function(ThemeMode mode) onThemeChanged;
  final Future<void> Function(String newUrl) onServerUrlChanged;
  final Future<void> Function() onLogout;

  const HomeShell({
    super.key,
    required this.api,
    required this.themeMode,
    required this.onThemeChanged,
    required this.onServerUrlChanged,
    required this.onLogout,
  });

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  void _goToTab(int tab) {
    setState(() => _index = tab);
  }

  void _openChat() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ChatScreen(api: widget.api),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final pages = <Widget>[
      DashboardScreen(api: widget.api, onNavigateTab: _goToTab),
      InboxScreen(api: widget.api),
      FinanceScreen(api: widget.api),
      AgendaScreen(api: widget.api),
      MoreScreen(
        api: widget.api,
        themeMode: widget.themeMode,
        onThemeChanged: widget.onThemeChanged,
        onServerUrlChanged: widget.onServerUrlChanged,
        onLogout: widget.onLogout,
      ),
    ];

    return Scaffold(
      body: IndexedStack(
        index: _index,
        children: pages,
      ),
      floatingActionButton: FloatingActionButton.small(
        onPressed: _openChat,
        tooltip: 'Conversar com IA',
        child: const Icon(Icons.auto_awesome),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: _goToTab,
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.dashboard_outlined),
            selectedIcon: Icon(Icons.dashboard),
            label: 'Hoje',
          ),
          NavigationDestination(
            icon: Icon(Icons.forum_outlined),
            selectedIcon: Icon(Icons.forum),
            label: 'Mensagens',
          ),
          NavigationDestination(
            icon: Icon(Icons.account_balance_wallet_outlined),
            selectedIcon: Icon(Icons.account_balance_wallet),
            label: 'Finanças',
          ),
          NavigationDestination(
            icon: Icon(Icons.checklist_outlined),
            selectedIcon: Icon(Icons.checklist),
            label: 'Agenda',
          ),
          NavigationDestination(
            icon: Icon(Icons.apps_outlined),
            selectedIcon: Icon(Icons.apps),
            label: 'Mais',
          ),
        ],
      ),
    );
  }
}
