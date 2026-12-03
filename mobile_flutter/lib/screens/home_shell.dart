import 'package:flutter/material.dart';

import '../services/api_client.dart';
import 'agenda_screen.dart';
import 'agents_screen.dart';
import 'dashboard_screen.dart';
import 'finance_screen.dart';
import 'goals_screen.dart';
import 'inbox_screen.dart';
import 'interests_screen.dart';
import 'more_screen.dart';
import 'profile_screen.dart';
import 'settings_screen.dart';
import 'voice_assistant_screen.dart';

class HomeShell extends StatefulWidget {
  final ApiClient api;
  final Map<String, dynamic> currentUser;
  final ThemeMode themeMode;
  final String paletteMode;
  final Future<void> Function(ThemeMode mode) onThemeChanged;
  final Future<void> Function(String mode)? onPaletteChanged;
  final void Function(int tab)? onTabChanged;
  final Future<void> Function(String newUrl) onServerUrlChanged;
  final Future<void> Function(Map<String, dynamic> updated) onUserUpdated;
  final VoidCallback onOpenOnboarding;
  final Future<void> Function() onLogout;

  const HomeShell({
    super.key,
    required this.api,
    required this.currentUser,
    required this.themeMode,
    this.paletteMode = 'auto',
    required this.onThemeChanged,
    this.onPaletteChanged,
    this.onTabChanged,
    required this.onServerUrlChanged,
    required this.onUserUpdated,
    required this.onOpenOnboarding,
    required this.onLogout,
  });

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;
  late String _scope;
  String _dashboardPeriod = 'daily';

  @override
  void initState() {
    super.initState();
    final def = (widget.currentUser['default_scope'] ?? 'personal').toString();
    _scope = def == 'couple' ? 'couple' : 'personal';
  }

  void _goToTab(int tab) {
    setState(() => _index = tab);
    widget.onTabChanged?.call(tab);
  }

  void _setScope(String newScope) {
    setState(() => _scope = newScope == 'couple' ? 'couple' : 'personal');
  }

  void _openGoals() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => GoalsScreen(api: widget.api, defaultScope: _scope),
      ),
    );
  }

  void _openProfile() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ProfileScreen(
          api: widget.api,
          currentUser: widget.currentUser,
          onUserUpdated: widget.onUserUpdated,
          onOpenOnboarding: () {
            Navigator.of(context).pop();
            widget.onOpenOnboarding();
          },
        ),
      ),
    );
  }

  void _openSettings() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => SettingsScreen(
          api: widget.api,
          currentUser: widget.currentUser,
          themeMode: widget.themeMode,
          paletteMode: widget.paletteMode,
          onThemeChanged: widget.onThemeChanged,
          onPaletteChanged: widget.onPaletteChanged,
          onServerUrlChanged: widget.onServerUrlChanged,
          onLogout: widget.onLogout,
        ),
      ),
    );
  }

  void _handleVoiceAction(Map<String, dynamic> action) {
    final type = (action['type'] ?? '').toString();
    final route = (action['route'] ?? '').toString();
    final params = (action['params'] as Map<String, dynamic>?) ?? <String, dynamic>{};

    if (type == 'switch_scope' && params['scope'] != null) {
      setState(() {
        _scope = params['scope'].toString() == 'couple' ? 'couple' : 'personal';
        _index = 0;
      });
      return;
    }

    if (params['period'] != null) {
      setState(() => _dashboardPeriod = params['period'].toString());
    }

    switch (route) {
      case 'dashboard':
        _goToTab(0);
        break;
      case 'inbox':
        _goToTab(1);
        break;
      case 'finance':
        _goToTab(2);
        break;
      case 'agenda':
        _goToTab(3);
        break;
      case 'goals':
        _openGoals();
        break;
      case 'interests':
        Navigator.of(context).push(
          MaterialPageRoute<void>(builder: (_) => InterestsScreen(api: widget.api)),
        );
        break;
      case 'agents':
        Navigator.of(context).push(
          MaterialPageRoute<void>(builder: (_) => AgentsScreen(api: widget.api)),
        );
        break;
      case 'profile':
        _openProfile();
        break;
      case 'settings':
        _openSettings();
        break;
      default:
        break;
    }
  }

  void _openVoiceAssistant() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => VoiceAssistantScreen(
          api: widget.api,
          scope: _scope,
          currentUser: widget.currentUser,
          onAction: _handleVoiceAction,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final pages = <Widget>[
      DashboardScreen(
        api: widget.api,
        scope: _scope,
        selectedPeriod: _dashboardPeriod,
        currentUser: widget.currentUser,
        onPeriodChanged: (p) => setState(() => _dashboardPeriod = p),
        onScopeChanged: _setScope,
        onNavigateTab: _goToTab,
        onOpenGoals: _openGoals,
      ),
      InboxScreen(api: widget.api),
      FinanceScreen(api: widget.api, scope: _scope),
      AgendaScreen(api: widget.api, scope: _scope, onOpenGoals: _openGoals),
      MoreScreen(
        api: widget.api,
        currentUser: widget.currentUser,
        scope: _scope,
        themeMode: widget.themeMode,
        paletteMode: widget.paletteMode,
        onThemeChanged: widget.onThemeChanged,
        onPaletteChanged: widget.onPaletteChanged,
        onServerUrlChanged: widget.onServerUrlChanged,
        onUserUpdated: widget.onUserUpdated,
        onOpenOnboarding: widget.onOpenOnboarding,
        onOpenVoice: _openVoiceAssistant,
        onLogout: widget.onLogout,
      ),
    ];

    return Scaffold(
      body: IndexedStack(
        index: _index,
        children: pages,
      ),
      floatingActionButton: FloatingActionButton.small(
        onPressed: _openVoiceAssistant,
        tooltip: 'Assistente de Voz',
        child: const Icon(Icons.mic),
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
