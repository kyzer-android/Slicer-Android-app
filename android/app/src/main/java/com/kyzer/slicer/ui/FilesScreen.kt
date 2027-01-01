package com.kyzer.slicer.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kyzer.slicer.Language
import com.kyzer.slicer.R
import com.kyzer.slicer.Reprint
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.HistoryEntry
import com.kyzer.slicer.net.PrinterFile
import com.kyzer.slicer.net.Slicing
import com.kyzer.slicer.tr
import java.text.SimpleDateFormat
import java.util.Date

@Composable
fun FilesScreen(ui: Ui, model: SlicerViewModel) {
    ui.reprint?.let { return ReprintPage(it, ui, model) }
    var tab by rememberSaveable { mutableIntStateOf(0) }
    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp).padding(top = 12.dp), Arrangement.spacedBy(12.dp)) {
        // Toucher un onglet relit aussi la liste sur l'imprimante.
        Choices(listOf(0 to tr(R.string.on_the_printer), 1 to tr(R.string.history)), tab) { tab = it; model.refreshFiles() }
        val files = ui.files
        val history = ui.history
        when {
            (if (tab == 0) files else history) == null -> Muted(if (ui.serverError != null || ui.status?.online == false) tr(R.string.printer_not_connected) else tr(R.string.loading))
            tab == 0 && files.isNullOrEmpty() -> Muted(tr(R.string.no_files_in_the_printers_memory))
            tab == 1 && history.isNullOrEmpty() -> Muted(tr(R.string.no_prints_in_the_history))
            tab == 0 -> LazyVerticalGrid(
                GridCells.Fixed(2), Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 12.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) { items(files.orEmpty(), key = { it.name }) { FileTile(it, ui, model) } }
            else -> LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                items(history.orEmpty(), key = { it.id }) { HistoryTile(it, ui, model) }
            }
        }
    }
}

@Composable
private fun FileTile(file: PrinterFile, ui: Ui, model: SlicerViewModel) =
    Surface(shape = MaterialTheme.shapes.medium, color = Palette.Card, contentColor = Palette.Text) {
        var deleting by remember { mutableStateOf(false) }
        Column {
            val picture = filePicture(model, file.name, file.created)
            Piece(picture, Modifier.fillMaxWidth().height(132.dp)) { model.viewFile(file.name, picture) }
            Column(Modifier.padding(start = 12.dp, end = 12.dp, top = 10.dp), Arrangement.spacedBy(5.dp)) {
                Text(file.name.removeSuffix(".gcode"), fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Row(horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "${duration(file.seconds)} · ${grams(file.grams)}", Modifier.weight(1f),
                        style = MaterialTheme.typography.bodyMedium, color = Palette.Muted, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    )
                    file.colours.filter { it.colour.isNotEmpty() }.take(4).forEach { Swatch(it.colour) }
                }
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                // L'imprimante ne donne aucun fichier pendant qu'elle travaille.
                val idle = ui.busy == null && ui.status?.idle == true
                // Tout doit tenir dans une demi-largeur de téléphone.
                TextButton({ model.prepareReprint(file) }, Modifier.weight(1f), enabled = idle, contentPadding = PaddingValues(horizontal = 8.dp)) {
                    Text(tr(R.string.print), maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                IconButton({ model.saveFile(file) }, Modifier.size(40.dp), enabled = idle) {
                    Icon(
                        painterResource(R.drawable.ic_download), tr(R.string.save_the_g_code_of, file.name.removeSuffix(".gcode")), Modifier.size(20.dp),
                        tint = if (idle) Palette.Muted else Palette.Muted.copy(alpha = 0.4f),
                    )
                }
                IconButton({ deleting = true }, Modifier.size(40.dp), enabled = ui.busy == null) {
                    Icon(painterResource(R.drawable.ic_trash), tr(R.string.delete_2, file.name.removeSuffix(".gcode")), Modifier.size(20.dp), tint = Palette.Muted)
                }
            }
        }
        if (deleting) {
            ConfirmDialog(tr(R.string.delete_this_file), tr(R.string.will_be_deleted_from_the_printer, file.name), tr(R.string.delete), { deleting = false }) { model.deleteFile(file) }
        }
    }

@Composable
private fun HistoryTile(entry: HistoryEntry, ui: Ui, model: SlicerViewModel) =
    Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.medium, color = Palette.Card, contentColor = Palette.Text) {
        val name = entry.filename.removeSuffix(".gcode")
        Row(Modifier.padding(10.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
            Box(
                Modifier.size(78.dp).clip(MaterialTheme.shapes.medium)
                    .clickable(entry.video != null && ui.busy == null, tr(R.string.play_the_video_of, name), Role.Button) { model.openVideo(entry) },
            ) {
                Piece(
                    filePicture(model, entry.filename, ui.files?.firstOrNull { it.name == entry.filename }?.created),
                    Modifier.fillMaxSize(),
                )
                if (entry.video != null) {
                    Box(
                        Modifier.align(Alignment.BottomStart).padding(4.dp).size(26.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.7f)),
                        Alignment.Center,
                    ) { Icon(painterResource(R.drawable.ic_play), tr(R.string.play_the_video_of, name), Modifier.size(14.dp), tint = Color.White) }
                    entry.videoSeconds?.let {
                        Text(
                            clock(it),
                            Modifier.align(Alignment.BottomEnd).padding(4.dp).clip(MaterialTheme.shapes.small)
                                .background(Color.Black.copy(alpha = 0.75f)).padding(horizontal = 4.dp),
                            color = Color.White, fontSize = 12.sp, lineHeight = 16.sp,
                        )
                    }
                }
            }
            Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
                Text(name, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Muted(entry.begin?.let { SimpleDateFormat("d MMMM, HH:mm", Language.current.locale).format(Date(it * 1000)) } ?: tr(R.string.unknown_date))
                Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
                    Text(
                        entry.result, style = MaterialTheme.typography.bodyMedium,
                        color = when (entry.outcome) {
                            "done" -> Palette.GreenText
                            "stopped" -> Palette.RedText
                            else -> Palette.Muted
                        },
                    )
                    Muted(videoText(entry))
                }
                if (entry.toRender != null) TextButton({ model.renderVideo(entry) }, enabled = ui.busy == null) { Text(tr(R.string.create_the_video)) }
            }
        }
    }

