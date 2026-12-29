package com.kyzer.slicer

import android.content.Intent
import android.net.Uri
import android.provider.MediaStore
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasScrollAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDialog
import androidx.compose.ui.test.isEnabled
import androidx.compose.ui.test.isSelectable
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onLast
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.UiDevice
import org.junit.Rule
import org.junit.Test
import org.junit.rules.ExternalResource
import org.junit.runner.RunWith
import java.io.File

/** Le parcours complet sur un vrai Android : le serveur et le slicer sont réels, l'imprimante est simulée. */
@OptIn(ExperimentalTestApi::class)
@RunWith(AndroidJUnit4::class)
class JourneyTest {
    /** Avant le premier écran : les textes attendus ici sont en français, l'émulateur est en anglais. */
    @get:Rule(order = 0)
    val french = object : ExternalResource() {
        override fun before() {
            val context = InstrumentationRegistry.getInstrumentation().targetContext
            Prefs(context).language = Language.French.code
            Language.load(context)
        }
    }

    @get:Rule(order = 1)
    val rule = createAndroidComposeRule<MainActivity>()

    private val tools = InstrumentationRegistry.getInstrumentation()

    private fun wait(text: String, seconds: Long = 20) {
        try {
            rule.waitUntilAtLeastOneExists(hasText(text, substring = true), seconds * 1000)
        } catch (e: ComposeTimeoutException) {
            picture("99-echec")
            val shown = rule.onAllNodes(hasText("", substring = true)).fetchSemanticsNodes()
                .flatMap { it.config.getOrNull(SemanticsProperties.Text).orEmpty() }
            throw AssertionError("« $text » absent. À l'écran : ${shown.joinToString(" | ")}", e)
        }
    }

    /** Un bouton de la page, à ne pas confondre avec l'onglet du même nom. */
    private fun press(text: String) {
        val button = hasText(text) and hasClickAction() and isEnabled() and hasAnyAncestor(hasScrollAction())
        rule.waitUntilAtLeastOneExists(button, 30_000)
        rule.onNode(button).performScrollTo().performClick()
    }

    private fun tab(name: String) = rule.onNode(hasText(name) and isSelectable() and !hasAnyAncestor(hasScrollAction())).performClick()

    private fun confirm(action: String) = rule.onNode(hasText(action) and hasClickAction() and hasAnyAncestor(isDialog())).performClick()

    private fun type(label: String, text: String) {
        val field = rule.onNode(hasSetTextAction() and hasText(label, substring = true))
        field.performScrollTo()
        field.performTextInput(text)
    }

    private fun picture(name: String) {
        rule.waitForIdle()
        Thread.sleep(700)
        val folder = InstrumentationRegistry.getArguments().getString("additionalTestOutputDir") ?: return
        UiDevice.getInstance(tools).takeScreenshot(File(folder, "$name.png"))
    }

    /** Taille d'une vidéo enregistrée par l'appli, ou null. */
    private fun saved(name: String): Long? = tools.targetContext.contentResolver.query(
        MediaStore.Video.Media.EXTERNAL_CONTENT_URI, arrayOf(MediaStore.Video.Media.SIZE),
        "${MediaStore.Video.Media.DISPLAY_NAME} = ? AND ${MediaStore.Video.Media.IS_PENDING} = 0", arrayOf(name), null,
    )?.use { if (it.moveToFirst()) it.getLong(0) else null }

