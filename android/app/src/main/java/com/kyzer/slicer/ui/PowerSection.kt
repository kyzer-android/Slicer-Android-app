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
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.PowerPlug
import com.kyzer.slicer.net.Status

/** Pourquoi l'imprimante ne répond pas, en deux mots pour l'en-tête. */
fun absence(status: Status?): String = when {
    status?.plug?.on == false -> "Éteinte"
    status?.plug?.starting == true -> "Démarrage…"
    else -> "Non connectée"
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
        ui.configured && ui.status == null && ui.serverError == null -> Notice("Connexion…")
        plug == null -> Notice("Imprimante non connectée")
        plug.on == false -> Section("Imprimante éteinte") {
            if (plug.error.isNotEmpty()) Warning(plug.error)
            MainButton("Allumer l'imprimante", ui.busy == null && plug.error.isEmpty()) { model.power(true) }
        }
        plug.starting -> Section("Démarrage…") {
            Text("L'imprimante s'allume. L'écran s'affichera dès qu'elle répondra.")
            LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
        }
        else -> {
            Notice("Imprimante non connectée")
            PowerSection(plug, null, ui, model)
        }
    }
}

@Composable
private fun Notice(text: String) = Section { Text(text, style = MaterialTheme.typography.titleMedium) }

/** Tout en bas de Suivi. [status] est null quand l'imprimante ne répond pas : la température est alors inconnue. */
@Composable
fun PowerSection(plug: PowerPlug, status: Status?, ui: Ui, model: SlicerViewModel) = Section("Alimentation") {
    var asking by remember { mutableStateOf(false) }
    val nozzle = status?.nozzle?.current
    if (plug.error.isNotEmpty()) Warning(plug.error)
    if (plug.notice.isNotEmpty()) Muted(plug.notice)
    if (plug.stopping) {
        Text(
            if (plug.afterPrint) "Extinction après l'impression" else "Refroidissement avant extinction",
            fontWeight = FontWeight.Medium,
        )
        Muted(waiting(plug, nozzle, status?.chamber))
        PlainButton("Annuler l'extinction", Modifier.fillMaxWidth(), ui.busy == null) { model.command("power/cancel") }
    } else {
        PlainButton("Éteindre l'imprimante", Modifier.fillMaxWidth(), plug.error.isEmpty() && ui.busy == null) { asking = true }
    }
    if (asking) {
        val working = status != null && !status.idle
        ConfirmDialog("Éteindre l'imprimante ?", warning(nozzle, plug, status != null, working), if (status == null) "Couper quand même" else "Éteindre", { asking = false }) {
            model.power(false, force = status == null)
        }
    }
}

/** Ce qui va se passer, avant de confirmer. */
fun warning(nozzle: Double?, plug: PowerPlug, answers: Boolean, working: Boolean): String = when {
    !answers -> "Elle ne répond pas : la température de la buse est inconnue. Vérifie qu'aucune impression n'est en cours et que la buse " +
        "est froide. La couper chaude peut la boucher."
    working -> "Rien n'est interrompu. L'imprimante finit son travail et s'éteindra toute seule ensuite, quand la buse sera à ${plug.limit} °C et la chambre à ${plug.chamberLimit} °C."
    nozzle == null -> "L'imprimante s'éteindra dès que sa buse sera froide."
    nozzle > plug.limit -> "La buse est à ${degrees(nozzle)} °C. L'imprimante s'éteindra toute seule quand elle sera à ${plug.limit} °C."
    else -> "La buse est froide : l'imprimante sera coupée tout de suite."
}

/** Ce que l'extinction demandée attend encore. */
fun waiting(plug: PowerPlug, nozzle: Double?, chamber: Double?): String {
    val targets = "buse à ${plug.limit} °C" + if (plug.chamber) " et chambre à ${plug.chamberLimit} °C" else ""
    val now = "buse à ${degrees(nozzle)} °C" + if (plug.chamber && chamber != null) ", chambre à ${degrees(chamber)} °C" else ""
    return if (plug.afterPrint) "L'imprimante finit, refroidit ($targets), puis s'éteint. Tu peux fermer l'appli."
    else "Extinction avec $targets. Maintenant : $now. Tu peux fermer l'appli."
}
