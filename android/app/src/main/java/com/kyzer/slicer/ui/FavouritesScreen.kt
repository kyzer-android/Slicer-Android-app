package com.kyzer.slicer.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.kyzer.slicer.Favourite
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui

/** Les modèles mis de côté, des deux sites. Ouvert depuis l'accueil ou depuis le navigateur. */
@Composable
fun FavouritesScreen(ui: Ui, snackbar: SnackbarHostState, model: SlicerViewModel) {
    BackHandler(onBack = model::closeFavourites)
    Surface(Modifier.fillMaxSize(), color = Palette.Background, contentColor = Palette.Text) {
        Column(Modifier.fillMaxSize()) {
            Surface(color = Palette.Bar, contentColor = Palette.Text) {
                Row(
                    Modifier.fillMaxWidth().statusBarsPadding().heightIn(min = 56.dp).padding(horizontal = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    IconButton(model::closeFavourites) { Icon(painterResource(R.drawable.ic_back), contentDescription = "Retour") }
                    Text("Favoris", Modifier.weight(1f).semantics { heading() }, style = MaterialTheme.typography.titleLarge)
                }
            }
            val favourites = ui.favourites
            if (favourites.isNullOrEmpty()) {
                Muted(
                    if (favourites == null) ui.serverError ?: "Lecture…"
                    else "Aucun favori. Sur la page d'un modèle, touche l'étoile en haut pour l'ajouter ici.",
                    Modifier.weight(1f).padding(16.dp),
                )
            } else {
                LazyColumn(Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(favourites, key = { it.key }) { FavouriteTile(it, ui.busy == null, model) }
                }
            }
            SnackbarHost(snackbar)
            Box(Modifier.navigationBarsPadding())
        }
    }
}

@Composable
private fun FavouriteTile(favourite: Favourite, enabled: Boolean, model: SlicerViewModel) {
    var removing by remember { mutableStateOf(false) }
    Row(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(Palette.Card)
            .clickable(role = Role.Button) { model.openFavourite(favourite) }.padding(start = 10.dp, top = 10.dp, bottom = 10.dp),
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
        IconButton({ removing = true }, enabled = enabled) {
            Icon(painterResource(R.drawable.ic_trash), "Enlever ${favourite.title} des favoris", Modifier.size(20.dp), tint = Palette.Muted)
        }
    }
    if (removing) {
        ConfirmDialog("Enlever ce favori ?", "« ${favourite.title} » ne sera plus dans ta liste.", "Enlever", { removing = false }) { model.removeFavourite(favourite.key) }
    }
}
