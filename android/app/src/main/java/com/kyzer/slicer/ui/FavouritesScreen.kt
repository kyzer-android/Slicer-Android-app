package com.kyzer.slicer.ui

import androidx.activity.compose.BackHandler
import androidx.annotation.DrawableRes
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kyzer.slicer.Favourite
import com.kyzer.slicer.Folder
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.inside
import com.kyzer.slicer.tr

private const val MAX_FOLDER_NAME = 40

/** Le dossier à nommer : [folder] s'il existe déjà, sinon un nouveau, où ranger [favourite]. */
private class Naming(val folder: Folder? = null, val favourite: Favourite? = null)

/** Les modèles mis de côté, des deux sites, avec leurs dossiers. Ouvert depuis l'accueil ou depuis le navigateur. */
@Composable
fun FavouritesScreen(ui: Ui, snackbar: SnackbarHostState, model: SlicerViewModel) {
    val folders = ui.folders
    val open = folders.firstOrNull { it.id == ui.folder }
    val leave = { if (open != null) model.openFolder(null) else model.closeFavourites() }
    val free = ui.busy == null
    var moving by remember { mutableStateOf<Favourite?>(null) }
    var removing by remember { mutableStateOf<Favourite?>(null) }
    var changing by remember { mutableStateOf<Folder?>(null) }
    var deleting by remember { mutableStateOf<Folder?>(null) }
    var naming by remember { mutableStateOf<Naming?>(null) }
    BackHandler(onBack = leave)
    Surface(Modifier.fillMaxSize(), color = Palette.Background, contentColor = Palette.Text) {
        Column(Modifier.fillMaxSize()) {
            Surface(color = Palette.Bar, contentColor = Palette.Text) {
                Row(
                    Modifier.fillMaxWidth().statusBarsPadding().heightIn(min = 56.dp).padding(horizontal = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    IconButton(leave) { Icon(painterResource(R.drawable.ic_back), contentDescription = tr(R.string.back)) }
                    Text(
                        open?.name ?: tr(R.string.favorites), Modifier.weight(1f).semantics { heading() },
                        style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    )
                    if (open == null) {
                        IconButton({ naming = Naming() }, enabled = free && ui.favourites != null) {
                            Icon(painterResource(R.drawable.ic_folder_add), contentDescription = tr(R.string.new_folder))
                        }
                    }
                    IconButton({ model.showFavouritesGrid(!ui.favouritesGrid) }) {
                        Icon(
                            painterResource(if (ui.favouritesGrid) R.drawable.ic_list else R.drawable.ic_grid),
                            contentDescription = if (ui.favouritesGrid) tr(R.string.show_as_a_list) else tr(R.string.show_as_a_grid),
                        )
                    }
                }
            }
            val favourites = ui.favourites
            val shown = favourites.orEmpty().inside(open, folders)
            val empty = when {
                favourites == null -> ui.serverError ?: tr(R.string.loading)
                shown.isNotEmpty() -> null
                open != null -> tr(R.string.this_folder_is_empty_to_move_a_favorite_here)
                folders.isEmpty() -> tr(R.string.no_favorites_on_a_models_page_tap_the_star)
                else -> null
            }
            if (empty != null) {
                Muted(empty, Modifier.weight(1f).padding(16.dp))
            } else {
                val space = Arrangement.spacedBy(if (ui.favouritesGrid) 6.dp else 10.dp)
                // Un dossier s'ouvre en haut, quelle que soit la position dans la liste qu'on quitte.
                key(open?.id) {
                    LazyVerticalGrid(
                        GridCells.Fixed(if (ui.favouritesGrid) 3 else 1), Modifier.weight(1f).fillMaxWidth(),
                        contentPadding = PaddingValues(12.dp), verticalArrangement = space, horizontalArrangement = space,
                    ) {
                        if (open == null) {
                            items(folders, key = { it.id }, span = { GridItemSpan(maxLineSpan) }) { folder ->
                                FolderTile(folder, favourites.orEmpty().count { it.folder == folder.id }, { model.openFolder(folder) }) { if (free) changing = folder }
                            }
                        }
                        items(shown, key = { it.key }) { favourite ->
                            val onOpen = { model.openFavourite(favourite) }
                            val onHold = { if (free) moving = favourite }
                            if (ui.favouritesGrid) FavouriteSquare(favourite, model, onOpen, onHold)
                            else FavouriteTile(favourite, free, model, onOpen, onHold) { removing = favourite }
                        }
                    }
                }
            }
            SnackbarHost(snackbar)
            Box(Modifier.navigationBarsPadding())
        }
    }
    moving?.let { favourite ->
        val inside = folders.firstOrNull { it.id == favourite.folder }
        val done = { moving = null }
        Sheet(tr(R.string.move_to), done) {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 16.dp)) {
                Muted(favourite.title, Modifier.padding(horizontal = 16.dp, vertical = 12.dp))
                folders.forEach { folder ->
                    SheetRow(R.drawable.ic_files, folder.name, chosen = folder == inside) {
                        done()
                        if (folder != inside) model.moveFavourite(favourite, folder)
                    }
                }
                SheetRow(R.drawable.ic_folder_add, tr(R.string.new_folder)) { done(); naming = Naming(favourite = favourite) }
                if (inside != null) SheetRow(R.drawable.ic_back, tr(R.string.remove_from_the_folder)) { done(); model.moveFavourite(favourite, null) }
                // En liste, la corbeille est déjà sur la tuile.
                if (ui.favouritesGrid) SheetRow(R.drawable.ic_trash, tr(R.string.remove_from_favorites)) { done(); removing = favourite }
            }
        }
    }
    changing?.let { folder ->
        val done = { changing = null }
        Sheet(folder.name, done) {
            Column(Modifier.padding(vertical = 8.dp)) {
                SheetRow(R.drawable.ic_edit, tr(R.string.rename)) { done(); naming = Naming(folder) }
                SheetRow(R.drawable.ic_trash, tr(R.string.delete_the_folder)) { done(); deleting = folder }
            }
        }
    }
    removing?.let { favourite ->
        ConfirmDialog(tr(R.string.remove_this_favorite), tr(R.string.will_no_longer_be_in_your_list, favourite.title), tr(R.string.remove), { removing = null }) { model.removeFavourite(favourite.key) }
    }
    deleting?.let { folder ->
        ConfirmDialog(
            tr(R.string.delete_this_folder), tr(R.string.the_favorites_in_arent_deleted_they_go_back, folder.name),
            tr(R.string.delete), { deleting = null },
        ) { model.removeFolder(folder) }
    }
    naming?.let { asked ->
        NameDialog(asked.folder, folders, { naming = null }) { name ->
            if (asked.folder != null) model.renameFolder(asked.folder, name) else model.addFolder(name, asked.favourite)
        }
    }
}

