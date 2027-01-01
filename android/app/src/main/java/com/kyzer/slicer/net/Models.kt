package com.kyzer.slicer.net

import com.kyzer.slicer.Favourite
import com.kyzer.slicer.Folder
import com.kyzer.slicer.R
import com.kyzer.slicer.tr
import org.json.JSONArray
import org.json.JSONObject

// Ce que renvoie le serveur, réduit à ce que l'appli affiche.

data class Tray(
    val id: Int,
    val label: String,
    val loaded: Boolean,
    val active: Boolean,
    val material: String,
    val name: String,
    val brand: String,
    val colour: String,
    val preset: String?,
    val presetChosen: Boolean,
    /** Reliée à la tête sans passer par le CANVAS, pour le TPU. */
    val direct: Boolean = false,
) {
    val title get() = if (loaded) listOf(brand, name.ifBlank { material }).filter { it.isNotBlank() }.joinToString(" ") else tr(R.string.empty)
}

/** Une matière que l'imprimante connaît, avec le profil de tranchage qui en découle pour chaque marque. */
data class Material(val name: String, val material: String, val elegoo: Boolean, val presets: Map<String, String?>)

/** Ce qu'on peut déclarer d'une bobine : les mêmes choix que sur l'écran de l'imprimante. */
data class Catalogue(val brands: List<String>, val colours: List<String>, val materials: List<Material>) {
    fun offered(brand: String) = materials.filter { it.elegoo || brand != "ELEGOO" }

    /** Les sous-menus : chaque matière avec ses types exacts. */
    fun families(brand: String): Map<String, List<Material>> = offered(brand).groupBy { it.material }
}

data class Heater(val current: Double?, val target: Double?)

data class PrintJob(val filename: String, val progress: Int, val layer: Int?, val layers: Int?, val remaining: Int?, val elapsed: Int?)

/** Un problème signalé par l'imprimante, expliqué par le serveur. */
data class Fault(val code: Int, val message: String)

/** La prise connectée de l'imprimante. [on] est null tant que son état est inconnu. */
data class PowerPlug(
    val on: Boolean?,
    val error: String,
    /** Allumée depuis peu : l'imprimante ne répond pas encore. */
    val starting: Boolean,
    /** L'extinction attend que la buse passe sous [limit] degrés. */
    val stopping: Boolean,
    val limit: Int,
    /** Demandée pendant une impression qui n'est pas finie. */
    val afterPrint: Boolean,
    /** Elle attend aussi que la chambre passe sous [chamberLimit] degrés. */
    val chamber: Boolean,
    val chamberLimit: Int,
    val notice: String,
)

data class PlugChoice(val id: String, val name: String)

data class PlugChoices(val error: String, val plugs: List<PlugChoice>)

data class Status(
    val online: Boolean,
    val error: String,
    val name: String,
    val state: String,
    val step: String,
    val stepCode: Int?,
    val idle: Boolean,
    val printing: Boolean,
    val paused: Boolean,
    /** Arrêt demandé, mais la machine finit d'abord ce qu'elle fait : le serveur dit quoi. Vide sinon. */
    val stopping: String,
    val faults: List<Fault>,
    val job: PrintJob?,
    val nozzle: Heater,
    val bed: Heater,
    val chamber: Double?,
    val fans: Map<String, Int>,
    val light: Boolean,
    val speed: String?,
    val position: Map<String, Double?>,
    val homed: String,
    val autoRefill: Boolean,
    val trays: List<Tray>,
    /** L'imprimante voit le CANVAS : son câble est branché. */
    val canvas: Boolean,
    /** La face de la dernière impression lancée par l'appli : celle qu'on propose. */
    val textured: Boolean,
    /** Null si aucune prise n'est réglée. */
    val plug: PowerPlug?,
)

