package com.kyzer.slicer.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.min
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.repeatOnLifecycle
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.SpoolChange
import com.kyzer.slicer.SpoolForm
import com.kyzer.slicer.SpoolStep
import com.kyzer.slicer.Ui
import com.kyzer.slicer.colourName
import com.kyzer.slicer.net.Catalogue
import com.kyzer.slicer.net.Material
import com.kyzer.slicer.net.Status
import com.kyzer.slicer.net.Tray
import com.kyzer.slicer.tr
import com.kyzer.slicer.withBrand
import org.json.JSONObject

/** L'imprimante et ses bobines. Pendant une impression, on regarde ; au repos, on peut changer de filament. */
@Composable
fun FilamentSection(status: Status, ui: Ui, model: SlicerViewModel) = Section(tr(R.string.filament)) {
    if (status.trays.isEmpty()) {
        Muted(tr(R.string.canvas_unplugged_only_tpu_on_a_direct_spool))
        return@Section
    }
    SpoolDrawing(status.trays, onPick = if (ui.busy == null) model::showSpool else null)
    if (status.idle) {
        MainButton(tr(R.string.change_filament), ui.busy == null, model::changeSpool)
        Muted(tr(R.string.tap_a_spool_to_see_its_details), Modifier.fillMaxWidth(), TextAlign.Center)
    } else {
        status.trays.firstOrNull { it.active }?.let { Muted(tr(R.string.spool_in_use, it.id + 1, it.title), Modifier.fillMaxWidth(), TextAlign.Center) }
    }
    HorizontalDivider(color = Palette.Control)
    SwitchRow(tr(R.string.auto_refill), status.autoRefill, detail = tr(R.string.switches_to_an_identical_spool_when_one_runs)) {
        model.command("auto-refill", JSONObject().put("on", it))
    }
}

/** Centre de chaque bobine sur le dessin, dans l'ordre des emplacements, et sortie de son tube sous le CANVAS. */
private val Places = listOf(98f to 116f, 98f to 200f, 214f to 200f, 214f to 116f)
private val Outlets = listOf(134f, 147f, 167f, 180f)
private const val WIDTH = 330f
private const val HEIGHT = 250f

/**
 * Le dessin de la machine : le CANVAS en haut, les bobines de chaque côté, la tête à droite.
 * Le trajet du filament engagé est coloré, et [selected] entoure la bobine choisie.
 * [onPick] rend les bobines sensibles au doigt, et les emplacements vides aussi si [pickEmpty].
 */