/** Toucher ouvre ; garder le doigt appuyé, avec une petite vibration, propose de ranger. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun Modifier.touch(onHoldLabel: String, onHold: () -> Unit, onOpen: () -> Unit): Modifier {
    val haptic = LocalHapticFeedback.current
    return combinedClickable(
        role = Role.Button, onLongClickLabel = onHoldLabel,
        onLongClick = {
            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
            onHold()
        },
        onClick = onOpen,
    )
}

@Composable
private fun FolderTile(folder: Folder, count: Int, onOpen: () -> Unit, onHold: () -> Unit) = Row(
    Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(Palette.Card).touch(tr(R.string.rename_or_delete), onHold, onOpen)
        .heightIn(min = 60.dp).padding(horizontal = 14.dp),
    Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
) {
    Icon(painterResource(R.drawable.ic_files), contentDescription = null, Modifier.size(26.dp), tint = Palette.AccentText)
    Text(folder.name, Modifier.weight(1f), fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    Muted(if (count > 1) tr(R.string.models, count) else if (count == 1) tr(R.string.n_1_model) else tr(R.string.empty))
    Icon(painterResource(R.drawable.ic_next), contentDescription = null, Modifier.size(18.dp), tint = Palette.Muted)
}

@Composable
private fun FavouriteTile(favourite: Favourite, enabled: Boolean, model: SlicerViewModel, onOpen: () -> Unit, onHold: () -> Unit, onRemove: () -> Unit) = Row(
    Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(Palette.Card).touch(tr(R.string.move), onHold, onOpen)
        .padding(start = 10.dp, top = 10.dp, bottom = 10.dp),
    Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
) {
    val picture = favouritePicture(model, favourite)
    Box(Modifier.size(92.dp).clip(MaterialTheme.shapes.small).background(Palette.Control), Alignment.Center) {
        if (picture == null) {
            Icon(painterResource(R.drawable.ic_star), contentDescription = null, Modifier.size(28.dp), tint = Palette.Muted)
        } else {
            Image(picture.asImageBitmap(), contentDescription = null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        }
    }
    Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
        Text(favourite.title, fontWeight = FontWeight.Medium, maxLines = 3, overflow = TextOverflow.Ellipsis)
        Muted(favourite.site?.label.orEmpty())
    }
    IconButton(onRemove, enabled = enabled) {
        Icon(painterResource(R.drawable.ic_trash), tr(R.string.remove_from_favorites_2, favourite.title), Modifier.size(20.dp), tint = Palette.Muted)
    }
}

/** L'image seule, ou le titre si le modèle n'en a pas. */
@Composable
private fun FavouriteSquare(favourite: Favourite, model: SlicerViewModel, onOpen: () -> Unit, onHold: () -> Unit) = Box(
    Modifier.fillMaxWidth().aspectRatio(1f).clip(MaterialTheme.shapes.small).background(Palette.Control).touch(tr(R.string.move_or_remove), onHold, onOpen),
    Alignment.Center,
) {
    val picture = favouritePicture(model, favourite)
    if (picture == null) {
        Text(favourite.title, Modifier.padding(8.dp), fontSize = 13.sp, lineHeight = 17.sp, maxLines = 5, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
    } else {
        Image(picture.asImageBitmap(), favourite.title, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
    }
}

@Composable
private fun SheetRow(@DrawableRes icon: Int, text: String, chosen: Boolean = false, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth().background(if (chosen) Palette.AccentTint else Color.Transparent).clickable(role = Role.Button, onClick = onClick)
        .heightIn(min = 56.dp).padding(horizontal = 16.dp),
    Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
) {
    Icon(painterResource(icon), contentDescription = null, Modifier.size(24.dp), tint = Palette.Muted)
    Text(text, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
    if (chosen) Muted(tr(R.string.its_here))
}

@Composable
private fun NameDialog(folder: Folder?, folders: List<Folder>, onDismiss: () -> Unit, onName: (String) -> Unit) {
    var value by remember { mutableStateOf(folder?.name.orEmpty().let { TextFieldValue(it, TextRange(it.length)) }) }
    val focus = remember { FocusRequester() }
    val name = value.text.trim()
    val taken = folders.any { it.id != folder?.id && it.name.equals(name, ignoreCase = true) }
    LaunchedEffect(Unit) { focus.requestFocus() }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (folder == null) tr(R.string.new_folder) else tr(R.string.rename_the_folder)) },
        text = {
            OutlinedTextField(
                value, { if (it.text.length <= MAX_FOLDER_NAME) value = it }, Modifier.fillMaxWidth().focusRequester(focus),
                label = { Text(tr(R.string.name)) }, isError = taken, singleLine = true,
                supportingText = if (taken) ({ Text(tr(R.string.you_already_have_a_folder_with_this_name)) }) else null,
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
            )
        },
        confirmButton = {
            TextButton({ onDismiss(); onName(name) }, enabled = name.isNotEmpty() && !taken) { Text(if (folder == null) tr(R.string.create) else tr(R.string.rename)) }
        },
        dismissButton = { TextButton(onDismiss) { Text(tr(R.string.cancel)) } },
    )
}
