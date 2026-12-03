package com.monitorpessoal.app

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.provider.Settings
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val channelName = "com.monitorpessoal/notifications"

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, channelName)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "isPermissionGranted" -> {
                        result.success(hasNotificationAccess())
                    }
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
                        val prefs = applicationContext.getSharedPreferences(
                            WhatsAppNotificationListener.PREFS_NAME,
                            Context.MODE_PRIVATE,
                        )
                        prefs.edit()
                            .putString("server_url", serverUrl)
                            .putString("webhook_token", webhookToken)
                            .putBoolean("enabled", enabled)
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
                                "serverUrl" to (prefs.getString("server_url", "") ?: ""),
                                "webhookTokenSet" to !prefs.getString("webhook_token", "").isNullOrEmpty(),
                                "forwardedCount" to prefs.getInt("forwarded_count", 0),
                                "lastForwardedAt" to (prefs.getString("last_forwarded_at", "") ?: ""),
                                "lastError" to (prefs.getString("last_error", "") ?: ""),
                            )
                        )
                    }
                    else -> result.notImplemented()
                }
            }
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
}
