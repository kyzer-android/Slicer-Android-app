package com.kyzer.slicer.ui

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.kyzer.slicer.PhoneFile
import com.kyzer.slicer.PhoneFiles
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Le sélecteur d'Android. Il ne connaît pas les types STL et 3MF : il montre donc tout. */
@Composable
fun rememberPicker(model: SlicerViewModel): () -> Unit {
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> uri?.let(model::open) }
    return { picker.launch(arrayOf("*/*")) }
}

/** Les STL et 3MF du téléphone, et rien d'autre. */
@Composable
fun PhoneScreen(ui: Ui, snackbar: SnackbarHostState, model: SlicerViewModel) {
    BackHandler(onBack = model::closePhone)
    val elsewhere = rememberPicker(model)
    Surface(Modifier.fillMaxSize(), color = Palette.Background, contentColor = Palette.Text) {
        Column(Modifier.fillMaxSize()) {
            Surface(color = Palette.Bar, contentColor = Palette.Text) {
                Row(
                    Modifier.fillMaxWidth().statusBarsPadding().heightIn(min = 56.dp).padding(horizontal = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    IconButton(model::closePhone) { Icon(painterResource(R.drawable.ic_back), contentDescription = "Retour") }
                    Text("Mes fichiers", Modifier.weight(1f).semantics { heading() }, style = MaterialTheme.typography.titleLarge, maxLines = 1)
                    TextButton(elsewhere, enabled = ui.busy == null) { Text("Chercher ailleurs") }
                }
            }
            val files = ui.phoneFiles
            if (!PhoneFiles.allowed()) {
                AllowFiles(model, Modifier.weight(1f))
            } else if (files.isNullOrEmpty()) {
                Muted(
                    if (files == null) "Lecture…" else "Aucun STL ni 3MF sur ce téléphone. « Chercher ailleurs » ouvre aussi Drive et les autres applis.",
                    Modifier.weight(1f).padding(16.dp),
                )
            } else {
                LazyColumn(Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(files, key = { it.file.path }) { FileRow(it, ui.busy == null) { model.open(Uri.fromFile(it.file)) } }
                }
            }
            SnackbarHost(snackbar)
            Box(Modifier.navigationBarsPadding())
        }
    }
}

/** Android ne donne cette autorisation que depuis ses réglages : on y va, et la liste se lit au retour. */
@Composable
private fun AllowFiles(model: SlicerViewModel, modifier: Modifier) = Column(modifier.padding(16.dp), Arrangement.spacedBy(14.dp)) {
    val context = LocalContext.current
    val settings = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { model.openPhone() }
    Text("Pour ne montrer que tes STL et 3MF, l'appli a besoin de l'accès à tous les fichiers. Elle ne s'en sert que pour cette liste.")
    Muted("Android ouvre ses réglages : active l'interrupteur, puis reviens ici. C'est à faire une seule fois.")
    MainButton("Autoriser") {
        try {
            settings.launch(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.fromParts("package", context.packageName, null)))
        } catch (_: ActivityNotFoundException) {
            settings.launch(Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION))
        }
    }
}

@Composable
private fun FileRow(file: PhoneFile, enabled: Boolean, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(Palette.Card)
        .clickable(enabled, role = Role.Button, onClick = onClick).padding(horizontal = 14.dp, vertical = 12.dp),
    Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
) {
    Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
        Text(file.file.nameWithoutExtension, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Muted("${file.kind} · ${megabytes(file.size)} · ${SimpleDateFormat("d MMMM yyyy", Locale.FRANCE).format(Date(file.modified))}")
        Muted("Dossier ${file.folder}")
    }
}