/** Une vitesse du projet : celle du créateur, ramenée au besoin au profil Elegoo. */
data class CreatorSpeed(val label: String, val unit: String, val used: Double, val author: Double, val standard: Double) {
    val limited get() = author > standard
}

/** Ventilation voulue par le créateur pour une couleur, en pour cent, et sa température de buse. */
data class CreatorCooling(val slot: Int, val min: Double?, val max: Double?, val auxiliary: Double?, val nozzle: Double? = null)

data class Creator(val speeds: List<CreatorSpeed>, val cooling: List<CreatorCooling>)

/** [material] est vide si le projet ne la donne pas, [name] si le filament du créateur est inconnu. */
data class ModelFilament(val slot: Int, val colour: String, val material: String, val name: String = "")

data class Model(
    val id: String,
    val filename: String,
    val title: String,
    val project: Boolean,
    /** Prévu pour une autre imprimante, puis adapté à la Carbon 2 par le serveur. */
    val converted: Boolean,
    val sourcePrinter: String,
    val plates: Int,
    val used: List<List<Int>>,
    val layerHeight: String,
    val walls: String,
    val infill: String,
    val supports: Boolean,
    val primeTower: Boolean,
    val filaments: List<ModelFilament>,
    val creator: Creator? = null,
) {
    /** Couleurs pour lesquelles il faut une bobine sur ce plateau. */
    fun slots(plate: Int): List<Int> = if (project) used.getOrNull(plate - 1) ?: filaments.map { it.slot } else listOf(0)
}

data class ModelTrays(val live: Boolean, val trays: List<Tray>, val suggested: List<Int?>)

/**
 * Cette bobine convient-elle à une pièce prévue dans cette matière ? Oui si le modèle ne la dit pas.
 *
 * Le TPU ne passe que par la bobine directe. L'ABS et l'ASA se valent avant de trancher ;
 * [sliced] : les températures sont déjà dans le fichier, il faut donc la même matière.
 */
fun suits(material: String, tray: Tray, sliced: Boolean = false): Boolean {
    fun family(name: String) = name.uppercase().let { if (it == "ASA" && !sliced) "ABS" else it }
    return material.isBlank() || (family(material) == family(tray.material) && tray.direct == (family(material) == "TPU"))
}

/** Un réglage que la conversion change. [before] est vide si l'ancien n'apprend rien. */
data class Change(val label: String, val before: String, val after: String)

/** Une pièce adaptée à une autre matière par le serveur, selon sa taille et sa forme. */
data class Conversion(
    val material: String,
    val label: String,
    val firmness: String,
    /** Les matières de bobine qui conviennent, par exemple ABS et ASA. */
    val materials: List<String>,
    val infill: Int,
    val infillBefore: Int,
    val walls: Int,
    val wallsBefore: Int,
    val changes: List<Change>,
    val notes: List<String>,
    val suggested: List<Int?>,
    /** Les vitesses du créateur, réglées pour l'ancienne matière, ne sont plus suivies. */
    val speedsReset: Boolean = false,
) {
    fun accepts(tray: Tray) = materials.any { suits(it, tray) }
}

data class Process(val name: String, val layerHeight: String, val mine: Boolean)

data class Filament(val name: String, val material: String, val mine: Boolean, val nozzle: Double? = null)

data class Presets(val process: List<Process>, val filaments: List<Filament>)

data class Stats(val seconds: Int, val grams: Double, val layers: Int, val changes: Int)

data class Job(
    val id: String,
    val state: String,
    val error: String,
    val gcodeName: String,
    val stats: Stats?,
    val warnings: List<String>,
) {
    val done get() = state == "done"
    val failed get() = state == "failed"
}

data class Launch(val warnings: List<String>)

/** Comment un fichier a été tranché. Un réglage inconnu est vide. */
data class Slicing(
    val date: Long?,
    val filament: String,
    val profile: String,
    val layer: String,
    val walls: String,
    val infill: String,
    val supports: Boolean?,
    val nozzle: String,
    val bed: String,
    val conversion: String,
)

