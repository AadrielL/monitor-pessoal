import 'package:flutter/services.dart';

class NotificationListenerStatus {
  final bool hasPermission;
  final bool enabled;
  final bool bankEnabled;
  final String defaultBankScope;
  final String userSlug;
  final String serverUrl;
  final bool webhookTokenSet;
  final int forwardedCount;
  final String lastForwardedAt;
  final String lastError;
  final int bankForwardedCount;
  final String lastBankForwardedAt;
  final String lastBankError;

  const NotificationListenerStatus({
    required this.hasPermission,
    required this.enabled,
    required this.bankEnabled,
    required this.defaultBankScope,
    required this.userSlug,
    required this.serverUrl,
    required this.webhookTokenSet,
    required this.forwardedCount,
    required this.lastForwardedAt,
    required this.lastError,
    required this.bankForwardedCount,
    required this.lastBankForwardedAt,
    required this.lastBankError,
  });

  factory NotificationListenerStatus.empty() {
    return const NotificationListenerStatus(
      hasPermission: false,
      enabled: false,
      bankEnabled: false,
      defaultBankScope: 'personal',
      userSlug: 'adriel',
      serverUrl: '',
      webhookTokenSet: false,
      forwardedCount: 0,
      lastForwardedAt: '',
      lastError: '',
      bankForwardedCount: 0,
      lastBankForwardedAt: '',
      lastBankError: '',
    );
  }

  factory NotificationListenerStatus.fromMap(Map<dynamic, dynamic> map) {
    return NotificationListenerStatus(
      hasPermission: map['hasPermission'] == true,
      enabled: map['enabled'] == true,
      bankEnabled: map['bankEnabled'] == true,
      defaultBankScope: (map['defaultBankScope'] ?? 'personal').toString(),
      userSlug: (map['userSlug'] ?? 'adriel').toString(),
      serverUrl: (map['serverUrl'] ?? '').toString(),
      webhookTokenSet: map['webhookTokenSet'] == true,
      forwardedCount: int.tryParse((map['forwardedCount'] ?? 0).toString()) ?? 0,
      lastForwardedAt: (map['lastForwardedAt'] ?? '').toString(),
      lastError: (map['lastError'] ?? '').toString(),
      bankForwardedCount: int.tryParse((map['bankForwardedCount'] ?? 0).toString()) ?? 0,
      lastBankForwardedAt: (map['lastBankForwardedAt'] ?? '').toString(),
      lastBankError: (map['lastBankError'] ?? '').toString(),
    );
  }
}

class NotificationBridge {
  static const MethodChannel _channel = MethodChannel('com.monitorpessoal/notifications');

  static Future<bool> isPermissionGranted() async {
    try {
      final res = await _channel.invokeMethod<bool>('isPermissionGranted');
      return res == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  static Future<void> openPermissionSettings() async {
    try {
      await _channel.invokeMethod('openPermissionSettings');
    } on MissingPluginException {
      // Ignorado fora do Android
    }
  }

  static Future<void> saveConfig({
    required String serverUrl,
    required String webhookToken,
    required bool enabled,
    bool bankEnabled = false,
    String defaultBankScope = 'personal',
    String userSlug = 'adriel',
  }) async {
    try {
      await _channel.invokeMethod('saveConfig', {
        'serverUrl': serverUrl.trim().replaceAll(RegExp(r'/+$'), ''),
        'webhookToken': webhookToken.trim(),
        'enabled': enabled,
        'bankEnabled': bankEnabled,
        'defaultBankScope': defaultBankScope,
        'userSlug': userSlug,
      });
    } on MissingPluginException {
      // Ignorado fora do Android
    }
  }

  static Future<NotificationListenerStatus> getStatus() async {
    try {
      final map = await _channel.invokeMethod<Map<dynamic, dynamic>>('getStatus');
      if (map == null) return NotificationListenerStatus.empty();
      return NotificationListenerStatus.fromMap(map);
    } on MissingPluginException {
      return NotificationListenerStatus.empty();
    } catch (_) {
      return NotificationListenerStatus.empty();
    }
  }
}
