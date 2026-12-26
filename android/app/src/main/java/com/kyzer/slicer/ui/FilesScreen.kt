package com.kyzer.slicer.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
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
    Column(Modifier.fillMaxSize()) {
        TabRow(tab) {
            listOf("Sur l'imprimante", "Historique").forEachIndexed { index, title ->
                Tab(tab == index, { tab = index }, Modifier.heightIn(min = 48.dp)) { Text(title) }
            }
        }
        LazyColumn(Modifier.fillMaxSize().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item { TextButton(model::refreshFiles) { Text("Actualiser") } }
            if (tab == 0) {
                ui.files?.let { files ->
                    items(files, key = { it.name }) { FileCard(it, ui, model) }
                    if (files.isEmpty()) item { Muted("Aucun fichier dans la mémoire de l'imprimante.") }
                } ?: item { Muted(if (ui.status?.online == false) "L'imprimante est hors ligne." else "Lecture…") }
            } else {
                ui.history?.let { history ->
                    items(history, key = { it.id }) { HistoryCard(it, ui, model) }
                    if (history.isEmpty()) item { Muted("Aucune impression dans l'historique.") }
                } ?: item { Muted(if (ui.status?.online == false) "L'imprimante est hors ligne." else "Lecture…") }
            }
            item { Text("", Modifier.padding(4.dp)) }
        }
    }
}

@Composable
private fun FileCard(file: PrinterFile, ui: Ui, model: SlicerViewModel) = Section {
    var deleting by remember { mutableStateOf(false) }
    Text(file.name.removeSuffix(".gcode"), fontWeight = FontWeight.SemiBold)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        file.colours.filter { it.colour.isNotEmpty() }.forEach { Swatch(it.colour, 20) }
        Muted("${duration(file.seconds)} · ${grams(file.grams)}")
    }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Button({ model.prepareReprint(file) }, enabled = ui.busy == null && ui.status?.idle == true) { Text("Imprimer") }
        TextButton({ deleting = true }, enabled = ui.busy == null) { Text("Supprimer", color = MaterialTheme.colorScheme.error) }
    }
    if (deleting) {
        ConfirmDialog("Supprimer ce fichier ?", "« ${file.name} » sera effacé de l'imprimante.", "Supprimer", { deleting = false }) { model.deleteFile(file) }
    }
}

@Composable
private fun HistoryCard(entry: HistoryEntry, ui: Ui, model: SlicerViewModel) = Section {
    Text(entry.filename.removeSuffix(".gcode"), fontWeight = FontWeight.SemiBold)
    val date = entry.begin?.let { SimpleDateFormat("d MMMM 'à' HH:mm", Locale.FRANCE).format(Date(it * 1000)) } ?: "Date inconnue"
    Muted("$date · ${entry.result.lowercase()}")
    when (entry.timelapse) {
        "ready" -> OutlinedButton({ model.openVideo(entry) }, enabled = ui.busy == null) { Text("Voir le timelapse") }
        "to_render" -> OutlinedButton({ model.renderVideo(entry) }, enabled = ui.busy == null) { Text("Créer la vidéo du timelapse") }
        "failed" -> Muted("Timelapse : la création de la vidéo a échoué.")
    }
}

/** Relancer un fichier déjà tranché : on associe seulement les bobines. */
@Composable
private fun ReprintPage(r: Reprint, ui: Ui, model: SlicerViewModel) = Page {
    var picking by remember { mutableStateOf<Int?>(null) }
    val complete = r.trays.isEmpty() || r.file.colours.all { c -> r.trays.any { it.id == r.chosen[c.slot] && it.loaded } }
    Section("Relancer ${r.file.name.removeSuffix(".gcode")}") {
        Muted("${duration(r.file.seconds)} · ${grams(r.file.grams)}")
        r.file.colours.forEach { colour ->
            val tray = r.trays.firstOrNull { it.id == r.chosen[colour.slot] }
            PickRow(
                "Couleur ${colour.slot + 1} · tranchée pour du ${colour.material.ifEmpty { "filament inconnu" }}",
                tray?.let { "${it.label} : ${it.title}" } ?: "Choisir une bobine",
                leading = { Swatch(tray?.colour ?: colour.colour, 32) },
            ) { picking = colour.slot }
        }
    }
    Section("Face du plateau") {
        Choices(listOf(true to "Texturée", false to "Lisse"), r.textured) { value -> model.editReprint { it.copy(textured = value) } }
        SwitchRow("Timelapse", r.timelapse) { value -> model.editReprint { it.copy(timelapse = value) } }
        AdvancedOptions(r.levelingOn, r.leveling) { value -> model.editReprint { it.copy(levelingOn = value) } }
    }
    var confirm by remember { mutableStateOf(false) }
    Button({ confirm = true }, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = complete && ui.busy == null) { Text("Imprimer") }
    TextButton({ model.editReprint { null } }) { Text("Annuler") }
    if (confirm) ConfirmDialog("Lancer l'impression ?", "Vérifie que le plateau est vide.", "Imprimer", { confirm = false }, model::startReprint)
    picking?.let { slot ->
        TrayDialog("Bobine", r.trays, r.chosen[slot], { picking = null }) { tray ->
            picking = null
            model.editReprint { it.copy(chosen = it.chosen + (slot to tray.id)) }
        }
    }
}
