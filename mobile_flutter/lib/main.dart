import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'screens/onboarding_screen.dart';
import 'screens/permissions_setup_screen.dart';
import 'services/api_client.dart';
import 'services/notification_bridge.dart';
import 'theme/app_theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const MonitorPessoalApp());
}

class MonitorPessoalApp extends StatefulWidget {
  final bool skipAutoRestore;
  final bool showPermissionsWizard;

  const MonitorPessoalApp({
    super.key,
    this.skipAutoRestore = false,
    this.showPermissionsWizard = false,
  });

  @override
  State<MonitorPessoalApp> createState() => _MonitorPessoalAppState();
}

class _MonitorPessoalAppState extends State<MonitorPessoalApp> {
  final ApiClient _api = ApiClient(baseUrl: 'http://192.168.0.10:8765');
  ThemeMode _themeMode = ThemeMode.light;
  String _paletteMode = 'auto';
  int _activeTab = 0;
  bool _booting = true;
  bool _permissionsWizardDone = false;
  bool _authenticated = false;
  bool _showOnboarding = false;
  String _savedUrl = '';
  Map<String, dynamic> _currentUser = <String, dynamic>{
    'id': 1,
    'slug': 'adriel',
    'full_name': 'Adriel Morais',
    'nickname': 'Adriel',
    'default_scope': 'personal',
    'onboarding_completed': 1,
  };

  @override
  void initState() {
    super.initState();
    if (widget.skipAutoRestore) {
      _booting = false;
      _permissionsWizardDone = !widget.showPermissionsWizard;
    } else {
      _restoreSession();
    }
  }

  Future<void> _restoreSession() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final url = prefs.getString('server_url') ?? '';
      final token = prefs.getString('auth_token') ?? '';
      final isLight = prefs.getBool('light_theme') ?? true;
      _paletteMode = prefs.getString('theme_palette') ?? 'auto';
      _permissionsWizardDone = prefs.getBool('permissions_wizard_done') ?? false;

