package com.kyzer.slicer.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Heater
import org.json.JSONObject

// Les quatre modes d'ElegooSlicer : Silent, Balanced, Sport et Ludicrous.
private val Speeds = listOf("silencieux" to "Silencieux", "normal" to "Équilibré", "sport" to "Sport", "extreme" to "Extrême")
private val Fans = listOf("piece" to "Pièce", "auxiliaire" to "Auxiliaire", "caisson" to "Caisson")

@Composable
fun ControlScreen(ui: Ui, model: SlicerViewModel) = Page {
    val status = ui.status
    if (status == null || !status.online) {
        Section("Imprimante hors ligne") { Text(ui.serverError ?: status?.error ?: "Connexion au serveur…") }
        return@Page
    }
    Section("Températures") {
        TemperatureField("Buse", status.nozzle, 320) { model.command("temperature", JSONObject().put("target", "nozzle").put("value", it)) }
        TemperatureField("Plateau", status.bed, 110) { model.command("temperature", JSONObject().put("target", "bed").put("value", it)) }
    }
    Section("Vitesse d'impression") {
        // Deux par ligne : les noms entiers ne tiennent pas à quatre sur un téléphone.
        Speeds.chunked(2).forEach { pair ->
            Choices(pair, status.speed) { model.command("speed", JSONObject().put("mode", it)) }
        }
    }
    Section("Ventilateurs") {
        Fans.forEach { (key, label) ->
            FanSlider(label, status.fans[key] ?: 0) { model.command("fan", JSONObject().put("fan", key).put("percent", it)) }
        }
    }
    Section("Divers") {
        SwitchRow("Lumière", status.light) { model.command("light", JSONObject().put("on", it)) }
        SwitchRow("Relais automatique des bobines", status.autoRefill, detail = "Passe à une bobine identique quand l'une est vide") {
            model.command("auto-refill", JSONObject().put("on", it))
        }
    }
    Section("Déplacements") {
        var distance by rememberSaveable { mutableIntStateOf(10) }
        Muted(listOf("x", "y", "z").joinToString("   ") { "${it.uppercase()} ${degrees(status.position[it])}" })
        Choices(listOf(1 to "1 mm", 10 to "10 mm", 50 to "50 mm"), distance) { distance = it }
        listOf("x" to "Gauche / droite", "y" to "Avant / arrière", "z" to "Plateau").forEach { (axis, label) ->
            val homed = axis in status.homed
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("${axis.uppercase()} · $label", Modifier.weight(1f))
                listOf(-1 to "−", 1 to "+").forEach { (sign, text) ->
                    OutlinedButton(
                        { model.command("move", JSONObject().put("axis", axis).put("distance", sign * distance)) },
                        Modifier.heightIn(min = 48.dp), enabled = status.idle && homed,
                    ) { Text(text, style = MaterialTheme.typography.titleLarge) }
                }
            }
        }
        if (!status.idle) Muted("Possible seulement quand l'imprimante est au repos.")
        else if (status.homed.length < 3) Muted("Lance d'abord le retour à l'origine.")
        Button({ model.command("home") }, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = status.idle) { Text("Retour à l'origine") }
    }
    Muted("Charger ou décharger un filament, régler le Z offset et lancer les calibrations se font sur l'écran de l'imprimante.")
}

@Composable
private fun TemperatureField(label: String, heater: Heater, max: Int, onApply: (Int) -> Unit) {
    var text by rememberSaveable { mutableStateOf("") }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        NumberField("$label : ${degrees(heater.current)} / ${degrees(heater.target)} °C", text, max, Modifier.weight(1f)) { text = it }
        Button({ text.toIntOrNull()?.let(onApply); text = "" }, Modifier.heightIn(min = 48.dp), enabled = text.isNotEmpty()) { Text("Régler") }
    }
}

/** La valeur suit l'imprimante, sauf pendant qu'on déplace le curseur. */
@Composable
private fun FanSlider(label: String, percent: Int, onChange: (Int) -> Unit) {
    var moving by remember { mutableStateOf(false) }
    var value by remember { mutableFloatStateOf(percent.toFloat()) }
    val shown = if (moving) value else percent.toFloat()
    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
        Text(label)
        Muted("${shown.toInt()} %")
    }
    Slider(shown, { moving = true; value = it }, valueRange = 0f..100f, onValueChangeFinished = { onChange(value.toInt()); moving = false })
}
