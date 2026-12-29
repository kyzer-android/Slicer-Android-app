package com.kyzer.slicer.maj

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build
import com.kyzer.slicer.R
import com.kyzer.slicer.tr

/** Réponses de l'installateur d'Android : demande de confirmation, puis résultat. */
class InstallReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> confirmation(intent)?.let { context.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            // Android ferme l'app pour la remplacer : rien à faire.
            PackageInstaller.STATUS_SUCCESS -> Unit
            PackageInstaller.STATUS_FAILURE_ABORTED -> onEnd?.invoke(null)
            PackageInstaller.STATUS_FAILURE_STORAGE -> onEnd?.invoke(tr(R.string.there_isnt_enough_space_on_the_phone))
            else -> onEnd?.invoke(tr(R.string.android_refused_the_installation, intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: tr(R.string.unknown_reason)))
        }
    }

    @Suppress("DEPRECATION")
    private fun confirmation(intent: Intent): Intent? =
        if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java) else intent.getParcelableExtra(Intent.EXTRA_INTENT)

    companion object {
        /** Prévient l'écran de mise à jour ; null si l'installation a simplement été refusée. Appelé sur le thread principal. */
        var onEnd: ((String?) -> Unit)? = null
    }
}
