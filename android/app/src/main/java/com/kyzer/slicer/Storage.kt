package com.kyzer.slicer

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import com.kyzer.slicer.net.ApiError
import com.kyzer.slicer.net.FileSort
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.io.OutputStream

/** Adresse et jeton du serveur, la langue et l'affichage choisi pour les favoris et les fichiers, gardés dans l'espace privé de l'appli (jamais sauvegardé ailleurs). */
class Prefs(context: Context) {
    private val prefs = context.getSharedPreferences("serveur", Context.MODE_PRIVATE)
    var server: String
        get() = prefs.getString("adresse", "").orEmpty()
        set(value) = prefs.edit().putString("adresse", value).apply()
    var token: String
        get() = prefs.getString("jeton", "").orEmpty()
        set(value) = prefs.edit().putString("jeton", value).apply()
    /** « fr », « en », ou vide pour suivre le téléphone. */
    var language: String
        get() = prefs.getString("langue", "") ?: ""
        set(value) = prefs.edit().putString("langue", value).apply()
    var favouritesGrid: Boolean
        get() = prefs.getBoolean("favoris-grille", false)
        set(value) = prefs.edit().putBoolean("favoris-grille", value).apply()
    var filesGrid: Boolean
        get() = prefs.getBoolean("fichiers-grille", true)
        set(value) = prefs.edit().putBoolean("fichiers-grille", value).apply()
    var fileSort: FileSort
        get() = FileSort.entries.firstOrNull { it.name == prefs.getString("fichiers-tri", "") } ?: FileSort.Recent
        set(value) = prefs.edit().putString("fichiers-tri", value.name).apply()
}

/** L'adresse donnée par une autre appli ne s'ouvre pas. [name] est le nom du fichier, s'il est connu. */
class Unopened(val name: String, val error: ApiError) : Exception(error.message)

/** Copie un fichier partagé dans le cache, avec un nom dont l'extension est sûre. */
suspend fun importFile(context: Context, uri: Uri): Pair<File, String> = withContext(Dispatchers.IO) {
    var name = uri.lastPathSegment ?: "piece"
    // La raison d'Android et l'appli d'origine : sans elles, on ne peut rien chercher.
    fun unopened(text: Int, e: Exception) =
        Unopened(name.substringAfterLast('/'), ApiError("${tr(text)} (${uri.authority ?: uri.scheme} : ${(e.message ?: e.javaClass.simpleName).take(300)})"))
    try {
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { if (it.moveToFirst()) it.getString(0) else null }?.let { name = it }
        val file = File(context.cacheDir, "modele")
        val input = context.contentResolver.openInputStream(uri) ?: throw FileNotFoundException()
        input.use { source -> file.outputStream().use(source::copyTo) }
        val head = file.inputStream().use { stream -> ByteArray(2).also { stream.read(it) } }
        file to modelName(name, head)
    } catch (e: IOException) {
        throw unopened(R.string.cant_read_this_file, e)
    } catch (e: SecurityException) {
        throw unopened(R.string.android_refuses_access_to_this_file_open_it, e)
    } catch (e: RuntimeException) {
        throw unopened(R.string.cant_read_this_file, e) // une erreur de l'autre appli arrive telle quelle ici
    }
}

private val Unreadable = listOf(".step", ".stp", ".obj", ".f3d", ".scad", ".rar", ".7z", ".pdf")

/** Un 3MF est une archive zip : ses deux premiers octets sont « PK ». */
fun modelName(name: String, head: ByteArray): String {
    val zip = head.contentEquals("PK".toByteArray())
    val clean = name.substringAfterLast('/')
    return when {
        clean.endsWith(".3mf", ignoreCase = true) || clean.endsWith(".stl", ignoreCase = true) -> clean
        Unreadable.any { clean.endsWith(it, ignoreCase = true) } ->
            throw ApiError(tr(R.string.the_format_isnt_supported_choose_the_3mf_or, clean.substringAfterLast('.').lowercase()))
        clean.endsWith(".gcode", ignoreCase = true) -> throw ApiError(tr(R.string.this_is_g_code_that_is_already_sliced_you))
        zip -> "$clean.3mf"
        else -> "$clean.stl"
    }
}

/** Une vidéo déjà regardée est gardée : on la relit même quand l'imprimante travaille et ne les donne plus. */
suspend fun video(context: Context, url: String, download: suspend (OutputStream) -> Unit): File = withContext(Dispatchers.IO) {
    val folder = File(context.cacheDir, "videos")
    val file = File(folder, fingerprint(url) + ".mp4")
    if (file.exists()) return@withContext file.also { it.setLastModified(System.currentTimeMillis()) }
    val temporary = File(folder, "en-cours")
    try {
        folder.mkdirs()
        temporary.outputStream().use { download(it) }
        if (!temporary.renameTo(file)) throw IOException(tr(R.string.renaming_failed))
    } catch (_: IOException) {
        temporary.delete()
        throw ApiError(tr(R.string.cant_keep_the_video_on_the_phone_check_the))
    }
    folder.listFiles().orEmpty().sortedByDescending { it.lastModified() }.drop(KEPT_VIDEOS).forEach { it.delete() }
    file
}

private const val KEPT_VIDEOS = 10

/** Le dossier de l'appli dans Téléchargements et dans Films. */
const val APP_FOLDER = "Mon Elegoo"

/** Écrit un fichier dans Téléchargements ou Films. En cas d'échec, rien ne reste derrière. */
suspend fun save(context: Context, name: String, mime: String, video: Boolean, write: suspend (OutputStream) -> Unit): Uri = withContext(Dispatchers.IO) {
    val collection = if (video) MediaStore.Video.Media.EXTERNAL_CONTENT_URI else MediaStore.Downloads.EXTERNAL_CONTENT_URI
    val folder = if (video) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_DOWNLOADS
    val values = ContentValues().apply {
        put(MediaStore.MediaColumns.DISPLAY_NAME, name)
        put(MediaStore.MediaColumns.MIME_TYPE, mime)
        put(MediaStore.MediaColumns.RELATIVE_PATH, "$folder/$APP_FOLDER")
        put(MediaStore.MediaColumns.IS_PENDING, 1)
    }
    val resolver = context.contentResolver
    val uri = resolver.insert(collection, values) ?: throw ApiError(tr(R.string.cant_save_to_the_phone))
    try {
        val out = resolver.openOutputStream(uri) ?: throw ApiError(tr(R.string.cant_save_to_the_phone))
        out.use { write(it) }
        resolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
        uri
    } catch (e: Exception) {
        resolver.delete(uri, null, null)
        throw if (e is IOException) ApiError(tr(R.string.cant_save_to_the_phone)) else e
    }
}
