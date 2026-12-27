package com.kyzer.slicer.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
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
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Heater
import com.kyzer.slicer.net.Status
import kotlinx.coroutines.delay
import org.json.JSONObject
import java.util.Locale

// Les quatre modes d'ElegooSlicer : Silent, Balanced, Sport et Ludicrous.
private val Speeds = listOf("silencieux" to "Silencieux", "normal" to "Équilibré", "sport" to "Sport", "extreme" to "Extrême")
private val Fans = listOf("piece" to "Pièce", "auxiliaire" to "Auxiliaire", "caisson" to "Caisson")
private val Steps = listOf(0.1 to "0,1 mm", 1.0 to "1 mm", 10.0 to "10 mm", 30.0 to "30 mm")

@Composable
fun ControlScreen(ui: Ui, model: SlicerViewModel) = Page {
    val status = ui.status
    if (status == null || !present(status)) {
        AbsentPrinter(ui, model)
        return@Page
    }
    CameraTile(model.api, ui.camera, model::showCamera)
    Section { SwitchRow("Lumière", status.light) { model.command("light", JSONObject().put("on", it)) } }
    Section("Températures", "Actuelle / cible") {
        TemperatureRow("Buse", status.nozzle, 320) { model.command("temperature", JSONObject().put("target", "nozzle").put("value", it)) }
        TemperatureRow("Plateau", status.bed, 110) { model.command("temperature", JSONObject().put("target", "bed").put("value", it)) }
        TemperatureRow("Caisson", Heater(status.chamber, null), 0, null)
    }
    Section("Vitesse d'impression") {
        // Deux par ligne : les noms entiers ne tiennent pas à quatre sur un téléphone.
        Speeds.chunked(2).forEach { pair ->
            Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
                pair.forEach { (mode, label) ->
                    Choice(label, mode == status.speed, true, Palette.Control, Modifier.weight(1f)) { model.command("speed", JSONObject().put("mode", mode)) }
                }
            }
        }
    }
    Section("Ventilateurs") {
        Fans.forEach { (key, label) ->
            FanRow(label, status.fans[key] ?: 0) { model.command("fan", JSONObject().put("fan", key).put("percent", it)) }
        }
    }
    MoveSection(status, model)
    Muted("Régler le Z offset et lancer les calibrations se font sur l'écran de l'imprimante.")
}

@Composable
private fun TemperatureRow(label: String, heater: Heater, max: Int, onApply: ((Int) -> Unit)?) {
    var editing by rememberSaveable { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().heightIn(min = 44.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Text("${degrees(heater.current)} °C", fontWeight = FontWeight.Medium)
        if (onApply != null) {
            val target = heater.target?.takeIf { it > 0 }
            OutlinedButton(
                { editing = true }, Modifier.heightIn(min = 44.dp).semantics { contentDescription = "Changer la cible, $label" }, shape = MaterialTheme.shapes.small,
            ) { Text(if (target == null) "Régler" else "${degrees(target)} °C") }
        }
    }
    if (editing && onApply != null) {
        var text by rememberSaveable { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { editing = false },
            title = { Text(label) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    NumberField("Température (°C)", text, max) { text = it }
                    Muted("De 0 à $max °C. 0 arrête la chauffe.")
                }
            },
            confirmButton = {
                TextButton({ text.toIntOrNull()?.let(onApply); editing = false }, enabled = text.isNotEmpty()) { Text("Régler") }
            },
            dismissButton = { TextButton({ editing = false }) { Text("Annuler") } },
        )
    }
}

fun fanUp(percent: Int): Int = ((percent / 10 + 1) * 10).coerceAtMost(100)
fun fanDown(percent: Int): Int = (((percent + 9) / 10 - 1) * 10).coerceAtLeast(0)

/**
 * Un ventilateur, par pas de 10 %. Des appuis rapprochés ne font qu'une commande, et la valeur demandée
 * reste affichée le temps que l'imprimante la confirme.
 */