    private fun open(asset: String) {
        val file = File(tools.targetContext.cacheDir, asset)
        tools.context.assets.open(asset).use { input -> file.outputStream().use(input::copyTo) }
        tools.targetContext.startActivity(
            Intent(Intent.ACTION_VIEW, Uri.fromFile(file), tools.targetContext, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }

    @Test
    fun fromSettingsToPrint() {
        // Premier lancement : l'appli demande le serveur, puis l'imprimante.
        wait("Saisis l'adresse de ton serveur")
        picture("01-premier-lancement")
        type("Adresse", "10.0.2.2:8480")
        type("Jeton", "jeton-de-demonstration")
        press("Se connecter")
        wait("Adresse IP")
        type("Adresse IP", "127.0.0.1")
        type("Code d'accès", "secret42")
        press("Saisir le numéro de série à la main")
        type("Numéro de série", "CC2TEST0001")
        press("Enregistrer et tester")
        wait("Connectée :")
        picture("02-reglages")

        // Un projet Bambu à plusieurs couleurs, jusqu'au lancement.
        open("bambu.3mf")
        wait("converti pour ta Carbon 2", 60)
        wait("Couleur 1 du modèle")
        picture("03-projet-bambu")
        rule.onNode(hasText("Ventilateur auxiliaire", substring = true)).performScrollTo()
        wait("300 → 200 mm/s")
        picture("03b-reglages-createur")
        press("Trancher")
        wait("Enregistrer le G-code", 180)
        picture("04-bambu-tranche")
        press("Imprimer")
        wait("Lancer l'impression ?")
        picture("05-confirmation")
        confirm("Imprimer")

        // Suivi et caméra.
        rule.waitUntilAtLeastOneExists(hasContentDescription("Arrêter l'impression"), 60_000)
        rule.waitUntilAtLeastOneExists(hasContentDescription("Vue de la caméra", substring = true), 20_000)
        picture("06-suivi")
        rule.onNode(hasContentDescription("Masquer la caméra")).performClick()
        press("Caméra")
        rule.waitUntilAtLeastOneExists(hasContentDescription("Vue de la caméra", substring = true), 20_000)
        tab("Contrôle")
        wait("Ventilateurs")
        picture("07-controle")

        // Un STL, pendant que l'imprimante travaille : on peut trancher, pas lancer.
        open("cube.stl")
        wait("Profil d'impression", 60)
        picture("08-stl")
        press("Trancher")
        wait("L'imprimante est occupée", 180)
        press("Enregistrer le G-code")
        wait("G-code enregistré")

        tab("Suivi")
        rule.onNode(hasContentDescription("Arrêter l'impression")).performClick()
        wait("Arrêter l'impression ?")
        confirm("Arrêter")
        wait("Aucune impression en cours")

        // La bobine 2 est encore dans la buse : son fil en sort avant qu'on puisse la retirer.
        press("Changer de filament")
        wait("Quelle bobine")
        rule.onAllNodes(hasContentDescription("Bobine 2", substring = true)).onLast().performClick()
        wait("Tu peux retirer la bobine 2", 30)
        picture("08b-changer-filament")
        press("Bobine insérée")
        wait("Lire la puce RFID")
        press("Matière")
        press("PLA")
        picture("08c-types")
        press("PLA Matte")
        press("Enregistrer")
        rule.waitUntilDoesNotExist(hasText("Lire la puce RFID"), 20_000)
        rule.onNode(hasContentDescription("Bobine 2", substring = true)).performScrollTo().performClick()
        wait("PLA Matte")
        picture("08d-details")
        rule.onNode(hasContentDescription("Fermer")).performClick()
        tab("Fichiers")
        rule.waitUntilAtLeastOneExists(hasContentDescription("Supprimer", substring = true), 20_000)
        picture("09-fichiers")
        tab("Historique")
        rule.waitUntilAtLeastOneExists(hasContentDescription("Lire la vidéo de x"), 20_000)
        picture("10-historique")

        // La vidéo s'ouvre dans l'appli, et n'est copiée sur le téléphone que si on le demande.
        rule.onNode(hasContentDescription("Lire la vidéo de x")).performClick()
        wait("Enregistrer sur le téléphone")
        picture("11-video")
        rule.onNode(hasText("Enregistrer sur le téléphone") and isEnabled()).performClick()
        rule.waitUntil(30_000) { saved("x.mp4") == 5_000L }
    }
}
