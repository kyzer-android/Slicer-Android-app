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
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Change
import com.kyzer.slicer.net.Conversion

private val Materials = listOf("PLA" to "PLA", "PETG" to "PETG", "ABS" to "ABS/ASA", "TPU" to "TPU")
private val Firmness = listOf("soft" to "Souple", "normal" to "Normal", "firm" to "Ferme")

/** Au-dessus de « Trancher » : adapter la pièce à une autre matière, sans rien connaître au tranchage. */
@Composable
fun ConvertButton(draft: Draft, ui: Ui, model: SlicerViewModel) {
    var asking by remember { mutableStateOf(false) }
    PlainButton(if (draft.conversion == null) "Convertir" else "Changer de matière", Modifier.fillMaxWidth(), ui.busy == null && draft.trays != null) { asking = true }
    if (asking) ConvertDialog(draft.conversion, { asking = false }, model::convert)
}

@Composable
private fun ConvertDialog(current: Conversion?, onDismiss: () -> Unit, onConvert: (String, String) -> Unit) {
    var material by remember { mutableStateOf(current?.material) }
    var firmness by remember { mutableStateOf(current?.firmness ?: "normal") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Convertir") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Dans quelle matière veux-tu imprimer cette pièce ? Ses réglages seront adaptés à la matière et à sa taille.")
                Choices(Materials.take(2), material) { material = it }
                Choices(Materials.drop(2), material) { material = it }
                if (material == "TPU") {
                    Text("Souplesse de la pièce")
                    Choices(Firmness, firmness) { firmness = it }
                }
            }
        },
        confirmButton = { TextButton({ onDismiss(); material?.let { onConvert(it, firmness) } }, enabled = material != null) { Text("Convertir") } },
        dismissButton = { TextButton(onDismiss) { Text("Annuler") } },
    )
}

/** Ce que la conversion change, avec les deux réglages qu'on peut encore corriger. */
@Composable
fun ConversionSection(conversion: Conversion, draft: Draft, ui: Ui, model: SlicerViewModel) = Section("Converti en ${conversion.label}") {
    InfillAndWalls(draft, model)
    Muted("Avant : ${conversion.infillBefore} % et ${conversion.wallsBefore} parois. Conseillé : ${conversion.infill} % et ${conversion.walls}.")
    conversion.changes.forEach { ValueRow(it.label, changeText(it)) }
    ValueRow("Températures et ventilation", "profil Elegoo")
    conversion.notes.forEach { Muted(it) }
    PlainButton("Annuler la conversion", Modifier.fillMaxWidth(), ui.busy == null && !draft.slicing, onClick = model::cancelConversion)
}

fun changeText(change: Change): String = if (change.before.isEmpty()) change.after else "${change.before} → ${change.after}"

/** Matière du modèle et de la bobine choisie quand elles diffèrent : ses réglages ne sont alors pas faits pour elle. */
fun otherMaterial(draft: Draft): Pair<String, String>? = draft.slots.firstNotNullOfOrNull { slot ->
    val wanted = draft.model.filaments.getOrNull(slot)?.material.orEmpty()
    val loaded = draft.trays?.trays?.firstOrNull { it.id == draft.chosen[slot] }?.material.orEmpty()
    if (wanted.isEmpty() || loaded.isEmpty() || family(wanted) == family(loaded)) null else wanted to loaded
}

private fun family(material: String) = material.uppercase().let { if (it == "ASA") "ABS" else it }

/** Bloque le lancement : avec le CANVAS branché, l'imprimante couperait le TPU pour charger une autre bobine. */
@Composable
fun UnplugDialog(onDismiss: () -> Unit) = AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text("Débranche d'abord le CANVAS") },
    text = {
        Text(
            "L'imprimante le voit encore. Elle pourrait couper le TPU pour charger une autre bobine.\n\n" +
                "1. Éteins l'imprimante.\n" +
                "2. Débranche le connecteur du CANVAS.\n" +
                "3. Fais passer le TPU par l'adaptateur jusqu'à la tête, capot retiré.\n" +
                "4. Rallume. Sur l'écran, déclare du TPU, puis charge-le.\n" +
                "5. Reviens ici : ta pièce tranchée t'attend.",
        )
    },
    confirmButton = { TextButton(onDismiss) { Text("J'ai compris") } },
)