@Composable
fun SpoolDrawing(trays: List<Tray>, selected: Int? = null, pickEmpty: Boolean = false, onPick: ((Tray) -> Unit)? = null) = BoxWithConstraints(Modifier.fillMaxWidth(), Alignment.Center) {
    // Une unité du dessin : il se réduit pour tenir sur un téléphone étroit.
    val unit = min(maxWidth / WIDTH, 1.dp)
    val shown = trays.filter { it.id in Places.indices }
    val active = shown.firstOrNull { it.active }?.id
    Box(Modifier.size(unit * WIDTH, unit * HEIGHT)) {
        Canvas(Modifier.fillMaxSize()) {
            val u = size.width / WIDTH
            fun box(x: Float, y: Float, w: Float, h: Float, r: Float, colour: Color) =
                drawRoundRect(colour, Offset(x * u, y * u), Size(w * u, h * u), CornerRadius(r * u))
            box(66f, 66f, 180f, 178f, 8f, Color(0xFF4A4A50))
            box(66f, 66f, 180f, 14f, 7f, Color(0xFF5B5B62))
            box(82f, 243f, 22f, 6f, 2f, Palette.Control)
            box(208f, 243f, 22f, 6f, 2f, Palette.Control)
            fun tube(engaged: Boolean, draw: Path.() -> Unit) = drawPath(
                Path().apply(draw), if (engaged) Palette.AccentBright else Color(0xFF8A8A92),
                style = Stroke((if (engaged) 4f else 2.5f) * u, cap = StrokeCap.Round),
            )
            // Le tube en service est tracé en dernier, par-dessus les autres.
            Places.indices.sortedBy { it == active }.forEach { slot ->
                val (x, y) = Places[slot]
                val side = if (slot < 2) 1 else -1
                val top = slot == 0 || slot == 3
                tube(slot == active) {
                    moveTo(Outlets[slot] * u, 58 * u)
                    cubicTo(
                        Outlets[slot] * u, (if (top) 80 else 120) * u,
                        (x + 14 * side) * u, (y - if (top) 60 else 70) * u,
                        (x + 26 * side) * u, (y - 26) * u,
                    )
                }
            }
            tube(active != null) {
                moveTo(157 * u, 24 * u)
                lineTo(157 * u, 12 * u)
                lineTo(292 * u, 12 * u)
                lineTo(292 * u, 34 * u)
            }
            box(116f, 22f, 82f, 38f, 6f, Palette.Inset)
            val head = if (active != null) Palette.AccentBright else Color(0xFF5B5B62)
            box(276f, 34f, 32f, 44f, 6f, head)
            drawPath(
                Path().apply {
                    moveTo(285 * u, 78 * u)
                    lineTo(299 * u, 78 * u)
                    lineTo(295 * u, 87 * u)
                    lineTo(289 * u, 87 * u)
                    close()
                },
                head,
            )
        }
        Box(Modifier.offset(unit * 116f, unit * 22f).size(unit * 82f, unit * 38f), Alignment.Center) {
            Text("CANVAS", color = Palette.Muted, fontSize = 11.sp, lineHeight = 14.sp, fontWeight = FontWeight.Medium)
        }
        Box(Modifier.offset(unit * 262f, unit * 92f).size(unit * 60f, unit * 20f), Alignment.Center) {
            Text(tr(R.string.head), color = Palette.Muted, fontSize = 12.sp, lineHeight = 14.sp)
        }
        shown.forEach { tray ->
            val (x, y) = Places[tray.id]
            val marked = tray.id == active || tray.id == selected
            val left = tray.id < 2
            Box(
                Modifier.offset(unit * (if (left) 23f else 263f), unit * (y - 13 + if (tray.id == 3) 14 else 0)).size(unit * 26f).clip(CircleShape)
                    .background(if (marked) Palette.Accent else Palette.Control),
                Alignment.Center,
            ) { Text("${tray.id + 1}", color = Color.White, fontSize = 13.sp, lineHeight = 16.sp, fontWeight = FontWeight.Medium) }
            SpoolDisc(
                tray, marked,
                Modifier.offset(unit * (x - 41f), unit * (y - 41f)).size(unit * 82f),
                onPick?.takeIf { tray.loaded || pickEmpty },
            )
        }
    }
}

@Composable
private fun SpoolDisc(tray: Tray, marked: Boolean, modifier: Modifier, onPick: ((Tray) -> Unit)?) {
    val colour = (if (tray.loaded) parseColour(tray.colour) else null) ?: Color(0xFF2B2B2F)
    val content = if (!tray.loaded) tr(R.string.empty) else tray.material.ifBlank { "?" }
    Box(
        modifier.clip(CircleShape)
            .then(if (marked) Modifier.border(4.dp, Palette.AccentBright, CircleShape) else Modifier)
            .then(if (onPick != null) Modifier.clickable(role = Role.Button) { onPick(tray) } else Modifier)
            .semantics { contentDescription = tr(R.string.spool, tray.id + 1, if (tray.loaded) tray.title.ifBlank { tr(R.string.unknown_content) } else tr(R.string.empty_2)) }
            .padding(4.dp),
        Alignment.Center,
    ) {
        Box(Modifier.fillMaxSize().clip(CircleShape).background(colour).border(1.dp, Color(0xFF9A9AA1), CircleShape), Alignment.Center) {
            Box(Modifier.padding(bottom = 10.dp).size(20.dp).clip(CircleShape).background(Color(0xFF6B6B70)))
            Text(
                content, Modifier.align(Alignment.BottomCenter).padding(bottom = 9.dp), fontSize = 12.sp, lineHeight = 14.sp, maxLines = 1,
                fontWeight = FontWeight.Medium, color = if (colour.luminance() > 0.3f) Color(0xFF111111) else Color.White,
            )
        }
    }
}

