package com.kyzer.slicer.ui

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.kyzer.slicer.BuildConfig
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.ServerSettings
import com.kyzer.slicer.net.Tray

@Composable
fun SettingsScreen(ui: Ui, model: SlicerViewModel) = Page {
    ServerSection(ui, model)
    val settings = ui.settings
    if (ui.configured && settings != null) {
        PrinterSection(settings, ui, model)
        Section("Buse montée") {
            Choices(settings.nozzles.map { it to it }, settings.nozzle, ui.busy == null, model::setNozzle)
            Muted("En millimètres. À changer dès que tu montes une autre buse.")
        }
        SpoolsSection(ui, model)
    }
    Muted("Slicer Centauri ${BuildConfig.VERSION_NAME}")
}

@Composable
private fun ServerSection(ui: Ui, model: SlicerViewModel) = Section("Serveur") {
    var address by rememberSaveable { mutableStateOf(model.server) }
    var token by rememberSaveable { mutableStateOf("") }
    when {
        !ui.configured -> Text("Saisis l'adresse de ton serveur et le jeton API_TOKEN du compose.")
        ui.serverError != null -> Warning(ui.serverError)
        else -> Text("Connecté", color = MaterialTheme.colorScheme.primary)
    }
    OutlinedTextField(
        address, { address = it }, Modifier.fillMaxWidth(), label = { Text("Adresse") }, placeholder = { Text("192.168.1.10:8480") },
        singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next),
    )
    Secret(token, if (ui.configured) "Jeton (déjà enregistré)" else "Jeton (API_TOKEN)") { token = it }
    Button({ model.connect(address, token) }, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = ui.busy == null && token.isNotBlank()) { Text("Se connecter") }
}

@Composable
private fun PrinterSection(settings: ServerSettings, ui: Ui, model: SlicerViewModel) = Section("Imprimante") {
    var host by rememberSaveable(settings.host) { mutableStateOf(settings.host) }
    var serial by rememberSaveable(settings.serial) { mutableStateOf(settings.serial) }
    var code by rememberSaveable { mutableStateOf("") }
    var manual by rememberSaveable { mutableStateOf(settings.serial.isNotEmpty()) }
    Muted("Active d'abord « LAN Only » sur l'écran de l'imprimante.")
    OutlinedTextField(
        host, { host = it }, Modifier.fillMaxWidth(), label = { Text("Adresse IP") }, placeholder = { Text("192.168.1.50") },
        singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
    )
    Secret(code, if (settings.accessCodeSet) "Code d'accès (déjà enregistré)" else "Code d'accès (vide si aucun)") { code = it }
    if (manual) {
        OutlinedTextField(serial, { serial = it }, Modifier.fillMaxWidth(), label = { Text("Numéro de série (vide : automatique)") }, singleLine = true)
    } else {
        TextButton({ manual = true }) { Text("Saisir le numéro de série à la main") }
    }
    Button({ model.savePrinter(host, code, serial); code = "" }, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = ui.busy == null && host.isNotBlank()) {
        Text("Enregistrer et tester")
    }
    ui.test?.let { test ->
        if (test.online) Text("Connectée : ${test.name}, série ${test.serial}, firmware ${test.firmware}", color = MaterialTheme.colorScheme.primary)
        else Warning(test.error)
    }
}

@Composable
private fun SpoolsSection(ui: Ui, model: SlicerViewModel) = Section("Profil des bobines") {
    var editing by remember { mutableStateOf<Tray?>(null) }
    Muted("Déduit de ce que l'imprimante sait de chaque bobine. Ton choix est retenu pour les bobines identiques.")
    val loaded = ui.trays.orEmpty().filter { it.loaded }
    loaded.forEach { tray ->
        PickRow(
            "${tray.label} : ${tray.title}", tray.preset?.substringBefore(" @") ?: "À choisir",
            leading = { Swatch(tray.colour, 32) },
        ) { model.needPresets(); editing = tray }
        if (tray.presetChosen) TextButton({ model.choosePreset(tray, null) }) { Text("Revenir au profil automatique de ${tray.label}") }
    }
    if (loaded.isEmpty()) Muted("Aucune bobine connue pour l'instant.")
    editing?.let { PresetDialog(it, ui, { editing = null }) { name -> model.choosePreset(it, name) } }
}

@Composable
private fun Secret(value: String, label: String, onChange: (String) -> Unit) = OutlinedTextField(
    value, onChange, Modifier.fillMaxWidth(), label = { Text(label) }, singleLine = true,
    visualTransformation = PasswordVisualTransformation(),
    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
)