/** La place prise, en octets. Sans [printerTotal], on ne connaît que le poids des G-codes ; sans [printerUsed], l'imprimante ne répond pas. */
data class Storage(val printerUsed: Long?, val printerTotal: Long?, val serverUsed: Long, val serverFree: Long)

fun readStorage(j: JSONObject): Storage {
    val printer = j.optJSONObject("printer")
    val server = j.getJSONObject("server")
    return Storage(printer?.number("used")?.toLong(), printer?.number("total")?.toLong(), server.getLong("used"), server.getLong("free"))
}

/**
 * [slicing] est null si le fichier vient d'ailleurs que de l'appli, ou d'une version qui ne gardait rien.
 * [original] : le serveur a encore son modèle, la pièce peut donc être retranchée.
 */
data class PrinterFile(
    val name: String,
    val seconds: Int?,
    val grams: Double?,
    val layers: Int?,
    val created: Long?,
    val colours: List<ModelFilament>,
    val slicing: Slicing?,
    val original: Boolean = false,
    /** Le poids du G-code sur l'imprimante, et ce que la pièce prend sur le serveur, en octets. */
    val bytes: Long = 0,
    val serverBytes: Long = 0,
)

enum class FileSort { Recent, Name, Size }

/** Les plus récents ou les plus gros d'abord, ou par nom. Un fichier sans date passe à la fin. */
fun List<PrinterFile>.arranged(sort: FileSort): List<PrinterFile> = when (sort) {
    FileSort.Recent -> sortedByDescending { it.created ?: 0 }
    FileSort.Name -> sortedWith(compareBy(String.CASE_INSENSITIVE_ORDER) { it.name })
    FileSort.Size -> sortedByDescending { it.bytes + it.serverBytes }
}

/** Ce que le modèle d'origine dit de la pièce. Un texte absent est vide. */
data class ModelDetails(
    val project: Boolean,
    val title: String,
    val filename: String,
    val designer: String,
    val description: String,
    val license: String,
    val profile: String,
    val application: String,
    val printer: String,
    val date: String,
    val plate: Int,
    val plates: Int,
    val objects: List<String>,
    /** Largeur, profondeur et hauteur de tout le plateau, en mm ; vide si la pièce n'a pas pu être mesurée. */
    val size: List<Double>,
    val filaments: List<ModelFilament>,
    val photos: Int,
    /** Les autres G-codes qui viennent du même modèle. */
    val shared: List<String>,
)

fun readDetails(j: JSONObject): ModelDetails {
    fun texts(key: String) = j.optJSONArray(key).let { a -> (0 until (a?.length() ?: 0)).map { a!!.getString(it) } }
    return ModelDetails(
        project = j.text("kind") == "3mf",
        title = j.text("title"),
        filename = j.text("filename"),
        designer = j.text("designer"),
        description = j.text("description"),
        license = j.text("license"),
        profile = j.text("profile"),
        application = j.text("application"),
        printer = j.text("printer"),
        date = j.text("date"),
        plate = j.whole("plate") ?: 1,
        plates = j.whole("plates") ?: 1,
        objects = texts("objects").filter { it.isNotEmpty() },
        size = j.optJSONArray("size").let { a -> (0 until (a?.length() ?: 0)).map { a!!.getDouble(it) } },
        filaments = j.optJSONArray("filaments").items { ModelFilament(it.whole("slot") ?: 0, it.text("colour"), it.text("material"), it.text("name")) },
        photos = j.whole("pictures") ?: 0,
        shared = texts("shared"),
    )
}

/** Le profil de cette bobine n'est pas celui du tranchage : les températures du fichier peuvent ne pas lui aller. */
fun otherProfile(slicing: Slicing?, tray: Tray): Boolean {
    val sliced = slicing?.filament.orEmpty()
    val spool = tray.preset?.substringBefore(" @") ?: return false
    return sliced.isNotEmpty() && spool !in sliced.split(", ")
}