/** Un panneau qui monte du bas, avec son titre, sa croix et, dans un sous-menu, une flèche de retour. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Sheet(title: String, onClose: () -> Unit, onBack: (() -> Unit)? = null, content: @Composable () -> Unit) = ModalBottomSheet(
    onDismissRequest = onClose,
    sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    shape = RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp),
    containerColor = Palette.Card,
    contentColor = Palette.Text,
    dragHandle = null,
) {
    Row(Modifier.fillMaxWidth().background(Palette.Band).padding(start = if (onBack == null) 16.dp else 4.dp), verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) IconButton(onBack) { Icon(painterResource(R.drawable.ic_back), contentDescription = tr(R.string.back)) }
        Text(title, Modifier.weight(1f).semantics { heading() }, style = MaterialTheme.typography.titleLarge)
        CloseButton(tr(R.string.close), onClick = onClose)
    }
    content()
}

/** Ce que l'imprimante sait d'une bobine. */
@Composable
fun SpoolDetails(tray: Tray, idle: Boolean, free: Boolean, model: SlicerViewModel) = Sheet(tr(R.string.spool_2, tray.id + 1), model::closeDetails) {
    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), Arrangement.spacedBy(14.dp), Alignment.CenterHorizontally) {
        Spool(tray.colour, 110.dp)
        Column(Modifier.fillMaxWidth()) {
            Detail(tr(R.string.brand), if (tray.brand.equals("Generic", ignoreCase = true)) tr(R.string.generic) else tray.brand)
            Detail(tr(R.string.material), tray.material)
            Detail(tr(R.string.exact_type), tray.name)
            Detail(tr(R.string.color), colourName(tray.colour).orEmpty(), tray.colour)
            Detail(tr(R.string.slicing_profile), tray.preset?.substringBefore(" @") ?: tr(R.string.none))
        }
        // Rien ne se modifie pendant une impression.
        if (idle) PlainButton(tr(R.string.edit), Modifier.fillMaxWidth(), free) { model.describeSpool(tray) }
    }
}

@Composable
private fun Detail(label: String, value: String, colour: String? = null) {
    Row(Modifier.fillMaxWidth().heightIn(min = 46.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f), color = Palette.Muted)
        if (colour != null && value.isNotBlank()) Swatch(colour, 22.dp)
        if (value.isBlank()) Text(tr(R.string.not_set), color = Palette.Disabled) else Text(value, fontWeight = FontWeight.Medium)
    }
    HorizontalDivider(color = Palette.Control)
}

