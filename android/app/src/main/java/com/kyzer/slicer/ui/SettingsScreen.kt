package com.kyzer.slicer.ui

import android.content.Intent
import android.provider.Settings
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardOptions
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.lifecycle.compose.LifecycleResumeEffect
import com.kyzer.slicer.Push
import com.kyzer.slicer.PushState
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.net.ServerSettings

@Composable
fun SettingsScreen(ui: Ui, model: SlicerViewModel) = Page {
    ServerSection(ui, model)
    val settings = ui.settings
    if (ui.configured && settings != null) {
        PrinterSection(settings, ui, model)
        Section("Buse montée (mm)") {
            Choices(settings.nozzles.map { it to it.replace('.', ',') }, settings.nozzle, ui.busy == null, model::setNozzle)
            Muted("À changer dès que tu montes une autre buse.")
        }
        PlugSection(settings, ui, model)
        PushSection(ui.push)
    }
}

@Composable
private fun ServerSection(ui: Ui, model: SlicerViewModel) = Section("Serveur", if (ui.configured && ui.serverError == null) "Connecté" else null) {
    var address by rememberSaveable { mutableStateOf(model.server) }
    var token by rememberSaveable { mutableStateOf("") }
    when {
        !ui.configured -> Text("Saisis l'adresse de ton serveur et le jeton API_TOKEN du compose.")
        ui.serverError != null -> Warning(ui.serverError)
    }
    OutlinedTextField(
        address, { address = it }, Modifier.fillMaxWidth(), label = { Text("Adresse") }, placeholder = { Text("192.168.1.10:8480") },
        singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next),
    )
    Secret(token, if (ui.configured) "Jeton (déjà enregistré)" else "Jeton (API_TOKEN)") { token = it }
    MainButton("Se connecter", ui.busy == null && token.isNotBlank()) { model.connect(address, token) }
}

@Composable
private fun PrinterSection(settings: ServerSettings, ui: Ui, model: SlicerViewModel) = Section("Imprimante", if (ui.status?.online == true) "Connectée" else null) {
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
    MainButton("Enregistrer et tester", ui.busy == null && host.isNotBlank()) { model.savePrinter(host, code, serial); code = "" }
    ui.test?.let { test ->
        if (test.online) Text("Connectée : ${test.name}, série ${test.serial}, firmware ${test.firmware}", color = Palette.GreenText)
        else Warning(test.error)
    }
}

@Composable
private fun PushSection(state: PushState) {
    val context = LocalContext.current
    var allowed by remember { mutableStateOf(Push.allowed(context)) }
    // Au retour des réglages d'Android, où l'autorisation a pu changer.
    LifecycleResumeEffect(Unit) {
        allowed = Push.allowed(context)
        onPauseOrDispose { }
    }
    val problem = pushProblem(state)
    Section("Notifications", if (problem == null && allowed && state == PushState.On) "Actives" else null) {
        Muted("Fin d'impression, bobine vide ou panne, même quand l'appli est fermée.")
        if (problem != null) Warning(problem)
        if (!allowed) {
            Warning("Android bloque les notifications de l'appli.")
            PlainButton("Les autoriser") {
                context.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName))
            }
        }
    }
}

/** Ce qui empêche les notifications d'arriver, et où le régler. */
fun pushProblem(state: PushState): String? = when (state) {
    PushState.Unknown, PushState.On -> null
    PushState.NotBuilt -> "Cette version a été compilée sans Firebase : il manque le secret GOOGLE_SERVICES_JSON sur GitHub."
    PushState.NoToken -> "Google ne répond pas. Vérifie l'accès à internet, puis rouvre l'appli."
    PushState.NoServerKey -> "Le serveur n'a pas la clé Firebase : renseigne FIREBASE_CREDENTIALS_BASE64 dans Portainer."
}

/** La prise passe par Zigbee2MQTT, donc par le serveur MQTT de Home Assistant. */
@Composable
private fun PlugSection(settings: ServerSettings, ui: Ui, model: SlicerViewModel) {
    val connected = settings.plugHost.isNotEmpty() && ui.plugs?.error?.isEmpty() == true
    Section("Prise de l'imprimante", if (connected) "Connectée" else null) {
        var host by rememberSaveable(settings.plugHost) { mutableStateOf(settings.plugHost) }
        var user by rememberSaveable(settings.plugUser) { mutableStateOf(settings.plugUser) }
        var password by rememberSaveable { mutableStateOf("") }
        var picking by rememberSaveable { mutableStateOf(false) }
        Muted("Une prise Zigbee2MQTT, pour allumer et éteindre l'imprimante depuis Suivi.")
        OutlinedTextField(
            host, { host = it }, Modifier.fillMaxWidth(), label = { Text("Adresse IP de Home Assistant") }, placeholder = { Text("192.168.1.20") },
            singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
        )
        OutlinedTextField(user, { user = it }, Modifier.fillMaxWidth(), label = { Text("Utilisateur Home Assistant") }, singleLine = true)
        Secret(password, if (settings.plugPasswordSet) "Mot de passe (déjà enregistré)" else "Mot de passe") { password = it }
        MainButton("Se connecter", ui.busy == null && host.isNotBlank()) { model.savePlugServer(host, user, password); password = "" }
        if (settings.plugHost.isEmpty()) return@Section
        ui.plugs?.let { found ->
            if (found.error.isNotEmpty()) Warning(found.error)
            else if (found.plugs.isEmpty()) Warning("Zigbee2MQTT n'annonce aucune prise.")
            else PickRow("Prise", found.plugs.firstOrNull { it.id == settings.plugId }?.name ?: "À choisir", ui.busy == null) { picking = true }
            if (picking) {
                PickDialog("Quelle prise alimente l'imprimante ?", found.plugs, found.plugs.firstOrNull { it.id == settings.plugId }, { it.name }, { picking = false }) {
                    picking = false
                    model.choosePlug(it.id)
                }
            }
        }
        TextButton(model::forgetPlug, enabled = ui.busy == null) { Text("Ne plus utiliser la prise") }
    }
}

@Composable
private fun Secret(value: String, label: String, onChange: (String) -> Unit) = OutlinedTextField(
    value, onChange, Modifier.fillMaxWidth(), label = { Text(label) }, singleLine = true,
    visualTransformation = PasswordVisualTransformation(),
    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
)
