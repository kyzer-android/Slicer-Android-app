package com.kyzer.slicer

import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.kyzer.slicer.ui.SlicerApp
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val model: SlicerViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // L'appli est toujours sombre : les icônes d'Android restent claires, même sur un téléphone en thème clair.
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT))
        setContent { SlicerApp(model) }
        // Une rotation recrée l'écran avec le même fichier : on ne l'ouvre qu'une fois.
        if (savedInstanceState == null) receive(intent)
        model.registerPhone()
        lifecycleScope.launch { repeatOnLifecycle(Lifecycle.State.STARTED) { model.follow() } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        receive(intent)
    }

    private fun receive(intent: Intent) {
        val uri = when (intent.action) {
            Intent.ACTION_VIEW -> intent.data
            Intent.ACTION_SEND -> shared(intent)
            else -> null
        }
        val text = if (intent.action == Intent.ACTION_SEND) intent.getCharSequenceExtra(Intent.EXTRA_TEXT) else null
        // Un fichier passe avant le texte qui l'accompagne.
        if (uri != null) model.open(uri) else if (text != null) model.openShared(text.toString())
        if (intent.getBooleanExtra(Push.OPEN_MONITOR, false)) model.show(Tab.Monitor)
    }

    @Suppress("DEPRECATION")
    private fun shared(intent: Intent): Uri? =
        if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java) else intent.getParcelableExtra(Intent.EXTRA_STREAM)
}
