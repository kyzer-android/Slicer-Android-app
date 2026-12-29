package com.kyzer.slicer.ui

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.PowerPlug
import com.kyzer.slicer.net.Status
import com.kyzer.slicer.tr

/** Pourquoi l'imprimante ne répond pas, en deux mots pour l'en-tête. */
fun absence(status: Status?): String = when {
    status?.plug?.on == false -> tr(R.string.off)
    status?.plug?.starting == true -> tr(R.string.starting_2)
    else -> tr(R.string.not_connected)
}

/** L'imprimante est là : elle répond, et sa prise n'est pas coupée. */
fun present(status: Status?): Boolean = status != null && status.online && status.plug?.on != false

/** Au-delà, l'état reçu n'est plus affiché : dix secondes, soit quelques demandes manquées. */
fun outdated(heard: Long, now: Long): Boolean = now - heard > 10_000

/**
 * À la place de l'écran quand l'imprimante est éteinte, démarre ou ne répond pas.
 * Rien d'autre n'est montré : la cause d'une coupure se lit dans les réglages.
 */
@Composable
fun AbsentPrinter(ui: Ui, model: SlicerViewModel) {
    val plug = ui.status?.plug
    when {
        ui.configured && ui.status == null && ui.serverError == null -> Notice(tr(R.string.connecting))
        plug == null -> Notice(tr(R.string.printer_not_connected_2))
        plug.on == false -> Section(tr(R.string.printer_off)) {
            if (plug.error.isNotEmpty()) Warning(plug.error)
            MainButton(tr(R.string.turn_on_the_printer), ui.busy == null && plug.error.isEmpty()) { model.power(true) }
        }
        plug.starting -> Section(tr(R.string.starting_2)) {
            Text(tr(R.string.the_printer_is_turning_on_the_screen_will))
            LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
        }
        else -> {
            Notice(tr(R.string.printer_not_connected_2))
            PowerSection(plug, null, ui, model)
        }
    }
}

@Composable
private fun Notice(text: String) = Section { Text(text, style = MaterialTheme.typography.titleMedium) }

/** Tout en bas de Suivi. [status] est null quand l'imprimante ne répond pas : la température est alors inconnue. */
@Composable
fun PowerSection(plug: PowerPlug, status: Status?, ui: Ui, model: SlicerViewModel) = Section(tr(R.string.power)) {
    var asking by remember { mutableStateOf(false) }
    val nozzle = status?.nozzle?.current
    if (plug.error.isNotEmpty()) Warning(plug.error)
    if (plug.notice.isNotEmpty()) Muted(plug.notice)
    if (plug.stopping) {
        Text(
            if (plug.afterPrint) tr(R.string.turning_off_after_the_print) else tr(R.string.cooling_down_before_turning_off),
            fontWeight = FontWeight.Medium,
        )
        Muted(waiting(plug, nozzle, status?.chamber))
        PlainButton(tr(R.string.cancel_turning_off), Modifier.fillMaxWidth(), ui.busy == null) { model.command("power/cancel") }
    } else {
        PlainButton(tr(R.string.turn_off_the_printer), Modifier.fillMaxWidth(), plug.error.isEmpty() && ui.busy == null) { asking = true }
    }
    if (asking) {
        val working = status != null && !status.idle
        ConfirmDialog(tr(R.string.turn_off_the_printer_2), warning(nozzle, plug, status != null, working), if (status == null) tr(R.string.cut_power_anyway) else tr(R.string.turn_off), { asking = false }) {
            model.power(false, force = status == null)
        }
    }
}

/** Ce qui va se passer, avant de confirmer. */
fun warning(nozzle: Double?, plug: PowerPlug, answers: Boolean, working: Boolean): String = when {
    !answers -> tr(R.string.it_isnt_answering_the_nozzle_temperature_is)
    working -> tr(R.string.nothing_is_interrupted_the_printer_finishes, plug.limit, plug.chamberLimit)
    nozzle == null -> tr(R.string.the_printer_will_turn_off_as_soon_as_its)
    nozzle > plug.limit -> tr(R.string.the_nozzle_is_at_c_the_printer_will_turn_off, degrees(nozzle), plug.limit)
    else -> tr(R.string.the_nozzle_is_cold_the_printer_will_be)
}

/** Ce que l'extinction demandée attend encore. */
fun waiting(plug: PowerPlug, nozzle: Double?, chamber: Double?): String {
    val targets = tr(R.string.nozzle_at_c, plug.limit) + if (plug.chamber) tr(R.string.and_chamber_at_c, plug.chamberLimit) else ""
    val now = tr(R.string.nozzle_at_c, degrees(nozzle)) + if (plug.chamber && chamber != null) tr(R.string.chamber_at_c, degrees(chamber)) else ""
    return if (plug.afterPrint) tr(R.string.the_printer_finishes_cools_down_then_turns, targets)
    else tr(R.string.turns_off_with_now_you_can_close_the_app, targets, now)
}
