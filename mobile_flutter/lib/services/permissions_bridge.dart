import 'package:flutter/services.dart';

class AppPermissionsStatus {
  final bool microphone;
  final bool notifications;
  final bool batteryOptimizationIgnored;
  final int sdkInt;

  const AppPermissionsStatus({
    required this.microphone,
    required this.notifications,
    required this.batteryOptimizationIgnored,
    required this.sdkInt,
  });

  factory AppPermissionsStatus.empty() {
    return const AppPermissionsStatus(
      microphone: false,
      notifications: false,
      batteryOptimizationIgnored: false,
      sdkInt: 0,
    );
  }

  factory AppPermissionsStatus.fromMap(Map<dynamic, dynamic> map) {
    return AppPermissionsStatus(
      microphone: map['microphone'] == true,
      notifications: map['notifications'] == true,
      batteryOptimizationIgnored: map['batteryOptimizationIgnored'] == true,
      sdkInt: int.tryParse((map['sdkInt'] ?? 0).toString()) ?? 0,
    );
  }

  bool get allGranted => microphone && notifications && batteryOptimizationIgnored;

  int get grantedCount =>
      (microphone ? 1 : 0) +
      (notifications ? 1 : 0) +
      (batteryOptimizationIgnored ? 1 : 0);
}

class PermissionsBridge {
  static const MethodChannel _channel = MethodChannel('com.monitorpessoal/permissions');

  static Future<AppPermissionsStatus> getStatus() async {
    try {
      final map = await _channel.invokeMethod<Map<dynamic, dynamic>>('getPermissionsStatus');
      if (map == null) return AppPermissionsStatus.empty();
      return AppPermissionsStatus.fromMap(map);
    } on MissingPluginException {
      return AppPermissionsStatus.empty();
    } catch (_) {
      return AppPermissionsStatus.empty();
    }
  }

  static Future<bool> requestMicrophone() async {
    try {
      final ok = await _channel.invokeMethod<bool>('requestMicrophone');
      return ok == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  static Future<void> openNotificationSettings() async {
    try {
      await _channel.invokeMethod('openNotificationSettings');
    } on MissingPluginException {
      // Ignorado fora do Android
    } catch (_) {
      // Ignorado fora do Android
    }
  }

  static Future<void> openBatterySettings() async {
    try {
      await _channel.invokeMethod('openBatterySettings');
    } on MissingPluginException {
      // Ignorado fora do Android
    } catch (_) {
      // Ignorado fora do Android
    }
  }

  static Future<void> openAppDetailsSettings() async {
    try {
      await _channel.invokeMethod('openAppDetailsSettings');
    } on MissingPluginException {
      // Ignorado fora do Android
    } catch (_) {
      // Ignorado fora do Android
    }
  }

  static Future<List<String>> getDeviceAbis() async {
    try {
      final raw = await _channel.invokeMethod<List<dynamic>>('getDeviceAbis');
      if (raw == null) return const <String>[];
      return raw.map((e) => e.toString()).where((e) => e.isNotEmpty).toList();
    } on MissingPluginException {
      return const <String>[];
    } catch (_) {
      return const <String>[];
    }
  }
}