@Composable
private fun FanRow(label: String, percent: Int, onChange: (Int) -> Unit) {
    var wanted by remember { mutableStateOf<Int?>(null) }
    var last by rememberSaveable { mutableIntStateOf(100) }
    val shown = wanted ?: percent
    LaunchedEffect(wanted) {
        val value = wanted ?: return@LaunchedEffect
        delay(400)
        onChange(value)
        delay(4_000)
        wanted = null
    }
    LaunchedEffect(shown) { if (shown > 0) last = shown }
    Row(Modifier.fillMaxWidth().heightIn(min = 44.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        StepButton("−", "Baisser, $label", shown > 0) { wanted = fanDown(shown) }
        Text("$shown %", Modifier.width(56.dp), fontWeight = FontWeight.Medium, textAlign = TextAlign.Center)
        StepButton("+", "Monter, $label", shown < 100) { wanted = fanUp(shown) }
        Box(
            Modifier.padding(start = 8.dp).heightIn(min = 44.dp)
                .toggleable(shown > 0, role = Role.Switch) { on -> wanted = if (on) last else 0 }
                .semantics { contentDescription = "Ventilateur $label" },
            Alignment.Center,
        ) { AccentSwitch(shown > 0) }
    }
}

@Composable
private fun StepButton(text: String, description: String, enabled: Boolean, onClick: () -> Unit) = Box(
    Modifier.size(44.dp).clip(MaterialTheme.shapes.small).background(Palette.Control)
        .clickable(enabled, role = Role.Button, onClick = onClick).semantics { contentDescription = description },
    Alignment.Center,
) { Text(text, fontSize = 20.sp, fontWeight = FontWeight.Medium, color = if (enabled) Palette.Text else Palette.Disabled) }

@Composable
private fun MoveSection(status: Status, model: SlicerViewModel) = Section("Déplacements") {
    var step by rememberSaveable { mutableStateOf(10.0) }
    // Un axe ne bouge que s'il connaît son origine, et jamais pendant une impression.
    fun free(axis: String) = status.idle && axis in status.homed
    fun move(axis: String, sign: Int) = model.command("move", JSONObject().put("axis", axis).put("distance", sign * step))
    fun home(axes: String) = model.command("home", JSONObject().put("axes", axes))

    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
        listOf("x", "y", "z").forEach { Text("${it.uppercase()} ${millimetres(status.position[it])}") }
    }
    // 288 dp en tout : tient sur un téléphone de 360 dp de large.
    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
        // Comme sur la page d'Elegoo, la flèche suit le plateau : le monter, c'est diminuer Z.
        AxisColumn {
            MoveButton("Z↑", "Monter le plateau", free("z")) { move("z", -1) }
            HomeButton("Z", status.idle) { home("z") }
            MoveButton("Z↓", "Descendre le plateau", free("z")) { move("z", 1) }
        }
        Box(Modifier.size(184.dp).clip(CircleShape).background(Palette.Control)) {
            Corner(Alignment.TopCenter) { MoveButton("Y+", "Vers l'arrière", free("y")) { move("y", 1) } }
            Corner(Alignment.BottomCenter) { MoveButton("Y−", "Vers l'avant", free("y")) { move("y", -1) } }
            Corner(Alignment.CenterStart) { MoveButton("X−", "Vers la gauche", free("x")) { move("x", -1) } }
            Corner(Alignment.CenterEnd) { MoveButton("X+", "Vers la droite", free("x")) { move("x", 1) } }
            Box(
                Modifier.align(Alignment.Center).size(64.dp).clip(CircleShape).background(Palette.Home)
                    .clickable(status.idle, role = Role.Button) { home("xyz") },
                Alignment.Center,
            ) { Icon(painterResource(R.drawable.ic_home), "Tout ramener à l'origine", Modifier.size(30.dp), tint = if (status.idle) Color.White else Palette.Disabled) }
        }
        AxisColumn {
            HomeButton("X", status.idle) { home("x") }
            HomeButton("Y", status.idle) { home("y") }
        }
    }
    Choices(Steps, step) { step = it }
    if (!status.idle) Muted("Possible seulement quand l'imprimante est au repos.")
    else if (status.homed.length < 3) Muted("Un axe ne bouge qu'après son retour à l'origine : touche la maison.")
}

private fun millimetres(value: Double?): String =
    if (value == null) "–" else String.format(Locale.FRANCE, "%.1f", value).removeSuffix(",0")

@Composable
private fun AxisColumn(content: @Composable () -> Unit) = Column(
    Modifier.width(52.dp).height(184.dp).clip(RoundedCornerShape(28.dp)).background(Palette.Control).padding(vertical = 4.dp),
    Arrangement.SpaceEvenly, Alignment.CenterHorizontally,
) { content() }

@Composable
private fun BoxScope.Corner(side: Alignment, content: @Composable () -> Unit) = Box(Modifier.align(side).padding(4.dp)) { content() }

@Composable
private fun MoveButton(text: String, description: String, enabled: Boolean, onClick: () -> Unit) = Box(
    Modifier.size(48.dp).clip(CircleShape).clickable(enabled, role = Role.Button, onClick = onClick).semantics { contentDescription = description },
    Alignment.Center,
) { Text(text, fontSize = 16.sp, fontWeight = FontWeight.Medium, color = if (enabled) Palette.Text else Palette.Disabled) }

@Composable
private fun HomeButton(axis: String, enabled: Boolean, onClick: () -> Unit) {
    val colour = if (enabled) Color.White else Palette.Disabled
    Column(
        Modifier.size(48.dp).clip(CircleShape).background(Palette.Home).clickable(enabled, role = Role.Button, onClick = onClick),
        Arrangement.Center, Alignment.CenterHorizontally,
    ) {
        Icon(painterResource(R.drawable.ic_home), "Ramener à l'origine", Modifier.size(19.dp), tint = colour)
        Text(axis, fontSize = 11.sp, lineHeight = 12.sp, fontWeight = FontWeight.Bold, color = colour)
    }
}