fun videoText(entry: HistoryEntry): String = when (entry.timelapse) {
    "ready" -> tr(R.string.video) + (entry.videoBytes?.let { " · ${megabytes(it)}" } ?: "")
    "to_render" -> tr(R.string.video_to_create)
    "failed" -> tr(R.string.video_failed)
    else -> tr(R.string.no_video)
}

@Composable
private fun SlicingSection(s: Slicing) = Section(
    tr(R.string.slicing_details), s.date?.let { SimpleDateFormat("d MMMM, HH:mm", Language.current.locale).format(Date(it * 1000)) },
) {
    listOf(
        "Filament" to s.filament,
        tr(R.string.settings_profile) to s.profile,
        tr(R.string.layer_height) to s.layer.withUnit("mm"),
        tr(R.string.walls) to s.walls,
        tr(R.string.infill_2) to s.infill,
        tr(R.string.supports) to (s.supports?.let { if (it) tr(R.string.yes) else tr(R.string.no) } ?: ""),
        tr(R.string.nozzle) to s.nozzle.withUnit("°C"),
        tr(R.string.bed) to s.bed.withUnit("°C"),
        tr(R.string.conversion) to s.conversion,
    ).filter { (_, value) -> value.isNotEmpty() }.forEach { (label, value) ->
        Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(16.dp)) {
            Text(label, color = Palette.Muted)
            Text(value, Modifier.weight(1f), textAlign = TextAlign.End)
        }
    }
}

private fun String.withUnit(unit: String) = if (isEmpty()) "" else "$this $unit"

/** Relancer un fichier déjà tranché : on associe seulement les bobines. */
@Composable
private fun ReprintPage(r: Reprint, ui: Ui, model: SlicerViewModel) = Page {
    var picking by remember { mutableStateOf<Int?>(null) }
    var confirm by remember { mutableStateOf(false) }
    val complete = r.trays.isEmpty() || r.file.colours.all { c -> r.trays.any { it.id == r.chosen[c.slot] && it.loaded } }
    val picture = filePicture(model, r.file.name, r.file.created)
    PieceSection(
        picture, r.file.name.removeSuffix(".gcode"), tr(R.string.already_sliced_on_the_printer),
        r.file.seconds, r.file.grams, r.file.layers, onClose = { model.editReprint { null } }, onView = { model.viewFile(r.file.name, picture) },
    )
    Section(if (r.file.colours.size > 1) tr(R.string.spools) else tr(R.string.spool_3)) {
        r.file.colours.forEach { colour ->
            TrayRow(
                tr(R.string.for_word, if (r.file.colours.size > 1) tr(R.string.color_sliced, colour.slot + 1) else tr(R.string.sliced), colour.material.ifEmpty { tr(R.string.unknown_filament) }),
                colour.colour.ifEmpty { null }, r.trays.firstOrNull { it.id == r.chosen[colour.slot] },
            ) { picking = colour.slot }
        }
    }
    r.file.slicing?.let { SlicingSection(it) }
    Section(tr(R.string.options)) {
        PlateChoice(r.textured) { value -> model.editReprint { it.copy(textured = value) } }
        SwitchRow(tr(R.string.timelapse), r.timelapse) { value -> model.editReprint { it.copy(timelapse = value) } }
    }
    val connected = present(ui.status)
    MainButton(tr(R.string.print), complete && connected && ui.busy == null) { confirm = true }
    if (confirm && connected) LaunchDialog(r.file.seconds, r.file.grams, r.textured, r.direct, ui, { confirm = false }) { model.startReprint() }
    picking?.let { slot ->
        val material = r.file.colours.firstOrNull { it.slot == slot }?.material.orEmpty()
        TraySheet(r.trays.filter { r.accepts(slot, it) }, r.chosen[slot], material, { picking = null }) { tray ->
            picking = null
            model.editReprint { it.copy(chosen = it.chosen + (slot to tray.id)) }
        }
    }
}