data class HistoryEntry(
    val id: String,
    val filename: String,
    val begin: Long?,
    /** Le résultat à afficher, et le même sans langue : « done », « stopped », ou vide. */
    val result: String,
    val outcome: String,
    val timelapse: String,
    val video: String?,
    val toRender: String?,
    val videoSeconds: Int?,
    val videoBytes: Long?,
)

data class ServerSettings(
    val host: String,
    val serial: String,
    val accessCodeSet: Boolean,
    val nozzle: String,
    val nozzles: List<String>,
    /** Le MQTT de Home Assistant, et la prise choisie. */
    val plugHost: String,
    val plugUser: String,
    val plugPasswordSet: Boolean,
    val plugId: String,
)

data class PrinterTest(val online: Boolean, val error: String, val name: String, val serial: String, val firmware: String)

/** Erreur du serveur, déjà rédigée pour être affichée. */
class ApiError(
    message: String, val code: Int = 0, val nozzleWanted: String? = null,
    /** La face posée n'a jamais été nivelée : l'imprimante refuse de démarrer. */
    val levelingNeeded: Boolean = false,
) : Exception(message)

// ---------------------------------------------------------------- Lecture du JSON

private fun JSONObject.text(key: String): String = if (isNull(key)) "" else optString(key)
private fun JSONObject.textOrNull(key: String): String? = text(key).ifEmpty { null }
private fun JSONObject.number(key: String): Double? = if (isNull(key)) null else optDouble(key).takeUnless { it.isNaN() }
private fun JSONObject.whole(key: String): Int? = number(key)?.toInt()
private fun <T> JSONArray?.items(read: (JSONObject) -> T): List<T> = this?.let { a -> (0 until a.length()).map { read(a.getJSONObject(it)) } } ?: emptyList()
private fun JSONArray?.texts(): List<String> = this?.let { a -> (0 until a.length()).map { a.getString(it) } } ?: emptyList()
private fun JSONObject.heater(key: String): Heater = optJSONObject(key).let { Heater(it?.number("current"), it?.number("target")) }

fun readTray(j: JSONObject) = Tray(
    id = j.getInt("tray_id"),
    label = j.text("label"),
    loaded = j.optBoolean("loaded"),
    active = j.optBoolean("active"),
    material = j.text("material"),
    name = j.text("name"),
    brand = j.text("brand"),
    colour = j.text("colour"),
    preset = j.textOrNull("preset"),
    presetChosen = j.optBoolean("preset_chosen"),
    direct = j.optBoolean("direct"),
)

fun readStatus(j: JSONObject): Status {
    val job = j.optJSONObject("job")
    val fans = j.optJSONObject("fans")
    val position = j.optJSONObject("position")
    return Status(
        online = j.optBoolean("online"),
        error = j.text("error"),
        name = j.text("name").ifEmpty { "Centauri Carbon 2" },
        state = j.text("state"),
        step = j.text("step"),
        stepCode = j.whole("step_code"),
        idle = j.optBoolean("idle"),
        printing = j.optBoolean("printing"),
        paused = j.optBoolean("paused"),
        stopping = j.text("stopping"),
        faults = j.optJSONArray("faults").items { Fault(it.getInt("code"), it.text("message")) },
        job = job?.let {
            PrintJob(it.text("filename"), it.whole("progress") ?: 0, it.whole("layer"), it.whole("layers"), it.whole("remaining_s"), it.whole("elapsed_s"))
        },
        nozzle = j.heater("nozzle"),
        bed = j.heater("bed"),
        chamber = j.number("chamber"),
        fans = listOf("piece", "auxiliaire", "caisson").associateWith { fans?.whole(it) ?: 0 },
        light = j.optBoolean("light"),
        speed = j.textOrNull("speed_mode"),
        position = listOf("x", "y", "z").associateWith { position?.number(it) },
        homed = j.text("homed"),
        autoRefill = j.optBoolean("auto_refill"),
        trays = j.optJSONArray("trays").items(::readTray),
        canvas = j.optBoolean("canvas"),
        textured = j.text("last_plate") != "smooth",
        plug = j.optJSONObject("plug")?.let {
            PowerPlug(
                on = if (it.isNull("on")) null else it.optBoolean("on"),
                error = it.text("error"),
                starting = it.optBoolean("starting"),
                stopping = it.optBoolean("stopping"),
                limit = it.whole("limit") ?: 50,
                afterPrint = it.optBoolean("after_print"),
                chamber = it.optBoolean("chamber"),
                chamberLimit = it.whole("chamber_limit") ?: 40,
                notice = it.text("notice"),
            )
        },
    )
}

