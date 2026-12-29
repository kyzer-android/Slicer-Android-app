package com.kyzer.slicer.ui

import android.graphics.Bitmap
import androidx.annotation.DrawableRes
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kyzer.slicer.Draft
import com.kyzer.slicer.PhoneFiles
import com.kyzer.slicer.R
import com.kyzer.slicer.Site
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Creator
import com.kyzer.slicer.net.CreatorSpeed
import com.kyzer.slicer.net.Model
import com.kyzer.slicer.net.ModelFilament
import com.kyzer.slicer.net.Tray

@Composable
fun PrintScreen(ui: Ui, model: SlicerViewModel) {
    val picker = rememberPicker(model)
    val draft = ui.draft
    val scroll = rememberScrollState()
    // Une fois tranché, on amène à l'écran le bouton Imprimer et les avertissements éventuels.
    LaunchedEffect(draft?.launch, draft?.launchError) {
        if (draft?.launch != null || draft?.launchError != null) scroll.animateScrollTo(scroll.maxValue)
    }
    if (draft != null) LaunchedEffect(draft.model.id, draft.look, draft.trays == null, draft.job == null) { model.drawPiece() }
    Page(scroll) {
        if (draft == null) {
            // En premier : c'est la réponse au fichier qu'on vient d'ouvrir.
            ui.nozzleWanted?.let { wanted ->
                Section("Buse différente") {
                    Text("Ce projet est prévu pour une buse de $wanted mm. Si c'est bien celle qui est montée, change le réglage.")
                    MainButton("J'ai une buse de $wanted mm", ui.busy == null) { model.useNozzle(wanted) }
                }
            }
            Text("Trouver un modèle", Modifier.padding(top = 6.dp).semantics { heading() }, fontSize = 20.sp, fontWeight = FontWeight.Medium)
            Site.entries.forEach { site -> SiteTile(site, ui.busy == null) { model.openSite(site) } }
            HomeRow(R.drawable.ic_star, "Favoris", "Tes modèles MakerWorld et Nexprint", ui.busy == null, model::openFavourites)
            HomeRow(R.drawable.ic_files, "Ouvrir un fichier du téléphone", "3MF ou STL, ou une archive ZIP", ui.busy == null) { if (PhoneFiles.supported) model.openPhone() else picker() }
            ui.archive?.let { archive ->
                PickDialog("Quel modèle ouvrir ?", archive.models, null, { it.substringAfterLast('/') }, model::closeArchive, model::pickModel)
            }
        } else {
            ModelSection(draft, ui, model)
            TraysSection(draft, ui, model)
            draft.model.creator?.let { CreatorSection(it, draft) }
            if (!draft.model.project) StlSection(draft, ui, model)
            draft.conversion?.let { ConversionSection(it, draft, ui, model) }
            Section("Options") {
                PlateChoice(draft.textured, !draft.slicing) { value -> model.adjust { it.copy(textured = value) } }
                SwitchRow("Timelapse", draft.timelapse) { value -> model.setLaunch { it.copy(timelapse = value) } }
            }
            Action(draft, ui, model)
        }
    }
}

/** L'entrée d'un site : une image en fond, son logo et son nom. Tout est dans l'appli, rien n'est téléchargé. */
@Composable
private fun SiteTile(site: Site, enabled: Boolean, onClick: () -> Unit) = Box(
    Modifier.fillMaxWidth().height(210.dp).clip(RoundedCornerShape(16.dp)).background(Palette.Card)
        .clickable(enabled, role = Role.Button, onClick = onClick),
) {
    Image(painterResource(site.picture), contentDescription = null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
    // Le bas est assombri pour que le nom reste lisible.
    Box(
        Modifier.fillMaxWidth().height(130.dp).align(Alignment.BottomCenter)
            .background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = 0.82f)))),
    )
    Row(
        Modifier.align(Alignment.BottomStart).fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        Box(Modifier.size(48.dp).clip(RoundedCornerShape(12.dp)).background(Color.White), Alignment.Center) {
            Image(painterResource(site.logo), contentDescription = null, Modifier.size(40.dp), contentScale = ContentScale.Fit)
        }
        Column(Modifier.weight(1f)) {
            Text(site.label, color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Bold)
            Text(site.detail, color = Color(0xFFE4E4E8), fontSize = 14.sp)
        }
        Icon(painterResource(R.drawable.ic_next), contentDescription = null, Modifier.size(24.dp), tint = Color.White)
    }
}

