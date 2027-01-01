package com.kyzer.slicer.net

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Base64
import com.kyzer.slicer.Favourite
import com.kyzer.slicer.Folder
import com.kyzer.slicer.Language
import com.kyzer.slicer.R
import com.kyzer.slicer.tr
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okio.BufferedSink
import okio.source
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.util.concurrent.TimeUnit

/** Toutes les demandes au serveur. Chaque fonction lève [ApiError] avec un message à afficher. */
class Api(val base: String, private val token: String) {
    private val root: HttpUrl = base.toHttpUrlOrNull() ?: throw ApiError(tr(R.string.wrong_server_address))

    suspend fun status() = call(request("printer/status").build(), quick) { readStatus(JSONObject(it)) }
    suspend fun presets() = get("presets", ::readPresets)
    suspend fun settings() = get("settings", ::readSettings)
    suspend fun saveSettings(changes: JSONObject) = send("PUT", "settings", changes, read = ::readSettings)
    /** Ce téléphone recevra les notifications. Renvoie faux si le serveur n'a pas la clé pour en envoyer. */
    suspend fun registerPhone(token: String): Boolean =
        send("POST", "devices", JSONObject().put("token", token)) { it.optBoolean("enabled") }

    suspend fun plugs() = get("plugs", ::readPlugs)
    suspend fun testPrinter() = send("POST", "settings/test", read = ::readTest)

    suspend fun trays(): Pair<Boolean, List<Tray>> = get("trays", ::readTrays)

    /** Relues à l'instant sur l'imprimante, pour suivre un changement de filament. */
    suspend fun followTrays(): List<Tray> =
        call(request("trays", query = mapOf("follow" to "true")).build()) { readTrays(JSONObject(it)).second }

    private fun readTrays(j: JSONObject): Pair<Boolean, List<Tray>> {
        val a = j.getJSONArray("trays")
        return j.optBoolean("live") to (0 until a.length()).map { readTray(a.getJSONObject(it)) }
    }

    suspend fun catalogue() = get("filaments", ::readCatalogue)

    /** Écrit dans l'imprimante, comme son propre écran. */
    suspend fun describeTray(tray: Int, brand: String, name: String, colour: String) {
        send("PUT", "trays/$tray/filament", JSONObject().put("brand", brand).put("name", name).put("colour", colour)) { }
    }

    suspend fun choosePreset(tray: Int, preset: String?) {
        send("PUT", "trays/$tray/preset", JSONObject().put("preset", preset ?: JSONObject.NULL)) { }
    }

    suspend fun modelTrays(model: String) = get("models/$model/trays", ::readModelTrays)

    /** Ce qui changera pour imprimer ce plateau dans une autre matière. */
    suspend fun conversion(model: String, material: String, firmness: String, plate: Int, process: String, orient: Boolean): Conversion {
        val query = mapOf("material" to material, "firmness" to firmness, "plate" to "$plate", "process" to process, "orient" to "$orient")
        return call(request("models/$model/conversion", query = query).build(), slow) { readConversion(JSONObject(it)) }
    }

    suspend fun upload(file: File, name: String, onProgress: (Int) -> Unit): Model {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("file", name, FileBody(file, onProgress)).build()
        return call(request("models").post(body).build(), slow) { readModel(JSONObject(it)) }
    }

    suspend fun slice(body: JSONObject) = send("POST", "jobs", body, read = ::readJob)
    suspend fun job(id: String) = get("jobs/$id", ::readJob)
    suspend fun launchAdvice(job: String) = get("jobs/$job/launch", ::readLaunch)

    suspend fun launch(job: String, timelapse: Boolean, level: Boolean) {
        send("POST", "jobs/$job/launch", JSONObject().put("timelapse", timelapse).put("level", level).put("confirm", true), slow) { }
    }

    /** Range la pièce sur l'imprimante, sans la lancer. */
    suspend fun store(job: String) = send("POST", "jobs/$job/upload", client = slow) { }