fun readCatalogue(j: JSONObject): Catalogue {
    val brands = j.optJSONArray("brands").texts()
    return Catalogue(
        brands = brands,
        colours = j.optJSONArray("colours").texts(),
        materials = j.optJSONArray("materials").items { m ->
            val presets = m.optJSONObject("presets")
            Material(m.text("name"), m.text("material"), m.optBoolean("elegoo"), brands.associateWith { presets?.textOrNull(it) })
        },
    )
}

private fun readFilament(j: JSONObject) = ModelFilament(j.getInt("slot"), j.text("colour"), j.text("material"), j.text("name"))

fun readModel(j: JSONObject): Model {
    val used = j.optJSONArray("used_filaments")
    return Model(
        id = j.getString("id"),
        filename = j.text("filename"),
        title = j.text("title").ifEmpty { j.text("filename") },
        project = j.text("kind") == "3mf",
        converted = j.optBoolean("converted"),
        sourcePrinter = j.text("source_printer"),
        plates = j.optInt("plates", 1),
        used = if (used == null) emptyList() else (0 until used.length()).map { i -> used.getJSONArray(i).let { a -> (0 until a.length()).map(a::getInt) } },
        layerHeight = j.text("layer_height"),
        walls = j.text("wall_loops"),
        infill = j.text("infill"),
        supports = j.optBoolean("supports"),
        primeTower = j.optBoolean("prime_tower"),
        filaments = j.optJSONArray("filaments").items(::readFilament),
        creator = j.optJSONObject("creator")?.let(::readCreator),
    )
}

private fun readCreator(j: JSONObject) = Creator(
    speeds = j.optJSONArray("speeds").items {
        CreatorSpeed(it.text("label"), it.text("unit"), it.getDouble("used"), it.getDouble("author"), it.getDouble("standard"))
    },
    cooling = j.optJSONArray("cooling").items {
        CreatorCooling(it.getInt("slot"), it.number("min"), it.number("max"), it.number("auxiliary"), it.number("nozzle"))
    },
)

private fun JSONObject.suggested(): List<Int?> = getJSONArray("suggested").let { a -> (0 until a.length()).map { if (a.isNull(it)) null else a.getInt(it) } }

fun readModelTrays(j: JSONObject) = ModelTrays(
    live = j.optBoolean("live"),
    trays = j.optJSONArray("trays").items(::readTray),
    suggested = j.suggested(),
)

fun readConversion(j: JSONObject) = Conversion(
    material = j.text("material"),
    label = j.text("label"),
    firmness = j.text("firmness"),
    materials = j.optJSONArray("materials").texts(),
    infill = j.getInt("infill"),
    infillBefore = j.getInt("infill_before"),
    walls = j.getInt("walls"),
    wallsBefore = j.getInt("walls_before"),
    changes = j.optJSONArray("changes").items { Change(it.text("label"), it.text("before"), it.text("after")) },
    notes = j.optJSONArray("notes").texts(),
    suggested = j.suggested(),
    speedsReset = j.optBoolean("speeds_reset"),
)

