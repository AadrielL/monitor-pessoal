package com.monitorpessoal.app

import android.app.Notification
import android.content.Context
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import org.json.JSONObject
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.concurrent.Executors

class WhatsAppNotificationListener : NotificationListenerService() {

    companion object {
        const val PREFS_NAME = "monitor_pessoal_listener"
        private val WHATSAPP_PACKAGES = setOf("com.whatsapp", "com.whatsapp.w4b")
        private val EXECUTOR = Executors.newSingleThreadExecutor()
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        if (sbn == null) return
        val pkg = sbn.packageName ?: return
        if (!WHATSAPP_PACKAGES.contains(pkg)) return

        val notification = sbn.notification ?: return
        if ((notification.flags and Notification.FLAG_GROUP_SUMMARY) != 0) return

        val prefs = applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        if (!prefs.getBoolean("enabled", false)) return

        val serverUrl = (prefs.getString("server_url", "") ?: "").trim().trimEnd('/')
        val webhookToken = (prefs.getString("webhook_token", "") ?: "").trim()
        if (serverUrl.isEmpty() || webhookToken.isEmpty()) return

        val extras = notification.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim().orEmpty()
        val bigText = extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString()?.trim().orEmpty()
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString()?.trim().orEmpty()
        val convTitle = extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()?.trim().orEmpty()

        val message = if (bigText.isNotEmpty()) bigText else text
        if (message.isEmpty()) return

        val appLabel = if (pkg == "com.whatsapp.w4b") "WhatsApp Business" else "WhatsApp"
        val sender = if (title.isNotEmpty()) title else "Contato WhatsApp"
        val groupName = if (convTitle.isNotEmpty() && convTitle != title) convTitle else ""

        val isoFmt = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
        isoFmt.timeZone = TimeZone.getTimeZone("UTC")
        val receivedAt = isoFmt.format(Date(sbn.postTime))

        val payload = JSONObject().apply {
            put("app", appLabel)
            put("title", title)
            put("sender", sender)
            put("group", groupName)
            put("message", message)
            put("received_at", receivedAt)
        }

        EXECUTOR.execute {
            sendToServer(serverUrl, webhookToken, payload.toString(), receivedAt)
        }
    }

    private fun sendToServer(
        serverUrl: String,
        webhookToken: String,
        jsonBody: String,
        timestamp: String,
    ) {
        val prefs = applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        var conn: HttpURLConnection? = null
        try {
            val url = URL("$serverUrl/api/webhooks/whatsapp")
            conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 7000
                readTimeout = 7000
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                setRequestProperty("X-Webhook-Token", webhookToken)
            }
            OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { writer ->
                writer.write(jsonBody)
                writer.flush()
            }
            val code = conn.responseCode
            if (code in 200..299) {
                val count = prefs.getInt("forwarded_count", 0) + 1
                prefs.edit()
                    .putInt("forwarded_count", count)
                    .putString("last_forwarded_at", timestamp)
                    .putString("last_error", "")
                    .apply()
            } else {
                prefs.edit().putString("last_error", "HTTP $code").apply()
            }
        } catch (e: Exception) {
            prefs.edit().putString("last_error", e.message ?: "Erro de rede").apply()
        } finally {
            conn?.disconnect()
        }
    }
}