    /** Le modèle d'un G-code de l'imprimante et son plateau. */
    suspend fun original(name: String): Pair<Model, Int> =
        call(request("printer/files", listOf(name, "model")).build()) { JSONObject(it).let { j -> readModel(j.getJSONObject("model")) to j.getInt("plate_index") } }

    /** La fiche d'une pièce. La première fois, le serveur la mesure : une grosse pièce demande quelques secondes. */
    suspend fun fileDetails(name: String): ModelDetails = call(request("printer/files", listOf(name, "details")).build(), slow) { readDetails(JSONObject(it)) }

    /** Une photo mise par le créateur dans son 3MF, ou rien si elle est illisible. */
    suspend fun filePhoto(name: String, index: Int): Bitmap? = picture(request("printer/files", listOf(name, "photos", "$index")).build())

    /** Renvoie ceux que l'imprimante a gardés. */
    suspend fun deleteFiles(names: Collection<String>): List<String> =
        send("POST", "printer/files/delete", JSONObject().put("filenames", JSONArray(names)), slow) { j ->
            j.getJSONArray("kept").let { kept -> (0 until kept.length()).map(kept::getString) }
        }

    suspend fun storage() = get("storage", ::readStorage)

    suspend fun files() = call(request("printer/files").build()) { readFiles(JSONArray(it)) }
    suspend fun history() = call(request("printer/history").build()) { readHistory(JSONArray(it)) }
    suspend fun deleteFile(name: String) = call(request("printer/files", listOf(name)).delete().build()) { }

    suspend fun printFile(name: String, slots: Map<Int, Int>, plate: String, timelapse: Boolean, level: Boolean) {
        val map = JSONObject().apply { slots.forEach { (tool, tray) -> put(tool.toString(), tray) } }
        send(
            "POST", "printer/print",
            JSONObject().put("filename", name).put("slot_map", map).put("plate", plate)
                .put("timelapse", timelapse).put("level", level).put("confirm", true),
            slow,
        ) { }
    }

    /** Commande simple : pause, lumière, déplacement... */
    suspend fun command(path: String, body: JSONObject = JSONObject()) = send("POST", "printer/$path", body) { }

    /** L'image du modèle ; le serveur la dessine dans cette couleur si le fichier n'en a pas. */
    suspend fun modelPicture(model: String, plate: Int, colour: String): Bitmap? =
        picture(request("models/$model/preview", query = mapOf("plate" to "$plate", "colour" to colour)).build())
    suspend fun jobPicture(job: String): Bitmap? = picture(request("jobs/$job/thumbnail").build())

    suspend fun favourites() = call(request("favourites").build()) { readFavourites(JSONArray(it)) }

    /** Ajoute le modèle, ou le met à jour ; renvoie la liste à jour. */
    suspend fun addFavourite(key: String, url: String, title: String, picture: ByteArray?): List<Favourite> {
        val body = JSONObject().put("url", url).put("title", title)
        if (picture != null) body.put("image", Base64.encodeToString(picture, Base64.NO_WRAP))
        return call(request("favourites", listOf(key)).put(body.toString().toRequestBody(JSON)).build(), slow) { readFavourites(JSONArray(it)) }
    }

    suspend fun removeFavourite(key: String) = call(request("favourites", listOf(key)).delete().build()) { readFavourites(JSONArray(it)) }

    /** Range un favori, ou l'en sort si [folder] est null. */
    suspend fun moveFavourite(key: String, folder: String?): List<Favourite> {
        val body = JSONObject().put("folder", folder ?: JSONObject.NULL)
        return call(request("favourites", listOf(key, "folder")).put(body.toString().toRequestBody(JSON)).build()) { readFavourites(JSONArray(it)) }
    }

    suspend fun folders() = call(request("folders").build()) { readFolders(JSONArray(it)) }

    /** Renvoie le numéro du nouveau dossier, et tous les dossiers. */
    suspend fun addFolder(name: String): Pair<String, List<Folder>> =
        send("POST", "folders", JSONObject().put("name", name)) { it.getString("id") to readFolders(it.getJSONArray("folders")) }