fun readPresets(j: JSONObject) = Presets(
    process = j.optJSONArray("process").items { Process(it.text("name"), it.text("layer_height"), it.optBoolean("user")) },
    filaments = j.optJSONArray("filament").items { Filament(it.text("name"), it.text("type"), it.optBoolean("user"), it.text("nozzle_temperature").toDoubleOrNull()) },
)

fun readJob(j: JSONObject) = Job(
    id = j.getString("id"),
    state = j.text("state"),
    error = j.text("error"),
    gcodeName = j.text("gcode_name"),
    stats = j.optJSONObject("stats")?.let { Stats(it.whole("print_time_s") ?: 0, it.number("filament_g") ?: 0.0, it.whole("layers") ?: 0, it.whole("filament_changes") ?: 0) },
    warnings = j.optJSONArray("warnings").texts(),
)

fun readLaunch(j: JSONObject) = Launch(j.optJSONArray("warnings").texts())

fun readFiles(a: JSONArray) = a.items { f ->
    PrinterFile(
        name = f.text("filename"),
        seconds = f.whole("print_time_s"),
        grams = f.number("filament_g"),
        layers = f.whole("layers"),
        created = f.number("created")?.toLong(),
        colours = f.optJSONArray("colours").items { ModelFilament(it.whole("tool") ?: 0, it.text("colour"), it.text("material")) }
            .ifEmpty { listOf(ModelFilament(0, "", "")) },
        slicing = f.optJSONObject("slicing")?.let(::readSlicing),
        original = f.optBoolean("original"),
        bytes = f.number("size")?.toLong() ?: 0,
        serverBytes = f.number("server_size")?.toLong() ?: 0,
    )
}

private fun readSlicing(j: JSONObject) = Slicing(
    date = j.number("date")?.toLong(),
    filament = j.text("filament"),
    profile = j.text("profile"),
    layer = j.text("layer"),
    walls = j.text("walls"),
    infill = j.text("infill"),
    supports = when (j.text("supports")) {
        "yes" -> true
        "no" -> false
        else -> null
    },
    nozzle = j.text("nozzle"),
    bed = j.text("bed"),
    conversion = j.text("conversion"),
)

fun readHistory(a: JSONArray) = a.items {
    HistoryEntry(
        id = it.text("id"),
        filename = it.text("filename"),
        begin = it.number("begin")?.toLong(),
        result = it.text("result"),
        outcome = it.text("outcome"),
        timelapse = it.text("timelapse_state"),
        video = it.textOrNull("timelapse"),
        toRender = it.textOrNull("timelapse_to_render"),
        videoSeconds = it.whole("timelapse_s"),
        videoBytes = it.number("timelapse_bytes")?.toLong(),
    )
}

fun readSettings(j: JSONObject) = ServerSettings(
    host = j.text("printer_host"),
    serial = j.text("printer_serial"),
    accessCodeSet = j.optBoolean("access_code_set"),
    nozzle = j.text("nozzle"),
    nozzles = j.optJSONArray("nozzles").texts(),
    plugHost = j.text("plug_host"),
    plugUser = j.text("plug_user"),
    plugPasswordSet = j.optBoolean("plug_password_set"),
    plugId = j.text("plug_id"),
)

fun readFavourites(a: JSONArray) = a.items {
    Favourite(it.getString("id"), it.getString("url"), it.text("title"), it.optBoolean("image"), it.number("added")?.toLong() ?: 0,
        folder = it.text("folder").ifEmpty { null })
}

fun readFolders(a: JSONArray?) = a.items { Folder(it.getString("id"), it.text("name")) }

fun readPlugs(j: JSONObject) = PlugChoices(j.text("error"), j.optJSONArray("plugs").items { PlugChoice(it.text("id"), it.text("name")) })

fun readTest(j: JSONObject) = PrinterTest(j.optBoolean("online"), j.text("error"), j.text("name"), j.text("serial"), j.text("firmware"))
