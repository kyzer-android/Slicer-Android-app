package com.kyzer.slicer.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.kyzer.slicer.Draft
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Creator
import com.kyzer.slicer.net.CreatorSpeed
import com.kyzer.slicer.net.Leveling
import com.kyzer.slicer.net.Model
import com.kyzer.slicer.net.Tray

@Composable
fun PrintScreen(ui: Ui, model: SlicerViewModel) {
    // Les gestionnaires de fichiers ne connaissent pas les types STL et 3MF : on accepte tout.
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> uri?.let(model::open) }
    val pick = { picker.launch(arrayOf("*/*")) }
    val draft = ui.draft
    val scroll = rememberScrollState()
    // Une fois tranché, on amène à l'écran le temps, le poids et le bouton Imprimer.
    LaunchedEffect(draft?.launch, draft?.launchError) {
        if (draft?.launch != null || draft?.launchError != null) scroll.animateScrollTo(scroll.maxValue)
    }
    Page(scroll) {
        if (draft == null) {
            Section("Choisir un modèle") {
                Text("Partage un fichier vers Slicer Centauri depuis ton navigateur, ou choisis-le ici.")
                Muted("STL, 3MF Elegoo et 3MF Bambu (MakerWorld). Pour garder les couleurs, prends le 3MF.")
                Button(pick, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = ui.busy == null) { Text("Choisir un fichier") }
            }
            ui.nozzleWanted?.let { wanted ->
                Section("Buse différente") {
                    Text("Ce projet est prévu pour une buse de $wanted mm. Si c'est bien celle qui est montée, change le réglage.")
                    Button({ model.useNozzle(wanted) }, Modifier.fillMaxWidth(), enabled = ui.busy == null) { Text("J'ai une buse de $wanted mm") }
                }
            }
        } else {
            ModelSection(draft, ui, model)
            TraysSection(draft, ui, model)
            draft.model.creator?.let { CreatorSection(it, draft) }
            if (!draft.model.project) StlSection(draft, ui, model)
            PlateSection(draft, model)
            SliceSection(draft, ui, model)
            if (draft.job?.done == true) LaunchSection(draft, ui, model)
        }
    }
}

@Composable
private fun ModelSection(draft: Draft, ui: Ui, model: SlicerViewModel) = Section {
    Row(horizontalArrangement = Arrangement.spacedBy(16.dp), verticalAlignment = Alignment.CenterVertically) {
        draft.picture?.let {
            Image(
                it.asImageBitmap(), contentDescription = "Aperçu du modèle",
                Modifier.size(104.dp).clip(MaterialTheme.shapes.medium).background(MaterialTheme.colorScheme.surfaceVariant),
                contentScale = ContentScale.Fit,
            )
        }
        Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
            Text(draft.model.title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Muted(origin(draft.model))
        }
    }
    if (draft.model.project) Muted(summary(draft.model))
    if (draft.model.plates > 1) {
        Text("Plateau à imprimer")
        var picking by remember { mutableStateOf(false) }
        if (draft.model.plates <= 4) {
            Choices((1..draft.model.plates).map { it to "$it" }, draft.plateIndex, ui.busy == null, model::choosePlate)
        } else {
            PickRow("Plateau", "${draft.plateIndex} sur ${draft.model.plates}") { picking = true }
        }
        if (picking) {
            PickDialog("Plateau", (1..draft.model.plates).toList(), draft.plateIndex, { "Plateau $it" }, { picking = false }) { picking = false; model.choosePlate(it) }
        }
    }
    TextButton(model::closeDraft) { Text("Choisir un autre fichier") }
}

private fun origin(m: Model) = when {
    m.bambu -> "Projet ${m.sourcePrinter}, converti pour ta Carbon 2"
    m.project -> "Projet ElegooSlicer"
    else -> "Fichier STL"
}

private fun summary(m: Model) =
    "Couche ${m.layerHeight} mm · ${m.walls} parois · remplissage ${m.infill} · supports ${if (m.supports) "oui" else "non"}" +
        if (m.filaments.size > 1 && m.slots(1).size > 1) " · tour de purge ${if (m.primeTower) "oui" else "non"}" else ""

