import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'screens/onboarding_screen.dart';
import 'services/api_client.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const MonitorPessoalApp());
}

class MonitorPessoalApp extends StatefulWidget {
  final bool skipAutoRestore;

  const MonitorPessoalApp({super.key, this.skipAutoRestore = false});

  @override
  State<MonitorPessoalApp> createState() => _MonitorPessoalAppState();
}

class _MonitorPessoalAppState extends State<MonitorPessoalApp> {
  final ApiClient _api = ApiClient(baseUrl: 'http://192.168.0.10:8765');
  ThemeMode _themeMode = ThemeMode.dark;
  bool _booting = true;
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
    } else {
      _restoreSession();
    }
  }

  Future<void> _restoreSession() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final url = prefs.getString('server_url') ?? '';
      final token = prefs.getString('auth_token') ?? '';
      final isLight = prefs.getBool('light_theme') ?? false;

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
    } finally {
      if (mounted) {
        setState(() => _booting = false);
      }
    }
  }

  Future<void> _handleAuthenticated(String url, String token, Map<String, dynamic> user) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('server_url', url);
    await prefs.setString('auth_token', token);
    _api.baseUrl = url;
    _api.token = token;
    if (!mounted) return;
    setState(() {
      _savedUrl = url;
      _currentUser = user.isNotEmpty ? user : _currentUser;
      _showOnboarding = (_currentUser['onboarding_completed'] ?? 1) == 0;
      _authenticated = true;
    });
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

  Future<void> _handleLogout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('auth_token');
    _api.token = null;
    if (mounted) {
      setState(() {
        _authenticated = false;
        _showOnboarding = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    const seed = Color(0xFF10B981);
    Widget homeWidget;
    if (_booting) {
      homeWidget = const Scaffold(body: Center(child: CircularProgressIndicator()));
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
        onThemeChanged: _handleThemeChanged,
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
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: seed, brightness: Brightness.light),
      ),
      darkTheme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: seed, brightness: Brightness.dark),
      ),
      home: homeWidget,
    );
  }
}