    suspend fun renameFolder(id: String, name: String) =
        call(request("folders", listOf(id)).put(JSONObject().put("name", name).toString().toRequestBody(JSON)).build()) { readFolders(JSONArray(it)) }

    suspend fun removeFolder(id: String) = call(request("folders", listOf(id)).delete().build()) { readFolders(JSONArray(it)) }

    suspend fun favouritePicture(key: String) = bytes(request("favourites", listOf(key, "image")).build())

    /** L'image d'une pièce déjà sur l'imprimante. */
    suspend fun filePicture(name: String) = bytes(request("printer/files", listOf(name, "thumbnail")).build())

    private suspend fun bytes(request: Request): ByteArray = withContext(Dispatchers.IO) {
        guarded {
            http.newCall(request).execute().use { r ->
                if (!r.isSuccessful) throw error(r)
                r.body!!.bytes()
            }
        }
    }

    /** Une image absente n'est pas une erreur : on n'affiche simplement rien. */
    private suspend fun picture(request: Request): Bitmap? = withContext(Dispatchers.IO) {
        try {
            http.newCall(request).execute().use { r -> if (r.isSuccessful) r.body?.byteStream()?.let(BitmapFactory::decodeStream) else null }
        } catch (_: IOException) {
            null
        }
    }

    /** La pièce à voir en 3D : celle qu'on prépare, ou une qui est sur l'imprimante. */
    suspend fun modelShape(model: String, plate: Int, out: OutputStream) =
        download(request("models/$model/shape", query = mapOf("plate" to "$plate")).build(), out)

    suspend fun fileShape(name: String, out: OutputStream) = download(request("printer/files", listOf(name, "shape")).build(), out)

    suspend fun saveGcode(job: String, out: OutputStream) = download(request("jobs/$job/gcode").build(), out)

    /** Un G-code déjà sur l'imprimante, tranché ici ou ailleurs. */
    suspend fun saveFile(name: String, out: OutputStream) = download(request("printer/files", listOf(name, "gcode")).build(), out)

    suspend fun saveVideo(url: String, out: OutputStream) =
        download(request("printer/timelapse", query = mapOf("url" to url)).build(), out)

    private suspend fun download(request: Request, out: OutputStream) = withContext(Dispatchers.IO) {
        guarded {
            slow.newCall(request).execute().use { r ->
                if (!r.isSuccessful) throw error(r)
                val buffer = ByteArray(64 * 1024)
                r.body!!.byteStream().use { input ->
                    while (true) {
                        currentCoroutineContext().ensureActive()
                        val n = input.read(buffer)
                        if (n < 0) break
                        out.write(buffer, 0, n)
                    }
                }
            }
        }
    }

    /** Images de la caméra, jusqu'à ce que l'écran cesse de les regarder. */
    fun camera(): Flow<Bitmap> = flow {
        val call = live.newCall(request("camera/stream").build())
        try {
            guarded {
                call.execute().use { r ->
                    if (!r.isSuccessful) throw error(r)
                    val source = r.body!!.source()
                    while (true) {
                        currentCoroutineContext().ensureActive()
                        val size = nextFrameSize(source::readUtf8Line) ?: break
                        val bytes = source.readByteArray(size)
                        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.let { emit(it) }
                    }
                }
            }
            throw ApiError(tr(R.string.the_camera_cut_the_stream))
        } finally {
            // Quitter l'écran libère la caméra côté serveur.
            call.cancel()
        }
    }.flowOn(Dispatchers.IO)

    // ------------------------------------------------------------ Technique

    private fun request(path: String, after: List<String> = emptyList(), query: Map<String, String> = emptyMap()): Request.Builder {
        val url = root.newBuilder().addPathSegments("api/$path").apply {
            after.forEach { addPathSegment(it) }
            query.forEach { (k, v) -> addQueryParameter(k, v) }
        }.build()
        return Request.Builder().url(url).header("Authorization", "Bearer $token")
            // Le serveur répond dans cette langue, et y garde les notifications de ce téléphone.
            .header("Accept-Language", Language.current.code)
    }

    private suspend fun <T> get(path: String, read: (JSONObject) -> T): T = call(request(path).build()) { read(JSONObject(it)) }