@Composable
private fun TraysSection(draft: Draft, ui: Ui, model: SlicerViewModel) = Section(if (draft.slots.size > 1) "Bobines" else "Bobine") {
    var picking by remember { mutableStateOf<Int?>(null) }
    var preset by remember { mutableStateOf<Tray?>(null) }
    val trays = draft.trays
    if (trays == null) {
        Muted("Lecture des bobines…")
        return@Section
    }
    if (!trays.live) Warning("Imprimante hors ligne : ce sont les dernières bobines connues.")
    draft.slots.forEach { slot ->
        val tray = trays.trays.firstOrNull { it.id == draft.chosen[slot] }
        val wanted = draft.model.filaments.getOrNull(slot)
        PickRow(
            label = if (draft.model.project && draft.slots.size > 1) "Couleur ${slot + 1} du modèle" else "Imprimer avec",
            value = tray?.let { "${it.label} : ${it.title}" } ?: "Choisir une bobine",
            enabled = !draft.slicing,
            leading = {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                    if (draft.slots.size > 1 && wanted != null) {
                        Swatch(wanted.colour, 20)
                        Muted("→")
                    }
                    Swatch(tray?.colour.orEmpty(), 32)
                }
            },
        ) { picking = slot }
        if (tray != null && tray.preset == null) {
            Warning("Aucun profil connu pour cette bobine.")
            OutlinedButton({ model.needPresets(); preset = tray }) { Text("Choisir un profil") }
        }
    }
    picking?.let { slot ->
        TrayDialog("Bobine", trays.trays, draft.chosen[slot], { picking = null }) { tray ->
            picking = null
            model.adjust { it.copy(chosen = it.chosen + (slot to tray.id)) }
        }
    }
    preset?.let { PresetDialog(it, ui, { preset = null }) { name -> model.choosePreset(it, name) } }
}

/** Ce qui est repris du projet Bambu, montré avant de trancher. */
@Composable
private fun CreatorSection(creator: Creator, draft: Draft) = Section("Réglages du créateur") {
    creator.speeds.forEach { ValueRow(it.label, speedText(it)) }
    val fans = draft.slots.map { slot -> slot to coolingText(creator, draft, slot) }
    if (fans.map { it.second }.distinct().size == 1) {
        ValueRow("Ventilation", fans[0].second)
    } else {
        fans.forEach { (slot, text) -> ValueRow("Ventilation, couleur ${slot + 1}", text) }
    }
    if (creator.speeds.any { it.limited }) Muted("Les vitesses plus rapides que le profil Elegoo de ton imprimante sont ramenées à ce profil.")
}

fun speedText(s: CreatorSpeed): String =
    "${Math.round(s.used)} ${s.unit}" + if (s.limited) " (créateur : ${Math.round(s.author)})" else ""

/** Même règle que le serveur : la ventilation du créateur ne vaut que pour la même matière. */
private fun coolingText(creator: Creator, draft: Draft, slot: Int): String {
    val wanted = creator.cooling.firstOrNull { it.slot == slot }
    val tray = draft.trays?.trays?.firstOrNull { it.id == draft.chosen[slot] }
    val material = draft.model.filaments.getOrNull(slot)?.material.orEmpty()
    return when {
        wanted?.max == null -> "profil Elegoo"
        tray != null && !tray.material.equals(material, ignoreCase = true) -> "profil Elegoo, car projet en $material"
        else -> "pièce ${Math.round(wanted.min ?: 0.0)} à ${Math.round(wanted.max)} %, auxiliaire ${Math.round(wanted.auxiliary ?: 0.0)} %"
    }
}

/** Le profil de tranchage d'une bobine, retenu ensuite pour toutes les bobines identiques. */
@Composable
fun PresetDialog(tray: Tray, ui: Ui, onDismiss: () -> Unit, onPick: (String) -> Unit) {
    val options = ui.presets?.filaments.orEmpty().filter { it.material.equals(tray.material, ignoreCase = true) }
    PickDialog(
        "Profil pour ${tray.title}", options, options.firstOrNull { it.name == tray.preset },
        { it.name.substringBefore(" @") + if (it.mine) " (à toi)" else "" }, onDismiss,
    ) { onDismiss(); onPick(it.name) }
}

