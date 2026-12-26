package com.kyzer.slicer.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Tab
import com.kyzer.slicer.Ui
import com.kyzer.slicer.maj.UpdateState

private val Tabs = listOf(
    Triple(Tab.Print, "Imprimer", R.drawable.ic_print),
    Triple(Tab.Monitor, "Suivi", R.drawable.ic_monitor),
    Triple(Tab.Control, "Contrôle", R.drawable.ic_control),
    Triple(Tab.Files, "Fichiers", R.drawable.ic_files),
    Triple(Tab.Settings, "Réglages", R.drawable.ic_settings),
)

@Composable
fun SlicerApp(model: SlicerViewModel) = SlicerTheme {
    val ui by model.ui.collectAsStateWithLifecycle()
    val update by model.updater.state.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(ui.message) {
        ui.message?.let {
            snackbar.showSnackbar(it, withDismissAction = true, duration = SnackbarDuration.Long)
            model.dismissMessage()
        }
    }
    Scaffold(
        snackbarHost = { SnackbarHost(snackbar) },
        topBar = { TopStatus(ui) },
        bottomBar = {
            NavigationBar {
                Tabs.forEach { (tab, label, icon) ->
                    NavigationBarItem(
                        selected = ui.tab == tab,
                        onClick = { model.show(tab) },
                        icon = { Icon(painterResource(icon), contentDescription = null) },
                        label = { Text(label, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                    )
                }
            }
        },
    ) { margins ->
        Column(Modifier.fillMaxSize().padding(margins)) {
            UpdateBanner(update, model::update)
            when (ui.tab) {
                Tab.Print -> PrintScreen(ui, model)
                Tab.Monitor -> MonitorScreen(ui, model)
                Tab.Control -> ControlScreen(ui, model)
                Tab.Files -> FilesScreen(ui, model)
                Tab.Settings -> SettingsScreen(ui, model)
            }
        }
    }
}

/** Toujours visible : l'état de l'imprimante, ou ce que l'appli est en train de faire. */
@Composable
private fun TopStatus(ui: Ui) {
    Surface(color = MaterialTheme.colorScheme.surfaceContainer) {
        Column(Modifier.fillMaxWidth().statusBarsPadding()) {
            Text(
                headline(ui),
                Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                style = MaterialTheme.typography.titleMedium,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (ui.busy != null) LinearProgressIndicator(Modifier.fillMaxWidth())
        }
    }
}

fun headline(ui: Ui): String {
    val status = ui.status
    return when {
        ui.busy != null -> ui.busy
        !ui.configured -> "Slicer Centauri"
        ui.serverError != null -> ui.serverError
        status == null -> "Connexion au serveur…"
        !status.online -> "Imprimante hors ligne"
        status.job != null && !status.idle -> "${step(status)} · ${status.job.progress} % · reste ${duration(status.job.remaining)}"
        else -> "${status.name} : ${status.state.lowercase()}"
    }
}

@Composable
private fun UpdateBanner(state: UpdateState, onUpdate: () -> Unit) {
    val (text, action) = when (state) {
        is UpdateState.Required -> (state.error ?: "Nouvelle version ${state.version.name}") to "Installer"
        is UpdateState.Downloading -> "Téléchargement de la mise à jour… ${state.percent} %" to null
        is UpdateState.Ready -> (state.error ?: "Mise à jour prête") to if (state.installing) null else "Installer"
        else -> return
    }
    Surface(color = MaterialTheme.colorScheme.primaryContainer, contentColor = MaterialTheme.colorScheme.onPrimaryContainer) {
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            Text(text, Modifier.weight(1f).padding(vertical = 12.dp))
            if (action != null) TextButton(onUpdate) { Text(action) }
        }
    }
}