    private suspend fun <T> send(method: String, path: String, body: JSONObject = JSONObject(), client: OkHttpClient = http, read: (JSONObject) -> T): T =
        call(request(path).method(method, body.toString().toRequestBody(JSON)).build(), client) { read(JSONObject(it.ifBlank { "{}" })) }

    /** La réponse est lue ici : si elle est inattendue, l'appli affiche un message au lieu de planter. */
    private suspend fun <T> call(request: Request, client: OkHttpClient = http, read: (String) -> T): T = withContext(Dispatchers.IO) {
        guarded {
            client.newCall(request).execute().use { r ->
                if (!r.isSuccessful) throw error(r)
                read(r.body?.string().orEmpty())
            }
        }
    }

    private inline fun <T> guarded(block: () -> T): T = try {
        block()
    } catch (e: IOException) {
        throw ApiError(tr(R.string.server_unreachable_check_the_wi_fi_and_the))
    } catch (e: JSONException) {
        throw ApiError(tr(R.string.unexpected_answer_from_the_server_is_it_up))
    }

    private fun error(r: Response): ApiError {
        val j = try { JSONObject(r.body?.string().orEmpty()) } catch (_: JSONException) { JSONObject() }
        val fallback = if (r.code == 422) tr(R.string.value_refused_by_the_server) else tr(R.string.server_error, r.code)
        return ApiError(
            j.optString("error").ifEmpty { fallback }, r.code, j.optString("nozzle_wanted").ifEmpty { null }, j.optBoolean("leveling_needed"),
        )
    }

    private class FileBody(private val file: File, private val onProgress: (Int) -> Unit) : RequestBody() {
        override fun contentType() = "application/octet-stream".toMediaType()
        override fun contentLength() = file.length()
        override fun writeTo(sink: BufferedSink) {
            val total = file.length().coerceAtLeast(1)
            var sent = 0L
            file.source().use { source ->
                while (true) {
                    val n = source.read(sink.buffer, 64 * 1024)
                    if (n < 0) break
                    sent += n
                    sink.emitCompleteSegments()
                    onProgress((sent * 100 / total).toInt())
                }
            }
        }
    }

    companion object {
        private val JSON = "application/json".toMediaType()
        private val http = OkHttpClient.Builder().connectTimeout(5, TimeUnit.SECONDS).readTimeout(25, TimeUnit.SECONDS).build()

        /** Envoi du G-code à l'imprimante, puis attente de son démarrage. */
        private val slow = http.newBuilder().readTimeout(3, TimeUnit.MINUTES).writeTimeout(1, TimeUnit.MINUTES).build()

        /** L'état, demandé sans cesse : le serveur l'a sous la main, une réponse lente est une réponse perdue. */
        private val quick = http.newBuilder().callTimeout(8, TimeUnit.SECONDS).build()
        private val live = http.newBuilder().readTimeout(20, TimeUnit.SECONDS).build()

        /** « 192.168.1.10 » suffit : on complète avec http:// et le port 8480. */
        fun normalise(typed: String): String? {
            val text = typed.trim().trimEnd('/')
            if (text.isEmpty()) return null
            val scheme = Regex("^https?://").find(text)?.value
            val url = ((scheme ?: "http://") + text.removePrefix(scheme.orEmpty())).toHttpUrlOrNull() ?: return null
            val hasPort = Regex(":\\d+$").containsMatchIn(text.removePrefix(scheme.orEmpty()).substringBefore('/'))
            return (if (scheme == null && !hasPort) url.newBuilder().port(8480).build() else url).toString().trimEnd('/')
        }

        /** Avance jusqu'à la prochaine image et donne sa taille en octets. */
        fun nextFrameSize(readLine: () -> String?): Long? {
            var size: Long? = null
            while (true) {
                val line = readLine() ?: return null
                if (line.startsWith("Content-Length:", ignoreCase = true)) size = line.substringAfter(':').trim().toLongOrNull()
                if (line.isEmpty() && size != null) return size
            }
        }
    }
}
