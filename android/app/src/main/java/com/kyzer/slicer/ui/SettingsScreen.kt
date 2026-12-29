package com.kyzer.slicer.ui

import android.app.Activity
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
import com.kyzer.slicer.Language
import com.kyzer.slicer.Push
import com.kyzer.slicer.PushState
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.decimal
import com.kyzer.slicer.net.ServerSettings
import com.kyzer.slicer.tr

@Composable
fun SettingsScreen(ui: Ui, model: SlicerViewModel) = Page {
    ServerSection(ui, model)
    val settings = ui.settings
    if (ui.configured && settings != null) {
        PrinterSection(settings, ui, model)
        Section(tr(R.string.installed_nozzle_mm)) {
            Choices(settings.nozzles.map { it to decimal(it) }, settings.nozzle, ui.busy == null, model::setNozzle)
            Muted(tr(R.string.change_it_as_soon_as_you_install_another))
        }
        PlugSection(settings, ui, model)
        PushSection(ui.push)
    }
    LanguageSection(model)
}

@Composable
private fun LanguageSection(model: SlicerViewModel) = Section(tr(R.string.language)) {
    val activity = LocalContext.current as? Activity
    val choices = listOf("" to tr(R.string.automatic)) + Language.entries.map { it.code to it.label }
    Choices(choices, model.language) { code ->
        if (code != model.language) {
            model.speak(code)
            // Tout l'écran est redessiné dans la nouvelle langue.
            activity?.recreate()
        }
    }
    Muted(tr(R.string.automatic_follows_the_phones_language))
}

@Composable
private fun ServerSection(ui: Ui, model: SlicerViewModel) = Section(tr(R.string.server), if (ui.configured && ui.serverError == null) tr(R.string.connected) else null) {
    var address by rememberSaveable { mutableStateOf(model.server) }
    var token by rememberSaveable { mutableStateOf("") }
    when {
        !ui.configured -> Text(tr(R.string.enter_your_servers_address_and_the_api_token))
        ui.serverError != null -> Warning(ui.serverError)
    }
    OutlinedTextField(
        address, { address = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.address)) }, placeholder = { Text("192.168.1.10:8480") },
        singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next),
    )
    Secret(token, if (ui.configured) tr(R.string.token_already_saved) else tr(R.string.token_api_token)) { token = it }
    MainButton(tr(R.string.connect), ui.busy == null && token.isNotBlank()) { model.connect(address, token) }
}

@Composable
private fun PrinterSection(settings: ServerSettings, ui: Ui, model: SlicerViewModel) = Section(tr(R.string.printer_2), if (ui.status?.online == true) tr(R.string.connected_2) else null) {
    var host by rememberSaveable(settings.host) { mutableStateOf(settings.host) }
    var serial by rememberSaveable(settings.serial) { mutableStateOf(settings.serial) }
    var code by rememberSaveable { mutableStateOf("") }
    var manual by rememberSaveable { mutableStateOf(settings.serial.isNotEmpty()) }
    Muted(tr(R.string.first_turn_on_lan_only_on_the_printers))
    OutlinedTextField(
        host, { host = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.ip_address)) }, placeholder = { Text("192.168.1.50") },
        singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
    )
    Secret(code, if (settings.accessCodeSet) tr(R.string.access_code_already_saved) else tr(R.string.access_code_empty_if_none)) { code = it }
    if (manual) {
        OutlinedTextField(serial, { serial = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.serial_number_empty_automatic)) }, singleLine = true)
    } else {
        TextButton({ manual = true }) { Text(tr(R.string.enter_the_serial_number_by_hand)) }
    }
    MainButton(tr(R.string.save_and_test), ui.busy == null && host.isNotBlank()) { model.savePrinter(host, code, serial); code = "" }
    ui.test?.let { test ->
        if (test.online) Text(tr(R.string.connected_serial_firmware, test.name, test.serial, test.firmware), color = Palette.GreenText)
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
    Section(tr(R.string.notifications), if (problem == null && allowed && state == PushState.On) tr(R.string.on) else null) {
        Muted(tr(R.string.print_finished_empty_spool_or_fault_even))
        if (problem != null) Warning(problem)
        if (!allowed) {
            Warning(tr(R.string.android_is_blocking_the_apps_notifications))
            PlainButton(tr(R.string.allow_them)) {
                context.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName))
            }
        }
    }
}

/** Ce qui empêche les notifications d'arriver, et où le régler. */
fun pushProblem(state: PushState): String? = when (state) {
    PushState.Unknown, PushState.On -> null
    PushState.NotBuilt -> tr(R.string.this_version_was_built_without_firebase_the)
    PushState.NoToken -> tr(R.string.google_isnt_answering_check_the_internet)
    PushState.NoServerKey -> tr(R.string.the_server_doesnt_have_the_firebase_key_set)
}

/** La prise passe par Zigbee2MQTT, donc par le serveur MQTT de Home Assistant. */
@Composable
private fun PlugSection(settings: ServerSettings, ui: Ui, model: SlicerViewModel) {
    val connected = settings.plugHost.isNotEmpty() && ui.plugs?.error?.isEmpty() == true
    Section(tr(R.string.printer_plug), if (connected) tr(R.string.connected_2) else null) {
        var host by rememberSaveable(settings.plugHost) { mutableStateOf(settings.plugHost) }
        var user by rememberSaveable(settings.plugUser) { mutableStateOf(settings.plugUser) }
        var password by rememberSaveable { mutableStateOf("") }
        var picking by rememberSaveable { mutableStateOf(false) }
        Muted(tr(R.string.a_zigbee2mqtt_plug_to_turn_the_printer_on))
        OutlinedTextField(
            host, { host = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.home_assistant_ip_address)) }, placeholder = { Text("192.168.1.20") },
            singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
        )
        OutlinedTextField(user, { user = it }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.home_assistant_user)) }, singleLine = true)
        Secret(password, if (settings.plugPasswordSet) tr(R.string.password_already_saved) else tr(R.string.password)) { password = it }
        MainButton(tr(R.string.connect), ui.busy == null && host.isNotBlank()) { model.savePlugServer(host, user, password); password = "" }
        if (settings.plugHost.isEmpty()) return@Section
        ui.plugs?.let { found ->
            if (found.error.isNotEmpty()) Warning(found.error)
            else if (found.plugs.isEmpty()) Warning(tr(R.string.zigbee2mqtt_reports_no_plug))
            else PickRow(tr(R.string.plug), found.plugs.firstOrNull { it.id == settings.plugId }?.name ?: tr(R.string.to_choose), ui.busy == null) { picking = true }
            if (picking) {
                PickDialog(tr(R.string.which_plug_powers_the_printer), found.plugs, found.plugs.firstOrNull { it.id == settings.plugId }, { it.name }, { picking = false }) {
                    picking = false
                    model.choosePlug(it.id)
                }
            }
        }
        TextButton(model::forgetPlug, enabled = ui.busy == null) { Text(tr(R.string.stop_using_the_plug)) }
    }
}

@Composable
private fun Secret(value: String, label: String, onChange: (String) -> Unit) = OutlinedTextField(
    value, onChange, Modifier.fillMaxWidth(), label = { Text(label) }, singleLine = true,
    visualTransformation = PasswordVisualTransformation(),
    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
)