/** Le changement de filament, étape par étape, ouvert depuis le suivi. */
@Composable
fun SpoolSheet(change: SpoolChange, ui: Ui, model: SlicerViewModel) {
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(owner) { owner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) { model.followSpools() } }
    val form = change.form
    val catalogue = ui.catalogue
    val number = (change.slot ?: 0) + 1
    // Le sous-menu ouvert : les matières, puis les types exacts de l'une d'elles.
    var choosing by remember { mutableStateOf(false) }
    var family by remember { mutableStateOf<String?>(null) }
    val menu = choosing && form != null
    val title = when {
        form != null && choosing -> "${if (form.brand == "Generic") tr(R.string.generic) else form.brand} · ${family ?: tr(R.string.material)}"
        change.step == SpoolStep.Choose -> tr(R.string.change_filament)
        change.step == SpoolStep.Describe -> tr(R.string.spool_2, number)
        else -> tr(R.string.change_spool, number)
    }
    // Un seul panneau, dont le contenu change : en rouvrir un à chaque sous-menu le ferait clignoter.
    Sheet(title, model::closeSpool, onBack = if (menu) ({ if (family != null) family = null else choosing = false }) else null) {
        if (choosing && form != null && catalogue != null) {
            // Chaque liste s'ouvre en haut, même si la précédente avait défilé.
            key(family) {
                MaterialMenu(catalogue.families(form.brand), family, form.name, { family = it }) { name ->
                    model.editSpool { it.copy(name = name) }
                    family = null
                    choosing = false
                }
            }
        } else Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), Arrangement.spacedBy(14.dp)) {
            when (change.step) {
                SpoolStep.Choose -> {
                    Announce(tr(R.string.which_spool), tr(R.string.tap_the_one_you_want_to_change_or_an_empty))
                    SpoolDrawing(change.trays, pickEmpty = true, onPick = if (ui.busy == null) model::pickSpool else null)
                }
                SpoolStep.Unloading -> {
                    SpoolDrawing(change.trays, change.slot)
                    Announce(tr(R.string.unloading), tr(R.string.the_nozzle_heats_up_then_the_filament_comes))
                    LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
                    ui.status?.takeIf { !it.idle }?.let { Muted(step(it), Modifier.fillMaxWidth(), TextAlign.Center) }
                }
                SpoolStep.Replace -> {
                    SpoolDrawing(change.trays, change.slot)
                    val empty = change.tray?.loaded == false
                    Announce(
                        if (empty) tr(R.string.insert_spool, number) else tr(R.string.you_can_remove_spool, number),
                        (if (empty) tr(R.string.put_it_in_place_then_slide) else tr(R.string.take_out_the_filament_and_the_spool_put_the)) + tr(R.string.its_filament_into_canvas_slot, number),
                    )
                    if (change.scanned) ChipNote(tr(R.string.tag_read_by_the_printer), change.tray?.title.orEmpty(), done = true)
                    MainButton(tr(R.string.spool_inserted), onClick = model::spoolInserted)
                }
                SpoolStep.Describe -> if (form != null && catalogue != null) {
                    if (change.tray?.loaded == false) Warning(tr(R.string.the_canvas_detects_no_filament_in_slot_push, number))
                    Describe(form, change.saved(form, catalogue), catalogue, ui.busy == null, { choosing = true }, model)
                }
            }
        }
    }
}

/** D'abord les matières, puis les types exacts. Une matière qui n'en a qu'un se choisit directement. */
@Composable
private fun MaterialMenu(
    families: Map<String, List<Material>>, open: String?, selected: String, onOpen: (String) -> Unit, onPick: (String) -> Unit,
) = Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 16.dp)) {
    val types = families[open]
    if (types != null) {
        types.forEach { MenuRow(it.name, null, it.name == selected) { onPick(it.name) } }
    } else {
        families.forEach { (family, all) ->
            val only = all.singleOrNull()
            if (only != null) MenuRow(family, only.name.takeIf { it != family }, only.name == selected) { onPick(only.name) }
            else MenuRow(family, tr(R.string.types, all.size), null) { onOpen(family) }
        }
    }
}

/** [selected] null : la ligne ouvre un sous-menu. */
@Composable
private fun MenuRow(label: String, detail: String?, selected: Boolean?, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().background(if (selected == true) Palette.AccentTint else Color.Transparent)
            .then(if (selected == null) Modifier.clickable(role = Role.Button, onClick = onClick) else Modifier.selectable(selected, role = Role.RadioButton, onClick = onClick))
            .heightIn(min = 50.dp).padding(horizontal = 16.dp),
        Arrangement.spacedBy(10.dp), Alignment.CenterVertically,
    ) {
        Text(label, fontWeight = FontWeight.Medium)
        Box(Modifier.weight(1f)) { if (detail != null) Muted(detail) }
        if (selected == null) Icon(painterResource(R.drawable.ic_next), contentDescription = null, Modifier.size(20.dp), tint = Palette.Muted)
        else RadioButton(selected, onClick = null)
    }
    HorizontalDivider(color = Palette.Band)
}

