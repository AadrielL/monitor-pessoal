import 'package:flutter/services.dart';

class VoiceCallbacks {
  final void Function(String text)? onPartial;
  final void Function(String text)? onFinal;
  final void Function(String error)? onError;
  final void Function()? onDone;
  final void Function()? onSpeakStart;
  final void Function()? onSpeakDone;
  final void Function()? onExternalVoiceTrigger;
  final void Function()? onPermissionGranted;

  const VoiceCallbacks({
    this.onPartial,
    this.onFinal,
    this.onError,
    this.onDone,
    this.onSpeakStart,
    this.onSpeakDone,
    this.onExternalVoiceTrigger,
    this.onPermissionGranted,
  });
}

class VoiceBridge {
  static const MethodChannel _channel = MethodChannel('com.monitorpessoal/voice');
  static final Map<String, VoiceCallbacks> _listeners = <String, VoiceCallbacks>{};
  static bool _handlerRegistered = false;

  static void _ensureHandler() {
    if (_handlerRegistered) return;
    _handlerRegistered = true;
    _channel.setMethodCallHandler((call) async {
      final listeners = _listeners.values.toList();
      switch (call.method) {
        case 'onPartial':
          final txt = (call.arguments ?? '').toString();
          for (final cb in listeners) {
            cb.onPartial?.call(txt);
          }
          break;
        case 'onFinal':
          final txt = (call.arguments ?? '').toString();
          for (final cb in listeners) {
            cb.onFinal?.call(txt);
          }
          break;
        case 'onError':
          final err = (call.arguments ?? '').toString();
          for (final cb in listeners) {
            cb.onError?.call(err);
          }
          break;
        case 'onDone':
          for (final cb in listeners) {
            cb.onDone?.call();
          }
          break;
        case 'onSpeakStart':
          for (final cb in listeners) {
            cb.onSpeakStart?.call();
          }
          break;
        case 'onSpeakDone':
          for (final cb in listeners) {
            cb.onSpeakDone?.call();
          }
          break;
        case 'onExternalVoiceTrigger':
          for (final cb in listeners) {
            cb.onExternalVoiceTrigger?.call();
          }
          break;
        case 'onPermissionGranted':
          for (final cb in listeners) {
            cb.onPermissionGranted?.call();
          }
          break;
      }
    });
  }

  static void registerListener(String id, VoiceCallbacks callbacks) {
    _ensureHandler();
    _listeners[id] = callbacks;
  }

  static void unregisterListener(String id) {
    _listeners.remove(id);
  }

  static void setCallbacks({
    void Function(String text)? onPartial,
    void Function(String text)? onFinal,
    void Function(String error)? onError,
    void Function()? onDone,
    void Function()? onSpeakStart,
    void Function()? onSpeakDone,
    void Function()? onExternalVoiceTrigger,
    void Function()? onPermissionGranted,
  }) {
    registerListener(
      'screen',
      VoiceCallbacks(
        onPartial: onPartial,
        onFinal: onFinal,
        onError: onError,
        onDone: onDone,
        onSpeakStart: onSpeakStart,
        onSpeakDone: onSpeakDone,
        onExternalVoiceTrigger: onExternalVoiceTrigger,
        onPermissionGranted: onPermissionGranted,
      ),
    );
  }

  static void clearCallbacks() {
    unregisterListener('screen');
  }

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
    } catch (_) {
      // Ignorado fora do Android
    }
  }

  static Future<bool> speak(String text) async {
    try {
      final ok = await _channel.invokeMethod<bool>('speak', {'text': text});
      return ok == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  static Future<void> stopSpeaking() async {
    try {
      await _channel.invokeMethod('stopSpeaking');
    } on MissingPluginException {
      // Ignorado fora do Android
    } catch (_) {
      // Ignorado fora do Android
    }
  }

  static Future<bool> consumeQuickVoiceTrigger() async {
    try {
      final launched = await _channel.invokeMethod<bool>('consumeQuickVoiceTrigger');
      return launched == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  static Future<bool> isQuickNotificationEnabled() async {
    try {
      final enabled = await _channel.invokeMethod<bool>('isQuickNotificationEnabled');
      return enabled == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  static Future<bool> setQuickNotificationEnabled(bool enabled) async {
    try {
      final ok = await _channel.invokeMethod<bool>(
        'setQuickNotificationEnabled',
        {'enabled': enabled},
      );
      return ok == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }
}
