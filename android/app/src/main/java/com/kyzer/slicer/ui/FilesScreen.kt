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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kyzer.slicer.R
import com.kyzer.slicer.Reprint
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.HistoryEntry
import com.kyzer.slicer.net.PrinterFile
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun FilesScreen(ui: Ui, model: SlicerViewModel) {
    ui.reprint?.let { return ReprintPage(it, ui, model) }
    var tab by rememberSaveable { mutableIntStateOf(0) }
    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp).padding(top = 12.dp), Arrangement.spacedBy(12.dp)) {
        // Toucher un onglet relit aussi la liste sur l'imprimante.
        Choices(listOf(0 to "Sur l'imprimante", 1 to "Historique"), tab) { tab = it; model.refreshFiles() }
        val files = ui.files
        val history = ui.history
        when {
            (if (tab == 0) files else history) == null -> Muted(if (ui.serverError != null || ui.status?.online == false) "Imprimante non connectée." else "Lecture…")
            tab == 0 && files.isNullOrEmpty() -> Muted("Aucun fichier dans la mémoire de l'imprimante.")
            tab == 1 && history.isNullOrEmpty() -> Muted("Aucune impression dans l'historique.")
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
            Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                TextButton({ model.prepareReprint(file) }, enabled = ui.busy == null && ui.status?.idle == true) { Text("Imprimer") }
                IconButton({ deleting = true }, enabled = ui.busy == null) {
                    Icon(painterResource(R.drawable.ic_trash), "Supprimer ${file.name.removeSuffix(".gcode")}", Modifier.size(20.dp), tint = Palette.Muted)
                }
            }
        }
        if (deleting) {
            ConfirmDialog("Supprimer ce fichier ?", "« ${file.name} » sera effacé de l'imprimante.", "Supprimer", { deleting = false }) { model.deleteFile(file) }
        }
    }

@Composable
private fun HistoryTile(entry: HistoryEntry, ui: Ui, model: SlicerViewModel) =
    Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.medium, color = Palette.Card, contentColor = Palette.Text) {
        val name = entry.filename.removeSuffix(".gcode")
        Row(Modifier.padding(10.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
            Box(
                Modifier.size(78.dp).clip(MaterialTheme.shapes.medium)
                    .clickable(entry.video != null && ui.busy == null, "Lire la vidéo de $name", Role.Button) { model.openVideo(entry) },
            ) {
                Piece(
                    filePicture(model, entry.filename, ui.files?.firstOrNull { it.name == entry.filename }?.created),
                    Modifier.fillMaxSize(),
                )
                if (entry.video != null) {
                    Box(
                        Modifier.align(Alignment.BottomStart).padding(4.dp).size(26.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.7f)),
                        Alignment.Center,
                    ) { Icon(painterResource(R.drawable.ic_play), "Lire la vidéo de $name", Modifier.size(14.dp), tint = Color.White) }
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
                Muted(entry.begin?.let { SimpleDateFormat("d MMMM, HH:mm", Locale.FRANCE).format(Date(it * 1000)) } ?: "Date inconnue")
                Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
                    Text(
                        entry.result, style = MaterialTheme.typography.bodyMedium,
                        color = when (entry.result) {
                            "Terminée" -> Palette.GreenText
                            "Interrompue" -> Palette.RedText
                            else -> Palette.Muted
                        },
                    )
                    Muted(videoText(entry))
                }
                if (entry.toRender != null) TextButton({ model.renderVideo(entry) }, enabled = ui.busy == null) { Text("Créer la vidéo") }
            }
        }
    }

fun videoText(entry: HistoryEntry): String = when (entry.timelapse) {
    "ready" -> "Vidéo" + (entry.videoBytes?.let { " · ${megabytes(it)}" } ?: "")
    "to_render" -> "Vidéo à créer"
    "failed" -> "Vidéo ratée"
    else -> "Pas de vidéo"
}

/** Relancer un fichier déjà tranché : on associe seulement les bobines. */
@Composable
private fun ReprintPage(r: Reprint, ui: Ui, model: SlicerViewModel) = Page {
    var picking by remember { mutableStateOf<Int?>(null) }
    var confirm by remember { mutableStateOf(false) }
    val complete = r.trays.isEmpty() || r.file.colours.all { c -> r.trays.any { it.id == r.chosen[c.slot] && it.loaded } }
    val picture = filePicture(model, r.file.name, r.file.created)
    PieceSection(
        picture, r.file.name.removeSuffix(".gcode"), "Déjà tranché, sur l'imprimante",
        r.file.seconds, r.file.grams, r.file.layers, onClose = { model.editReprint { null } }, onView = { model.viewFile(r.file.name, picture) },
    )
    Section(if (r.file.colours.size > 1) "Bobines" else "Bobine") {
        r.file.colours.forEach { colour ->
            TrayRow(
                "${if (r.file.colours.size > 1) "Couleur ${colour.slot + 1} · tranchée" else "Tranchée"} pour du ${colour.material.ifEmpty { "filament inconnu" }}",
                colour.colour.ifEmpty { null }, r.trays.firstOrNull { it.id == r.chosen[colour.slot] },
            ) { picking = colour.slot }
        }
    }
    Section("Options") {
        PlateChoice(r.textured) { value -> model.editReprint { it.copy(textured = value) } }
        SwitchRow("Timelapse", r.timelapse) { value -> model.editReprint { it.copy(timelapse = value) } }
    }
    val connected = present(ui.status)
    MainButton("Imprimer", complete && connected && ui.busy == null) { confirm = true }
    if (confirm && connected) LaunchDialog(r.file.seconds, r.file.grams, r.textured, r.direct, ui, { confirm = false }) { model.startReprint() }
    picking?.let { slot ->
        val material = r.file.colours.firstOrNull { it.slot == slot }?.material.orEmpty()
        TraySheet(r.trays.filter { r.accepts(slot, it) }, r.chosen[slot], material, { picking = null }) { tray ->
            picking = null
            model.editReprint { it.copy(chosen = it.chosen + (slot to tray.id)) }
        }
    }
}
