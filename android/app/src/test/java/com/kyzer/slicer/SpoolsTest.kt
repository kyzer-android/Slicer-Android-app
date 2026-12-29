package com.kyzer.slicer

import com.kyzer.slicer.net.Tray
import com.kyzer.slicer.net.readCatalogue
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class SpoolsTest {
    @Before
    fun french() = Texts.speak(Language.French)

    private val catalogue = readCatalogue(JSONObject("""{"brands":["ELEGOO","Generic"],"colours":["#FFFFFF","#F72221"],"materials":[
        {"name":"PLA","material":"PLA","elegoo":true,"presets":{"ELEGOO":"Elegoo PLA @ECC2","Generic":null}},
        {"name":"PLA Matte","material":"PLA","elegoo":true,"presets":{}},
        {"name":"ABS","material":"ABS","elegoo":true,"presets":{}},
        {"name":"ABS-GF","material":"ABS","elegoo":false,"presets":{}},
        {"name":"PVA","material":"PVA","elegoo":false,"presets":{}}]}"""))

    private fun tray(id: Int, loaded: Boolean = true, active: Boolean = false, name: String = "PLA", colour: String = "#FFFFFF") =
        Tray(id, "A${id + 1}", loaded, active, name.substringBefore(" ").substringBefore("-"), name, if (name.isEmpty()) "" else "ELEGOO", colour, null, false)

    private val start = listOf(tray(0), tray(1, loaded = false), tray(2, name = "ABS"), tray(3))

    private fun SpoolChange.sees(vararg trays: Tray, idle: Boolean = true) =
        seen(start.map { old -> trays.firstOrNull { it.id == old.id } ?: this.trays.first { it.id == old.id } }, idle, catalogue)

    @Test
    fun `seul un fil engage dans la buse est decharge d'abord`() {
        val engaged = tray(0, active = true)
        val choice = SpoolChange(SpoolStep.Choose, listOf(engaged) + start.drop(1))
        assertEquals(SpoolStep.Replace, choice.pick(start[3]).step)
        assertEquals(SpoolStep.Replace, choice.pick(start[1]).step)
        val moving = choice.pick(engaged).sees(idle = false)
        assertEquals(SpoolStep.Unloading, moving.step)
        assertEquals(SpoolStep.Replace, moving.sees(tray(0)).step)
    }

    @Test
    fun `un dechargement rate est signale, sans se presser`() {
        val engaged = tray(0, active = true)
        var change = SpoolChange(SpoolStep.Choose, listOf(engaged) + start.drop(1)).pick(engaged).sees(idle = false)
        repeat(3) { change = change.sees() }
        assertFalse(change.stuck)
        assertTrue(change.sees().stuck)
    }

    @Test
    fun `rien n'avance tant qu'on n'a pas dit que la bobine est inseree`() {
        val waiting = SpoolChange(SpoolStep.Choose, start).pick(start[2]).sees(tray(2, loaded = false, name = "ABS")).sees(tray(2, name = "ABS"))
        assertEquals(SpoolStep.Replace, waiting.step)
        assertNull(waiting.form)
        val inserted = waiting.inserted(catalogue)
        assertEquals(SpoolForm(2, "ELEGOO", "ABS", "#FFFFFF"), inserted.form)
        assertTrue(inserted.saved(inserted.form!!, catalogue))
        assertFalse(inserted.saved(inserted.form!!.copy(colour = "#F72221"), catalogue))
    }

    @Test
    fun `une puce lue avant ou apres remplit la fiche, autant de fois qu'il faut`() {
        val before = SpoolChange(SpoolStep.Choose, start).pick(start[1]).sees(tray(1, loaded = false, name = "PLA Matte", colour = "#f72221"))
        assertTrue(before.scanned)
        val form = before.inserted(catalogue).form!!
        assertEquals(SpoolForm(1, "ELEGOO", "PLA Matte", "#F72221", read = true), form)
        val after = before.inserted(catalogue).sees(tray(1, name = "ABS"))
        assertEquals("ABS", after.form?.name)
    }

    @Test
    fun `la puce d'un autre emplacement ne change rien`() {
        val change = SpoolChange(SpoolStep.Choose, start).pick(start[1]).sees(tray(3, name = "PLA Matte"))
        assertFalse(change.scanned)
        assertFalse(change.inserted(catalogue).form!!.read)
    }

    @Test
    fun `une fiche effacee puis retrouvee n'est pas une puce`() {
        val change = SpoolChange(SpoolStep.Choose, start).pick(start[0]).sees(tray(0, loaded = false, name = "")).sees(tray(0))
        assertFalse(change.scanned)
    }

    @Test
    fun `les sous-menus rangent les types par matiere`() {
        assertEquals(mapOf("PLA" to listOf("PLA", "PLA Matte"), "ABS" to listOf("ABS")), catalogue.families("ELEGOO").mapValues { f -> f.value.map { it.name } })
        assertEquals(listOf("PLA", "ABS", "PVA"), catalogue.families("Generic").keys.toList())
    }

    @Test
    fun `une couleur porte son nom, sinon son code`() {
        assertEquals(listOf("Rouge", "#123456", null), listOf("#f72221", "#123456FF", "").map(::colourName))
    }

    @Test
    fun `une fiche vide ou inconnue donne un choix de depart`() {
        assertEquals(SpoolForm(0, "ELEGOO", "PLA", "#FFFFFF"), describe(tray(0, name = "", colour = ""), catalogue))
        assertEquals("ABS", describe(tray(0, name = "ABS Maison"), catalogue).name)
    }

    @Test
    fun `changer de marque garde une matiere qu'elle propose`() {
        val generic = SpoolForm(0, "Generic", "ABS-GF", "#FFFFFF")
        assertEquals("ABS", generic.withBrand("ELEGOO", catalogue).name)
        assertEquals("PLA", generic.copy(name = "PVA").withBrand("ELEGOO", catalogue).name)
        assertEquals("ABS", generic.copy(brand = "ELEGOO", name = "ABS").withBrand("Generic", catalogue).name)
        assertNull(catalogue.materials[0].presets["Generic"])
    }
}
