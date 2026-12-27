package com.kyzer.slicer.ui

import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Tab
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Api
import com.kyzer.slicer.net.ApiError
import com.kyzer.slicer.net.Heater
import com.kyzer.slicer.net.PrintJob
import com.kyzer.slicer.net.Status
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** L'étape en cours est plus parlante que l'état général : « Chauffe de la buse » plutôt que « Impression ». */
fun step(status: Status): String = if (status.idle) status.state else status.step.ifEmpty { status.state }

@Composable
fun MonitorScreen(ui: Ui, model: SlicerViewModel) = Page {
    val status = ui.status
    if (status == null || !status.online) {
        Section("Imprimante hors ligne") {
            Text(ui.serverError ?: status?.error ?: "Connexion au serveur…")
            OutlinedButton({ model.show(Tab.Settings) }) { Text("Ouvrir les réglages") }
        }
        return@Page
    }
    Section {
        Text(step(status), style = MaterialTheme.typography.headlineSmall)
        val job = status.job
        if (job != null && !status.idle) Progress(job, status, ui, model) else Muted("Aucune impression en cours.")
    }
    Camera(model.api)
    Section("Températures") {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
            Temperature("Buse", status.nozzle)
            Temperature("Plateau", status.bed)
            Temperature("Caisson", Heater(status.chamber, null))
        }
    }
    Section("Bobines") {
        status.trays.forEach { tray ->
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Swatch(if (tray.loaded) tray.colour else "", 28)
                Text("${tray.label} : ${tray.title}" + if (tray.active) " (en cours)" else "")
            }
        }
        if (status.trays.isEmpty()) Muted("Aucun Canvas détecté.")
    }
}

@Composable
private fun Progress(job: PrintJob, status: Status, ui: Ui, model: SlicerViewModel) {
    var stopping by remember { mutableStateOf(false) }
    Text(job.filename.removeSuffix(".gcode"), maxLines = 2, overflow = TextOverflow.Ellipsis)
    LinearProgressIndicator({ job.progress / 100f }, Modifier.fillMaxWidth())
    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
        Text("${job.progress} %")
        Text("Couche ${job.layer ?: "–"}/${job.layers ?: "–"}")
    }
    job.remaining?.let { left ->
        val end = SimpleDateFormat("HH:mm", Locale.FRANCE).format(Date(System.currentTimeMillis() + left * 1000L))
        Text("Reste ${duration(left)}, fin vers $end")
    }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        if (status.paused) {
            Button({ model.command("resume") }, Modifier.weight(1f).heightIn(min = 48.dp)) { Text("Reprendre") }
        } else {
            OutlinedButton({ model.command("pause") }, Modifier.weight(1f).heightIn(min = 48.dp), enabled = status.printing) { Text("Pause") }
        }
        OutlinedButton(
            { stopping = true }, Modifier.weight(1f).heightIn(min = 48.dp),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
        ) { Text("Arrêter") }
    }
    if (stopping) {
        ConfirmDialog("Arrêter l'impression ?", "Elle ne pourra pas reprendre.", "Arrêter", { stopping = false }) {
            model.command("stop", JSONObject().put("confirm", true))
        }
    }
}

@Composable
private fun Temperature(label: String, heater: Heater) = Column {
    Muted(label)
    Text("${degrees(heater.current)} °C", style = MaterialTheme.typography.titleLarge)
    heater.target?.takeIf { it > 0 }?.let { Muted("cible ${degrees(it)} °C") }
}

/** La caméra ne s'allume qu'à la demande, et s'éteint quand on quitte l'écran. */
@Composable
private fun Camera(api: Api?) = Section("Caméra") {
    var on by rememberSaveable { mutableStateOf(false) }
    var full by remember { mutableStateOf(false) }
    var frame by remember { mutableStateOf<Bitmap?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    if (on && api != null) {
        LaunchedEffect(api) {
            // Les images arrivent d'un autre fil : l'affichage reste sur celui de l'écran, y compris pendant les essais.
            withContext(Dispatchers.Main.immediate) {
                error = null
                try {
                    api.camera().collect { frame = it }
                } catch (e: ApiError) {
                    error = e.message
                    on = false
                    frame = null
                }
            }
        }
        val picture = frame
        if (picture == null) {
            Muted("Ouverture de la caméra…")
        } else {
            Image(
                picture.asImageBitmap(), contentDescription = "Vue de la caméra. Toucher pour agrandir.",
                Modifier.fillMaxWidth().aspectRatio(picture.width / picture.height.toFloat()).clip(MaterialTheme.shapes.medium).clickable { full = true },
            )
            if (full) {
                Dialog({ full = false }, DialogProperties(usePlatformDefaultWidth = false)) {
                    Box(Modifier.fillMaxSize().background(Color.Black).clickable { full = false }, Alignment.Center) {
                        Image(picture.asImageBitmap(), contentDescription = "Vue de la caméra en grand. Toucher pour fermer.", Modifier.fillMaxSize(), contentScale = ContentScale.Fit)
                    }
                }
            }
        }
    }
    error?.let { Warning(it) }
    OutlinedButton({ on = !on; frame = null }) { Text(if (on) "Masquer la caméra" else "Afficher la caméra") }
}
