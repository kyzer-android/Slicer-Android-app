package com.kyzer.slicer.ui

import android.graphics.Bitmap
import android.net.Uri
import androidx.annotation.DrawableRes
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import com.kyzer.slicer.Draft
import com.kyzer.slicer.Goal
import com.kyzer.slicer.Language
import com.kyzer.slicer.PhoneFiles
import com.kyzer.slicer.R
import com.kyzer.slicer.Site
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Tab
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.Creator
import com.kyzer.slicer.net.CreatorSpeed
import com.kyzer.slicer.net.Model
import com.kyzer.slicer.net.ModelFilament
import com.kyzer.slicer.net.Tray
import com.kyzer.slicer.tr
import java.text.SimpleDateFormat
import java.util.Date

@Composable
fun PrintScreen(ui: Ui, model: SlicerViewModel) {
    val picker = rememberPicker(model)
    val draft = ui.draft
    val scroll = rememberScrollState()
    // Une fois tranché, on amène à l'écran le bouton Imprimer et les avertissements éventuels.
    LaunchedEffect(draft?.launch, draft?.launchError) {
        if (draft?.launch != null || draft?.launchError != null) scroll.animateScrollTo(scroll.maxValue)
    }
    // Les bobines apparaissent sous le bouton qu'on vient de toucher, et le fichier rangé à la fin du tranchage.
    LaunchedEffect(draft?.spools, draft?.goal == Goal.Save && draft.job?.done == true) {
        if (draft?.spools == true || (draft?.goal == Goal.Save && draft.job?.done == true)) scroll.animateScrollTo(scroll.maxValue)
    }
    if (draft != null) LaunchedEffect(draft.model.id, draft.look, draft.trays == null, draft.job == null) { model.drawPiece() }
    Page(scroll) {
        if (draft == null) {
            // En premier : c'est la réponse au fichier qu'on vient d'ouvrir.
            ui.nozzleWanted?.let { wanted ->
                Section(tr(R.string.different_nozzle)) {
                    Text(tr(R.string.this_project_is_made_for_a_mm_nozzle_if, wanted))
                    MainButton(tr(R.string.i_have_a_mm_nozzle, wanted), ui.busy == null) { model.useNozzle(wanted) }
                }
            }
            Text(tr(R.string.find_a_model), Modifier.padding(top = 6.dp).semantics { heading() }, fontSize = 20.sp, fontWeight = FontWeight.Medium)
            Site.entries.forEach { site -> SiteTile(site, ui.busy == null) { model.openSite(site) } }
            HomeRow(R.drawable.ic_star, tr(R.string.favorites), tr(R.string.your_makerworld_and_nexprint_models), ui.busy == null, model::openFavourites)
            HomeRow(R.drawable.ic_files, tr(R.string.open_a_file_from_the_phone), tr(R.string.n_3mf_or_stl_or_a_zip_archive), ui.busy == null) { if (PhoneFiles.supported) model.openPhone() else picker() }
            ui.archive?.let { archive ->
                PickDialog(tr(R.string.which_model_do_you_want_to_open), archive.models, null, { it.substringAfterLast('/') }, model::closeArchive, model::pickModel)
            }
            ui.sameName?.let { files ->
                PickDialog(
                    tr(R.string.which_file_do_you_want_to_open), files, null,
                    { "${tr(R.string.folder, it.folder)} · ${megabytes(it.size)} · ${SimpleDateFormat("d MMMM yyyy", Language.current.locale).format(Date(it.modified))}" },
                    model::closeSameName,
                ) { model.open(Uri.fromFile(it.file)) }
            }
        } else {
            ModelSection(draft, ui, model)
            // Le choix des bobines le dit déjà.
            if (!draft.spools) MaterialSection(draft)
            draft.model.creator?.let { CreatorSection(it, draft, ui) }
            if (!draft.model.project) StlSection(draft, ui, model)
            draft.conversion?.let { ConversionSection(it, draft, ui, model) }
            Section(tr(R.string.options)) {
                PlateChoice(draft.textured, !draft.slicing) { value -> model.adjust { it.copy(textured = value) } }
                SwitchRow(tr(R.string.timelapse), draft.timelapse) { value -> model.setLaunch { it.copy(timelapse = value) } }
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
            Piece(picture, Modifier.fillMaxWidth().height(196.dp), tr(R.string.preview_of_the_part), onClick = onView)
            CloseButton(tr(R.string.choose_another_file), Modifier.align(Alignment.TopEnd), onClose)
        }
        Column(Modifier.padding(horizontal = 14.dp, vertical = 12.dp), Arrangement.spacedBy(6.dp)) {
            Text(title, style = MaterialTheme.typography.titleLarge)
            if (subtitle != null) Muted(subtitle)
            content?.invoke(this)
        }
        if (seconds != null || grams != null || layers != null) {
            HorizontalDivider(color = Palette.Control)
            Row(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
                Figure(duration(seconds), tr(R.string.time), Modifier.weight(1f))
                Figure(grams(grams), "filament", Modifier.weight(1f))
                Figure(layers?.toString() ?: "–", tr(R.string.layers), Modifier.weight(1f))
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
        if (stats != null && stats.changes > 0) Muted(tr(R.string.filament_changes, stats.changes))
        if (draft.model.plates > 1) {
            var picking by remember { mutableStateOf(false) }
            if (draft.model.plates <= 4) {
                Text(tr(R.string.plate_to_print))
                Choices((1..draft.model.plates).map { it to "$it" }, draft.plateIndex, ui.busy == null, model::choosePlate)
            } else {
                PickRow(tr(R.string.plate_to_print), tr(R.string.of, draft.plateIndex, draft.model.plates), ui.busy == null) { picking = true }
            }
            if (picking) {
                PickDialog(tr(R.string.plate), (1..draft.model.plates).toList(), draft.plateIndex, { tr(R.string.plate_2, it) }, { picking = false }) { picking = false; model.choosePlate(it) }
            }
        }
    }
}

/** La matière voulue par le créateur, pour chaque couleur de ce plateau. */
@Composable
private fun MaterialSection(draft: Draft) = Section(tr(R.string.planned_material)) {
    draft.slots.forEach { slot ->
        val filament = draft.model.filaments.getOrNull(slot)
        val name = filament?.name.orEmpty()
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            filament?.colour?.ifEmpty { null }?.let { Swatch(it, 20.dp) }
            Column(Modifier.weight(1f)) {
                // Un filament connu dit déjà sa matière.
                val known = filament?.material.isNullOrEmpty() && name.isNotEmpty() && draft.conversion == null
                Text(if (known) name else materialText(draft, slot).replaceFirstChar { it.titlecase() })
                if (name.isNotEmpty() && !known) Muted(name)
            }
        }
    }
}

private fun origin(m: Model) = when {
    m.converted -> tr(R.string.project_converted_for_your_carbon_2, m.sourcePrinter)
    m.project -> tr(R.string.elegooslicer_project)
    else -> tr(R.string.stl_file)
}

private fun summary(m: Model) =
    tr(R.string.mm_layers_walls_infill_supports, m.layerHeight, m.walls, m.infill, if (m.supports) tr(R.string.yes) else tr(R.string.no)) +
        if (m.filaments.size > 1 && m.slots(1).size > 1) tr(R.string.prime_tower, if (m.primeTower) tr(R.string.yes) else tr(R.string.no)) else ""

/** Une ligne par couleur : celle du modèle s'il y en a plusieurs, puis la bobine qui l'imprimera. */
@Composable
fun TrayRow(label: String?, wanted: String?, tray: Tray?, enabled: Boolean = true, onClick: () -> Unit) = PickRow(
    label, tray?.let { "${it.label} · ${it.title}" } ?: tr(R.string.choose_a_spool), enabled,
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
private fun TraysSection(draft: Draft, ui: Ui, model: SlicerViewModel) = Section(if (draft.slots.size > 1) tr(R.string.spools) else tr(R.string.spool_3)) {
    var picking by remember { mutableStateOf<Int?>(null) }
    var preset by remember { mutableStateOf<Tray?>(null) }
    val trays = draft.trays
    if (trays == null) {
        Muted(tr(R.string.reading_the_spools))
        return@Section
    }
    if (!trays.live) Warning(tr(R.string.printer_not_connected_these_are_the_last))
    val several = draft.model.project && draft.slots.size > 1
    if (draft.model.project && !several) {
        val converted = draft.conversion?.let { tr(R.string.converted_to_2, it.label) }.orEmpty()
        Muted(expected(draft.slots.firstOrNull()?.let(draft.model.filaments::getOrNull)) + converted)
    }
    draft.slots.forEach { slot ->
        val tray = trays.trays.firstOrNull { it.id == draft.chosen[slot] }
        TrayRow(
            if (several) tr(R.string.model_color, slot + 1, materialText(draft, slot)) else null,
            if (several) draft.model.filaments.getOrNull(slot)?.colour else null,
            tray, !draft.slicing,
        ) { picking = slot }
        if (tray != null && tray.preset == null) {
            Warning(tr(R.string.no_known_profile_for_this_spool))
            PlainButton(tr(R.string.choose_a_profile)) { model.needPresets(); preset = tray }
        }
    }
    draft.slots.filter { slot -> trays.trays.none { it.loaded && draft.accepts(slot, it) } }.map(draft::wanted).distinct().forEach { wanted ->
        Warning(missingSpool(wanted) + if (draft.conversion == null) tr(R.string.load_one_or_tap_convert_below) else tr(R.string.load_one_it_will_be_selected_by_itself))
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
    return material.ifEmpty { tr(R.string.material_not_specified) } + new?.let { " → ${it.label}" }.orEmpty()
}

/** La matière choisie par le créateur, et son filament exact s'il est connu. */
fun expected(filament: ModelFilament?): String {
    val name = filament?.name.orEmpty()
    return when {
        filament == null || (filament.material.isEmpty() && name.isEmpty()) -> tr(R.string.material_not_specified_in_the_project)
        filament.material.isEmpty() -> tr(R.string.made_for, name)
        name.isEmpty() -> tr(R.string.made_for, filament.material)
        else -> tr(R.string.made_for_2, filament.material, name)
    }
}

/** Ce qui est repris d'un projet converti, montré avant de trancher. */
@Composable
private fun CreatorSection(creator: Creator, draft: Draft, ui: Ui) = Section(tr(R.string.creators_settings)) {
    if (draft.conversion?.speedsReset == true) ValueRow(tr(R.string.speeds), tr(R.string.elegoo_profile)) else creator.speeds.forEach { ValueRow(it.label, speedText(it)) }
    val fans = draft.slots.map { slot -> slot to cooling(creator, draft, slot) }
    if (fans.map { it.second }.distinct().size == 1) {
        fans[0].second.forEach { (label, value) -> ValueRow(label, value) }
    } else {
        fans.forEach { (slot, rows) -> rows.forEach { (label, value) -> ValueRow(tr(R.string.color_3, label, slot + 1), value) } }
    }
    if (creator.speeds.any { it.limited }) Muted(tr(R.string.the_arrow_marks_a_creators_speed_brought))
    draft.slots.mapNotNull { slot ->
        val tray = draft.trays?.trays?.firstOrNull { it.id == draft.chosen[slot] } ?: return@mapNotNull null
        val spool = ui.presets?.filaments?.firstOrNull { it.name == tray.preset }?.nozzle
        val material = draft.model.filaments.getOrNull(slot)?.material.orEmpty()
        val planned = creator.cooling.firstOrNull { it.slot == slot }?.nozzle
        otherNozzle(planned, spool, tray.material.equals(material, ignoreCase = true))
    }.distinct().forEach { (planned, spool) -> Muted(tr(R.string.the_creator_planned_c_your_spool_uses_c, planned, spool)) }
}

/** Les deux températures de buse, créateur puis bobine, si elles diffèrent pour une même matière. */
fun otherNozzle(planned: Double?, spool: Double?, sameMaterial: Boolean): Pair<Long, Long>? {
    if (planned == null || spool == null || !sameMaterial) return null
    return (Math.round(planned) to Math.round(spool)).takeIf { it.first != it.second }
}

fun speedText(s: CreatorSpeed): String =
    (if (s.limited) "${Math.round(s.author)} → " else "") + "${Math.round(s.used)} ${s.unit}"

/** Même règle que le serveur : la ventilation du créateur ne vaut que pour la même matière. */
private fun cooling(creator: Creator, draft: Draft, slot: Int): List<Pair<String, String>> {
    val wanted = creator.cooling.firstOrNull { it.slot == slot }
    val tray = draft.trays?.trays?.firstOrNull { it.id == draft.chosen[slot] }
    val material = draft.model.filaments.getOrNull(slot)?.material.orEmpty()
    return when {
        wanted?.max == null -> listOf(tr(R.string.cooling) to tr(R.string.elegoo_profile))
        tray != null && !tray.material.equals(material, ignoreCase = true) -> 
            listOf(tr(R.string.cooling) to if (material.isEmpty()) tr(R.string.elegoo_profile_as_the_projects_material_is) else tr(R.string.elegoo_profile_as_the_project_is_in, material))
        else -> listOf(
            tr(R.string.part_fan) to tr(R.string.to, Math.round(wanted.min ?: 0.0), Math.round(wanted.max)),
            tr(R.string.auxiliary_fan) to "${Math.round(wanted.auxiliary ?: 0.0)} %",
        )
    }
}

/** Le profil de tranchage d'une bobine, retenu ensuite pour toutes les bobines identiques. */
@Composable
fun PresetDialog(tray: Tray, ui: Ui, onDismiss: () -> Unit, onPick: (String) -> Unit) {
    val options = ui.presets?.filaments.orEmpty().filter { it.material.equals(tray.material, ignoreCase = true) }
    PickDialog(
        tr(R.string.profile_for, tray.title), options, options.firstOrNull { it.name == tray.preset },
        { it.name.substringBefore(" @") + if (it.mine) tr(R.string.yours) else "" }, onDismiss,
    ) { onDismiss(); onPick(it.name) }
}

@Composable
private fun StlSection(draft: Draft, ui: Ui, model: SlicerViewModel) = Section(tr(R.string.settings)) {
    var picking by remember { mutableStateOf(false) }
    val process = ui.presets?.process.orEmpty()
    PickRow(tr(R.string.print_profile), draft.process.substringBefore(" @").ifEmpty { tr(R.string.loading_2) }, enabled = !draft.slicing) { picking = true }
    if (picking) {
        PickDialog(tr(R.string.print_profile), process, process.firstOrNull { it.name == draft.process }, { it.name.substringBefore(" @") }, { picking = false }) { choice ->
            picking = false
            model.adjustShape { it.copy(process = choice.name) }
        }
    }
    if (draft.conversion == null) {
        InfillAndWalls(draft, model)
        Muted(tr(R.string.leave_empty_to_keep_the_profiles_values))
    }
    SwitchRow(tr(R.string.supports), draft.supports, detail = tr(R.string.for_overhanging_parts)) { value -> model.adjust { it.copy(supports = value) } }
    SwitchRow(tr(R.string.orient_automatically), draft.orient) { value -> model.adjustShape { it.copy(orient = value) } }
}

@Composable
fun InfillAndWalls(draft: Draft, model: SlicerViewModel) = Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
    NumberField(tr(R.string.infill), draft.infill, 100, Modifier.weight(1f)) { value -> model.adjust { it.copy(infill = value) } }
    NumberField(tr(R.string.walls), draft.walls, 20, Modifier.weight(1f)) { value -> model.adjust { it.copy(walls = value) } }
}

@Composable
fun NumberField(label: String, value: String, max: Int, modifier: Modifier = Modifier, onChange: (String) -> Unit) = OutlinedTextField(
    value, { text -> if (text.isEmpty() || text.toIntOrNull()?.let { it in 0..max } == true) onChange(text) },
    modifier, label = { Text(label) }, singleLine = true,
    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
)

@Composable
fun PlateChoice(textured: Boolean, enabled: Boolean = true, onChange: (Boolean) -> Unit) =
    Choices(listOf(true to tr(R.string.textured_side), false to tr(R.string.smooth_side)), textured, enabled, onChange)

/** Le bas de l'écran : trancher, attendre, puis imprimer. */
@Composable
private fun Action(draft: Draft, ui: Ui, model: SlicerViewModel) {
    val job = draft.job
    when {
        job == null || job.failed -> {
            if (job != null) Section { Warning(job.error) }
            ConvertButton(draft, ui, model)
            if (draft.spools) {
                TraysSection(draft, ui, model)
                if (!draft.ready) Muted(tr(R.string.first_choose_a_spool_for_each_color))
                MainButton(tr(R.string.slice), draft.ready && ui.busy == null) { model.slice(Goal.Print) }
                PlainButton(tr(R.string.back), Modifier.fillMaxWidth(), ui.busy == null) { model.setLaunch { it.copy(spools = false) } }
            } else {
                MainButton(tr(R.string.slice_and_print), ui.busy == null) { model.setLaunch { it.copy(spools = true) } }
                SaveButton(draft, ui, model)
            }
        }
        draft.slicing -> Section {
            Text(if (job.state == "queued") tr(R.string.waiting_for_the_slicer) else tr(R.string.slicing))
            LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
        }
        draft.goal == Goal.Save -> Saving(draft, ui, model)
        else -> Launching(draft, ui, model)
    }
}

/** Trancher pour plus tard : aucune bobine, seulement la matière si le modèle ne la dit pas. */
@Composable
private fun SaveButton(draft: Draft, ui: Ui, model: SlicerViewModel) {
    var choosing by remember { mutableStateOf(false) }
    PlainButton(tr(R.string.slice_and_save), Modifier.fillMaxWidth(), ui.busy == null) {
        if (draft.materialUnknown) { model.needPresets(); choosing = true } else model.slice(Goal.Save)
    }
    if (choosing) {
        val usual = listOf("PLA", "PETG", "TPU", "ABS", "ASA")
        val materials = ui.presets?.filaments.orEmpty().map { it.material }.filter { it.isNotEmpty() }.distinct()
            .sortedWith(compareBy({ usual.indexOf(it).let { i -> if (i < 0) usual.size else i } }, { it }))
        PickDialog(tr(R.string.in_which_material), materials, null, { it }, { choosing = false }) { choosing = false; model.slice(Goal.Save, it) }
    }
}

/** La pièce tranchée pour plus tard : rangée sur l'imprimante, ou sur le téléphone si elle n'est pas disponible. */
@Composable
private fun Saving(draft: Draft, ui: Ui, model: SlicerViewModel) {
    val job = draft.job ?: return
    if (job.warnings.isNotEmpty()) Section { job.warnings.forEach { Warning(it) } }
    if (draft.saved) {
        Section { Text(tr(R.string.stored_on_the_printer_as, job.gcodeName.removeSuffix(".gcode"))) }
        MainButton(tr(R.string.see_in_files), ui.busy == null) { model.show(Tab.Files) }
    } else {
        val ready = printerReady(ui)
        MainButton(tr(R.string.save_on_the_printer), ready && ui.busy == null, model::store)
    }
    PlainButton(tr(R.string.save_to_the_phone), Modifier.fillMaxWidth(), ui.busy == null, onClick = model::saveGcode)
}

/** L'imprimante peut recevoir un fichier. Sinon, dit pourquoi. */
@Composable
private fun printerReady(ui: Ui): Boolean {
    val status = ui.status
    val ready = status != null && present(status) && status.idle
    if (!ready) Muted(if (status != null && present(status)) tr(R.string.the_printer_is_busy, step(status).lowercase()) else tr(R.string.printer, absence(status).lowercase()))
    return ready
}

@Composable
private fun Launching(draft: Draft, ui: Ui, model: SlicerViewModel) {
    TraysSection(draft, ui, model)
    val launch = draft.launch
    val warnings = draft.job?.warnings.orEmpty() + launch?.warnings.orEmpty() + listOfNotNull(draft.launchError)
    if (warnings.isNotEmpty()) Section { warnings.forEach { Warning(it) } }
    if (draft.launchError != null) {
        MainButton(tr(R.string.slice_again), draft.ready && ui.busy == null) { model.slice(Goal.Print) }
        return
    }
    val ready = printerReady(ui)
    MainButton(tr(R.string.print), ready && launch != null && ui.busy == null) { model.setLaunch { it.copy(asking = true) } }
    PlainButton(tr(R.string.save_the_g_code), Modifier.fillMaxWidth(), ui.busy == null, onClick = model::saveGcode)
    if (draft.asking && ready && launch != null) {
        LaunchDialog(draft.job?.stats?.seconds, draft.job?.stats?.grams, draft.textured, draft.direct, warnings, ui, model, { model.setLaunch { it.copy(asking = false) } }) { model.launchPrint() }
    }
}

/**
 * La dernière vérification avant de lancer, avec le plateau filmé par la caméra.
 * [direct] : le filament ne passe pas par le CANVAS, qui doit alors être débranché.
 */
@Composable
fun LaunchDialog(
    seconds: Int?, grams: Double?, textured: Boolean, direct: Boolean, warnings: List<String>, ui: Ui, model: SlicerViewModel,
    onDismiss: () -> Unit, onConfirm: () -> Unit,
) {
    if (direct && ui.status?.canvas == true) return UnplugDialog(onDismiss)
    Dialog(onDismiss) {
        Surface(shape = MaterialTheme.shapes.medium, color = Palette.Card, contentColor = Palette.Text) {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                val camera = rememberCamera(model.api)
                val picture = camera.frame
                Box(
                    Modifier.fillMaxWidth().aspectRatio(if (picture == null) 16 / 9f else picture.width / picture.height.toFloat()).background(Color.Black),
                    Alignment.Center,
                ) {
                    // Sans image, on peut quand même aller voir le plateau et lancer.
                    if (picture != null) Image(picture.asImageBitmap(), tr(R.string.camera_view_of_the_bed), Modifier.fillMaxSize())
                    else Muted(camera.error ?: tr(R.string.opening_the_camera), Modifier.padding(horizontal = 24.dp), TextAlign.Center)
                }
                Column(Modifier.padding(horizontal = 18.dp, vertical = 16.dp), Arrangement.spacedBy(10.dp)) {
                    Text(tr(R.string.is_the_bed_ready), style = MaterialTheme.typography.titleLarge)
                    Text(
                        tr(R.string.time_of_filament_check_that_the_bed_is_empty, duration(seconds), grams(grams), if (textured) tr(R.string.the_textured_one) else tr(R.string.the_smooth_one)) +
                            if (direct) tr(R.string.canvas_unplugged_all_good_also_check_that) else "",
                    )
                    warnings.forEach { Warning(it) }
                    Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp, Alignment.End)) {
                        TextButton(onDismiss) { Text(tr(R.string.cancel)) }
                        TextButton({ onDismiss(); onConfirm() }) { Text(tr(R.string.print)) }
                    }
                }
            }
        }
    }
}
