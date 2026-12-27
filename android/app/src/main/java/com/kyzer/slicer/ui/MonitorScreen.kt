package com.kyzer.slicer.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Tab
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Heater
import com.kyzer.slicer.net.PrintJob
import com.kyzer.slicer.net.Status
import com.kyzer.slicer.net.Tray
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
        OfflineSection(ui, model)
        return@Page
    }
    CameraTile(model.api, ui.camera, model::showCamera)
    val job = status.job
    Section {
        if (job != null && !status.idle) {
            Progress(job, status, ui, model)
        } else {
            Text(step(status), style = MaterialTheme.typography.titleMedium)
            Muted("Aucune impression en cours.")
        }
    }
    Section("Températures", "Actuelle / cible") {
        Temperature("Buse", status.nozzle)
        Temperature("Plateau", status.bed)
        Temperature("Caisson", Heater(status.chamber, null))
    }
    FilamentSection(status, model)
}

@Composable
fun OfflineSection(ui: Ui, model: SlicerViewModel) = Section("Imprimante hors ligne") {
    Text(ui.serverError ?: ui.status?.error ?: "Connexion au serveur…")
    PlainButton("Ouvrir les réglages") { model.show(Tab.Settings) }
}

@Composable
private fun Progress(job: PrintJob, status: Status, ui: Ui, model: SlicerViewModel) {
    var stopping by remember { mutableStateOf(false) }
    val picture = filePicture(model, job.filename, ui.files?.firstOrNull { it.name == job.filename }?.created)
    Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        Piece(picture, Modifier.size(92.dp).clip(MaterialTheme.shapes.medium))
        Column(Modifier.weight(1f), Arrangement.spacedBy(6.dp)) {
            Text(job.filename.removeSuffix(".gcode"), fontSize = 17.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(
                step(status),
                Modifier.clip(MaterialTheme.shapes.small).background(Color(0xFF0C3A63)).padding(horizontal = 10.dp, vertical = 4.dp),
                color = Color(0xFF7CC0FF), fontSize = 13.sp, fontWeight = FontWeight.Medium,
            )
            Text("${job.progress} %", color = Palette.BlueText, fontSize = 28.sp, lineHeight = 34.sp, fontWeight = FontWeight.Bold)
        }
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (status.paused) {
                IconTile(R.drawable.ic_play, "Reprendre") { model.command("resume") }
            } else {
                IconTile(R.drawable.ic_pause, "Mettre en pause", enabled = status.printing) { model.command("pause") }
            }
            IconTile(R.drawable.ic_stop, "Arrêter l'impression", tint = Palette.Red) { stopping = true }
        }
    }
    Box(Modifier.fillMaxWidth().height(8.dp).clip(MaterialTheme.shapes.small).background(Palette.Control)) {
        Box(Modifier.fillMaxWidth((job.progress / 100f).coerceIn(0f, 1f)).height(8.dp).clip(MaterialTheme.shapes.small).background(Palette.BrightBlue))
    }
    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
        Text("Couche ${job.layer ?: "–"} / ${job.layers ?: "–"}")
        job.remaining?.let { left ->
            val end = SimpleDateFormat("HH:mm", Locale.FRANCE).format(Date(System.currentTimeMillis() + left * 1000L))
            Text("Reste ${duration(left)} · fin $end")
        }
    }
    if (stopping) {
        ConfirmDialog("Arrêter l'impression ?", "Elle ne pourra pas reprendre.", "Arrêter", { stopping = false }) {
            model.command("stop", JSONObject().put("confirm", true))
        }
    }
}

@Composable
private fun Temperature(label: String, heater: Heater) = Row(Modifier.fillMaxWidth().heightIn(min = 32.dp), verticalAlignment = Alignment.CenterVertically) {
    Text(label, Modifier.weight(1f))
    Text(
        buildAnnotatedString {
            withStyle(SpanStyle(fontWeight = FontWeight.Medium)) { append("${degrees(heater.current)} °C") }
            heater.target?.takeIf { it > 0 }?.let { withStyle(SpanStyle(color = Palette.Muted)) { append(" / ${degrees(it)} °C") } }
        },
    )
}

/** Les bobines, celle de la buse entourée de bleu. On en touche une pour la charger ou la décharger. */
@Composable
private fun FilamentSection(status: Status, model: SlicerViewModel) = Section("Filament") {
    if (status.trays.isEmpty()) {
        Muted("Aucun Canvas détecté.")
        return@Section
    }
    var picked by rememberSaveable { mutableStateOf<Int?>(null) }
    var moving by remember { mutableStateOf<Boolean?>(null) }
    val tray = status.trays.firstOrNull { it.id == picked && it.loaded }
    status.trays.chunked(4).forEach { row ->
        Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(6.dp)) {
            row.forEach { SpoolTile(it, it.id == tray?.id, Modifier.weight(1f)) { picked = if (it.id == picked) null else it.id } }
            repeat(4 - row.size) { Box(Modifier.weight(1f)) }
        }
    }
    Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
        PlainButton("Charger", Modifier.weight(1f), status.idle && tray?.active == false) { moving = true }
        PlainButton("Décharger", Modifier.weight(1f), status.idle && tray?.active == true) { moving = false }
    }
    if (!status.idle) Muted("Charger et décharger : possible quand l'imprimante est au repos.")
    else if (tray == null) Muted("Touche une bobine pour la charger ou la décharger.")
    HorizontalDivider(color = Palette.Control)
    SwitchRow("Relais automatique", status.autoRefill, detail = "Passe à une bobine identique quand l'une est vide") {
        model.command("auto-refill", JSONObject().put("on", it))
    }
    val load = moving
    if (load != null && tray != null) {
        ConfirmDialog(
            "${if (load) "Charger" else "Décharger"} la bobine ${tray.label} ?",
            "L'imprimante va chauffer la buse et la déplacer. Vérifie que le plateau est vide.",
            if (load) "Charger" else "Décharger", { moving = null },
        ) { model.command("filament", JSONObject().put("tray_id", tray.id).put("load", load)) }
    }
}

@Composable
private fun SpoolTile(tray: Tray, picked: Boolean, modifier: Modifier, onClick: () -> Unit) = Column(
    modifier.clip(MaterialTheme.shapes.medium).background(if (picked) Palette.BlueTint else Color.Transparent)
        .selectable(picked, tray.loaded, Role.RadioButton, onClick).padding(vertical = 8.dp),
    horizontalAlignment = Alignment.CenterHorizontally,
) {
    Spool(if (tray.loaded) tray.colour else "", 64.dp, active = tray.active)
    Text(tray.label, Modifier.padding(top = 8.dp), fontSize = 13.sp, fontWeight = FontWeight.Medium)
    Muted(if (tray.loaded) tray.material.ifEmpty { tray.name } else "Vide")
}
