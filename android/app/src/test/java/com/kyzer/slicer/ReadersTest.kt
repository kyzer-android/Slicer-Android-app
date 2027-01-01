package com.kyzer.slicer

import com.kyzer.slicer.net.Api
import com.kyzer.slicer.net.ApiError
import com.kyzer.slicer.net.FileSort
import com.kyzer.slicer.net.ModelTrays
import com.kyzer.slicer.net.Storage
import com.kyzer.slicer.net.Tray
import com.kyzer.slicer.net.arranged
import com.kyzer.slicer.net.otherProfile
import com.kyzer.slicer.net.readConversion
import com.kyzer.slicer.net.readDetails
import com.kyzer.slicer.net.readFiles
import com.kyzer.slicer.net.readHistory
import com.kyzer.slicer.net.readJob
import com.kyzer.slicer.net.readModel
import com.kyzer.slicer.net.readModelTrays
import com.kyzer.slicer.net.readStatus
import com.kyzer.slicer.net.readStorage
import com.kyzer.slicer.net.readTray
import com.kyzer.slicer.net.suits
import com.kyzer.slicer.ui.absence
import com.kyzer.slicer.ui.changeText
import com.kyzer.slicer.ui.clock
import com.kyzer.slicer.ui.duration
import com.kyzer.slicer.ui.expected
import com.kyzer.slicer.ui.fanDown
import com.kyzer.slicer.ui.fanUp
import com.kyzer.slicer.ui.materialText
import com.kyzer.slicer.ui.otherNozzle
import com.kyzer.slicer.ui.outdated
import com.kyzer.slicer.ui.present
import com.kyzer.slicer.ui.pushProblem
import com.kyzer.slicer.ui.shortStep
import com.kyzer.slicer.ui.speedText
import com.kyzer.slicer.ui.videoText
import com.kyzer.slicer.ui.waiting
import com.kyzer.slicer.ui.warning
import java.io.File
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class ReadersTest {
    @Before
    fun french() = Texts.speak(Language.French)

    @get:Rule
    val temporary = TemporaryFolder()

    @Test
    fun `l'adresse du serveur est completee`() {
        assertEquals("http://192.168.1.10:8480", Api.normalise(" 192.168.1.10 "))
        assertEquals("http://192.168.1.10:9000", Api.normalise("192.168.1.10:9000/"))
        assertEquals("https://slicer.maison", Api.normalise("https://slicer.maison/"))
        assertNull(Api.normalise("pas une adresse"))
        assertNull(Api.normalise(" "))
    }

    @Test
    fun `une image de la camera est trouvee dans le flux`() {
        val lines = listOf("--image", "Content-Type: image/jpeg", "Content-Length: 1234", "", "suite").iterator()
        assertEquals(1234L, Api.nextFrameSize { if (lines.hasNext()) lines.next() else null })
        assertNull(Api.nextFrameSize { null })
    }

    @Test
    fun `le nom du fichier garde une extension sure`() {
        val zip = "PK".toByteArray()
        val other = "so".toByteArray()
        assertEquals("cube.3mf", modelName("cube.3mf", zip))
        assertEquals("cube.3mf", modelName("dossier/cube", zip))
        assertEquals("cube.stl", modelName("cube", other))
        assertThrows(ApiError::class.java) { modelName("cube.gcode", other) }
    }

    @Test
    fun `une imprimante hors ligne se lit sans donnees`() {
        val status = readStatus(JSONObject("""{"online":false,"error":"Éteinte","name":"","job":null,"nozzle":{"current":null}}"""))
        assertFalse(status.online)
        assertEquals("Centauri Carbon 2", status.name)
        assertNull(status.job)
        assertNull(status.nozzle.current)
        assertEquals(0, status.fans["piece"])
    }

    @Test
    fun `un probleme de l'imprimante est lu avec son code`() {
        val status = readStatus(JSONObject("""{"online":true,"faults":[{"code":1211,"message":"Bobine vide."}]}"""))
        assertEquals(1211, status.faults.single().code)
        assertEquals("Bobine vide.", status.faults.single().message)
        assertTrue(readStatus(JSONObject("""{"online":true}""")).faults.isEmpty())
        // La face proposée est celle de la dernière impression, texturée si on ne sait pas.
        assertTrue(readStatus(JSONObject("""{"online":true}""")).textured)
        assertFalse(readStatus(JSONObject("""{"online":false,"last_plate":"smooth"}""")).textured)
    }

    @Test
    fun `l'en-tete raccourcit les etapes longues`() {
        fun short(step: String) = shortStep(readStatus(JSONObject("""{"online":true,"state":"Impression","step":"$step"}""")))
        assertEquals("Purge", short("Changement de couleur : purge"))
        assertEquals("Nivellement", short("Nivellement"))
        assertEquals("Impression", short(""))
    }

    @Test
    fun `la prise dit si l'imprimante est eteinte ou injoignable`() {
        fun read(plug: String, online: Boolean = false) = readStatus(JSONObject("""{"online":$online,"plug":$plug}"""))
        assertNull(read("null").plug)
        assertEquals("Non connectée", absence(read("null")))
        assertEquals("Non connectée", absence(read("""{"on":null}""")))
        assertEquals("Éteinte", absence(read("""{"on":false}""")))
        assertEquals("Démarrage…", absence(read("""{"on":true,"starting":true}""")))
        // Juste après la coupure, le serveur peut croire l'imprimante encore là.
        assertFalse(present(read("""{"on":false}""", online = true)))
        assertTrue(present(read("""{"on":true}""", online = true)))
        assertTrue(present(read("null", online = true)))
    }

    @Test
    fun `les reglages disent pourquoi les notifications n'arrivent pas`() {
        assertNull(pushProblem(PushState.On))
        assertTrue("GOOGLE_SERVICES_JSON" in pushProblem(PushState.NotBuilt)!!)
        assertTrue("FIREBASE_CREDENTIALS_BASE64" in pushProblem(PushState.NoServerKey)!!)
    }

    @Test
    fun `l'extinction annonce ce qui va se passer`() {
        val plug = readStatus(JSONObject("{\"online\":true,\"plug\":{\"on\":true,\"limit\":50,\"chamber_limit\":40,\"stopping\":true,\"after_print\":true,\"chamber\":true}}")).plug!!
        assertTrue("180 °C" in warning(180.4, plug, answers = true, working = false))
        assertTrue("tout de suite" in warning(49.0, plug, answers = true, working = false))
        assertTrue("inconnue" in warning(null, plug, answers = false, working = false))
        assertTrue("Rien n'est interrompu" in warning(220.0, plug, answers = true, working = true))
        assertTrue("chambre à 40 °C" in waiting(plug, 220.0, 45.0))
        assertTrue("Maintenant : buse à 60 °C, chambre à 45 °C" in waiting(plug.copy(afterPrint = false), 60.0, 45.0))
        assertFalse("chambre" in waiting(plug.copy(afterPrint = false, chamber = false), 60.0, 45.0))
    }

    private fun tray(id: Int, material: String) =
        readTray(JSONObject("{\"tray_id\":$id,\"label\":\"A\",\"loaded\":true,\"material\":\"$material\",\"preset\":\"p\",\"direct\":${id == 99}}"))

    private fun conversion(material: String, infill: Int, suggested: String) = readConversion(JSONObject(
        "{\"material\":\"$material\",\"label\":\"$material\",\"firmness\":\"normal\",\"materials\":[\"$material\"],\"infill\":$infill,\"infill_before\":15," +
            "\"walls\":3,\"walls_before\":2,\"changes\":[{\"label\":\"Motif\",\"before\":\"grille\",\"after\":\"gyroïde\"}],\"notes\":[],\"suggested\":$suggested}"))

    @Test
    fun `la matiere prevue par le createur est toujours dite`() {
        fun of(material: String, name: String) = expected(readModel(JSONObject(
            "{\"id\":\"a\",\"kind\":\"3mf\",\"filaments\":[{\"slot\":0,\"colour\":\"#FFFFFF\",\"material\":\"$material\",\"name\":\"$name\"}]}")).filaments[0])
        assertEquals("Prévu pour : PLA (Bambu PLA Basic)", of("PLA", "Bambu PLA Basic"))
        assertEquals("Prévu pour : PETG", of("PETG", ""))
        assertEquals("Matière non précisée dans le projet", of("", ""))
        assertEquals("Matière non précisée dans le projet", expected(null))
    }

    @Test
    fun `convertir change la bobine et garde ce qui a ete corrige`() {
        val model = readModel(JSONObject("{\"id\":\"a\",\"kind\":\"3mf\",\"used_filaments\":[[0]],\"filaments\":[{\"slot\":0,\"colour\":\"#FFFFFF\",\"material\":\"PLA\"}]}"))
        val trays = ModelTrays(true, listOf(tray(0, "PLA"), tray(3, "PETG"), tray(99, "TPU")), listOf(0))
        val draft = Draft(model, trays, mapOf(0 to 3), textured = false)
        assertEquals("PLA", materialText(draft, 0))

        val petg = draft.converted(conversion("PETG", 15, "[3]"))
        assertEquals(listOf("15", "3", "grille → gyroïde"), listOf(petg.infill, petg.walls, changeText(petg.conversion!!.changes[0])))
        assertTrue(petg.textured && petg.ready && !petg.direct)
        assertEquals("PLA → PETG", materialText(petg, 0))
        // Même matière recalculée pour un autre plateau : la correction reste, le conseil suit.
        val again = petg.copy(infill = "40", textured = false).converted(conversion("PETG", 20, "[3]"))
        assertEquals("40" to "3", again.infill to again.walls)
        assertFalse(again.textured)
        assertEquals("20", petg.converted(conversion("PETG", 20, "[3]")).infill)

        val tpu = again.converted(conversion("TPU", 20, "[99]"))
        assertEquals("20", tpu.infill)
        assertEquals(mapOf(0 to 99), tpu.chosen)
        assertTrue(tpu.direct && tpu.ready)
        // Pas de bobine de cette matière : rien n'est choisi, on ne peut pas trancher.
        assertFalse(petg.converted(conversion("ABS", 15, "[null]")).ready)
    }

    @Test
    fun `la piece suit les bobines de l'imprimante`() {
        fun spool(id: Int, material: String, colour: String) = tray(id, material).copy(colour = colour)
        val model = readModel(JSONObject("{\"id\":\"a\",\"kind\":\"3mf\",\"used_filaments\":[[0,1]],\"filaments\":[" +
            "{\"slot\":0,\"colour\":\"#FF0000\",\"material\":\"PLA\"},{\"slot\":1,\"colour\":\"#000000\",\"material\":\"PLA\"}]}"))
        val grey = listOf(spool(1, "PLA", "#808080"), spool(2, "PLA", "#808080"), spool(3, "PLA", "#000000"), tray(99, "TPU"))
        val red = grey.map { if (it.id == 2) it.copy(colour = "#ff0000") else it }
        assertTrue(sameSpools(grey, grey.filterNot { it.direct }))
        assertFalse(sameSpools(grey, red))
        assertTrue(sameSpools(red, red.map { it.copy(colour = it.colour.uppercase()) }))

        assertEquals(listOf("#FF0000", "#000000"), Draft(model).colours)
        val before = Draft(model).withTrays(ModelTrays(true, grey, listOf(1, 3)))
        assertEquals(listOf("#808080", "#000000"), before.colours)
        assertEquals(mapOf(0 to 1, 1 to 3), before.chosen)
        // Un projet a sa propre image ; celle d'un STL suit la couleur de la bobine.
        assertEquals("1 ", before.look)
        assertEquals("1 #808080", Draft(readModel(JSONObject("""{"id":"b","kind":"stl"}"""))).withTrays(ModelTrays(true, grey, listOf(1))).look)
        // La bobine 2 devient rouge : la couleur rouge du modèle y passe toute seule.
        val after = ModelTrays(true, red, listOf(2, 3))
        assertEquals(mapOf(0 to 2, 1 to 3), before.withTrays(after).chosen)
        // Choisie à la main, elle ne bouge plus, sauf si elle ne convient plus.
        val mine = before.pick(0, grey[0])
        assertEquals(1, mine.withTrays(after).chosen[0])
        val swapped = red.map { if (it.id == 1) it.copy(material = "PETG") else it }
        assertEquals(2, mine.withTrays(ModelTrays(true, swapped, listOf(2, 3))).chosen[0])
        // Déjà tranchée : la nouvelle couleur s'affiche, le choix reste. Il est refait si on retranche.
        val job = readJob(JSONObject("{\"id\":\"j\",\"state\":\"done\"}"))
        val sliced = before.copy(job = job).withTrays(after)
        assertEquals(1, sliced.chosen[0])
        assertEquals("#ff0000", sliced.trays!!.trays[1].colour)
        assertEquals(2, sliced.copy(job = null).rechosen().chosen[0])
    }

    @Test
    fun `seules les bobines de la bonne matiere sont proposees`() {
        val all = listOf(tray(0, "PLA"), tray(1, "PETG"), tray(2, "ABS"), tray(3, "ASA"), tray(4, "TPU"), tray(99, "TPU"))
        fun offered(material: String, sliced: Boolean = false) = all.filter { suits(material, it, sliced) }.map { it.id }
        assertEquals(listOf(0), offered("PLA"))
        assertEquals(listOf(2, 3), offered("ABS"))
        assertEquals(listOf(3), offered("ASA", sliced = true))
        assertEquals(listOf(99), offered("TPU"))
        assertEquals(emptyList<Int>(), offered("PLA-CF"))
        assertEquals(all.map { it.id }, offered(""))
    }

    @Test
    fun `seules les couleurs du plateau demandent une bobine`() {
        val project = readModel(JSONObject("""{"id":"a","kind":"3mf","filename":"x.3mf","converted":true,"plates":2,"used_filaments":[[0,2],[1]],
            "filaments":[{"slot":0,"colour":"#FFFFFF","material":"PLA"},{"slot":1,"colour":"#000000","material":"PLA"},{"slot":2,"colour":"#FF0000","material":"PLA"}]}"""))
        assertEquals(listOf(0, 2), project.slots(1))
        assertEquals(listOf(1), project.slots(2))
        assertEquals("x.3mf", project.title)
        val stl = readModel(JSONObject("""{"id":"b","kind":"stl","filename":"x.stl"}"""))
        assertEquals(listOf(0), stl.slots(1))
    }

    @Test
    fun `une vitesse trop rapide est annoncee comme ramenee`() {
        val creator = readModel(JSONObject("""{"id":"a","kind":"3mf","filename":"x.3mf","creator":{"speeds":[
            {"label":"Paroi extérieure","unit":"mm/s","used":60,"author":60,"standard":160},
            {"label":"Paroi intérieure","unit":"mm/s","used":200,"author":300,"standard":200}],
            "cooling":[{"slot":0,"min":60,"max":100,"auxiliary":null,"nozzle":210}]}}""")).creator!!
        assertEquals(listOf("60 mm/s", "300 → 200 mm/s"), creator.speeds.map(::speedText))
        assertNull(creator.cooling[0].auxiliary)
        assertEquals(210L to 220L, otherNozzle(creator.cooling[0].nozzle, 220.0, true))
        assertNull(otherNozzle(210.0, 210.0, true))
        assertNull(otherNozzle(210.0, 240.0, false))
        assertNull(otherNozzle(null, 220.0, true))
        assertNull(readModel(JSONObject("""{"id":"a","kind":"3mf","filename":"x.3mf","creator":null}""")).creator)
    }

    @Test
    fun `une bobine sans proposition reste vide`() {
        val trays = readModelTrays(JSONObject("""{"live":true,"suggested":[1,null],"trays":[{"tray_id":1,"label":"A2","loaded":true,"brand":"ELEGOO","name":"PLA","colour":"#000000","preset":null}]}"""))
        assertEquals(listOf(1, null), trays.suggested)
        assertEquals("ELEGOO PLA", trays.trays[0].title)
        assertNull(trays.trays[0].preset)
    }

    @Test
    fun `un fichier sans couleurs demande une seule bobine`() {
        assertEquals(1, readFiles(JSONArray("""[{"filename":"a.gcode","colours":[]}]"""))[0].colours.size)
    }

    @Test
    fun `les fichiers se rangent par date ou par nom`() {
        val files = readFiles(JSONArray("""[{"filename":"b.gcode","created":5},{"filename":"C.gcode"},{"filename":"a.gcode","created":9,"original":true}]"""))
        assertEquals(listOf("a.gcode", "b.gcode", "C.gcode"), files.arranged(FileSort.Name).map { it.name })
        assertEquals(listOf("a.gcode", "b.gcode", "C.gcode"), files.arranged(FileSort.Recent).map { it.name })
        val older = files.map { if (it.name == "a.gcode") it.copy(created = 1) else it }
        assertEquals(listOf("b.gcode", "a.gcode", "C.gcode"), older.arranged(FileSort.Recent).map { it.name })
        assertEquals(listOf(false, false, true), files.map { it.original })
        // La taille compte le G-code et le modèle gardé sur le serveur.
        val sized = readFiles(JSONArray("""[{"filename":"petit","size":9},{"filename":"gros","size":2,"server_size":50},{"filename":"moyen","size":30}]"""))
        assertEquals(listOf("gros", "moyen", "petit"), sized.arranged(FileSort.Size).map { it.name })
    }

    @Test
    fun `la fiche d'une piece, complete ou presque vide`() {
        val full = readDetails(JSONObject("""{"kind":"3mf","title":"Cube","designer":"Moi","plate":2,"plates":3,"objects":["A","","B"],
            "size":[40,40.5,10],"filaments":[{"slot":1,"colour":"#FFFFFF","material":"PLA"}],"pictures":2,"shared":["x.gcode"],"license":null}"""))
        assertEquals(listOf("A", "B"), full.objects)
        assertEquals(listOf(40.0, 40.5, 10.0), full.size)
        assertEquals(listOf(2, 3, 2), listOf(full.plate, full.plates, full.photos))
        assertEquals("", full.license)
        val stl = readDetails(JSONObject("""{"kind":"stl","filename":"pied.stl","size":[],"objects":[]}"""))
        assertFalse(stl.project)
        assertTrue(stl.size.isEmpty() && stl.filaments.isEmpty() && stl.photos == 0)
    }

    @Test
    fun `une bobine au profil different est signalee`() {
        fun file(filament: String) = readFiles(JSONArray("""[{"filename":"a.gcode","slicing":{"filament":"$filament"}}]"""))[0].slicing
        fun spool(preset: String?) = Tray(0, "A1", true, false, "PLA", "", "", "", preset, false)
        assertFalse(otherProfile(file("Elegoo PLA, Elegoo PETG"), spool("Elegoo PLA @ECC2")))
        assertTrue(otherProfile(file("Elegoo PLA"), spool("Elegoo PLA Silk @ECC2")))
        assertFalse(otherProfile(null, spool("Elegoo PLA @ECC2")))
        assertFalse(otherProfile(file("Elegoo PLA"), spool(null)))
    }

    @Test
    fun `la place occupee, imprimante eteinte ou muette`() {
        val server = """"server":{"used":5,"free":7}"""
        assertEquals(Storage(null, null, 5, 7), readStorage(JSONObject("""{"printer":null,$server}""")))
        assertEquals(Storage(3, null, 5, 7), readStorage(JSONObject("""{"printer":{"used":3,"total":null},$server}""")))
        assertEquals(Storage(3, 8_000_000_000, 5, 7), readStorage(JSONObject("""{"printer":{"used":3,"total":8000000000},$server}""")))
    }

    @Test
    fun `un fichier garde ses infos de tranchage, s'il en a`() {
        val files = readFiles(JSONArray("""[{"filename":"a.gcode","slicing":null},{"filename":"b_TPU.gcode","slicing":
            {"date":1798700000,"filament":"Elegoo TPU 95A","layer":"0.2","supports":"no","bed":"35"}}]"""))
        assertNull(files[0].slicing)
        val slicing = files[1].slicing!!
        assertEquals(listOf("Elegoo TPU 95A", "0.2", "35", ""), listOf(slicing.filament, slicing.layer, slicing.bed, slicing.walls))
        assertEquals(1798700000L, slicing.date)
        assertEquals(false, slicing.supports)
    }

    @Test
    fun `l'image d'une piece est gardee jusqu'au remplacement du fichier`() {
        val folder = temporary.root
        assertNull(Pieces.storedFor(folder, "cube.gcode"))
        File(folder, Pieces.fileName("cube.gcode", 100)).writeText("image")
        assertNull(Pieces.storedFor(folder, "autre.gcode"))
        val stored = Pieces.storedFor(folder, "cube.gcode")!!
        assertTrue(Pieces.isCurrent(stored, "cube.gcode", 100))
        assertTrue(Pieces.isCurrent(stored, "cube.gcode", null))
        assertFalse(Pieces.isCurrent(stored, "cube.gcode", 200))
    }

    @Test
    fun `l'historique annonce la duree et la taille des videos`() {
        val (ready, none) = readHistory(JSONArray("""[
            {"id":"a","filename":"a.gcode","timelapse_state":"ready","timelapse":"a.mp4","timelapse_s":67,"timelapse_bytes":7100000},
            {"id":"b","filename":"b.gcode","timelapse_state":"none","timelapse":null,"timelapse_s":null}]"""))
        assertEquals("1:07", clock(ready.videoSeconds!!))
        assertEquals("Vidéo · 7,1 Mo", videoText(ready))
        assertEquals("Pas de vidéo", videoText(none))
        assertNull(none.videoBytes)
    }

    @Test
    fun `les ventilateurs avancent par dizaines sans depasser`() {
        assertEquals(listOf(80, 90, 10, 100), listOf(79, 80, 0, 100).map(::fanUp))
        assertEquals(listOf(70, 60, 0, 0), listOf(79, 70, 5, 0).map(::fanDown))
    }

    @Test
    fun `les durees sont lisibles`() {
        assertEquals("12 min", duration(725))
        assertEquals("1 h 05", duration(3900))
        assertEquals("–", duration(null))
    }

    @Test
    fun `un etat de plus de dix secondes n'est plus affiche`() {
        assertEquals(false, outdated(50_000, 52_000))
        assertEquals(false, outdated(50_000, 60_000))
        assertEquals(true, outdated(50_000, 60_001))
    }
}
