package com.kyzer.slicer.ui

import android.graphics.Bitmap
import androidx.annotation.DrawableRes
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kyzer.slicer.Favourite
import com.kyzer.slicer.Language
import com.kyzer.slicer.Pieces
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.net.ApiError
import com.kyzer.slicer.net.Tray
import com.kyzer.slicer.tr
import kotlinx.coroutines.delay

/** Un écran défilant, avec les marges de l'appli. */
@Composable
fun Page(scroll: ScrollState = rememberScrollState(), content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier.fillMaxWidth().verticalScroll(scroll).padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        content = content,
    )
}

/** Une tuile, avec son bandeau de titre s'il y en a un et, à droite de celui-ci, un petit complément. */
@Composable
fun Section(title: String? = null, extra: String? = null, content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.medium, color = Palette.Card, contentColor = Palette.Text) {
        Column {
            if (title != null) {
                Row(Modifier.fillMaxWidth().background(Palette.Band).padding(horizontal = 14.dp, vertical = 11.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(title, Modifier.weight(1f).semantics { heading() }, style = MaterialTheme.typography.titleMedium)
                    if (extra != null) Muted(extra)
                }
            }
            Column(Modifier.padding(horizontal = 14.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(10.dp), content = content)
        }
    }
}

@Composable
fun Muted(text: String, modifier: Modifier = Modifier, align: TextAlign? = null) =
    Text(text, modifier, style = MaterialTheme.typography.bodyMedium, color = Palette.Muted, textAlign = align)

@Composable
fun Warning(text: String) = Text(text, style = MaterialTheme.typography.bodyMedium, color = Palette.RedText)

/** « #RRGGBB » ou « #RRGGBBAA » ; null si l'imprimante ne donne pas de couleur lisible. */
fun parseColour(text: String): Color? {
    val hex = text.removePrefix("#")
    if (hex.length < 6) return null
    return hex.take(6).toLongOrNull(16)?.let { Color(0xFF000000 or it) }
}

/** Une pastille de couleur. */
@Composable
fun Swatch(colour: String, size: Dp = 14.dp) = Box(
    Modifier.size(size).clip(CircleShape).background(parseColour(colour) ?: Palette.Band).border(1.dp, Color(0xFF8A8A90), CircleShape),
)

/** Une bobine vue de face, dans sa vraie couleur ; [active] l'entoure d'un anneau. */
@Composable
fun Spool(colour: String, size: Dp, active: Boolean = false) = Canvas(Modifier.size(size)) {
    val unit = this.size.minDimension / 64f
    val centre = Offset(this.size.width / 2, this.size.height / 2)
    if (active) drawCircle(Palette.AccentBright, 30 * unit, centre, style = Stroke(3 * unit))
    drawCircle(parseColour(colour) ?: Palette.Band, 26 * unit, centre)
    drawCircle(Color(0xFF77777D), 26 * unit, centre, style = Stroke(1 * unit))
    drawCircle(Color(0xFF6B6B70), 10 * unit, centre)
    drawCircle(Palette.Card, 10 * unit, centre, style = Stroke(2 * unit))
}

/** L'image d'une pièce, ou un cube si l'imprimante n'en a pas. [onClick] l'ouvre en 3D, [onHold] réagit au doigt laissé appuyé. */
@Composable
fun Piece(picture: Bitmap?, modifier: Modifier, description: String? = null, onHold: (() -> Unit)? = null, onClick: (() -> Unit)? = null) {
    val touch = if (onClick == null) Modifier else if (onHold != null) Modifier.touch(tr(R.string.select), onHold, onClick) else Modifier.clickable(onClickLabel = tr(R.string.view_in_3d), role = Role.Button, onClick = onClick)
    Box(modifier.background(if (picture == null) Palette.Control else Palette.Piece).then(touch), Alignment.Center) {
        if (picture == null) {
            Icon(painterResource(R.drawable.ic_print), contentDescription = null, Modifier.size(38.dp), tint = Color(0xFFA9A9B0))
        } else {
            Image(picture.asImageBitmap(), description, Modifier.fillMaxSize().padding(6.dp), contentScale = ContentScale.Fit)
        }
    }
}

/** L'image d'un fichier de l'imprimante : gardée sur le téléphone, demandée une seule fois. */
@Composable
fun filePicture(model: SlicerViewModel, name: String, created: Long?): Bitmap? = picture(model, model.pieces, name, created)

@Composable
fun favouritePicture(model: SlicerViewModel, favourite: Favourite): Bitmap? =
    if (favourite.hasPicture) picture(model, model.favouritePictures, favourite.key, favourite.added) else null

@Composable
private fun picture(model: SlicerViewModel, pieces: Pieces, name: String, created: Long?): Bitmap? {
    val picture by produceState(pieces.ready(name), name, created) {
        value = pieces.ready(name)
        val api = model.api ?: return@produceState
        // L'imprimante est parfois occupée au lancement d'une impression : on lui laisse le temps de répondre.
        for (attempt in 1..4) {
            try {
                value = pieces.get(api, name, created)
                break
            } catch (_: ApiError) {
                delay(8_000)
            }
        }
    }
    return picture
}

@Composable
fun SwitchRow(label: String, checked: Boolean, enabled: Boolean = true, detail: String? = null, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 44.dp).toggleable(checked, enabled, Role.Switch, onChange),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Column(Modifier.weight(1f)) {
            Text(label)
            if (detail != null) Muted(detail)
        }
        AccentSwitch(checked, enabled)
    }
}

