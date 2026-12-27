package com.kyzer.slicer

import com.kyzer.slicer.net.Tray
import com.kyzer.slicer.net.readCatalogue
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SpoolsTest {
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
    fun `le fil sorti de la buse, on peut retirer une bobine`() {
        val loaded = SpoolChange(SpoolStep.Unloading, listOf(tray(0, active = true)) + start.drop(1))
        val moving = loaded.sees(idle = false)
        assertEquals(SpoolStep.Unloading, moving.step)
        assertEquals(SpoolStep.Remove, moving.sees(tray(0)).step)
    }

    @Test
    fun `un dechargement rate est signale, sans se presser`() {
        var change = SpoolChange(SpoolStep.Unloading, listOf(tray(0, active = true)) + start.drop(1)).sees(idle = false)
        repeat(3) { change = change.sees() }
        assertFalse(change.stuck)
        assertTrue(change.sees().stuck)
    }

    @Test
    fun `la bobine changee est reperee toute seule`() {
        val removed = SpoolChange(SpoolStep.Remove, start).sees(tray(2, loaded = false, name = "ABS"))
        assertNull(removed.form)
        val inserted = removed.sees(tray(2, name = "ABS"))
        assertEquals(SpoolForm(2, "ELEGOO", "ABS", "#FFFFFF", detected = true), inserted.form)
        assertTrue(inserted.saved(inserted.form!!, catalogue))
        assertFalse(inserted.saved(inserted.form!!.copy(colour = "#F72221"), catalogue))
    }

    @Test
    fun `l'emplacement deja vide compte aussi`() {
        assertEquals(1, SpoolChange(SpoolStep.Remove, start).sees(tray(1)).form?.tray)
    }

    @Test
    fun `une puce lue avant de mettre le fil remplit la fiche`() {
        val scanned = SpoolChange(SpoolStep.Remove, start).sees(tray(1, loaded = false, name = "PLA Matte", colour = "#f72221"))
        assertEquals(1, scanned.scanned)
        assertNull(scanned.form)
        val form = scanned.sees(tray(1, name = "PLA Matte", colour = "#f72221")).form!!
        assertTrue(form.read && form.detected)
        assertEquals("PLA Matte" to "#F72221", form.name to form.colour)
    }

    @Test
    fun `une puce lue apres remplit la fiche ouverte, autant de fois qu'il faut`() {
        val open = SpoolChange(SpoolStep.Remove, start).sees(tray(1))
        val first = open.sees(tray(1, name = "PLA Matte"))
        assertEquals("PLA Matte", first.form?.name)
        val second = first.sees(tray(1, name = "ABS"))
        assertEquals("ABS", second.form?.name)
        assertTrue(second.form!!.read)
    }

    @Test
    fun `une fiche effacee puis retrouvee n'est pas une puce`() {
        val change = SpoolChange(SpoolStep.Remove, start).sees(tray(0, loaded = false, name = "")).sees(tray(0))
        assertNull(change.scanned)
        assertFalse(change.form!!.read)
    }

    @Test
    fun `retirer de nouveau le fil revient en arriere`() {
        val back = SpoolChange(SpoolStep.Remove, start).sees(tray(1)).sees(tray(1, loaded = false))
        assertNull(back.form)
        assertEquals(1, back.sees(tray(1)).form?.tray)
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
