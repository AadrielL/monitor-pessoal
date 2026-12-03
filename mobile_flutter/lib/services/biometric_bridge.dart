import 'package:flutter/services.dart';

class BiometricBridge {
  static const MethodChannel _channel = MethodChannel('com.monitorpessoal/biometrics');

  static Future<bool> isAvailable() async {
    try {
      final ok = await _channel.invokeMethod<bool>('isAvailable');
      return ok == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  static Future<bool> authenticate({
    String title = 'Desbloquear Monitor Pessoal',
    String subtitle = 'Confirme com seu rosto ou digital',
  }) async {
    try {
      final ok = await _channel.invokeMethod<bool>('authenticate', {
        'title': title,
        'subtitle': subtitle,
      });
      return ok == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }
}
