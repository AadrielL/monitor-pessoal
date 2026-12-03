package com.monitorpessoal.app

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.app.ActivityCompat
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.util.Locale

class MainActivity : FlutterFragmentActivity(), TextToSpeech.OnInitListener {
    private val notifChannelName = "com.monitorpessoal/notifications"
    private val bioChannelName = "com.monitorpessoal/biometrics"
    private val voiceChannelName = "com.monitorpessoal/voice"
    private val permChannelName = "com.monitorpessoal/permissions"
    private val reqRecordAudio = 2042
    private val reqMicSetup = 2043
    private val reqPostNotif = 2044
    private val quickVoiceNotifId = 4101
    private val quickVoiceChannelId = "mp_voice_ready"
    private val voicePrefsName = "mp_voice_prefs"

    private var voiceChannel: MethodChannel? = null
    private var speechRecognizer: SpeechRecognizer? = null
    private var textToSpeech: TextToSpeech? = null
    private var ttsReady = false
    private var pendingVoiceLocale = "pt-BR"
    private var pendingVoiceStartAfterPerm = false
    private var pendingMicPermResult: MethodChannel.Result? = null
    private var pendingQuickVoiceLaunch = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        checkVoiceLaunchIntent(intent)
        val voicePrefs = getSharedPreferences(voicePrefsName, Context.MODE_PRIVATE)
        if (voicePrefs.getBoolean("quick_notif_enabled", false) && hasPostNotificationPermission()) {
            showQuickVoiceNotification()
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        checkVoiceLaunchIntent(intent)
    }