/** Les autres chemins, plus discrets : les favoris, et un fichier déjà sur le téléphone. */
@Composable
private fun HomeRow(@DrawableRes icon: Int, label: String, detail: String, enabled: Boolean, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(Palette.Card).clickable(enabled, role = Role.Button, onClick = onClick)
        .heightIn(min = 64.dp).padding(horizontal = 16.dp, vertical = 10.dp),
    Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
) {
    Icon(painterResource(icon), contentDescription = null, Modifier.size(24.dp), tint = Palette.Muted)
    Column(Modifier.weight(1f)) {
        Text(label, fontWeight = FontWeight.Medium)
        Muted(detail)
    }
    Icon(painterResource(R.drawable.ic_next), contentDescription = null, Modifier.size(20.dp), tint = Palette.Muted)
}

/** La pièce en grand, avec sa croix, son nom et, dès qu'on les connaît, la durée, le poids et les couches. */
@Composable
fun PieceSection(
    picture: Bitmap?, title: String, subtitle: String?, seconds: Int?, grams: Double?, layers: Int?,
    onClose: () -> Unit, onView: () -> Unit, content: (@Composable ColumnScope.() -> Unit)? = null,
) = Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.medium, color = Palette.Card, contentColor = Palette.Text) {
    Column {
        Box {
            Piece(picture, Modifier.fillMaxWidth().height(196.dp), "Aperçu de la pièce", onView)
            CloseButton("Choisir un autre fichier", Modifier.align(Alignment.TopEnd), onClose)
        }
        Column(Modifier.padding(horizontal = 14.dp, vertical = 12.dp), Arrangement.spacedBy(6.dp)) {
            Text(title, style = MaterialTheme.typography.titleLarge)
            if (subtitle != null) Muted(subtitle)
            content?.invoke(this)
        }
        if (seconds != null || grams != null || layers != null) {
            HorizontalDivider(color = Palette.Control)
            Row(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
                Figure(duration(seconds), "durée", Modifier.weight(1f))
                Figure(grams(grams), "filament", Modifier.weight(1f))
                Figure(layers?.toString() ?: "–", "couches", Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun Figure(value: String, label: String, modifier: Modifier) = Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
    Text(value, color = Palette.AccentText, fontSize = 18.sp, fontWeight = FontWeight.Bold)
    Muted(label)
}

@Composable
private fun ModelSection(draft: Draft, ui: Ui, model: SlicerViewModel) {
    val stats = draft.job?.stats
    PieceSection(draft.picture, draft.model.title, origin(draft.model), stats?.seconds, stats?.grams, stats?.layers, model::closeDraft, model::viewDraft) {
        if (draft.model.project) Muted(summary(draft.model))
        if (stats != null && stats.changes > 0) Muted("${stats.changes} changements de filament")
        if (draft.model.plates > 1) {
            var picking by remember { mutableStateOf(false) }
            if (draft.model.plates <= 4) {
                Text("Plateau à imprimer")
                Choices((1..draft.model.plates).map { it to "$it" }, draft.plateIndex, ui.busy == null, model::choosePlate)
            } else {
                PickRow("Plateau à imprimer", "${draft.plateIndex} sur ${draft.model.plates}", ui.busy == null) { picking = true }
            }
            if (picking) {
                PickDialog("Plateau", (1..draft.model.plates).toList(), draft.plateIndex, { "Plateau $it" }, { picking = false }) { picking = false; model.choosePlate(it) }
            }
        }
    }
}

private fun origin(m: Model) = when {
    m.converted -> "Projet ${m.sourcePrinter}, converti pour ta Carbon 2"
    m.project -> "Projet ElegooSlicer"
    else -> "Fichier STL"
}

private fun summary(m: Model) =
    "Couche ${m.layerHeight} mm · ${m.walls} parois · remplissage ${m.infill} · supports ${if (m.supports) "oui" else "non"}" +
        if (m.filaments.size > 1 && m.slots(1).size > 1) " · tour de purge ${if (m.primeTower) "oui" else "non"}" else ""

/** Une ligne par couleur : celle du modèle s'il y en a plusieurs, puis la bobine qui l'imprimera. */
@Composable
fun TrayRow(label: String?, wanted: String?, tray: Tray?, enabled: Boolean = true, onClick: () -> Unit) = PickRow(
    label, tray?.let { "${it.label} · ${it.title}" } ?: "Choisir une bobine", enabled,
    leading = {
        if (wanted != null) {
            Swatch(wanted, 20.dp)
            Muted("→")
        }
        Spool(tray?.colour.orEmpty(), 44.dp, active = tray != null)
    },
    onClick = onClick,
)

@Composable
private fun TraysSection(draft: Draft, ui: Ui, model: SlicerViewModel) = Section(if (draft.slots.size > 1) "Bobines" else "Bobine") {
    var picking by remember { mutableStateOf<Int?>(null) }
    var preset by remember { mutableStateOf<Tray?>(null) }
    val trays = draft.trays
    if (trays == null) {
        Muted("Lecture des bobines…")
        return@Section
    }
    if (!trays.live) Warning("Imprimante non connectée : ce sont les dernières bobines connues.")
    val several = draft.model.project && draft.slots.size > 1
    if (draft.model.project && !several) {
        val converted = draft.conversion?.let { ", converti en ${it.label}" }.orEmpty()
        Muted(expected(draft.slots.firstOrNull()?.let(draft.model.filaments::getOrNull)) + converted)
    }
    draft.slots.forEach { slot ->
        val tray = trays.trays.firstOrNull { it.id == draft.chosen[slot] }
        TrayRow(
            if (several) "Couleur ${slot + 1} du modèle · ${materialText(draft, slot)}" else null,
            if (several) draft.model.filaments.getOrNull(slot)?.colour else null,
            tray, !draft.slicing,
        ) { picking = slot }
        if (tray != null && tray.preset == null) {
            Warning("Aucun profil connu pour cette bobine.")
            PlainButton("Choisir un profil") { model.needPresets(); preset = tray }
        }
    }
    draft.slots.filter { slot -> trays.trays.none { it.loaded && draft.accepts(slot, it) } }.map(draft::wanted).distinct().forEach { wanted ->
        Warning(missingSpool(wanted) + if (draft.conversion == null) " Charge-en une, ou touche « Convertir » plus bas." else " Charge-en une, elle sera choisie toute seule.")
    }
    picking?.let { slot ->
        TraySheet(trays.trays.filter { draft.accepts(slot, it) }, draft.chosen[slot], draft.wanted(slot), { picking = null }) { tray ->
            picking = null
            // Garder la même bobine ne doit pas faire perdre le tranchage.
            if (tray.id != draft.chosen[slot]) model.adjust { it.pick(slot, tray) }
        }
    }
    preset?.let { PresetDialog(it, ui, { preset = null }) { name -> model.choosePreset(it, name) } }
}

/** La matière d'une couleur, et celle qui la remplace si la pièce est convertie. */
fun materialText(draft: Draft, slot: Int): String {
    val material = draft.model.filaments.getOrNull(slot)?.material.orEmpty()
    val new = draft.conversion?.takeIf { it.materials.none { name -> name.equals(material, ignoreCase = true) } }
    return material.ifEmpty { "matière non précisée" } + new?.let { " → ${it.label}" }.orEmpty()
}

/** La matière choisie par le créateur, et son filament exact s'il est connu. */
fun expected(filament: ModelFilament?): String {
    val name = filament?.name.orEmpty()
    return when {
        filament == null || (filament.material.isEmpty() && name.isEmpty()) -> "Matière non précisée dans le projet"
        filament.material.isEmpty() -> "Prévu pour : $name"
        name.isEmpty() -> "Prévu pour : ${filament.material}"
        else -> "Prévu pour : ${filament.material} ($name)"
    }
}

/** Ce qui est repris d'un projet converti, montré avant de trancher. */
@Composable
private fun CreatorSection(creator: Creator, draft: Draft) = Section("Réglages du créateur") {
    if (draft.conversion?.speedsReset == true) ValueRow("Vitesses", "profil Elegoo") else creator.speeds.forEach { ValueRow(it.label, speedText(it)) }
    val fans = draft.slots.map { slot -> slot to cooling(creator, draft, slot) }
    if (fans.map { it.second }.distinct().size == 1) {
        fans[0].second.forEach { (label, value) -> ValueRow(label, value) }
    } else {
        fans.forEach { (slot, rows) -> rows.forEach { (label, value) -> ValueRow("$label, couleur ${slot + 1}", value) } }
    }
    if (creator.speeds.any { it.limited }) Muted("La flèche marque une vitesse du créateur ramenée au profil Elegoo de ton imprimante.")
}

fun speedText(s: CreatorSpeed): String =
    (if (s.limited) "${Math.round(s.author)} → " else "") + "${Math.round(s.used)} ${s.unit}"

/** Même règle que le serveur : la ventilation du créateur ne vaut que pour la même matière. */
private fun cooling(creator: Creator, draft: Draft, slot: Int): List<Pair<String, String>> {
    val wanted = creator.cooling.firstOrNull { it.slot == slot }
    val tray = draft.trays?.trays?.firstOrNull { it.id == draft.chosen[slot] }
    val material = draft.model.filaments.getOrNull(slot)?.material.orEmpty()
    return when {
        wanted?.max == null -> listOf("Ventilation" to "profil Elegoo")
        tray != null && !tray.material.equals(material, ignoreCase = true) -> 
            listOf("Ventilation" to if (material.isEmpty()) "profil Elegoo, car matière du projet inconnue" else "profil Elegoo, car projet en $material")
        else -> listOf(
            "Ventilateur pièce" to "${Math.round(wanted.min ?: 0.0)} à ${Math.round(wanted.max)} %",
            "Ventilateur auxiliaire" to "${Math.round(wanted.auxiliary ?: 0.0)} %",
        )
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
            model.adjustShape { it.copy(process = choice.name) }
        }
    }
    if (draft.conversion == null) {
        InfillAndWalls(draft, model)
        Muted("Laisse vide pour garder les valeurs du profil.")
    }
    SwitchRow("Supports", draft.supports, detail = "Pour les parties dans le vide") { value -> model.adjust { it.copy(supports = value) } }
    SwitchRow("Orienter automatiquement", draft.orient) { value -> model.adjustShape { it.copy(orient = value) } }
}

@Composable
fun InfillAndWalls(draft: Draft, model: SlicerViewModel) = Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
    NumberField("Remplissage (%)", draft.infill, 100, Modifier.weight(1f)) { value -> model.adjust { it.copy(infill = value) } }
    NumberField("Parois", draft.walls, 20, Modifier.weight(1f)) { value -> model.adjust { it.copy(walls = value) } }
}

@Composable
fun NumberField(label: String, value: String, max: Int, modifier: Modifier = Modifier, onChange: (String) -> Unit) = OutlinedTextField(
    value, { text -> if (text.isEmpty() || text.toIntOrNull()?.let { it in 0..max } == true) onChange(text) },
    modifier, label = { Text(label) }, singleLine = true,
    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
)

@Composable
fun PlateChoice(textured: Boolean, enabled: Boolean = true, onChange: (Boolean) -> Unit) =
    Choices(listOf(true to "Face texturée", false to "Face lisse"), textured, enabled, onChange)

/** Le bas de l'écran : trancher, attendre, puis imprimer. */
@Composable
private fun Action(draft: Draft, ui: Ui, model: SlicerViewModel) {
    val job = draft.job
    when {
        job == null || job.failed -> {
            if (job != null) Section { Warning(job.error) }
            if (!draft.ready) Muted("Choisis d'abord une bobine pour chaque couleur.")
            ConvertButton(draft, ui, model)
            MainButton("Trancher", draft.ready && ui.busy == null, model::slice)
        }
        draft.slicing -> Section {
            Text(if (job.state == "queued") "En attente du slicer…" else "Tranchage en cours…")
            LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
        }
        else -> Launching(draft, ui, model)
    }
}

@Composable
private fun Launching(draft: Draft, ui: Ui, model: SlicerViewModel) {
    var confirm by remember { mutableStateOf(false) }
    val launch = draft.launch
    val warnings = draft.job?.warnings.orEmpty() + launch?.warnings.orEmpty() + listOfNotNull(draft.launchError)
    if (warnings.isNotEmpty()) Section { warnings.forEach { Warning(it) } }
    if (draft.launchError != null) {
        MainButton("Retrancher", draft.ready && ui.busy == null, model::slice)
        return
    }
    val status = ui.status
    val ready = status != null && present(status) && status.idle
    if (!ready) Muted(if (status != null && present(status)) "L'imprimante est occupée : ${step(status).lowercase()}." else "Imprimante : ${absence(status).lowercase()}.")
    MainButton("Imprimer", ready && launch != null && ui.busy == null) { confirm = true }
    PlainButton("Enregistrer le G-code", Modifier.fillMaxWidth(), ui.busy == null, onClick = model::saveGcode)
    if (confirm && ready) LaunchDialog(draft.job?.stats?.seconds, draft.job?.stats?.grams, draft.textured, draft.direct, ui, { confirm = false }) { model.launchPrint() }
}

/** La dernière vérification avant de lancer. [direct] : le filament ne passe pas par le CANVAS, qui doit alors être débranché. */
@Composable
fun LaunchDialog(seconds: Int?, grams: Double?, textured: Boolean, direct: Boolean, ui: Ui, onDismiss: () -> Unit, onConfirm: () -> Unit) {
    if (direct && ui.status?.canvas == true) return UnplugDialog(onDismiss)
    ConfirmDialog(
        "Lancer l'impression ?",
        "Durée ${duration(seconds)}, ${grams(grams)} de filament. Vérifie que le plateau est vide, et que la face posée est ${if (textured) "la texturée" else "la lisse"}." +
            if (direct) "\n\nCANVAS débranché : c'est bon. Vérifie aussi que le TPU va droit à la tête par l'adaptateur, qu'il sort bien de la buse, et que le capot est retiré." else "",
        "Imprimer", onDismiss, onConfirm,
    )
}