/** L'interrupteur seul : c'est sa ligne, ou son bouton, qui réagit au doigt. */
@Composable
fun AccentSwitch(checked: Boolean, enabled: Boolean = true) = Switch(
    checked, onCheckedChange = null, enabled = enabled,
    colors = SwitchDefaults.colors(
        checkedThumbColor = Color.White, checkedTrackColor = Palette.AccentBright,
        uncheckedThumbColor = Color.White, uncheckedTrackColor = Color(0xFF55555B), uncheckedBorderColor = Color(0xFF55555B),
    ),
)

/** Un nom à gauche, sa valeur à droite. */
@Composable
fun ValueRow(label: String, value: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(label, Modifier.weight(1.3f))
        Text(value, Modifier.weight(1f), fontWeight = FontWeight.Medium, textAlign = TextAlign.End)
    }
}

/** Quelques choix courts, tous visibles. */
@Composable
fun <T> Choices(options: List<Pair<T, String>>, selected: T?, enabled: Boolean = true, onSelect: (T) -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(Palette.Inset).padding(4.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        options.forEach { (value, label) -> Choice(label, value == selected, enabled, Color.Transparent, Modifier.weight(1f)) { onSelect(value) } }
    }
}

@Composable
fun Choice(label: String, selected: Boolean, enabled: Boolean, background: Color, modifier: Modifier = Modifier, onClick: () -> Unit) = Box(
    modifier.heightIn(min = 44.dp).clip(MaterialTheme.shapes.small)
        .background(if (selected) Palette.Accent else background)
        .selectable(selected, enabled, Role.RadioButton, onClick)
        .padding(horizontal = 4.dp),
    Alignment.Center,
) {
    Text(
        label, fontSize = 14.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis,
        color = if (!enabled && !selected) Palette.Disabled else if (selected) Color.White else Palette.Text,
    )
}

/** Le bouton principal d'un écran. */
@Composable
fun MainButton(text: String, enabled: Boolean = true, onClick: () -> Unit) = Button(
    onClick, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled, MaterialTheme.shapes.medium,
    ButtonDefaults.buttonColors(
        containerColor = Palette.Accent, contentColor = Color.White,
        disabledContainerColor = Palette.Control, disabledContentColor = Palette.Disabled,
    ),
) { Text(text, fontSize = 17.sp, fontWeight = FontWeight.Medium) }

/** Un bouton gris, pour le reste. */
@Composable
fun PlainButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, @DrawableRes icon: Int? = null, onClick: () -> Unit) = Button(
    onClick, modifier.heightIn(min = 44.dp), enabled, MaterialTheme.shapes.small,
    ButtonDefaults.buttonColors(
        containerColor = Palette.Control, contentColor = Palette.Text,
        disabledContainerColor = Palette.Band, disabledContentColor = Palette.Disabled,
    ),
) {
    if (icon != null) Icon(painterResource(icon), contentDescription = null, Modifier.padding(end = 10.dp).size(20.dp))
    Text(text, maxLines = 1, overflow = TextOverflow.Ellipsis)
}

/** Une icône seule sur un carré gris. */
@Composable
fun IconTile(@DrawableRes icon: Int, description: String, enabled: Boolean = true, tint: Color = Color.White, onClick: () -> Unit) = Box(
    Modifier.size(44.dp).clip(MaterialTheme.shapes.medium).background(Palette.Control).clickable(enabled, role = Role.Button, onClick = onClick),
    Alignment.Center,
) { Icon(painterResource(icon), description, Modifier.size(22.dp), tint = if (enabled) tint else Palette.Disabled) }

/** La croix posée sur une image, en haut à droite. */
@Composable
fun CloseButton(description: String, modifier: Modifier = Modifier, onClick: () -> Unit) = Box(
    modifier.padding(4.dp).size(44.dp).clip(CircleShape).clickable(role = Role.Button, onClick = onClick),
    Alignment.Center,
) {
    Box(Modifier.size(30.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.62f)), Alignment.Center) {
        Icon(painterResource(R.drawable.ic_close), description, Modifier.size(20.dp), tint = Color.White)
    }
}