@Composable
private fun StlSection(draft: Draft, ui: Ui, model: SlicerViewModel) = Section("Réglages") {
    var picking by remember { mutableStateOf(false) }
    val process = ui.presets?.process.orEmpty()
    PickRow("Profil d'impression", draft.process.substringBefore(" @").ifEmpty { "Chargement…" }, enabled = !draft.slicing) { picking = true }
    if (picking) {
        PickDialog("Profil d'impression", process, process.firstOrNull { it.name == draft.process }, { it.name.substringBefore(" @") }, { picking = false }) { choice ->
            picking = false
            model.adjust { it.copy(process = choice.name) }
        }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        NumberField("Remplissage (%)", draft.infill, 100, Modifier.weight(1f)) { value -> model.adjust { it.copy(infill = value) } }
        NumberField("Parois", draft.walls, 20, Modifier.weight(1f)) { value -> model.adjust { it.copy(walls = value) } }
    }
    Muted("Laisse vide pour garder les valeurs du profil.")
    SwitchRow("Supports", draft.supports, detail = "Pour les parties dans le vide") { value -> model.adjust { it.copy(supports = value) } }
    SwitchRow("Orienter automatiquement", draft.orient) { value -> model.adjust { it.copy(orient = value) } }
}

@Composable
fun NumberField(label: String, value: String, max: Int, modifier: Modifier = Modifier, onChange: (String) -> Unit) = OutlinedTextField(
    value, { text -> if (text.isEmpty() || text.toIntOrNull()?.let { it in 0..max } == true) onChange(text) },
    modifier, label = { Text(label) }, singleLine = true,
    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
)

@Composable
private fun PlateSection(draft: Draft, model: SlicerViewModel) = Section("Face du plateau") {
    Choices(listOf(true to "Texturée", false to "Lisse"), draft.textured, !draft.slicing) { value -> model.adjust { it.copy(textured = value) } }
}

@Composable
private fun SliceSection(draft: Draft, ui: Ui, model: SlicerViewModel) {
    val job = draft.job
    when {
        job == null || job.failed -> Section {
            if (job != null) Warning(job.error)
            Button(model::slice, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = draft.ready && ui.busy == null) { Text("Trancher") }
            if (!draft.ready) Muted("Choisis d'abord une bobine pour chaque couleur.")
        }
        draft.slicing -> Section {
            Text(if (job.state == "queued") "En attente du slicer…" else "Tranchage en cours…")
            LinearProgressIndicator(Modifier.fillMaxWidth())
        }
        else -> Section("Tranché") {
            job.stats?.let { s ->
                Text("${duration(s.seconds)} · ${grams(s.grams)}", style = MaterialTheme.typography.headlineSmall)
                Muted("${s.layers} couches" + if (s.changes > 0) " · ${s.changes} changements de filament" else "")
            }
            job.warnings.forEach { Warning(it) }
            OutlinedButton(model::saveGcode, enabled = ui.busy == null) { Text("Enregistrer le G-code") }
        }
    }
}

@Composable
private fun LaunchSection(draft: Draft, ui: Ui, model: SlicerViewModel) = Section("Lancer l'impression") {
    var confirm by remember { mutableStateOf(false) }
    val launch = draft.launch
    draft.launchError?.let {
        Warning(it)
        Button(model::slice, Modifier.fillMaxWidth(), enabled = draft.ready && ui.busy == null) { Text("Retrancher") }
        return@Section
    }
    launch?.warnings?.forEach { Warning(it) }
    SwitchRow("Timelapse", draft.timelapse) { value -> model.setLaunch { it.copy(timelapse = value) } }
    AdvancedOptions(draft.leveling, launch?.leveling) { value -> model.setLaunch { it.copy(leveling = value) } }
    val status = ui.status
    val ready = status?.online == true && status.idle
    if (!ready) Muted(if (status?.online == true) "L'imprimante est occupée : ${step(status).lowercase()}." else "L'imprimante est hors ligne.")
    Button({ confirm = true }, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = ready && launch != null && ui.busy == null) { Text("Imprimer") }
    if (confirm) {
        ConfirmDialog(
            "Lancer l'impression ?", "Vérifie que le plateau est vide, et que la face posée est ${if (draft.textured) "la texturée" else "la lisse"}.",
            "Imprimer", { confirm = false }, model::launchPrint,
        )
    }
}

/** Le nivellement complet : décoché, sauf quand la règle de l'appli le conseille. Il est alors montré d'office. */
@Composable
fun AdvancedOptions(checked: Boolean, advice: Leveling?, onChange: (Boolean) -> Unit) {
    var open by remember { mutableStateOf(false) }
    if (open || advice?.checked == true) {
        val detail = advice?.reason ?: advice?.since?.let { "Dernier nivellement : il y a $it impression${if (it > 1) "s" else ""}" }
        SwitchRow("Nivellement complet", checked, detail = detail ?: "Ajoute quelques minutes", onChange = onChange)
    } else {
        TextButton({ open = true }) { Text("Options avancées") }
    }
}
