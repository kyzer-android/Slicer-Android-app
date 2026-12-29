package com.kyzer.slicer

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import androidx.core.app.NotificationCompat
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull

class MonElegoo : Application() {
    override fun onCreate() {
        super.onCreate()
        Language.load(this)
        Push.init(this)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        Language.load(this)
        Push.name(this)
    }
}

/** Où en sont les notifications sur ce téléphone, pour l'expliquer dans les réglages. */
enum class PushState { Unknown, On, NotBuilt, NoToken, NoServerKey }

/** Les nouvelles de l'imprimante, même appli fermée. Sans configuration Firebase à la compilation, tout est inactif. */
object Push {
    private const val CHANNEL = "impressions"

    /** Ouvre directement Suivi quand on touche une notification. */
    const val OPEN_MONITOR = "suivi"

    var built = false
        private set

    /** Le nom des notifications dans les réglages d'Android, à redonner quand la langue change. */
    fun name(context: Context) {
        context.getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, tr(R.string.prints), NotificationManager.IMPORTANCE_HIGH).apply {
                description = tr(R.string.print_finished_empty_spool_or_fault)
            },
        )
    }

    fun init(context: Context) {
        name(context)
        if (BuildConfig.FB_APP_ID.isEmpty()) return
        FirebaseApp.initializeApp(
            context,
            FirebaseOptions.Builder().setApplicationId(BuildConfig.FB_APP_ID).setApiKey(BuildConfig.FB_API_KEY)
                .setProjectId(BuildConfig.FB_PROJECT).setGcmSenderId(BuildConfig.FB_SENDER).build(),
        )
        built = true
    }

    /** L'adresse de ce téléphone chez Google, ou null s'il ne la donne pas (pas d'internet, pas de services Google). */
    suspend fun token(): String? {
        if (!built) return null
        val answer = CompletableDeferred<String?>()
        FirebaseMessaging.getInstance().token.addOnCompleteListener { answer.complete(if (it.isSuccessful) it.result else null) }
        return withTimeoutOrNull(20_000) { answer.await() }
    }

    fun allowed(context: Context) = context.getSystemService(NotificationManager::class.java).areNotificationsEnabled()

    fun show(context: Context, title: String, text: String) {
        val open = PendingIntent.getActivity(
            context, 0,
            Intent(context, MainActivity::class.java).putExtra(OPEN_MONITOR, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val notification = NotificationCompat.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_print)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(open)
            .build()
        // Une par événement : la fin d'une impression ne cache pas la panne d'avant. Sans autorisation, Android l'ignore.
        context.getSystemService(NotificationManager::class.java).notify(System.currentTimeMillis().toInt(), notification)
    }
}

class PushService : FirebaseMessagingService() {
    override fun onMessageReceived(message: RemoteMessage) {
        val title = message.data["title"] ?: return
        Push.show(this, title, message.data["text"].orEmpty())
    }

    // L'adresse est renvoyée au serveur à chaque ouverture de l'appli : rien à faire ici.
    override fun onNewToken(token: String) = Unit
}
