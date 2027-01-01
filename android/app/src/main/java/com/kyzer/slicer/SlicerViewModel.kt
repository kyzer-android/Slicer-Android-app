package com.kyzer.slicer

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import android.os.SystemClock
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.kyzer.slicer.maj.InstallReceiver
import com.kyzer.slicer.maj.Updater
import com.kyzer.slicer.net.Api
import com.kyzer.slicer.net.ApiError
import com.kyzer.slicer.net.Catalogue
import com.kyzer.slicer.net.Conversion
import com.kyzer.slicer.net.FileSort
import com.kyzer.slicer.net.HistoryEntry
import com.kyzer.slicer.net.Job
import com.kyzer.slicer.net.Launch
import com.kyzer.slicer.net.Model
import com.kyzer.slicer.net.ModelDetails
import com.kyzer.slicer.net.ModelTrays
import com.kyzer.slicer.net.PlugChoices
import com.kyzer.slicer.net.Presets
import com.kyzer.slicer.net.PrinterFile
import com.kyzer.slicer.net.PrinterTest
import com.kyzer.slicer.net.ServerSettings
import com.kyzer.slicer.net.Status
import com.kyzer.slicer.net.Storage
import com.kyzer.slicer.net.Tray
import com.kyzer.slicer.net.suits
import com.kyzer.slicer.ui.outdated
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job as Coroutine
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.OutputStream

enum class Tab { Print, Monitor, Control, Files, Settings }

/** Ce qu'on fera de la pièce une fois tranchée : l'imprimer, ou la garder pour plus tard. */
enum class Goal { Print, Save }

/** Un modèle en préparation, du fichier jusqu'au lancement. */
data class Draft(
    val model: Model,
    val trays: ModelTrays? = null,
    /** Bobine choisie pour chaque couleur du modèle. */
    val chosen: Map<Int, Int> = emptyMap(),
    /** Couleurs dont la bobine a été choisie à la main ; les autres suivent la plus ressemblante. */
    val picked: Set<Int> = emptySet(),
    val picture: Bitmap? = null,
    /** Le [look] que montre [picture]. */
    val pictured: String = "",
    val plateIndex: Int = 1,
    val textured: Boolean = true,
    val process: String = "",
    val infill: String = "",
    val walls: String = "",
    val supports: Boolean = false,
    val orient: Boolean = false,
    /** Adaptée à une autre matière ; [infill] et [walls] partent alors des valeurs conseillées. */
    val conversion: Conversion? = null,
    val job: Job? = null,
    val launch: Launch? = null,
    val launchError: String? = null,
    val timelapse: Boolean = true,
    /** « Trancher et imprimer » est choisi : on montre les bobines. */
    val spools: Boolean = false,
    /** Le but du tranchage [job]. */
    val goal: Goal = Goal.Print,
    /** « Le plateau est-il prêt ? » est affiché. */
    val asking: Boolean = false,
    /** Le G-code est rangé sur l'imprimante. */
    val saved: Boolean = false,
) {
    val slots get() = model.slots(plateIndex)
    /** Ni le modèle ni une conversion ne disent la matière : il faut la demander pour trancher sans bobine. */
    val materialUnknown get() = conversion == null && slots.any { model.filaments.getOrNull(it)?.material.isNullOrEmpty() }
    val slicing get() = job != null && !job.done && !job.failed
    val ready get() = slots.all { slot -> trays?.trays?.any { it.id == chosen[slot] && it.loaded && it.preset != null } == true }
    /** Le filament ira droit à la tête, CANVAS débranché. */
    val direct get() = slots.any { slot -> trays?.trays?.any { it.id == chosen[slot] && it.direct } == true }

    /** La matière que cette couleur attend, vide si le modèle ne la dit pas. */
    fun wanted(slot: Int): String = conversion?.label ?: model.filaments.getOrNull(slot)?.material.orEmpty()

    /** La couleur de chaque bobine choisie, sinon celle du modèle. */
    val colours: List<String> get() = (0 until model.filaments.size.coerceAtLeast(1)).map { slot ->
        trays?.trays?.firstOrNull { it.id == chosen[slot] && !it.direct }?.colour?.ifEmpty { null } ?: model.filaments.getOrNull(slot)?.colour.orEmpty()
    }

    /** Ce que l'image doit montrer : un STL est dessiné dans la couleur de sa bobine, un projet a sa propre image. */
    val look: String get() = "$plateIndex " + if (model.project) "" else colours[0]

    fun accepts(slot: Int, tray: Tray): Boolean = conversion?.accepts(tray) ?: suits(model.filaments.getOrNull(slot)?.material.orEmpty(), tray)

    fun pick(slot: Int, tray: Tray) = copy(chosen = chosen + (slot to tray.id), picked = picked + slot)

    /** Refait le choix automatique. Une bobine choisie à la main reste, tant qu'elle convient. */
    fun rechosen(): Draft {
        val now = trays ?: return this
        val manual = chosen.filter { (slot, id) -> slot in picked && now.trays.any { it.id == id && it.loaded && accepts(slot, it) } }
        val automatic = (conversion?.suggested ?: now.suggested).withIndex().mapNotNull { (slot, id) -> id?.let { slot to it } }.toMap()
        return copy(chosen = automatic + manual, picked = manual.keys)
    }

    /** Les bobines viennent de changer. Une pièce tranchée garde les siennes : le serveur dira s'il faut recommencer. */
    fun withTrays(new: ModelTrays, suggested: List<Int?>? = null): Draft {
        val next = copy(trays = new, conversion = conversion?.let { it.copy(suggested = suggested ?: it.suggested) })
        return if (job == null || job.failed) next.rechosen() else next
    }

    /** Applique une conversion. Recalculée pour la même matière, elle garde ce qui a été corrigé à la main. */
    fun converted(new: Conversion): Draft {
        val same = conversion?.takeIf { it.material == new.material && it.firmness == new.firmness }
        fun kept(typed: String, advised: Int?) = typed.takeIf { it.isNotEmpty() && (conversion == null || (same != null && it != "$advised")) }
        return copy(
            conversion = new,
            infill = kept(infill, same?.infill) ?: "${new.infill}",
            walls = kept(walls, same?.walls) ?: "${new.walls}",
            textured = if (same == null && new.material != "PLA") true else textured,
            job = null, launch = null, launchError = null,
        ).rechosen()
    }
}