@Composable
private fun Announce(title: String, text: String) = Column(Modifier.fillMaxWidth(), Arrangement.spacedBy(6.dp), Alignment.CenterHorizontally) {
    Text(title, fontSize = 20.sp, lineHeight = 26.sp, fontWeight = FontWeight.Medium, textAlign = TextAlign.Center)
    Text(text, color = Palette.Muted, textAlign = TextAlign.Center)
}

@Composable
private fun ChipNote(title: String, text: String, done: Boolean = false) = Row(
    Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(if (done) Palette.GreenTint else Palette.AccentTint)
        .padding(horizontal = 14.dp, vertical = 12.dp),
    Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
) {
    Icon(painterResource(R.drawable.ic_chip), contentDescription = null, Modifier.size(32.dp), tint = if (done) Palette.GreenText else Palette.AccentText)
    Column(Modifier.weight(1f)) {
        Text(title, fontWeight = FontWeight.Medium)
        Muted(text)
    }
}

/** La fiche à remplir : les mêmes choix que sur l'écran de l'imprimante. */
@Composable
private fun Describe(form: SpoolForm, saved: Boolean, catalogue: Catalogue, free: Boolean, onMaterial: () -> Unit, model: SlicerViewModel) {
    if (form.read) {
        ChipNote(tr(R.string.tag_read_by_the_printer), tr(R.string.nothing_to_fill_in, form.brand, form.name), done = true)
    } else {
        ChipNote(tr(R.string.read_the_rfid_tag), tr(R.string.hold_the_spool_in_front_of_the_canvas_and))
    }
    Choices(catalogue.brands.map { it to if (it == "Generic") tr(R.string.generic) else it }, form.brand, free) { brand ->
        model.editSpool { it.withBrand(brand, catalogue) }
    }
    Box(Modifier.clip(MaterialTheme.shapes.medium).background(Palette.Inset).padding(horizontal = 14.dp)) {
        PickRow(tr(R.string.material), form.name, free, onClick = onMaterial)
    }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Muted(tr(R.string.color))
        // La couleur d'une puce n'est pas toujours dans la liste : on la garde, en premier.
        val colours = (if (form.colour in catalogue.colours) emptyList() else listOf(form.colour)) + catalogue.colours
        colours.chunked(8).forEach { row ->
            Row(Modifier.fillMaxWidth()) {
                row.forEach { colour ->
                    ColourDot(colour, colour == form.colour, free, Modifier.weight(1f)) { model.editSpool { it.copy(colour = colour) } }
                }
                repeat(8 - row.size) { Box(Modifier.weight(1f)) }
            }
        }
    }
    val preset = catalogue.materials.firstOrNull { it.name == form.name }?.presets?.get(form.brand)
    Muted(
        if (preset == null) tr(R.string.elegooslicer_has_no_profile_for_this) else tr(R.string.slicing_profile_2, preset.substringBefore(" @")),
        Modifier.fillMaxWidth(), TextAlign.Center,
    )
    if (saved) MainButton(tr(R.string.done), free, model::closeSpool) else MainButton(tr(R.string.save), free, model::saveSpool)
}

@Composable
private fun ColourDot(colour: String, selected: Boolean, enabled: Boolean, modifier: Modifier, onClick: () -> Unit) = Box(
    modifier.height(42.dp).selectable(selected, enabled, Role.RadioButton, onClick).semantics { contentDescription = tr(R.string.color_2, colour) },
    Alignment.Center,
) {
    if (selected) Box(Modifier.size(38.dp).clip(CircleShape).background(Palette.AccentBright))
    if (selected) Box(Modifier.size(33.dp).clip(CircleShape).background(Palette.Card))
    Swatch(colour, if (selected) 28.dp else 30.dp)
}
