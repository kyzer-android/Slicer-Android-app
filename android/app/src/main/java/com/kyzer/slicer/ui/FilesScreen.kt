package com.kyzer.slicer.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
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
import com.kyzer.slicer.net.arranged
import com.kyzer.slicer.net.otherProfile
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
        if (tab == 0) FilesHeader(ui, model)
        val files = remember(ui.files, ui.filesByName) { ui.files?.arranged(ui.filesByName) }
        val history = ui.history
        when {
            (if (tab == 0) files else history) == null -> Muted(if (ui.serverError != null || ui.status?.online == false) tr(R.string.printer_not_connected) else tr(R.string.loading))
            tab == 0 && files.isNullOrEmpty() -> Muted(tr(R.string.no_files_in_the_printers_memory))
            tab == 1 && history.isNullOrEmpty() -> Muted(tr(R.string.no_prints_in_the_history))
            tab == 0 -> LazyVerticalGrid(
                GridCells.Fixed(if (ui.filesGrid) 2 else 1), Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(bottom = 12.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) { items(files.orEmpty(), key = { it.name }) { FileTile(it, ui, model) } }
            else -> LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                items(history.orEmpty(), key = { it.id }) { HistoryTile(it, ui, model) }
            }
        }
        if (tab == 0) ui.selection?.let { SelectionBar(it, ui, model) }
    }
}

/** La place prise, puis le tri et l'affichage. */
@Composable
private fun FilesHeader(ui: Ui, model: SlicerViewModel) = Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    ui.storage?.let { s ->
        SpaceLine(
            tr(R.string.printer_2), if (s.printerUsed == null || s.printerTotal == null) null else s.printerUsed / s.printerTotal.toFloat(),
            if (s.printerUsed == null) tr(R.string.not_connected) else if (s.printerTotal == null) tr(R.string.of_g_codes, space(s.printerUsed))
            else tr(R.string.used_out_of, space(s.printerUsed), space(s.printerTotal)),
        )
        SpaceLine(
            tr(R.string.server), s.serverUsed / (s.serverUsed + s.serverFree).coerceAtLeast(1).toFloat(),
            tr(R.string.used_and_free, space(s.serverUsed), space(s.serverFree)),
        )
    }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Muted(ui.files?.size?.let { if (it > 1) tr(R.string.files_count, it) else "" }.orEmpty(), Modifier.weight(1f))
        TextButton({ model.sortFiles(!ui.filesByName) }) { Text(if (ui.filesByName) tr(R.string.sorted_by_name) else tr(R.string.newest_first)) }
        IconButton({ model.showFilesGrid(!ui.filesGrid) }) {
            Icon(
                painterResource(if (ui.filesGrid) R.drawable.ic_list else R.drawable.ic_grid),
                contentDescription = if (ui.filesGrid) tr(R.string.show_as_a_list) else tr(R.string.show_as_a_grid),
            )
        }
    }
}

/** Une ligne : où, une jauge si on connaît le total, et les chiffres. */
@Composable
private fun SpaceLine(label: String, part: Float?, detail: String) = Row(
    Modifier.fillMaxWidth(), Arrangement.spacedBy(10.dp), Alignment.CenterVertically,
) {
    Muted(label, Modifier.width(84.dp))
    Box(Modifier.weight(1f).height(6.dp).clip(CircleShape).background(if (part == null) Color.Transparent else Palette.Control)) {
        if (part != null) Box(Modifier.fillMaxWidth(part.coerceIn(0.01f, 1f)).height(6.dp).clip(CircleShape).background(if (part > 0.9f) Palette.Red else Palette.AccentBright))
    }
    Muted(detail)
}

@Composable
private fun SelectionBar(selection: Set<String>, ui: Ui, model: SlicerViewModel) {
    var deleting by remember { mutableStateOf(false) }
    BackHandler(onBack = model::endSelection)
    Row(Modifier.fillMaxWidth().padding(bottom = 6.dp), Arrangement.spacedBy(4.dp), Alignment.CenterVertically) {
        Text(if (selection.size > 1) tr(R.string.n_selected, selection.size) else tr(R.string.one_selected, selection.size), Modifier.weight(1f))
        TextButton(model::endSelection) { Text(tr(R.string.cancel)) }
        TextButton({ deleting = true }, enabled = selection.isNotEmpty() && ui.busy == null) { Text(tr(R.string.delete)) }
    }
    if (deleting) {
        ConfirmDialog(
            if (selection.size > 1) tr(R.string.delete_these_files, selection.size) else tr(R.string.delete_this_file),
            tr(R.string.they_will_be_deleted_with_their_models), tr(R.string.delete), { deleting = false }, model::deleteSelection,
        )
    }
}