    private fun checkVoiceLaunchIntent(targetIntent: Intent?) {
        if (targetIntent?.getBooleanExtra("start_voice_handsfree", false) == true) {
            targetIntent.removeExtra("start_voice_handsfree")
            pendingQuickVoiceLaunch = true
            voiceChannel?.invokeMethod("onExternalVoiceTrigger", true)
        }
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val messenger = flutterEngine.dartExecutor.binaryMessenger

        textToSpeech = TextToSpeech(applicationContext, this)

        MethodChannel(messenger, notifChannelName).setMethodCallHandler { call, result ->
            when (call.method) {
                "isPermissionGranted" -> result.success(hasNotificationAccess())
                "openPermissionSettings" -> {
                    val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).apply {
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                    startActivity(intent)
                    result.success(true)
                }
                "saveConfig" -> {
                    val serverUrl = call.argument<String>("serverUrl")?.trim().orEmpty()
                    val webhookToken = call.argument<String>("webhookToken")?.trim().orEmpty()
                    val enabled = call.argument<Boolean>("enabled") ?: false
                    val bankEnabled = call.argument<Boolean>("bankEnabled") ?: false
                    val defaultBankScope = call.argument<String>("defaultBankScope")?.trim().orEmpty().ifEmpty { "personal" }
                    val userSlug = call.argument<String>("userSlug")?.trim().orEmpty().ifEmpty { "adriel" }
                    val prefs = applicationContext.getSharedPreferences(
                        WhatsAppNotificationListener.PREFS_NAME,
                        Context.MODE_PRIVATE,
                    )
                    prefs.edit()
                        .putString("server_url", serverUrl)
                        .putString("webhook_token", webhookToken)
                        .putBoolean("enabled", enabled)
                        .putBoolean("bank_enabled", bankEnabled)
                        .putString("default_bank_scope", defaultBankScope)
                        .putString("user_slug", userSlug)
                        .apply()
                    result.success(true)
                }
                "getStatus" -> {
                    val prefs = applicationContext.getSharedPreferences(
                        WhatsAppNotificationListener.PREFS_NAME,
                        Context.MODE_PRIVATE,
                    )
                    result.success(
                        mapOf(
                            "hasPermission" to hasNotificationAccess(),
                            "enabled" to prefs.getBoolean("enabled", false),
                            "bankEnabled" to prefs.getBoolean("bank_enabled", false),
                            "defaultBankScope" to (prefs.getString("default_bank_scope", "personal") ?: "personal"),
                            "userSlug" to (prefs.getString("user_slug", "adriel") ?: "adriel"),
                            "serverUrl" to (prefs.getString("server_url", "") ?: ""),
                            "webhookTokenSet" to !prefs.getString("webhook_token", "").isNullOrEmpty(),
                            "forwardedCount" to prefs.getInt("forwarded_count", 0),
                            "lastForwardedAt" to (prefs.getString("last_forwarded_at", "") ?: ""),
                            "lastError" to (prefs.getString("last_error", "") ?: ""),
                            "bankForwardedCount" to prefs.getInt("bank_forwarded_count", 0),
                            "lastBankForwardedAt" to (prefs.getString("last_bank_forwarded_at", "") ?: ""),
                            "lastBankError" to (prefs.getString("last_bank_error", "") ?: ""),
                        )
                    )
                }
                else -> result.notImplemented()
            }
        }

        MethodChannel(messenger, bioChannelName).setMethodCallHandler { call, result ->
            when (call.method) {
                "isAvailable" -> {
                    val bm = BiometricManager.from(this)
                    val code = bm.canAuthenticate(
                        BiometricManager.Authenticators.BIOMETRIC_STRONG or
                            BiometricManager.Authenticators.BIOMETRIC_WEAK
                    )
                    result.success(code == BiometricManager.BIOMETRIC_SUCCESS)
                }
                "authenticate" -> {
                    val title = call.argument<String>("title") ?: "Desbloquear Monitor Pessoal"
                    val subtitle = call.argument<String>("subtitle") ?: "Use seu rosto ou digital para entrar"
                    authenticateBiometric(title, subtitle, result)
                }
                else -> result.notImplemented()
            }
        }

        voiceChannel = MethodChannel(messenger, voiceChannelName)
        voiceChannel?.setMethodCallHandler { call, result ->
            when (call.method) {
                "isAvailable" -> {
                    result.success(SpeechRecognizer.isRecognitionAvailable(this))
                }
                "startListening" -> {
                    val lang = call.argument<String>("locale") ?: "pt-BR"
                    pendingVoiceLocale = lang
                    val granted = ContextCompat.checkSelfPermission(
                        this,
                        Manifest.permission.RECORD_AUDIO
                    ) == PackageManager.PERMISSION_GRANTED
                    if (!granted) {
                        pendingVoiceStartAfterPerm = true
                        ActivityCompat.requestPermissions(
                            this,
                            arrayOf(Manifest.permission.RECORD_AUDIO),
                            reqRecordAudio
                        )
                        result.success(false)
                    } else {
                        startSpeechRecognizer(lang)
                        result.success(true)
                    }
                }
                "stopListening" -> {
                    runOnUiThread {
                        speechRecognizer?.stopListening()
                    }
                    result.success(true)
                }
                "speak" -> {
                    val text = call.argument<String>("text") ?: ""
                    if (ttsReady && text.isNotEmpty()) {
                        textToSpeech?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "mp_voice_reply")
                        result.success(true)
                    } else {
                        result.success(false)
                    }
                }
                "stopSpeaking" -> {
                    textToSpeech?.stop()
                    result.success(true)
                }
                "isSpeaking" -> {
                    result.success(textToSpeech?.isSpeaking == true)
                }
                "consumeQuickVoiceTrigger" -> {
                    val launched = pendingQuickVoiceLaunch
                    pendingQuickVoiceLaunch = false
                    result.success(launched)
                }
                "isQuickNotificationEnabled" -> {
                    val voicePrefs = getSharedPreferences(voicePrefsName, Context.MODE_PRIVATE)
                    result.success(voicePrefs.getBoolean("quick_notif_enabled", false))
                }
                "setQuickNotificationEnabled" -> {
                    val enabled = call.argument<Boolean>("enabled") ?: false
                    val voicePrefs = getSharedPreferences(voicePrefsName, Context.MODE_PRIVATE)
                    voicePrefs.edit().putBoolean("quick_notif_enabled", enabled).apply()
                    if (enabled) {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && !hasPostNotificationPermission()) {
                            ActivityCompat.requestPermissions(
                                this,
                                arrayOf(Manifest.permission.POST_NOTIFICATIONS),
                                reqPostNotif,
                            )
                        } else {
                            showQuickVoiceNotification()
                        }
                    } else {
                        cancelQuickVoiceNotification()
                    }
                    result.success(true)
                }
                else -> result.notImplemented()
            }
        }

        MethodChannel(messenger, permChannelName).setMethodCallHandler { call, result ->
            when (call.method) {
                "getPermissionsStatus" -> {
                    result.success(
                        mapOf(
                            "microphone" to hasMicrophonePermission(),
                            "notifications" to hasNotificationAccess(),
                            "batteryOptimizationIgnored" to isIgnoringBatteryOptimizations(),
                            "sdkInt" to Build.VERSION.SDK_INT,
                        )
                    )
                }
                "requestMicrophone" -> {
                    if (hasMicrophonePermission()) {
                        result.success(true)
                    } else {
                        pendingMicPermResult?.success(false)
                        pendingMicPermResult = result
                        ActivityCompat.requestPermissions(
                            this,
                            arrayOf(Manifest.permission.RECORD_AUDIO),
                            reqMicSetup,
                        )
                    }
                }
                "openNotificationSettings" -> {
                    val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).apply {
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                    startActivity(intent)
                    result.success(true)
                }
                "openBatterySettings" -> {
                    try {
                        val intent = Intent(
                            Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                            Uri.parse("package:$packageName"),
                        )
                        startActivity(intent)
                    } catch (_: Exception) {
                        val fallback = Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS).apply {
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        }
                        startActivity(fallback)
                    }
                    result.success(true)
                }
                "openAppDetailsSettings" -> {
                    val intent = Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:$packageName"),
                    ).apply {
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                    startActivity(intent)
                    result.success(true)
                }
                "getDeviceAbis" -> {
                    result.success(Build.SUPPORTED_ABIS.toList())
                }
                else -> result.notImplemented()
            }
        }
    }

    private fun authenticateBiometric(
        title: String,
        subtitle: String,
        result: MethodChannel.Result,
    ) {
        var replied = false
        val executor = ContextCompat.getMainExecutor(this)
        val prompt = BiometricPrompt(
            this,
            executor,
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(authResult: BiometricPrompt.AuthenticationResult) {
                    super.onAuthenticationSucceeded(authResult)
                    if (!replied) {
                        replied = true
                        result.success(true)
                    }
                }

                override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                    super.onAuthenticationError(errorCode, errString)
                    if (!replied) {
                        replied = true
                        result.success(false)
                    }
                }

                override fun onAuthenticationFailed() {
                    super.onAuthenticationFailed()
                }
            }
        )
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle(title)
            .setSubtitle(subtitle)
            .setAllowedAuthenticators(
                BiometricManager.Authenticators.BIOMETRIC_STRONG or
                    BiometricManager.Authenticators.BIOMETRIC_WEAK
            )
            .setNegativeButtonText("Usar PIN / Senha")
            .build()
        prompt.authenticate(info)
    }

    private fun startSpeechRecognizer(localeTag: String) {
        runOnUiThread {
            if (!SpeechRecognizer.isRecognitionAvailable(this)) {
                voiceChannel?.invokeMethod("onError", "Reconhecimento de voz indisponível neste aparelho.")
                return@runOnUiThread
            }
            speechRecognizer?.destroy()
            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this).apply {
                setRecognitionListener(object : RecognitionListener {
                    override fun onReadyForSpeech(params: Bundle?) {}
                    override fun onBeginningOfSpeech() {}
                    override fun onRmsChanged(rmsdB: Float) {}
                    override fun onBufferReceived(buffer: ByteArray?) {}
                    override fun onEndOfSpeech() {
                        voiceChannel?.invokeMethod("onDone", null)
                    }

                    override fun onError(error: Int) {
                        voiceChannel?.invokeMethod("onError", "Código de voz $error")
                    }

                    override fun onResults(results: Bundle?) {
                        val list = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        val text = list?.firstOrNull().orEmpty()
                        voiceChannel?.invokeMethod("onFinal", text)
                    }

                    override fun onPartialResults(partialResults: Bundle?) {
                        val list = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        val text = list?.firstOrNull().orEmpty()
                        if (text.isNotEmpty()) {
                            voiceChannel?.invokeMethod("onPartial", text)
                        }
                    }

                    override fun onEvent(eventType: Int, params: Bundle?) {}
                })
            }

            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, localeTag)
                putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            }
            speechRecognizer?.startListening(intent)
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray,
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == reqRecordAudio && pendingVoiceStartAfterPerm) {
            pendingVoiceStartAfterPerm = false
            if (grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                startSpeechRecognizer(pendingVoiceLocale)
                voiceChannel?.invokeMethod("onPermissionGranted", true)
            } else {
                voiceChannel?.invokeMethod("onError", "Permissão de microfone negada.")
            }
        }
        if (requestCode == reqMicSetup) {
            val granted = grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED
            val pending = pendingMicPermResult
            pendingMicPermResult = null
            pending?.success(granted)
        }
        if (requestCode == reqPostNotif) {
            val granted = grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED
            if (granted) {
                showQuickVoiceNotification()
            }
        }
    }

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            val res = textToSpeech?.setLanguage(Locale("pt", "BR"))
            ttsReady = res != TextToSpeech.LANG_MISSING_DATA && res != TextToSpeech.LANG_NOT_SUPPORTED
            textToSpeech?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) {
                    runOnUiThread { voiceChannel?.invokeMethod("onSpeakStart", utteranceId) }
                }

                override fun onDone(utteranceId: String?) {
                    runOnUiThread { voiceChannel?.invokeMethod("onSpeakDone", utteranceId) }
                }

                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) {
                    runOnUiThread { voiceChannel?.invokeMethod("onSpeakDone", utteranceId) }
                }

                override fun onError(utteranceId: String?, errorCode: Int) {
                    runOnUiThread { voiceChannel?.invokeMethod("onSpeakDone", utteranceId) }
                }
            })
        }
    }

    private fun hasPostNotificationPermission(): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return true
        return ContextCompat.checkSelfPermission(
            this,
            Manifest.permission.POST_NOTIFICATIONS,
        ) == PackageManager.PERMISSION_GRANTED
    }

    private fun showQuickVoiceNotification() {
        if (!hasPostNotificationPermission()) return
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                quickVoiceChannelId,
                "Atalho de Voz Monitor Pessoal",
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = "Mantém atalho silencioso para abrir o agente de voz em 1 toque."
                setShowBadge(false)
            }
            nm.createNotificationChannel(channel)
        }
        val launchIntent = Intent(this, MainActivity::class.java).apply {
            addFlags(
                Intent.FLAG_ACTIVITY_NEW_TASK or
                    Intent.FLAG_ACTIVITY_SINGLE_TOP or
                    Intent.FLAG_ACTIVITY_CLEAR_TOP
            )
            putExtra("start_voice_handsfree", true)
        }
        val piFlags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        } else {
            PendingIntent.FLAG_UPDATE_CURRENT
        }
        val pi = PendingIntent.getActivity(this, quickVoiceNotifId, launchIntent, piFlags)
        val notif = NotificationCompat.Builder(this, quickVoiceChannelId)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle("Monitor Pessoal — Agente de Voz")
            .setContentText("Toque para abrir já ouvindo em modo mãos-livres")
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setSilent(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setContentIntent(pi)
            .build()
        nm.notify(quickVoiceNotifId, notif)
    }

    private fun cancelQuickVoiceNotification() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return
        nm.cancel(quickVoiceNotifId)
    }

    override fun onDestroy() {
        speechRecognizer?.destroy()
        textToSpeech?.stop()
        textToSpeech?.shutdown()
        super.onDestroy()
    }

    private fun hasNotificationAccess(): Boolean {
        val enabledListeners = Settings.Secure.getString(
            contentResolver,
            "enabled_notification_listeners",
        ) ?: return false
        val expectedComponent = ComponentName(this, WhatsAppNotificationListener::class.java)
            .flattenToString()
        return enabledListeners.contains(expectedComponent) || enabledListeners.contains(packageName)
    }

    private fun hasMicrophonePermission(): Boolean {
        return ContextCompat.checkSelfPermission(
            this,
            Manifest.permission.RECORD_AUDIO,
        ) == PackageManager.PERMISSION_GRANTED
    }

    private fun isIgnoringBatteryOptimizations(): Boolean {
        val pm = getSystemService(Context.POWER_SERVICE) as? PowerManager ?: return false
        return pm.isIgnoringBatteryOptimizations(packageName)
    }
}