/** Une ligne qui ouvre une liste de choix. */
@Composable
fun PickRow(
    label: String?, value: String, enabled: Boolean = true, detail: String? = null,
    leading: (@Composable () -> Unit)? = null, onClick: () -> Unit,
) {
    Row(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable(enabled, role = Role.Button, onClick = onClick).heightIn(min = 52.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        leading?.invoke()
        Column(Modifier.weight(1f)) {
            if (label != null) Muted(label)
            Text(value)
            if (detail != null) Muted(detail)
        }
        Text(tr(R.string.change), color = if (enabled) Palette.AccentText else Palette.Disabled, fontWeight = FontWeight.Medium)
    }
}

@Composable
fun <T> PickDialog(title: String, options: List<T>, selected: T?, label: (T) -> String, onDismiss: () -> Unit, onPick: (T) -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            LazyColumn {
                items(options) { option ->
                    Row(
                        Modifier.fillMaxWidth().heightIn(min = 48.dp).selectable(option == selected, role = Role.RadioButton) { onPick(option) },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        RadioButton(option == selected, onClick = null)
                        Text(label(option), Modifier.padding(start = 12.dp))
                    }
                }
            }
        },
        confirmButton = { TextButton(onDismiss) { Text(tr(R.string.close)) } },
    )
}

@Composable
fun ConfirmDialog(title: String, text: String, action: String, onDismiss: () -> Unit, onConfirm: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = { Text(text) },
        confirmButton = { TextButton({ onDismiss(); onConfirm() }) { Text(action) } },
        dismissButton = { TextButton(onDismiss) { Text(tr(R.string.cancel)) } },
    )
}

/** Le profil d'une bobine, sans le nom de la machine qui le suit. */
fun profileName(preset: String?): String = preset?.let { tr(R.string.profile, it.substringBefore(" @")) } ?: tr(R.string.profile_to_choose)

fun missingSpool(material: String) = tr(R.string.no_spool_in_the_canvas, if (material.isEmpty()) "" else tr(R.string.text, material))

/** Choix d'une bobine, dans un panneau qui monte du bas : sa vraie couleur, son emplacement et ce qu'elle contient. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TraySheet(trays: List<Tray>, selected: Int?, material: String, onDismiss: () -> Unit, onPick: (Tray) -> Unit) {
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        shape = RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp),
        containerColor = Palette.Card,
        contentColor = Palette.Text,
        dragHandle = null,
    ) {
        Row(Modifier.fillMaxWidth().background(Palette.Band).padding(start = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(tr(R.string.choose_the_spool), Modifier.weight(1f).semantics { heading() }, style = MaterialTheme.typography.titleLarge)
            CloseButton(tr(R.string.close), onClick = onDismiss)
        }
        Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 16.dp)) {
            trays.forEach { tray ->
                val chosen = tray.id == selected
                Row(
                    Modifier.fillMaxWidth().background(if (chosen) Palette.AccentTint else Color.Transparent)
                        .selectable(chosen, tray.loaded, Role.RadioButton) { onPick(tray) }
                        .heightIn(min = 68.dp).padding(horizontal = 16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    Spool(if (tray.loaded) tray.colour else "", 48.dp)
                    Column(Modifier.weight(1f)) {
                        Text("${tray.label} · ${tray.title}", fontWeight = FontWeight.Medium, color = if (tray.loaded) Palette.Text else Palette.Disabled)
                        if (tray.loaded) Muted(profileName(tray.preset))
                    }
                    if (tray.loaded) RadioButton(chosen, onClick = null)
                }
            }
            if (trays.isEmpty()) Text(tr(R.string.load_one_it_will_appear_here_by_itself, missingSpool(material)), Modifier.padding(16.dp))
        }
    }
}

fun duration(seconds: Int?): String {
    if (seconds == null) return "–"
    val minutes = (seconds + 30) / 60
    return if (minutes >= 60) "${minutes / 60} h ${"%02d".format(minutes % 60)}" else "$minutes min"
}

/** « 0:07 », pour une vidéo. */
fun clock(seconds: Int): String = "${seconds / 60}:${"%02d".format(seconds % 60)}"

/** Une place sur un disque : en Mo, puis en Go. */
fun space(bytes: Long): String =
    if (bytes < 1_000_000_000) String.format(Language.current.locale, tr(R.string.n_0f_mb), bytes / 1e6)
    else String.format(Language.current.locale, tr(R.string.n_1f_gb), bytes / 1e9)

fun megabytes(bytes: Long): String = String.format(Language.current.locale, tr(R.string.n_1f_mb), bytes / 1_000_000.0)

fun degrees(value: Double?): String = if (value == null) "–" else "${Math.round(value)}"

fun grams(value: Double?): String = if (value == null) "–" else String.format(Language.current.locale, if (value < 10) "%.1f g" else "%.0f g", value)