/** Un fichier de l'imprimante qu'on s'apprête à relancer. */
data class Reprint(
    val file: PrinterFile,
    val trays: List<Tray>,
    val chosen: Map<Int, Int>,
    val timelapse: Boolean = true,
    val textured: Boolean = true,
) {
    val direct get() = trays.any { it.direct && it.id in chosen.values }

    fun accepts(slot: Int, tray: Tray) = suits(file.colours.firstOrNull { it.slot == slot }?.material.orEmpty(), tray, sliced = true)

    fun withTrays(new: List<Tray>) =
        copy(trays = new, chosen = chosen.filter { (slot, id) -> new.any { it.id == id && it.loaded && accepts(slot, it) } })
}

/** La fiche ouverte d'un fichier de l'imprimante. [details] manque tant qu'il se charge, ou si son modèle n'est plus sur le serveur. */
data class FileSheet(val name: String, val loading: Boolean, val details: ModelDetails? = null, val photos: Map<Int, Bitmap> = emptyMap())

/** Un timelapse ouvert dans le lecteur. */
data class Video(val name: String, val file: File)

/** Une pièce ouverte en grand : en 3D, ou seulement son image s'il n'y a pas de [shape]. */
data class Viewer(val title: String, val picture: Bitmap?, val shape: File?, val colours: List<String> = emptyList(), val reason: String = "")

/** Une page demandée au navigateur ouvert. Chaque demande est unique, même pour une même adresse. */
class Jump(val url: String)

/**
 * Le navigateur intégré. Pendant qu'on prépare une pièce qui en vient, il est seulement caché :
 * la page reste telle quelle, et la croix de la pièce y ramène.
 */
data class Browser(
    /** Change quand il faut repartir d'une page neuve. */
    val id: Int,
    val site: Site,
    /** La page affichée, suivie au fil de la navigation. */
    val address: String,
    val shown: Boolean = true,
    /** Ouvert depuis les favoris de l'accueil : la flèche retour y ramène. */
    val fromFavourites: Boolean = false,
    val jump: Jump? = null,
)

data class Ui(
    val tab: Tab = Tab.Print,
    /** Affichée tant qu'on ne la masque pas ; elle revient au prochain lancement. */
    val camera: Boolean = true,
    val configured: Boolean = false,
    val status: Status? = null,
    val serverError: String? = null,
    val message: String? = null,
    /** Libellé de l'action en cours ; les boutons sont alors bloqués. */
    val busy: String? = null,
    val draft: Draft? = null,
    val nozzleWanted: String? = null,
    val presets: Presets? = null,
    val files: List<PrinterFile>? = null,
    val history: List<HistoryEntry>? = null,
    val storage: Storage? = null,
    /** Les fichiers en grille plutôt qu'en liste. */
    val filesGrid: Boolean = true,
    val fileSort: FileSort = FileSort.Recent,
    val sheet: FileSheet? = null,
    /** Les fichiers cochés ; null hors de la sélection. */
    val selection: Set<String>? = null,
    val reprint: Reprint? = null,
    /** Pourquoi l'imprimante veut être nivelée avant ce lancement ; l'appli le propose. */
    val leveling: String? = null,
    val settings: ServerSettings? = null,
    /** La bobine dont la fiche est ouverte. */
    val details: Tray? = null,
    val change: SpoolChange? = null,
    val catalogue: Catalogue? = null,
    val test: PrinterTest? = null,
    /** Les prises proposées par Home Assistant, une fois les réglages ouverts. */
    val plugs: PlugChoices? = null,
    val push: PushState = PushState.Unknown,
    val video: Video? = null,
    val viewer: Viewer? = null,
    val browser: Browser? = null,
    /** Null tant que le serveur ne les a pas donnés. */
    val favourites: List<Favourite>? = null,
    val favouritesOpen: Boolean = false,
    val folders: List<Folder> = emptyList(),
    /** Le dossier de favoris ouvert ; null à la racine. */
    val folder: String? = null,
    /** Les favoris en grille d'images plutôt qu'en liste. */
    val favouritesGrid: Boolean = false,
    val archive: Archive? = null,
    /** Plusieurs fichiers du téléphone portent le nom de celui qu'on a partagé : on laisse choisir. */
    val sameName: List<PhoneFile>? = null,
    /** Les modèles du téléphone ; null tant qu'ils ne sont pas lus. */
    val phoneFiles: List<PhoneFile>? = null,
    val phoneOpen: Boolean = false,
) {
    val browsing get() = browser?.shown == true
}

class SlicerViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = Prefs(app)
    private val _ui = MutableStateFlow(Ui())
    val ui: StateFlow<Ui> = _ui
    val updater = Updater(app) { prefs.server.ifEmpty { null } }
    val pieces = Pieces(File(app.cacheDir, "pieces"))
    val favouritePictures = Pieces(File(app.cacheDir, "favoris")) { api, key -> api.favouritePicture(key) }
    private val downloads = SiteDownloads(File(app.cacheDir, "telechargement"))
    var api: Api? = null
        private set

    val server get() = prefs.server
    private var slicing: Coroutine? = null
    private var pending: Uri? = null
    private var browsers = 0
    private var afterLeveling: () -> Unit = {}

    init {
        InstallReceiver.onEnd = updater::installEnded
        if (prefs.server.isNotEmpty() && prefs.token.isNotEmpty()) {
            try {
                api = Api(prefs.server, prefs.token)
                _ui.update { it.copy(configured = true) }
            } catch (_: ApiError) {
                // Adresse devenue illisible : on la redemande.
            }
        }
        if (api == null) _ui.update { it.copy(tab = Tab.Settings) }
        _ui.update { it.copy(favouritesGrid = prefs.favouritesGrid, filesGrid = prefs.filesGrid, fileSort = prefs.fileSort) }
        // Les images que la 1.120 téléchargeait pour l'accueil.
        viewModelScope.launch(Dispatchers.IO) { File(app.filesDir, "sites").deleteRecursively() }
    }

    override fun onCleared() {
        InstallReceiver.onEnd = null
    }

    // ------------------------------------------------------------ Général

    fun show(tab: Tab) {
        _ui.update { it.copy(tab = tab, selection = null, sheet = null) }
        when (tab) {
            Tab.Files -> refreshFiles()
            Tab.Settings -> refreshSettings()
            else -> Unit
        }
    }

    fun showCamera(on: Boolean) = _ui.update { it.copy(camera = on) }

    fun dismissMessage() = _ui.update { it.copy(message = null) }

    /** Lance une action et affiche son erreur éventuelle. */
    private fun act(label: String? = null, block: suspend (Api) -> Unit): Coroutine? {
        val api = api ?: return null.also { show(Tab.Settings) }
        if (label != null && _ui.value.busy != null) return null
        return viewModelScope.launch {
            if (label != null) _ui.update { it.copy(busy = label) }
            try {
                block(api)
            } catch (e: ApiError) {
                _ui.update { it.copy(message = e.message, nozzleWanted = e.nozzleWanted ?: it.nozzleWanted) }
            } finally {
                if (label != null) _ui.update { it.copy(busy = null) }
            }
        }
    }

    /** Quand le serveur a donné l'état de l'imprimante pour la dernière fois, et pourquoi il ne le donne plus. */
    private var heard = 0L
    private var failure: String? = null

    /** Un état trop ancien peut être faux : une panne réglée depuis, une impression finie. On ne l'affiche plus. */
    private fun forgetOldStatus() = _ui.update {
        when {
            it.status == null -> it.copy(serverError = failure)
            outdated(heard, SystemClock.elapsedRealtime()) -> it.copy(status = null, serverError = failure)
            else -> it
        }
    }

    /** Appelée tant que l'appli est à l'écran. */
    suspend fun follow(): Unit = coroutineScope {
        updater.opened()
        // Au retour dans l'appli, l'échec d'avant ne dit rien de la connexion d'aujourd'hui.
        failure = null
        forgetOldStatus()
        // À part : une demande sans réponse ne doit pas laisser l'ancien état à l'écran.
        launch {
            while (true) {
                delay(1_000)
                forgetOldStatus()
            }
        }
        while (true) {
            api?.let { api ->
                updater.check()
                try {
                    val status = api.status()
                    heard = SystemClock.elapsedRealtime()
                    failure = null
                    _ui.update { it.copy(status = status, serverError = null) }
                    syncSpools(api, status)
                } catch (e: ApiError) {
                    failure = e.message
                    forgetOldStatus()
                }
            }
            delay(2_000)
        }
    }

    // ------------------------------------------------------------ Imprimer

    /** Un fichier du téléphone, ou partagé par une autre appli. */
    fun open(uri: Uri) {
        _ui.update { it.copy(browser = null, favouritesOpen = false, phoneOpen = false) }
        load(uri)
    }

    /** La liste des modèles du téléphone, relue à chaque ouverture. */
    fun openPhone() {
        if (api == null) return show(Tab.Settings)
        _ui.update { it.copy(phoneOpen = true) }
        if (!PhoneFiles.allowed()) return
        viewModelScope.launch {
            val found = PhoneFiles.list(getApplication())
            _ui.update { it.copy(phoneFiles = found) }
        }
    }

    fun closePhone() = _ui.update { it.copy(phoneOpen = false) }

    private fun load(uri: Uri) {
        if (api == null) {
            pending = uri
            _ui.update { it.copy(tab = Tab.Settings, message = tr(R.string.set_the_server_address_first_the_file_will)) }
            return
        }
        slicing?.cancel()
        _ui.update { it.copy(tab = Tab.Print, draft = null, nozzleWanted = null, archive = null, sameName = null) }
        act(tr(R.string.reading_the_file)) { api ->
            pending = uri
            val (file, name) = try {
                importFile(getApplication(), uri)
            } catch (e: Unopened) {
                val found = PhoneFiles.find(getApplication(), uri.path.orEmpty(), e.name)
                if (found.size > 1) {
                    pending = null
                    _ui.update { it.copy(sameName = found) }
                    return@act
                }
                val real = Uri.fromFile(found.firstOrNull()?.file ?: throw e.error)
                pending = real
                try {
                    importFile(getApplication(), real)
                } catch (_: Unopened) {
                    throw e.error
                }
            }
            if (unpack(file)) return@act
            val textured = api.status().textured
            val model = api.upload(file, name) { percent -> _ui.update { it.copy(busy = if (percent < 100) tr(R.string.sending_to_the_server, percent) else tr(R.string.analyzing_the_model)) } }
            file.delete()
            pending = null
            prepare(api, Draft(model, textured = textured))
        }
    }

    fun closeSameName() = _ui.update { it.copy(sameName = null) }

    private suspend fun prepare(api: Api, draft: Draft) {
        _ui.update { it.copy(draft = draft) }
        loadTrays(api)
        if (_ui.value.presets == null) api.presets().let { new -> _ui.update { it.copy(presets = new) } }
        val standard = _ui.value.presets?.process.orEmpty().let { all -> all.firstOrNull { "Standard" in it.name } ?: all.firstOrNull() }
        edit { it.copy(process = standard?.name.orEmpty()) }
    }

    /** Un ZIP n'est pas un modèle : on ouvre celui qu'il contient, ou on laisse choisir. Renvoie vrai si c'en était un. */
    private suspend fun unpack(file: File): Boolean {
        val models = withContext(Dispatchers.IO) { modelsIn(file) } ?: return false
        if (models.isEmpty()) throw ApiError(tr(R.string.this_archive_contains_no_stl_or_3mf))
        val kept = File(file.parentFile, "archive")
        if (!file.renameTo(kept)) throw ApiError(tr(R.string.cant_read_this_archive))
        if (models.size > 1) _ui.update { it.copy(archive = Archive(kept, models)) } else later { openFrom(kept, models[0]) }
        return true
    }

    fun pickModel(model: String) {
        val archive = _ui.value.archive ?: return
        _ui.update { it.copy(archive = null) }
        openFrom(archive.file, model)
    }

    fun closeArchive() = _ui.update { it.copy(archive = null, browser = it.browser?.copy(shown = true)) }

    private fun openFrom(archive: File, model: String) {
        act(tr(R.string.reading_the_archive)) {
            val file = withContext(Dispatchers.IO) { extract(archive, model, File(archive.parentFile, "extrait").apply { deleteRecursively() }) }
            later { load(Uri.fromFile(file)) }
        }
    }

    /** Enchaîne une action une fois celle en cours terminée : il n'y en a qu'une à la fois. */
    private fun later(next: () -> Unit) {
        viewModelScope.launch {
            _ui.first { it.busy == null }
            next()
        }
    }

    // ------------------------------------------------------------ Sites de modèles

    fun openSite(site: Site) {
        if (api == null) return show(Tab.Settings)
        val fresh = Browser(++browsers, site, site.home)
        // Encore là si la pièce qu'on en a tirée n'a pas pu s'ouvrir : on le retrouve où il était.
        _ui.update { ui -> ui.copy(browser = ui.browser?.takeIf { it.site == site }?.copy(shown = true) ?: fresh) }
        refreshFavourites()
    }

    /** Un lien partagé depuis une autre appli, seul ou au milieu d'un texte. */
    fun openShared(text: String) {
        val url = sharedLink(text)
        val site = url?.let(::siteOf)
        if (url == null || site == null) {
            val accepted = Site.entries.joinToString(tr(R.string.and)) { it.label }
            _ui.update { it.copy(message = tr(R.string.this_share_contains_no_link_to_a_supported, accepted)) }
            return
        }
        if (api == null) {
            _ui.update { it.copy(tab = Tab.Settings, message = tr(R.string.set_the_server_address_first_then_share_this)) }
            return
        }
        val fresh = Browser(++browsers, site, url)
        _ui.update { ui ->
            ui.copy(
                tab = Tab.Print, favouritesOpen = false, phoneOpen = false, video = null,
                // Déjà devant : sa flèche retour ramène à la page quittée.
                browser = ui.browser?.takeIf { it.shown }?.copy(jump = Jump(url)) ?: fresh,
            )
        }
        refreshFavourites()
    }

    /** La croix : retour à l'accueil. */
    fun closeSite() = _ui.update { it.copy(browser = null) }

    /** La flèche retour, sur la première page. */
    fun leaveSite() = _ui.update { it.copy(browser = null, favouritesOpen = it.browser?.fromFavourites == true) }

    private fun browser(id: Int, change: (Browser) -> Browser) = _ui.update { ui -> ui.copy(browser = ui.browser?.let { if (it.id == id) change(it) else it }) }

    fun visited(id: Int, url: String) {
        if (url.startsWith("https://")) browser(id) { it.copy(address = url, site = siteOf(url) ?: it.site) }
    }

    fun jumped(id: Int) = browser(id) { it.copy(jump = null) }

    /** Android a arrêté la page pour récupérer de la mémoire. Cachée, elle se rouvrira à la même adresse quand on y reviendra. */
    fun siteLost(id: Int) {
        if (_ui.value.browsing) {
            _ui.update { it.copy(browser = null, message = tr(R.string.the_site_stopped_probably_because_memory_ran)) }
        } else {
            val next = ++browsers
            browser(id) { it.copy(id = next, jump = null) }
        }
    }

    /** Le site propose un fichier : on le récupère, puis on l'ouvre comme un fichier partagé. */
    fun download(url: String, agent: String, page: String?, disposition: String?) {
        act(tr(R.string.downloading)) {
            val file = downloads.fetch(url, agent, page, disposition) { percent ->
                if (percent != null) _ui.update { it.copy(busy = tr(R.string.downloading_2, percent)) }
            }
            later { received(file) }
        }
    }

    /** Pour les fichiers fabriqués par la page ; ses réponses arrivent d'un autre fil. */
    fun siteBridge() = downloads.Bridge(
        onFile = { file -> later { received(file) } },
        onError = { message -> _ui.update { it.copy(message = message) } },
    )

    private fun received(file: File) {
        _ui.update { it.copy(browser = it.browser?.copy(shown = false), favouritesOpen = false) }
        load(Uri.fromFile(file))
    }

    // ------------------------------------------------------------ Favoris

    private fun refreshFavourites() {
        act { api ->
            val favourites = api.favourites()
            val folders = api.folders()
            _ui.update { it.copy(favourites = favourites, folders = folders) }
        }
    }

    fun openFavourites() {
        if (api == null) return show(Tab.Settings)
        _ui.update { it.copy(favouritesOpen = true, folder = null) }
        refreshFavourites()
    }

    fun closeFavourites() = _ui.update { it.copy(favouritesOpen = false) }

    fun openFolder(folder: Folder?) = _ui.update { it.copy(folder = folder?.id) }

    fun showFavouritesGrid(on: Boolean) {
        prefs.favouritesGrid = on
        _ui.update { it.copy(favouritesGrid = on) }
    }

    /** Dans le navigateur déjà ouvert s'il y en a un : sa flèche retour ramène alors à la page quittée. */
    fun openFavourite(favourite: Favourite) {
        val site = favourite.site ?: return
        val fresh = Browser(++browsers, site, favourite.url, fromFavourites = true)
        _ui.update { ui -> ui.copy(favouritesOpen = false, browser = ui.browser?.takeIf { it.shown }?.copy(jump = Jump(favourite.url)) ?: fresh) }
    }

    /** [answer] : ce que la page affichée à [url] a répondu à [ModelScript]. */
    fun addFavourite(url: String, agent: String, answer: String?) {
        val key = modelKey(url) ?: return
        act(tr(R.string.adding_to_favorites)) { api ->
            val page = readPage(url, answer)
            val picture = page.picture?.let { downloads.picture(it, agent, url) }
            val new = api.addFavourite(key, plainAddress(url), page.title, picture)
            _ui.update { it.copy(favourites = new, message = if (picture == null) tr(R.string.added_to_favorites_but_the_site_gave_no) else it.message) }
        }
    }

    fun removeFavourite(key: String) {
        act(tr(R.string.removing_the_favorite)) { api ->
            api.removeFavourite(key).let { new -> _ui.update { it.copy(favourites = new) } }
            favouritePictures.forget(key)
        }
    }

    fun moveFavourite(favourite: Favourite, folder: Folder?) {
        act(tr(R.string.moving_the_favorite)) { api -> api.moveFavourite(favourite.key, folder?.id).let { new -> _ui.update { it.copy(favourites = new) } } }
    }

    /** Crée un dossier et, si on le demande, y range [favourite]. */
    fun addFolder(name: String, favourite: Favourite?) {
        act(tr(R.string.creating_the_folder)) { api ->
            val (id, folders) = api.addFolder(name)
            _ui.update { it.copy(folders = folders) }
            if (favourite != null) api.moveFavourite(favourite.key, id).let { new -> _ui.update { it.copy(favourites = new) } }
        }
    }

    fun renameFolder(folder: Folder, name: String) {
        act(tr(R.string.renaming)) { api -> api.renameFolder(folder.id, name).let { new -> _ui.update { it.copy(folders = new) } } }
    }

    /** Ses favoris redeviennent non rangés. */
    fun removeFolder(folder: Folder) {
        act(tr(R.string.deleting_the_folder)) { api -> api.removeFolder(folder.id).let { new -> _ui.update { it.copy(folders = new) } } }
    }

    // ------------------------------------------------------------ Vue 3D

    /** La pièce en préparation, dans les couleurs des bobines choisies. */
    fun viewDraft() {
        val draft = _ui.value.draft ?: return
        view(draft.model.title, draft.picture, draft.colours) { api, out -> api.modelShape(draft.model.id, draft.plateIndex, out) }
    }

    /** Une pièce qui est sur l'imprimante, ou en cours d'impression. */
    fun viewFile(name: String, picture: Bitmap?) = view(name.removeSuffix(".gcode"), picture, emptyList()) { api, out -> api.fileShape(name, out) }

    private fun view(title: String, picture: Bitmap?, colours: List<String>, load: suspend (Api, OutputStream) -> Unit) {
        act(tr(R.string.preparing_the_3d_view)) { api ->
            val file = File(getApplication<Application>().cacheDir, "vue3d")
            val viewer = try {
                withContext(Dispatchers.IO) { file.outputStream() }.use { load(api, it) }
                Viewer(title, picture, file, colours)
            } catch (e: ApiError) {
                // Le serveur répond, mais n'a pas cette pièce : on montre au moins son image.
                if (e.code !in listOf(404, 413, 422)) throw e
                Viewer(title, picture, null, reason = e.message.orEmpty())
            }
            _ui.update { it.copy(viewer = viewer) }
        }
    }

    /** Le téléphone n'a pas pu dessiner la pièce. Appelé depuis le fil de la page. */
    fun viewFailed() = _ui.update { ui ->
        ui.copy(viewer = ui.viewer?.copy(shape = null, reason = tr(R.string.this_phone_couldnt_show_the_part_in_3d)))
    }

    fun closeViewer() = _ui.update { it.copy(viewer = null) }

    // ------------------------------------------------------------ Tranchage

    /** La croix de la pièce : retour au site d'où elle vient, là où on l'a quitté, sinon à l'accueil. */
    fun closeDraft() {
        slicing?.cancel()
        _ui.update { it.copy(draft = null, nozzleWanted = null, browser = it.browser?.copy(shown = true)) }
    }

    private suspend fun loadTrays(api: Api) {
        val model = _ui.value.draft?.model ?: return
        val trays = api.modelTrays(model.id)
        val was = _ui.value.draft?.conversion
        val suggested = was?.let { advice(api, it.material, it.firmness) }?.suggested
        edit { draft -> draft.withTrays(trays, suggested.takeIf { draft.conversion?.material == was?.material }) }
    }

    /** Une bobine changée sur l'imprimante, ou depuis un autre téléphone, se voit aussitôt dans la pièce en préparation. */
    private suspend fun syncSpools(api: Api, status: Status) {
        if (!status.online) return
        val ui = _ui.value
        ui.draft?.trays?.let { known ->
            if (!known.live || !sameSpools(known.trays, status.trays)) {
                loadTrays(api)
                _ui.value.draft?.job?.takeIf { it.done }?.let { loadLaunch(api, it.id) }
            }
        }
        if (ui.reprint != null && !sameSpools(ui.reprint.trays, status.trays)) {
            val (_, trays) = api.trays()
            editReprint { it.withTrays(trays) }
        }
    }

    private suspend fun advice(api: Api, material: String, firmness: String): Conversion? =
        _ui.value.draft?.let { api.conversion(it.model.id, material, firmness, it.plateIndex, it.process, it.orient) }

    fun convert(material: String, firmness: String) {
        slicing?.cancel()
        act(tr(R.string.converting)) { api -> advice(api, material, firmness)?.let { new -> edit { it.converted(new) } } }
    }

    fun cancelConversion() {
        adjust { it.copy(conversion = null, infill = "", walls = "") }
    }

    /** Un réglage dont dépend la conversion : elle est recalculée avec. */
    fun adjustShape(change: (Draft) -> Draft) {
        adjust(change)
        _ui.value.draft?.conversion?.let { convert(it.material, it.firmness) }
    }

    private fun edit(change: (Draft) -> Draft) = _ui.update { ui -> ui.copy(draft = ui.draft?.let(change)) }

    /** Tout réglage changé après un tranchage rend ce tranchage caduc. */
    fun adjust(change: (Draft) -> Draft) {
        slicing?.cancel()
        // Les bobines ont pu changer depuis le tranchage : le choix automatique est refait.
        edit { change(it).copy(job = null, launch = null, launchError = null, asking = false, saved = false).rechosen() }
    }

    /** Demande l'image de la pièce sans bloquer l'écran : dessiner un gros STL prend quelques secondes. */
    suspend fun drawPiece() {
        val api = api ?: return
        val draft = _ui.value.draft ?: return
        // Une fois tranchée, la pièce a l'image de son G-code. Avant de lire les bobines, sa couleur n'est pas connue.
        if (draft.job != null || draft.pictured == draft.look || (!draft.model.project && draft.trays == null)) return
        val picture = api.modelPicture(draft.model.id, draft.plateIndex, draft.colours.getOrNull(draft.slots.firstOrNull() ?: 0).orEmpty())
        edit {
            if (it.model.id == draft.model.id && it.look == draft.look && it.job == null) {
                it.copy(picture = picture, pictured = if (picture == null) "" else draft.look)
            } else it
        }
    }

    fun setLaunch(change: (Draft) -> Draft) = edit(change)

    fun choosePlate(index: Int) {
        adjust { it.copy(plateIndex = index) }
        act { api ->
            _ui.value.draft?.conversion?.let { was -> advice(api, was.material, was.firmness)?.let { new -> edit { it.converted(new) } } }
        }
    }

    /** [material] : celle d'une pièce tranchée sans bobine, si le modèle ne la dit pas. */
    fun slice(goal: Goal, material: String = "") {
        val draft = _ui.value.draft ?: return
        slicing?.cancel()
        val work = act(tr(R.string.sending_to_the_slicer)) { api ->
            val slots = draft.slots
            val body = JSONObject().put("model_id", draft.model.id)
            if (goal == Goal.Save) {
                body.put("save", true)
                if (material.isNotEmpty()) body.put("material", material)
            } else {
                // Une couleur déclarée mais inutilisée est envoyée vide.
                body.put("trays", JSONArray().apply {
                    val count = if (draft.model.project) draft.model.filaments.size else 1
                    repeat(count) { slot -> put(if (slot in slots) draft.chosen.getValue(slot) else JSONObject.NULL) }
                })
            }
            body.put("plate", if (draft.textured) "textured" else "smooth").put("plate_index", draft.plateIndex)
            if (!draft.model.project) {
                val overrides = JSONObject().put("supports", draft.supports)
                if (draft.conversion == null) overrides.putNumbers(draft)
                body.put("process", draft.process).put("orient", draft.orient).put("overrides", overrides)
            }
            draft.conversion?.let { body.put("conversion", JSONObject().put("material", it.material).put("firmness", it.firmness).putNumbers(draft)) }
            var job = api.slice(body)
            edit { it.copy(job = job, launch = null, launchError = null, goal = goal, asking = false, saved = false) }
            _ui.update { it.copy(busy = null) }
            while (!job.done && !job.failed) {
                delay(700)
                job = api.job(job.id)
                edit { it.copy(job = job) }
            }
            if (job.done) {
                val picture = api.jobPicture(job.id)
                edit { it.copy(picture = picture ?: it.picture) }
                loadLaunch(api, job.id)
                edit { it.copy(asking = it.launch != null && _ui.value.status?.idle == true) }
            }
        }
        slicing = work
        if (goal == Goal.Save) viewModelScope.launch {
            work?.join()
            val done = _ui.value.draft
            if (work?.isCancelled == false && done?.goal == Goal.Save && done.job?.done == true && _ui.value.status?.idle == true) store()
        }
    }

    /** Range sur l'imprimante la pièce tranchée pour plus tard. */
    fun store() {
        val job = _ui.value.draft?.job ?: return
        act(tr(R.string.sending_to_the_printer)) { api ->
            api.store(job.id)
            pieces.forget(job.gcodeName)
            edit { if (it.job?.id == job.id) it.copy(saved = true) else it }
        }
    }

    private fun JSONObject.putNumbers(draft: Draft): JSONObject = apply {
        draft.infill.toIntOrNull()?.let { put("infill", it) }
        draft.walls.toIntOrNull()?.let { put("walls", it) }
    }

    private suspend fun loadLaunch(api: Api, job: String) {
        if (_ui.value.draft?.goal == Goal.Save) return  // aucune bobine à vérifier
        try {
            val launch = api.launchAdvice(job)
            edit { it.copy(launch = launch, launchError = null) }
        } catch (e: ApiError) {
            // Bobine ou buse changée : l'appli propose de retrancher.
            edit { it.copy(launch = null, launchError = e.message) }
        }
    }

    /** Propose de niveler, puis de refaire le même lancement. */
    private fun askLeveling(error: ApiError, retry: () -> Unit) {
        afterLeveling = retry
        _ui.update { it.copy(leveling = error.message) }
    }

    fun closeLeveling() = _ui.update { it.copy(leveling = null) }

    fun levelAndPrint() = afterLeveling()

    fun launchPrint(level: Boolean = false) {
        val draft = _ui.value.draft ?: return
        val job = draft.job ?: return
        act(tr(R.string.sending_to_the_printer)) { api ->
            try {
                pieces.forget(job.gcodeName)
                api.launch(job.id, draft.timelapse, level)
                _ui.update { it.copy(tab = Tab.Monitor, draft = null, browser = null) }
            } catch (e: ApiError) {
                loadLaunch(api, job.id)
                if (!e.levelingNeeded) throw e
                askLeveling(e) { launchPrint(level = true) }
            }
        }
    }

    fun saveGcode() {
        val job = _ui.value.draft?.job ?: return
        act(tr(R.string.saving)) { api ->
            save(getApplication(), job.gcodeName, "application/octet-stream", video = false) { api.saveGcode(job.id, it) }
            _ui.update { it.copy(message = tr(R.string.g_code_saved_in_downloads_folder, APP_FOLDER)) }
        }
    }

    /** Le projet est fait pour une autre buse : on change celle déclarée, puis on rouvre le fichier. */
    fun useNozzle(nozzle: String) {
        act(tr(R.string.changing_the_nozzle)) { api ->
            val settings = api.saveSettings(JSONObject().put("nozzle", nozzle))
            _ui.update { it.copy(settings = settings, presets = null, nozzleWanted = null, message = null) }
        }?.invokeOnCompletion { if (_ui.value.nozzleWanted == null) pending?.let(::load) }
    }

    // ------------------------------------------------------------ Bobines

    fun choosePreset(tray: Tray, preset: String?) {
        act(tr(R.string.saving)) { api ->
            api.choosePreset(tray.id, preset)
            if (_ui.value.draft != null) {
                adjust { it }
                loadTrays(api)
            }
        }
    }

    fun needPresets() {
        if (_ui.value.presets == null) act { api -> api.presets().let { new -> _ui.update { it.copy(presets = new) } } }
    }

    fun refreshTrays() {
        act { api -> if (_ui.value.draft != null) loadTrays(api) }
    }

    // ------------------------------------------------------------ Changement de filament

    /** Première étape : quelle bobine ? */
    fun changeSpool() {
        act(tr(R.string.reading_the_spools)) { api ->
            loadCatalogue(api)
            val trays = api.followTrays()
            _ui.update { it.copy(change = SpoolChange(SpoolStep.Choose, trays)) }
        }
    }

    fun pickSpool(tray: Tray) {
        act(if (tray.active) tr(R.string.unloading) else tr(R.string.preparing)) { api ->
            if (tray.active) api.command("unload")
            _ui.update { it.copy(change = it.change?.pick(tray)) }
        }
    }

    fun spoolInserted() = _ui.update { it.copy(change = it.change?.inserted(it.catalogue)) }

    /** La fiche d'une bobine, à lire seulement : possible aussi pendant une impression. */
    fun showSpool(tray: Tray) {
        act(tr(R.string.reading_the_spool)) { api ->
            val shown = api.trays().second.firstOrNull { it.id == tray.id && it.loaded } ?: throw ApiError(tr(R.string.this_slot_is_empty))
            _ui.update { it.copy(details = shown) }
        }
    }

    fun closeDetails() = _ui.update { it.copy(details = null) }

    /** Corrige la fiche d'une bobine déjà en place. */
    fun describeSpool(tray: Tray) {
        act(tr(R.string.reading_the_spools)) { api ->
            val catalogue = loadCatalogue(api)
            val change = SpoolChange(SpoolStep.Describe, api.followTrays(), tray.id)
            if (change.tray?.loaded != true) throw ApiError(tr(R.string.this_slot_is_empty))
            _ui.update { it.copy(details = null, change = change.inserted(catalogue)) }
        }
    }

    private suspend fun loadCatalogue(api: Api): Catalogue =
        _ui.value.catalogue ?: api.catalogue().also { new -> _ui.update { it.copy(catalogue = new) } }

    /** Appelée tant que le panneau est à l'écran. */
    suspend fun followSpools() {
        while (_ui.value.change != null) {
            try {
                val now = api?.followTrays() ?: return
                // Pendant l'enregistrement, c'est l'appli qui change la bobine, pas une puce.
                if (_ui.value.busy == null) spoolsSeen(now)
            } catch (_: ApiError) {
                // Une lecture manquée se rattrape à la suivante ; une panne durable s'affiche dans l'en-tête.
            }
            delay(1_500)
        }
    }

    private fun spoolsSeen(now: List<Tray>) {
        val ui = _ui.value
        // Sans l'état, on croirait l'imprimante au repos, donc le filament coincé.
        val status = ui.status ?: return
        val change = ui.change?.seen(now, status.idle, ui.catalogue) ?: return
        _ui.update {
            if (change.stuck) it.copy(change = null, message = tr(R.string.the_filament_is_still_in_the_nozzle_check))
            else it.copy(change = change)
        }
    }

    fun editSpool(change: (SpoolForm) -> SpoolForm) =
        _ui.update { ui -> ui.copy(change = ui.change?.let { it.copy(form = it.form?.let(change)) }) }

    fun closeSpool() {
        _ui.update { it.copy(change = null) }
        spoolsChanged()
    }

    fun saveSpool() {
        val form = _ui.value.change?.form ?: return
        act(tr(R.string.saving)) { api ->
            api.describeTray(form.tray, form.brand, form.name, form.colour)
            val status = api.status()
            _ui.update { it.copy(change = null, status = status) }
            spoolsChanged()
        }
    }

    /** Un modèle en préparation suit les nouvelles bobines ; s'il était tranché, le serveur dira s'il faut recommencer. */
    private fun spoolsChanged() {
        if (_ui.value.draft == null) return
        act { api ->
            loadTrays(api)
            _ui.value.draft?.job?.takeIf { it.done }?.let { loadLaunch(api, it.id) }
        }
    }

    // ------------------------------------------------------------ Imprimante

    fun command(path: String, body: JSONObject = JSONObject()) {
        act { api ->
            api.command(path, body)
            api.status().let { new -> _ui.update { it.copy(status = new) } }
        }
    }

    // ------------------------------------------------------------ Fichiers

    fun refreshFiles() {
        act { api ->
            api.files().let { new -> _ui.update { it.copy(files = new) } }
            api.history().let { new -> _ui.update { it.copy(history = new) } }
        }
        act { api -> loadStorage(api) }
    }

    /** Un simple complément : son absence ne mérite pas un message. */
    private suspend fun loadStorage(api: Api) {
        val storage = try { api.storage() } catch (_: ApiError) { null }
        _ui.update { it.copy(storage = storage) }
    }

    fun showFilesGrid(on: Boolean) {
        prefs.filesGrid = on
        _ui.update { it.copy(filesGrid = on) }
    }

    fun sortFiles(sort: FileSort) {
        prefs.fileSort = sort
        _ui.update { it.copy(fileSort = sort) }
    }

    private var reading: Coroutine? = null

    /** La fiche d'une pièce, puis les photos de son créateur, une à une. */
    fun openFile(file: PrinterFile) {
        reading?.cancel()
        _ui.update { it.copy(sheet = FileSheet(file.name, loading = file.original)) }
        if (!file.original) return
        fun sheet(change: (FileSheet) -> FileSheet) = _ui.update { ui -> ui.copy(sheet = ui.sheet?.let { if (it.name == file.name) change(it) else it }) }
        reading = act { api ->
            val details = try {
                api.fileDetails(file.name)
            } finally {
                sheet { it.copy(loading = false) }
            }
            sheet { it.copy(details = details) }
            repeat(details.photos) { index ->
                api.filePhoto(file.name, index)?.let { photo -> sheet { it.copy(photos = it.photos + (index to photo)) } }
            }
        }
    }

    fun closeFile() {
        reading?.cancel()
        _ui.update { it.copy(sheet = null) }
    }

    /** Une photo du créateur, en grand. */
    fun viewPhoto(title: String, photo: Bitmap) = _ui.update { it.copy(viewer = Viewer(title, photo, null)) }

    /** Coche ou décoche un fichier ; le premier ouvre la sélection. */
    fun toggleFile(name: String) = _ui.update { ui ->
        val now = ui.selection.orEmpty()
        ui.copy(selection = if (name in now) now - name else now + name)
    }

    fun endSelection() = _ui.update { it.copy(selection = null) }

    fun deleteFile(file: PrinterFile) = delete(setOf(file.name))

    fun deleteSelection() = delete(_ui.value.selection.orEmpty())

    private fun delete(names: Set<String>) {
        if (names.isEmpty()) return
        act(tr(R.string.deleting)) { api ->
            val kept = api.deleteFiles(names)
            api.files().let { new -> _ui.update { it.copy(files = new, selection = null, sheet = it.sheet?.takeIf { s -> s.name !in names || s.name in kept }) } }
            if (kept.isNotEmpty()) _ui.update { it.copy(message = tr(R.string.kept_by_the_printer, kept.joinToString { name -> name.removeSuffix(".gcode") })) }
            loadStorage(api)
        }
    }

    /** Rouvre le modèle d'un G-code, comme si on venait de le charger. */
    fun sliceAgain(file: PrinterFile) {
        slicing?.cancel()
        act(tr(R.string.opening_the_model)) { api ->
            val (model, plate) = api.original(file.name)
            val textured = api.status().textured
            pending = null
            _ui.update {
                it.copy(tab = Tab.Print, reprint = null, selection = null, sheet = null, nozzleWanted = null, archive = null, browser = null, favouritesOpen = false, phoneOpen = false)
            }
            prepare(api, Draft(model, plateIndex = plate, textured = textured))
        }
    }

    fun saveFile(file: PrinterFile) {
        act(tr(R.string.saving)) { api ->
            save(getApplication(), file.name, "application/octet-stream", video = false) { api.saveFile(file.name, it) }
            _ui.update { it.copy(message = tr(R.string.g_code_saved_in_downloads_folder, APP_FOLDER)) }
        }
    }

    /** L'un après l'autre. Au premier échec on s'arrête : ceux qui restent sont toujours cochés. */
    fun saveSelection() {
        val names = _ui.value.selection.orEmpty().toList()
        if (names.isEmpty()) return
        act(tr(R.string.saving)) { api ->
            names.forEachIndexed { done, name ->
                if (names.size > 1) _ui.update { it.copy(busy = tr(R.string.saving_n_of, done + 1, names.size)) }
                try {
                    save(getApplication(), name, "application/octet-stream", video = false) { api.saveFile(name, it) }
                } catch (e: ApiError) {
                    throw if (names.size == 1) e else ApiError(tr(R.string.saved_before_stopping, done, names.size, name.removeSuffix(".gcode"), e.message))
                }
                _ui.update { it.copy(selection = it.selection?.minus(name)?.ifEmpty { null }) }
            }
            val message = if (names.size > 1) tr(R.string.g_codes_saved_in_downloads_folder, names.size, APP_FOLDER) else tr(R.string.g_code_saved_in_downloads_folder, APP_FOLDER)
            _ui.update { it.copy(message = message) }
        }
    }

    fun prepareReprint(file: PrinterFile) {
        act(tr(R.string.preparing)) { api ->
            val (_, trays) = api.trays()
            val textured = api.status().textured
            _ui.update { it.copy(reprint = Reprint(file, trays, emptyMap(), textured = textured)) }
        }
    }

    fun editReprint(change: (Reprint) -> Reprint?) = _ui.update { ui -> ui.copy(reprint = ui.reprint?.let(change)) }

    fun startReprint(level: Boolean = false) {
        val r = _ui.value.reprint ?: return
        act(tr(R.string.starting)) { api ->
            try {
                api.printFile(r.file.name, r.chosen, if (r.textured) "textured" else "smooth", r.timelapse, level)
                _ui.update { it.copy(reprint = null, tab = Tab.Monitor) }
            } catch (e: ApiError) {
                if (!e.levelingNeeded) throw e
                askLeveling(e) { startReprint(level = true) }
            }
        }
    }

    fun renderVideo(entry: HistoryEntry) {
        val url = entry.toRender ?: return
        act(tr(R.string.request_sent)) { api ->
            api.command("timelapse/render", JSONObject().put("url", url))
            _ui.update { it.copy(message = tr(R.string.the_printer_is_creating_the_video_tap)) }
        }
    }

    fun openVideo(entry: HistoryEntry) {
        val url = entry.video ?: return
        act(tr(R.string.getting_the_video)) { api ->
            val file = video(getApplication(), url) { api.saveVideo(url, it) }
            _ui.update { it.copy(video = Video(entry.filename.removeSuffix(".gcode"), file)) }
        }
    }

    fun closeVideo() = _ui.update { it.copy(video = null) }

    fun saveVideo() {
        val video = _ui.value.video ?: return
        act(tr(R.string.saving)) {
            save(getApplication(), video.name + ".mp4", "video/mp4", video = true) { out -> video.file.inputStream().use { it.copyTo(out) } }
            _ui.update { it.copy(message = tr(R.string.video_saved_in_movies_folder, APP_FOLDER)) }
        }
    }

    // ------------------------------------------------------------ Réglages

    fun refreshSettings() {
        if (api == null) return
        act { api ->
            val settings = api.settings()
            _ui.update { it.copy(settings = settings) }
            if (settings.plugHost.isNotEmpty()) api.plugs().let { new -> _ui.update { it.copy(plugs = new) } }
        }
    }

    val language get() = prefs.language

    /** Les textes déjà reçus du serveur restent dans l'ancienne langue jusqu'à leur prochaine lecture. */
    fun speak(code: String) {
        prefs.language = code
        Language.load(getApplication())
        Push.name(getApplication())
        _ui.update { it.copy(message = null, test = null, status = null, serverError = null) }
        refreshSettings()
    }

    /** Sans message en cas d'échec : l'état se lit dans les réglages, et on réessaie à chaque ouverture. */
    fun registerPhone() {
        val api = api ?: return
        viewModelScope.launch {
            val state = try {
                val token = Push.token()
                when {
                    !Push.built -> PushState.NotBuilt
                    token == null -> PushState.NoToken
                    api.registerPhone(token) -> PushState.On
                    else -> PushState.NoServerKey
                }
            } catch (_: ApiError) {
                PushState.Unknown
            }
            _ui.update { it.copy(push = state) }
        }
    }

    fun connect(address: String, token: String) {
        val url = Api.normalise(address)
        if (url == null || token.isBlank()) {
            _ui.update { it.copy(message = if (url == null) tr(R.string.wrong_server_address) else tr(R.string.enter_the_token_api_token)) }
            return
        }
        if (_ui.value.busy != null) return
        viewModelScope.launch {
            _ui.update { it.copy(busy = tr(R.string.connecting_to_the_server)) }
            try {
                val candidate = Api(url, token.trim())
                val settings = candidate.settings()
                prefs.server = url
                prefs.token = token.trim()
                api = candidate
                failure = null
                _ui.update { it.copy(configured = true, settings = settings, serverError = null, presets = null) }
            } catch (e: ApiError) {
                _ui.update { it.copy(message = e.message) }
            } finally {
                _ui.update { it.copy(busy = null) }
            }
            if (api != null) {
                refreshSettings()
                registerPhone()
                pending?.let(::open)
            }
        }
    }

    fun savePrinter(host: String, code: String, serial: String) {
        act(tr(R.string.connecting_to_the_printer)) { api ->
            val changes = JSONObject().put("printer_host", host.trim()).put("printer_serial", serial.trim())
            if (code.isNotBlank()) changes.put("printer_access_code", code.trim())
            val settings = api.saveSettings(changes)
            _ui.update { it.copy(settings = settings, test = null) }
            api.testPrinter().let { new -> _ui.update { it.copy(test = new) } }
        }
    }

    fun savePlugServer(host: String, user: String, password: String) {
        act(tr(R.string.connecting_to_home_assistant)) { api ->
            val changes = JSONObject().put("plug_host", host.trim()).put("plug_user", user.trim())
            if (password.isNotEmpty()) changes.put("plug_password", password)
            val settings = api.saveSettings(changes)
            _ui.update { it.copy(settings = settings, plugs = null) }
            api.plugs().let { new -> _ui.update { it.copy(plugs = new) } }
        }
    }

    fun choosePlug(id: String) {
        act(tr(R.string.saving)) { api ->
            val settings = api.saveSettings(JSONObject().put("plug_id", id))
            _ui.update { it.copy(settings = settings) }
        }
    }

    fun forgetPlug() {
        act(tr(R.string.saving)) { api ->
            val changes = JSONObject().put("plug_host", "").put("plug_user", "").put("plug_password", "").put("plug_id", "")
            val settings = api.saveSettings(changes)
            _ui.update { it.copy(settings = settings, plugs = null) }
        }
    }

    /** [force] : couper sans connaître la température, quand l'imprimante ne répond pas. */
    fun power(on: Boolean, force: Boolean = false) {
        act(if (on) tr(R.string.turning_on) else tr(R.string.turning_off)) { api ->
            api.command("power", JSONObject().put("on", on).put("force", force))
            api.status().let { new -> _ui.update { it.copy(status = new) } }
        }
    }

    fun setNozzle(nozzle: String) {
        act(tr(R.string.saving)) { api ->
            val settings = api.saveSettings(JSONObject().put("nozzle", nozzle))
            _ui.update { it.copy(settings = settings, presets = null) }
            if (_ui.value.draft != null) adjust { it }
        }
    }

    fun update() {
        viewModelScope.launch {
            when (val state = updater.state.value) {
                is com.kyzer.slicer.maj.UpdateState.Required -> updater.download(state.version).also { updater.install() }
                is com.kyzer.slicer.maj.UpdateState.Ready -> updater.install()
                else -> Unit
            }
        }
    }
}
