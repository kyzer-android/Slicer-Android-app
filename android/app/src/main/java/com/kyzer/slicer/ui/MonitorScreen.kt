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
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kyzer.slicer.Language
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Fault
import com.kyzer.slicer.net.Heater
import com.kyzer.slicer.net.PrintJob
import com.kyzer.slicer.net.Status
import com.kyzer.slicer.tr
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date

/** L'étape en cours est plus parlante que l'état général : « Chauffe de la buse » plutôt que « Impression ». */
fun step(status: Status): String = if (status.idle) status.state else status.step.ifEmpty { status.state }

/** Pour l'en-tête, étroit : « Purge » plutôt que « Changement de couleur : purge ». */
fun shortStep(status: Status): String = step(status).substringAfter(" : ").replaceFirstChar { it.uppercase() }

@Composable
fun MonitorScreen(ui: Ui, model: SlicerViewModel) = Page {
    val status = ui.status
    if (status == null || !present(status)) {
        AbsentPrinter(ui, model)
        return@Page
    }
    if (status.faults.isNotEmpty()) FaultSection(status.faults)
    val job = status.job
    CameraTile(model.api, job.takeIf { !status.idle }, ui.camera, model::showCamera)
    Section {
        if (job != null && !status.idle) {
            Progress(job, status, ui, model)
        } else {
            Text(step(status), style = MaterialTheme.typography.titleMedium)
            Muted(tr(R.string.no_print_in_progress))
        }
    }
    Section(tr(R.string.temperatures), tr(R.string.current_target)) {
        Temperature(tr(R.string.nozzle), status.nozzle)
        Temperature(tr(R.string.bed), status.bed)
        Temperature(tr(R.string.chamber), Heater(status.chamber, null))
    }
    FilamentSection(status, ui, model)
    status.plug?.let { PowerSection(it, status, ui, model) }
}

/** En premier : c'est ce qui empêche l'impression d'avancer. */
@Composable
private fun FaultSection(faults: List<Fault>) = Section(if (faults.size > 1) tr(R.string.problems_reported) else tr(R.string.problem_reported)) {
    faults.forEach { fault ->
        Column {
            Text(fault.message, color = Palette.RedText, fontWeight = FontWeight.Medium)
            Text("Code ${fault.code}", color = Palette.Muted, fontSize = 12.sp)
        }
    }
}

@Composable
private fun Progress(job: PrintJob, status: Status, ui: Ui, model: SlicerViewModel) {
    var stopping by remember { mutableStateOf(false) }
    val picture = filePicture(model, job.filename, ui.files?.firstOrNull { it.name == job.filename }?.created)
    Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        Piece(picture, Modifier.size(92.dp).clip(MaterialTheme.shapes.medium)) { model.viewFile(job.filename, picture) }
        Column(Modifier.weight(1f), Arrangement.spacedBy(6.dp)) {
            Text(job.filename.removeSuffix(".gcode"), fontSize = 17.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(
                step(status),
                Modifier.clip(MaterialTheme.shapes.small).background(Palette.AccentTint).padding(horizontal = 10.dp, vertical = 4.dp),
                color = Color(0xFF8ADFD7), fontSize = 13.sp, fontWeight = FontWeight.Medium,
            )
            Text("${job.progress} %", color = Palette.AccentText, fontSize = 28.sp, lineHeight = 34.sp, fontWeight = FontWeight.Bold)
        }
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (status.paused) {
                IconTile(R.drawable.ic_play, tr(R.string.resume)) { model.command("resume") }
            } else {
                IconTile(R.drawable.ic_pause, tr(R.string.pause), enabled = status.printing) { model.command("pause") }
            }
            IconTile(R.drawable.ic_stop, tr(R.string.stop_the_print), tint = Palette.Red) { stopping = true }
        }
    }
    Box(Modifier.fillMaxWidth().height(8.dp).clip(MaterialTheme.shapes.small).background(Palette.Control)) {
        Box(Modifier.fillMaxWidth((job.progress / 100f).coerceIn(0f, 1f)).height(8.dp).clip(MaterialTheme.shapes.small).background(Palette.AccentBright))
    }
    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
        Text(tr(R.string.layer, job.layer ?: "–", job.layers ?: "–"))
        job.remaining?.let { left ->
            val end = SimpleDateFormat("HH:mm", Language.current.locale).format(Date(System.currentTimeMillis() + left * 1000L))
            Text(tr(R.string.left_ends, duration(left), end))
        }
    }
    if (status.stopping.isNotEmpty()) Text(status.stopping, color = Palette.RedText, fontWeight = FontWeight.Medium)
    if (stopping) {
        ConfirmDialog(tr(R.string.stop_the_print_2), tr(R.string.it_cant_be_resumed), tr(R.string.stop), { stopping = false }) {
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
