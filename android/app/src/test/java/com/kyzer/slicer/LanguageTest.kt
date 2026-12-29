package com.kyzer.slicer

import com.kyzer.slicer.ui.absence
import com.kyzer.slicer.ui.duration
import com.kyzer.slicer.ui.grams
import com.kyzer.slicer.ui.megabytes
import com.kyzer.slicer.ui.missingSpool
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** Les fichiers de langue de l'appli, lus tels quels : les tests n'ont pas d'Android pour le faire. */
object Texts {
    private val app = listOf("src/main", "android/app/src/main").map(::File).first { it.isDirectory }

    fun file(language: Language): Map<String, String> {
        val file = File(app, if (language == Language.English) "res/values/strings.xml" else "res/values-${language.code}/strings.xml")
        val rows = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file).getElementsByTagName("string")
        return (0 until rows.length).map { rows.item(it) as Element }.associate { it.getAttribute("name") to it.textContent }
    }

    fun sources(): Sequence<File> = File(app, "java").walk().filter { it.extension == "kt" }

    fun speak(language: Language) {
        val texts = file(language)
        val names = R.string::class.java.fields.filter { it.type == Int::class.javaPrimitiveType }.associate { it.getInt(null) to it.name }
        Language.use(language) { id, args ->
            val text = texts.getValue(names.getValue(id)).removeSurrounding("\"")
                .replace("\\n", "\n").replace("\\'", "'").replace("\\\"", "\"").replace("\\?", "?")
            if (args.isEmpty()) text else String.format(language.locale, text, *args)
        }
    }
}

class LanguageTest {
    @After
    fun back() = Texts.speak(Language.French)

    @Test
    fun `chaque texte existe dans les deux langues, avec les memes valeurs a remplir`() {
        val french = Texts.file(Language.French)
        val english = Texts.file(Language.English)
        assertEquals(french.keys, english.keys)
        val slots = Regex("%\\d\\\$s|%%|%\\.\\df")
        for ((name, text) in french) {
            val other = english.getValue(name)
            assertTrue(name, text.isNotBlank() && other.isNotBlank())
            assertEquals(name, slots.findAll(text).map { it.value }.filter { it != "%%" }.sorted().toList(), slots.findAll(other).map { it.value }.filter { it != "%%" }.sorted().toList())
        }
    }

    @Test
    fun `aucun texte francais ne reste dans le code ni dans l'anglais`() {
        val accents = Regex("[éèêàçùîôûœÉÈÀÇ«»]")
        // Les guillemets français servent aussi à couper un lien partagé ; « Français » est le nom de la langue.
        val allowed = listOf("\"Français\"", "https?://")
        val left = Texts.sources().flatMap { file ->
            val code = file.readText().replace(Regex("/\\*.*?\\*/", RegexOption.DOT_MATCHES_ALL), "")
            code.lineSequence().map { it.replace(Regex("(^|\\s)//.*"), "") }
                .filter { line -> allowed.none { it in line } && Regex("\"[^\"]*\"").findAll(line).any { accents.containsMatchIn(it.value) } }
                .map { "${file.name} : ${it.trim()}" }
        }.toList()
        assertEquals(emptyList<String>(), left)
        assertEquals(emptyList<String>(), Texts.file(Language.English).values.filter { accents.containsMatchIn(it) })
    }

    @Test
    fun `la langue suit le telephone, sauf choix contraire`() {
        assertEquals(Language.French, Language.of("", "fr"))
        assertEquals(Language.English, Language.of("", "en"))
        assertEquals(Language.English, Language.of("", "de"))
        assertEquals(Language.French, Language.of("fr", "en"))
        assertEquals(Language.English, Language.of("en", "fr"))
    }

    @Test
    fun `les textes et les nombres changent de langue ensemble`() {
        Texts.speak(Language.French)
        assertEquals(listOf("Non connectée", "4,1 Mo", "9,5 g", "0,4"), listOf(absence(null), megabytes(4_100_000), grams(9.5), decimal("0.4")))
        assertEquals("Aucune bobine de PLA dans le CANVAS.", missingSpool("PLA"))
        assertEquals("Rouge", colourName("#F72221"))
        Texts.speak(Language.English)
        assertEquals(listOf("Not connected", "4.1 MB", "9.5 g", "0.4"), listOf(absence(null), megabytes(4_100_000), grams(9.5), decimal("0.4")))
        assertEquals("No PLA spool in the CANVAS.", missingSpool("PLA"))
        assertEquals("No spool in the CANVAS.", missingSpool(""))
        assertEquals("Red", colourName("#F72221"))
        assertEquals("The Elegoo community", Site.Nexprint.detail)
        assertEquals("1 h 05", duration(3_900))
    }
}