      _themeMode = isLight ? ThemeMode.light : ThemeMode.dark;
      _savedUrl = url;
      if (url.isNotEmpty) {
        _api.baseUrl = url;
      }
      if (token.isNotEmpty) {
        _api.token = token;
        try {
          final me = await _api.getMe();
          _authenticated = me['authenticated'] == true;
          if (_authenticated && me['user'] is Map) {
            _currentUser = Map<String, dynamic>.from(me['user'] as Map);
            _showOnboarding = (_currentUser['onboarding_completed'] ?? 1) == 0;
          }
        } catch (_) {
          _authenticated = true;
        }
      }
      if (_authenticated && url.isNotEmpty) {
        await _syncNotificationListenerConfig(url, _currentUser);
      }
    } finally {
      if (mounted) {
        setState(() => _booting = false);
      }
    }
  }

  Future<void> _handlePermissionsFinished() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool('permissions_wizard_done', true);
    } catch (_) {
      // Ignora falha ao gravar preferencia em ambiente sem SharedPreferences
    }
    if (mounted) {
      setState(() => _permissionsWizardDone = true);
    }
    if (_authenticated && _savedUrl.isNotEmpty) {
      await _syncNotificationListenerConfig(_savedUrl, _currentUser);
    }
  }

  Future<void> _syncNotificationListenerConfig(String url, Map<String, dynamic> user) async {
    try {
      final sys = await _api.getSystemStatus();
      final webhookToken = (sys['webhook_token'] ?? '').toString().trim();
      if (webhookToken.isEmpty) return;

      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('webhook_token', webhookToken);

      final st = await NotificationBridge.getStatus();
      final userCustomized = prefs.getBool('notif_user_customized') ?? false;
      final userSlug = (user['slug'] ?? 'adriel').toString();
      final defaultScope = user['default_scope'] == 'couple' ? 'couple' : 'personal';

      if (!userCustomized) {
        await NotificationBridge.saveConfig(
          serverUrl: url,
          webhookToken: webhookToken,
          enabled: st.hasPermission,
          bankEnabled: st.hasPermission,
          defaultBankScope: defaultScope,
          userSlug: userSlug,
        );
      } else {
        await NotificationBridge.saveConfig(
          serverUrl: url,
          webhookToken: webhookToken,
          enabled: st.enabled,
          bankEnabled: st.bankEnabled,
          defaultBankScope: st.defaultBankScope,
          userSlug: userSlug,
        );
      }
    } catch (_) {
      // Servidor indisponivel no momento; sincronizara em nova sessao
    }
  }

  Future<void> _handleAuthenticated(String url, String token, Map<String, dynamic> user) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('server_url', url);
    await prefs.setString('auth_token', token);
    _api.baseUrl = url;
    _api.token = token;
    final effectiveUser = user.isNotEmpty ? user : _currentUser;
    if (!mounted) return;
    setState(() {
      _savedUrl = url;
      _currentUser = effectiveUser;
      _showOnboarding = (_currentUser['onboarding_completed'] ?? 1) == 0;
      _authenticated = true;
    });
    await _syncNotificationListenerConfig(url, effectiveUser);
  }

  Future<void> _handleUserUpdated(Map<String, dynamic> updated) async {
    if (!mounted) return;
    setState(() {
      _currentUser = updated;
      _showOnboarding = false;
    });
  }

  Future<void> _handleServerUrlChanged(String newUrl) async {
    final cleaned = newUrl.trim().replaceAll(RegExp(r'/+$'), '');
    if (cleaned.isEmpty) return;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('server_url', cleaned);
    _api.baseUrl = cleaned;
    if (mounted) {
      setState(() => _savedUrl = cleaned);
    }
  }

  Future<void> _handleThemeChanged(ThemeMode mode) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool('light_theme', mode == ThemeMode.light);
    if (mounted) {
      setState(() => _themeMode = mode);
    }
  }

  Future<void> _handlePaletteChanged(String mode) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('theme_palette', mode);
    if (mounted) {
      setState(() => _paletteMode = mode);
    }
  }

  Future<void> _handleLogout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('auth_token');
    _api.token = null;
    if (mounted) {
      setState(() {
        _authenticated = false;
        _showOnboarding = false;
        _activeTab = 0;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final activePaletteKey = resolvePaletteKey(_paletteMode, _activeTab);
    Widget homeWidget;
    if (_booting) {
      homeWidget = const Scaffold(body: Center(child: CircularProgressIndicator()));
    } else if (!_permissionsWizardDone) {
      homeWidget = PermissionsSetupScreen(
        autoRequestMicrophone: !widget.skipAutoRestore,
        onFinished: _handlePermissionsFinished,
      );
    } else if (!_authenticated) {
      homeWidget = LoginScreen(
        api: _api,
        initialUrl: _savedUrl,
        skipNetworkBoot: widget.skipAutoRestore,
        onAuthenticated: _handleAuthenticated,
      );
    } else if (_showOnboarding) {
      homeWidget = OnboardingScreen(
        api: _api,
        user: _currentUser,
        onCompleted: _handleUserUpdated,
      );
    } else {
      homeWidget = HomeShell(
        api: _api,
        currentUser: _currentUser,
        themeMode: _themeMode,
        paletteMode: _paletteMode,
        onThemeChanged: _handleThemeChanged,
        onPaletteChanged: _handlePaletteChanged,
        onTabChanged: (tab) => setState(() => _activeTab = tab),
        onServerUrlChanged: _handleServerUrlChanged,
        onUserUpdated: _handleUserUpdated,
        onOpenOnboarding: () => setState(() => _showOnboarding = true),
        onLogout: _handleLogout,
      );
    }

    return MaterialApp(
      title: 'Monitor Pessoal',
      debugShowCheckedModeBanner: false,
      themeMode: _themeMode,
      themeAnimationDuration: const Duration(milliseconds: 520),
      themeAnimationCurve: Curves.easeInOutCubic,
      theme: buildSoftTheme(activePaletteKey, Brightness.light),
      darkTheme: buildSoftTheme(activePaletteKey, Brightness.dark),
      home: homeWidget,
    );
  }
}
