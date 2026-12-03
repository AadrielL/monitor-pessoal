import 'package:flutter/services.dart';

class VoiceBridge {
  static const MethodChannel _channel = MethodChannel('com.monitorpessoal/voice');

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

  static void setCallbacks({
    void Function(String text)? onPartial,
    void Function(String text)? onFinal,
    void Function(String error)? onError,
    void Function()? onDone,
  }) {
    _channel.setMethodCallHandler((call) async {
      switch (call.method) {
        case 'onPartial':
          onPartial?.call((call.arguments ?? '').toString());
          break;
        case 'onFinal':
          onFinal?.call((call.arguments ?? '').toString());
          break;
        case 'onError':
          onError?.call((call.arguments ?? '').toString());
          break;
        case 'onDone':
          onDone?.call();
          break;
      }
    });
  }

  static void clearCallbacks() {
    _channel.setMethodCallHandler(null);
  }

  static Future<bool> startListening({String locale = 'pt-BR'}) async {
    try {
      final ok = await _channel.invokeMethod<bool>('startListening', {'locale': locale});
      return ok == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  static Future<void> stopListening() async {
    try {
      await _channel.invokeMethod('stopListening');
    } on MissingPluginException {
      // Ignorado fora do Android
    }
  }

  static Future<void> speak(String text) async {
    try {
      await _channel.invokeMethod('speak', {'text': text});
    } on MissingPluginException {
      // Ignorado fora do Android
    }
  }

  static Future<void> stopSpeaking() async {
    try {
      await _channel.invokeMethod('stopSpeaking');
    } on MissingPluginException {
      // Ignorado fora do Android
    }
  }
}
