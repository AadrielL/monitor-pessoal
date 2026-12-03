import 'package:flutter/services.dart';

class NotificationListenerStatus {
  final bool hasPermission;
  final bool enabled;
  final String serverUrl;
  final bool webhookTokenSet;
  final int forwardedCount;
  final String lastForwardedAt;
  final String lastError;

  const NotificationListenerStatus({
    required this.hasPermission,
    required this.enabled,
    required this.serverUrl,
    required this.webhookTokenSet,
    required this.forwardedCount,
    required this.lastForwardedAt,
    required this.lastError,
  });

  factory NotificationListenerStatus.empty() {
    return const NotificationListenerStatus(
      hasPermission: false,
      enabled: false,
      serverUrl: '',
      webhookTokenSet: false,
      forwardedCount: 0,
      lastForwardedAt: '',
      lastError: '',
    );
  }

  factory NotificationListenerStatus.fromMap(Map<dynamic, dynamic> map) {
    return NotificationListenerStatus(
      hasPermission: map['hasPermission'] == true,
      enabled: map['enabled'] == true,
      serverUrl: (map['serverUrl'] ?? '').toString(),
      webhookTokenSet: map['webhookTokenSet'] == true,
      forwardedCount: int.tryParse((map['forwardedCount'] ?? 0).toString()) ?? 0,
      lastForwardedAt: (map['lastForwardedAt'] ?? '').toString(),
      lastError: (map['lastError'] ?? '').toString(),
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
  }) async {
    try {
      await _channel.invokeMethod('saveConfig', {
        'serverUrl': serverUrl.trim().replaceAll(RegExp(r'/+$'), ''),
        'webhookToken': webhookToken.trim(),
        'enabled': enabled,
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
