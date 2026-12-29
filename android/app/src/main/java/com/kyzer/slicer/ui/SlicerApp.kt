package com.kyzer.slicer.ui

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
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
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.kyzer.slicer.BuildConfig
import com.kyzer.slicer.Push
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
    val blocked by model.updater.blocking.collectAsStateWithLifecycle()
    if (blocked) return@SlicerTheme UpdateScreen(update, model::update)
    if (ui.configured) AskNotifications()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(ui.message) {
        ui.message?.let {
            snackbar.showSnackbar(it, withDismissAction = true, duration = SnackbarDuration.Long)
            model.dismissMessage()
        }
    }
    Box(Modifier.fillMaxSize()) {
        Scaffold(
            snackbarHost = { if (ui.video == null && ui.viewer == null && !ui.browsing && !ui.favouritesOpen && !ui.phoneOpen) SnackbarHost(snackbar) },
            topBar = { TopStatus(ui) },
            bottomBar = {
                NavigationBar(containerColor = Palette.Bar) {
                    Tabs.forEach { (tab, label, icon) ->
                        NavigationBarItem(
                            selected = ui.tab == tab,
                            onClick = { model.show(tab) },
                            icon = { Icon(painterResource(icon), contentDescription = null) },
                            label = { Text(label, style = MaterialTheme.typography.labelMedium, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = Palette.AccentText, selectedTextColor = Palette.AccentText, indicatorColor = Color.Transparent,
                                unselectedIconColor = Palette.Muted, unselectedTextColor = Palette.Muted,
                            ),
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
        ui.details?.let { SpoolDetails(it, ui.status?.idle == true, ui.busy == null, model) }
        ui.change?.let { SpoolSheet(it, ui, model) }
        ui.leveling?.let { reason ->
            ConfirmDialog(
                "Niveler puis imprimer ?",
                "$reason\n\nVérifie que c'est bien elle qui est posée, et que le plateau est vide. Le nivellement prend quelques minutes, " +
                    "une seule fois pour cette face, puis l'impression démarre.",
                "Niveler et imprimer", model::closeLeveling, model::levelAndPrint,
            )
        }
        ui.browser?.let { key(it.id) { BrowserScreen(it, ui, snackbar, model) } }
        // Par-dessus le navigateur : en les fermant, on y retrouve sa page.
        if (ui.favouritesOpen) FavouritesScreen(ui, snackbar, model)
        if (ui.phoneOpen) PhoneScreen(ui, snackbar, model)
        // Par-dessus le reste : en le fermant, on retrouve l'historique là où on l'avait laissé.
        ui.viewer?.let { ViewerScreen(it, model::viewFailed, model::closeViewer) }
        ui.video?.let { PlayerScreen(it, ui.busy, snackbar, model::saveVideo, model::closeVideo) }
    }
}

/** Android 13 et plus : une seule question, au premier lancement une fois le serveur réglé. Android ignore les suivantes. */
@Composable
private fun AskNotifications() {
    if (Build.VERSION.SDK_INT < 33) return
    val asking = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    var asked by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current
    LaunchedEffect(Unit) {
        if (!asked && Push.built && !Push.allowed(context)) {
            asked = true
            asking.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }
}

/** Toujours visible : l'état de l'imprimante, ou ce que l'appli est en train de faire. */
@Composable
private fun TopStatus(ui: Ui) {
    Surface(color = Palette.Bar) {
        Column(Modifier.fillMaxWidth().statusBarsPadding()) {
            Row(
                Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(horizontal = 16.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(title(ui), Modifier.semantics { heading() }, style = MaterialTheme.typography.titleLarge, maxLines = 1)
                Row(Modifier.weight(1f), Arrangement.spacedBy(8.dp, Alignment.End), Alignment.CenterVertically) {
                    if (ui.busy == null && ui.tab == Tab.Settings) {
                        Muted("Version ${BuildConfig.VERSION_NAME}")
                    } else if (ui.busy != null || ui.configured) {
                        if (ui.busy == null) {
                            Box(Modifier.size(8.dp).clip(CircleShape).background(if (present(ui.status) && ui.serverError == null) Palette.Green else Palette.Red))
                        }
                        Text(
                            stateText(ui), style = MaterialTheme.typography.bodyMedium, color = Palette.Muted,
                            textAlign = TextAlign.End, maxLines = 2, overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }
            if (ui.busy != null) LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
        }
    }
}

private fun title(ui: Ui) = when (ui.tab) {
    Tab.Print -> "Imprimer"
    Tab.Monitor, Tab.Control -> ui.status?.name?.ifEmpty { null } ?: "Mon Elegoo"
    Tab.Files -> "Fichiers"
    Tab.Settings -> "Réglages"
}

/** Le coin droit de l'en-tête. Le détail d'une erreur est donné dans l'écran lui-même. */
fun stateText(ui: Ui): String {
    val status = ui.status
    return when {
        ui.busy != null -> ui.busy
        ui.serverError != null -> "Non connectée"
        status == null -> "Connexion…"
        !present(status) -> absence(status)
        status.job != null && !status.idle -> "${shortStep(status)} · ${status.job.progress} %"
        else -> status.state
    }
}

/** Rien d'autre à l'écran tant que la nouvelle version n'est pas installée. */
@Composable
private fun UpdateScreen(state: UpdateState, onUpdate: () -> Unit) = Surface(Modifier.fillMaxSize(), color = Palette.Background, contentColor = Palette.Text) {
    Column(
        Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().padding(24.dp),
        Arrangement.spacedBy(16.dp, Alignment.CenterVertically), Alignment.CenterHorizontally,
    ) {
        Icon(painterResource(R.drawable.ic_download), contentDescription = null, Modifier.size(48.dp), tint = Palette.AccentText)
        Text("Mise à jour nécessaire", Modifier.semantics { heading() }, style = MaterialTheme.typography.titleLarge)
        val (text, error) = when (state) {
            is UpdateState.Required -> "Version ${state.version.name}, à installer avant de continuer." to state.error
            is UpdateState.Downloading -> "Téléchargement de la version ${state.version.name}… ${state.percent} %" to null
            is UpdateState.Ready -> "Version ${state.version.name} téléchargée." to state.error
            else -> "Vérification…" to null
        }
        Text(text, color = Palette.Muted, textAlign = TextAlign.Center)
        if (error != null) Warning(error)
        if (state is UpdateState.Downloading) {
            LinearProgressIndicator({ state.percent / 100f }, Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
        } else {
            MainButton("Installer", state is UpdateState.Required || (state is UpdateState.Ready && !state.installing), onUpdate)
        }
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
    Surface(color = Palette.AccentTint, contentColor = Palette.Text) {
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            Text(text, Modifier.weight(1f).padding(vertical = 12.dp))
            if (action != null) TextButton(onUpdate) { Text(action) }
        }
    }
}
