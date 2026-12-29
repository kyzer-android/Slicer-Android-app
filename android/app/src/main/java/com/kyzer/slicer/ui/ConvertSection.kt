package com.kyzer.slicer.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.kyzer.slicer.Draft
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Change
import com.kyzer.slicer.net.Conversion
import com.kyzer.slicer.tr

private val Materials = listOf("PLA" to "PLA", "PETG" to "PETG", "ABS" to "ABS/ASA", "TPU" to "TPU")
private val Firmness get() = listOf("soft" to tr(R.string.soft), "normal" to tr(R.string.normal), "firm" to tr(R.string.firm))

/** Au-dessus de « Trancher » : adapter la pièce à une autre matière, sans rien connaître au tranchage. */
@Composable
fun ConvertButton(draft: Draft, ui: Ui, model: SlicerViewModel) {
    var asking by remember { mutableStateOf(false) }
    PlainButton(if (draft.conversion == null) tr(R.string.convert) else tr(R.string.change_material), Modifier.fillMaxWidth(), ui.busy == null && draft.trays != null) { asking = true }
    if (asking) ConvertDialog(draft.conversion, { asking = false }, model::convert)
}

@Composable
private fun ConvertDialog(current: Conversion?, onDismiss: () -> Unit, onConvert: (String, String) -> Unit) {
    var material by remember { mutableStateOf(current?.material) }
    var firmness by remember { mutableStateOf(current?.firmness ?: "normal") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(tr(R.string.convert)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(tr(R.string.which_material_do_you_want_to_print_this))
                Choices(Materials.take(2), material) { material = it }
                Choices(Materials.drop(2), material) { material = it }
                if (material == "TPU") {
                    Text(tr(R.string.flexibility_of_the_part))
                    Choices(Firmness, firmness) { firmness = it }
                }
            }
        },
        confirmButton = { TextButton({ onDismiss(); material?.let { onConvert(it, firmness) } }, enabled = material != null) { Text(tr(R.string.convert)) } },
        dismissButton = { TextButton(onDismiss) { Text(tr(R.string.cancel)) } },
    )
}

/** Ce que la conversion change, avec les deux réglages qu'on peut encore corriger. */
@Composable
fun ConversionSection(conversion: Conversion, draft: Draft, ui: Ui, model: SlicerViewModel) = Section(tr(R.string.converted_to, conversion.label)) {
    InfillAndWalls(draft, model)
    Muted(tr(R.string.before_and_walls_recommended_and, conversion.infillBefore, conversion.wallsBefore, conversion.infill, conversion.walls))
    conversion.changes.forEach { ValueRow(it.label, changeText(it)) }
    ValueRow(tr(R.string.temperatures_and_cooling), tr(R.string.elegoo_profile))
    conversion.notes.forEach { Muted(it) }
    PlainButton(tr(R.string.undo_the_conversion), Modifier.fillMaxWidth(), ui.busy == null && !draft.slicing, onClick = model::cancelConversion)
}

fun changeText(change: Change): String = if (change.before.isEmpty()) change.after else "${change.before} → ${change.after}"

/** Bloque le lancement : avec le CANVAS branché, l'imprimante couperait le TPU pour charger une autre bobine. */
@Composable
fun UnplugDialog(onDismiss: () -> Unit) = AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text(tr(R.string.unplug_the_canvas_first)) },
    text = {
        Text(
            tr(R.string.the_printer_still_sees_it_it_could_cut_the),
        )
    },
    confirmButton = { TextButton(onDismiss) { Text(tr(R.string.got_it)) } },
)
