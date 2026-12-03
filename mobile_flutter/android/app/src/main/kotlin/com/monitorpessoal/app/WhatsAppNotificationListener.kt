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
        private val BANK_PACKAGES = mapOf(
            "com.nu.production" to "Nubank",
            "br.com.intermedium" to "Inter",
            "com.mercadopago.wallet" to "Mercado Pago",
            "com.picpay" to "PicPay",
            "com.itau" to "Itaú",
            "com.itau.pers" to "Itaú",
            "com.bradesco" to "Bradesco",
            "com.bradesco.next" to "Next",
            "com.santander.app" to "Santander",
            "br.com.bb.android" to "Banco do Brasil",
            "br.com.gabba.Caixa" to "Caixa",
            "br.gov.caixa.tem" to "Caixa Tem",
            "com.c6bank.app" to "C6 Bank",
            "br.com.uol.ps.myaccount" to "PagBank"
        )
        private val EXECUTOR = Executors.newSingleThreadExecutor()
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        if (sbn == null) return
        val pkg = sbn.packageName ?: return
        val isWhatsApp = WHATSAPP_PACKAGES.contains(pkg)
        val bankName = BANK_PACKAGES[pkg]
        if (!isWhatsApp && bankName == null) return

        val notification = sbn.notification ?: return
        if ((notification.flags and Notification.FLAG_GROUP_SUMMARY) != 0) return

        val prefs = applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val serverUrl = (prefs.getString("server_url", "") ?: "").trim().trimEnd('/')
        val webhookToken = (prefs.getString("webhook_token", "") ?: "").trim()
        if (serverUrl.isEmpty() || webhookToken.isEmpty()) return

        if (isWhatsApp && !prefs.getBoolean("enabled", false)) return
        if (bankName != null && !prefs.getBoolean("bank_enabled", false)) return

        val extras = notification.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim().orEmpty()
        val bigText = extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString()?.trim().orEmpty()
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString()?.trim().orEmpty()
        val convTitle = extras.getCharSequence("android.conversationTitle")?.toString()?.trim().orEmpty()

        val message = if (bigText.isNotEmpty()) bigText else text
        if (message.isEmpty()) return

        val isoFmt = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
        isoFmt.timeZone = TimeZone.getTimeZone("UTC")
        val receivedAt = isoFmt.format(Date(sbn.postTime))
        val userSlug = (prefs.getString("user_slug", "adriel") ?: "adriel").trim()

        if (isWhatsApp) {
            val appLabel = if (pkg == "com.whatsapp.w4b") "WhatsApp Business" else "WhatsApp"
            val sender = if (title.isNotEmpty()) title else "Contato WhatsApp"
            val groupName = if (convTitle.isNotEmpty() && convTitle != title) convTitle else ""

            val payload = JSONObject().apply {
                put("app", appLabel)
                put("title", title)
                put("sender", sender)
                put("group", groupName)
                put("message", message)
                put("user_slug", userSlug)
                put("received_at", receivedAt)
            }
            EXECUTOR.execute {
                sendToServer(
                    endpoint = "$serverUrl/api/webhooks/whatsapp",
                    webhookToken = webhookToken,
                    jsonBody = payload.toString(),
                    timestamp = receivedAt,
                    isBank = false,
                )
            }
        } else if (bankName != null) {
            val defaultScope = (prefs.getString("default_bank_scope", "personal") ?: "personal").trim()
            val payload = JSONObject().apply {
                put("package", pkg)
                put("bank", bankName)
                put("title", title)
                put("message", message)
                put("user_slug", userSlug)
                put("scope", defaultScope)
                put("received_at", receivedAt)
            }
            EXECUTOR.execute {
                sendToServer(
                    endpoint = "$serverUrl/api/webhooks/bank-notification",
                    webhookToken = webhookToken,
                    jsonBody = payload.toString(),
                    timestamp = receivedAt,
                    isBank = true,
                )
            }
        }
    }

    private fun sendToServer(
        endpoint: String,
        webhookToken: String,
        jsonBody: String,
        timestamp: String,
        isBank: Boolean,
    ) {
        val prefs = applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val countKey = if (isBank) "bank_forwarded_count" else "forwarded_count"
        val timeKey = if (isBank) "last_bank_forwarded_at" else "last_forwarded_at"
        val errKey = if (isBank) "last_bank_error" else "last_error"

        var conn: HttpURLConnection? = null
        try {
            val url = URL(endpoint)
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
                val count = prefs.getInt(countKey, 0) + 1
                prefs.edit()
                    .putInt(countKey, count)
                    .putString(timeKey, timestamp)
                    .putString(errKey, "")
                    .apply()
            } else {
                prefs.edit().putString(errKey, "HTTP $code").apply()
            }
        } catch (e: Exception) {
            prefs.edit().putString(errKey, e.message ?: "Erro de rede").apply()
        } finally {
            conn?.disconnect()
        }
    }
}