/** En grille ou en ligne. Garder le doigt appuyé commence une sélection ; toucher coche ensuite. */
@Composable
private fun FileTile(file: PrinterFile, ui: Ui, model: SlicerViewModel) =
    Surface(shape = MaterialTheme.shapes.medium, color = Palette.Card, contentColor = Palette.Text) {
        val picture = filePicture(model, file.name, file.created)
        val hold = { if (ui.selection == null) model.toggleFile(file.name) }
        Box {
            if (ui.filesGrid) {
                Column {
                    Piece(picture, Modifier.fillMaxWidth().height(132.dp), onHold = hold) { model.viewFile(file.name, picture) }
                    FileText(file, Modifier.fillMaxWidth().held(hold).padding(start = 12.dp, end = 12.dp, top = 10.dp), dated = false)
                    FileButtons(file, ui, model)
                    if (file.original) SliceAgainButton(file, ui, model, Modifier.fillMaxWidth())
                }
            } else {
                Column {
                    Row(Modifier.padding(start = 10.dp, end = 10.dp, top = 10.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
                        Piece(picture, Modifier.size(64.dp).clip(MaterialTheme.shapes.medium), onHold = hold) { model.viewFile(file.name, picture) }
                        FileText(file, Modifier.weight(1f).held(hold), dated = true)
                    }
                    FileButtons(file, ui, model) { if (file.original) SliceAgainButton(file, ui, model) }
                }
            }
            ui.selection?.let { selection ->
                val checked = file.name in selection
                // Par-dessus toute la tuile : plus aucun bouton ne répond pendant la sélection.
                Box(
                    Modifier.matchParentSize().background(if (checked) Palette.Accent.copy(alpha = 0.3f) else Color.Transparent)
                        .toggleable(checked, role = Role.Checkbox) { model.toggleFile(file.name) },
                ) {
                    Box(
                        Modifier.padding(8.dp).size(26.dp).clip(RoundedCornerShape(6.dp)).background(if (checked) Palette.Accent else Palette.Card)
                            .border(2.dp, if (checked) Color.White else Palette.Muted, RoundedCornerShape(6.dp)),
                        Alignment.Center,
                    ) { if (checked) Text("✓", color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.Bold) }
                }
            }
        }
    }

@Composable
private fun FileText(file: PrinterFile, modifier: Modifier, dated: Boolean) = Column(modifier, Arrangement.spacedBy(5.dp)) {
    Text(file.name.removeSuffix(".gcode"), fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    Row(horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(
            "${duration(file.seconds)} · ${grams(file.grams)}", Modifier.weight(1f),
            style = MaterialTheme.typography.bodyMedium, color = Palette.Muted, maxLines = 1, overflow = TextOverflow.Ellipsis,
        )
        file.colours.filter { it.colour.isNotEmpty() }.take(4).forEach { Swatch(it.colour) }
    }
    if (dated) Muted(file.created?.let { SimpleDateFormat("d MMMM, HH:mm", Language.current.locale).format(Date(it * 1000)) } ?: tr(R.string.unknown_date))
}

/** [more] : un bouton de plus à côté d'« Imprimer », quand il y a la place. */
@Composable
private fun FileButtons(file: PrinterFile, ui: Ui, model: SlicerViewModel, more: @Composable () -> Unit = {}) {
    var deleting by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        // L'imprimante ne donne aucun fichier pendant qu'elle travaille.
        val idle = ui.busy == null && ui.status?.idle == true
        // Tout doit tenir dans une demi-largeur de téléphone.
        Row(Modifier.weight(1f)) {
            TextButton({ model.prepareReprint(file) }, enabled = idle, contentPadding = PaddingValues(horizontal = 8.dp)) {
                Text(tr(R.string.print), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            more()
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
    if (deleting) {
        ConfirmDialog(
            tr(R.string.delete_this_file),
            tr(R.string.will_be_deleted_from_the_printer, file.name) + if (file.original) tr(R.string.its_model_too) else "",
            tr(R.string.delete), { deleting = false },
        ) { model.deleteFile(file) }
    }
}

@Composable
private fun SliceAgainButton(file: PrinterFile, ui: Ui, model: SlicerViewModel, modifier: Modifier = Modifier) =
    TextButton({ model.sliceAgain(file) }, modifier, enabled = ui.busy == null, contentPadding = PaddingValues(horizontal = 8.dp)) {
        Text(tr(R.string.slice_again), maxLines = 1, overflow = TextOverflow.Ellipsis)
    }

/** Réagit au doigt laissé appuyé, avec une petite vibration, sans rien faire quand on touche. */
@Composable
private fun Modifier.held(onHold: () -> Unit): Modifier {
    val haptic = LocalHapticFeedback.current
    val latest by rememberUpdatedState(onHold)
    return pointerInput(Unit) {
        detectTapGestures(onLongPress = {
            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
            latest()
        })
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
        val others = r.file.colours.mapNotNull { c -> r.trays.firstOrNull { it.id == r.chosen[c.slot] } }.distinct().filter { otherProfile(r.file.slicing, it) }
        others.forEach { Warning(tr(R.string.sliced_for_this_spool_uses, r.file.slicing?.filament.orEmpty(), it.label, it.preset.orEmpty().substringBefore(" @"))) }
    }
    r.file.slicing?.let { SlicingSection(it) }
    Section(tr(R.string.options)) {
        PlateChoice(r.textured) { value -> model.editReprint { it.copy(textured = value) } }
        SwitchRow(tr(R.string.timelapse), r.timelapse) { value -> model.editReprint { it.copy(timelapse = value) } }
    }
    val connected = present(ui.status)
    MainButton(tr(R.string.print), complete && connected && ui.busy == null) { confirm = true }
    if (r.file.original) PlainButton(tr(R.string.slice_again), Modifier.fillMaxWidth(), ui.busy == null) { model.sliceAgain(r.file) }
    if (confirm && connected) LaunchDialog(r.file.seconds, r.file.grams, r.textured, r.direct, emptyList(), ui, model, { confirm = false }) { model.startReprint() }
    picking?.let { slot ->
        val material = r.file.colours.firstOrNull { it.slot == slot }?.material.orEmpty()
        TraySheet(r.trays.filter { r.accepts(slot, it) }, r.chosen[slot], material, { picking = null }) { tray ->
            picking = null
            model.editReprint { it.copy(chosen = it.chosen + (slot to tray.id)) }
        }
    }
}
