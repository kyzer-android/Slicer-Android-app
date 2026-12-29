package com.kyzer.slicer

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import com.kyzer.slicer.net.ApiError
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.io.OutputStream

/** Adresse et jeton du serveur, et l'affichage choisi pour les favoris, gardés dans l'espace privé de l'appli (jamais sauvegardé ailleurs). */
class Prefs(context: Context) {
    private val prefs = context.getSharedPreferences("serveur", Context.MODE_PRIVATE)
    var server: String
        get() = prefs.getString("adresse", "").orEmpty()
        set(value) = prefs.edit().putString("adresse", value).apply()
    var token: String
        get() = prefs.getString("jeton", "").orEmpty()
        set(value) = prefs.edit().putString("jeton", value).apply()
    var favouritesGrid: Boolean
        get() = prefs.getBoolean("favoris-grille", false)
        set(value) = prefs.edit().putBoolean("favoris-grille", value).apply()
}

/** Copie un fichier partagé dans le cache, avec un nom dont l'extension est sûre. */
suspend fun importFile(context: Context, uri: Uri): Pair<File, String> = withContext(Dispatchers.IO) {
    try {
        val name = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: uri.lastPathSegment ?: "piece"
        val file = File(context.cacheDir, "modele")
        val input = context.contentResolver.openInputStream(uri) ?: throw ApiError("Impossible d'ouvrir ce fichier")
        input.use { source -> file.outputStream().use(source::copyTo) }
        val head = file.inputStream().use { stream -> ByteArray(2).also { stream.read(it) } }
        file to modelName(name, head)
    } catch (_: IOException) {
        throw ApiError("Impossible de lire ce fichier")
    } catch (_: SecurityException) {
        throw ApiError("Android refuse l'accès à ce fichier. Ouvre-le depuis l'appli.")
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
            throw ApiError("Le format .${clean.substringAfterLast('.').lowercase()} n'est pas pris en charge. Choisis le 3MF ou le STL.")
        clean.endsWith(".gcode", ignoreCase = true) -> throw ApiError("C'est un G-code déjà tranché. Il faut le STL ou le 3MF du modèle.")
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
        if (!temporary.renameTo(file)) throw IOException("Renommage impossible")
    } catch (_: IOException) {
        temporary.delete()
        throw ApiError("Impossible de garder la vidéo sur le téléphone. Vérifie la place libre.")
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
    val uri = resolver.insert(collection, values) ?: throw ApiError("Impossible d'enregistrer sur le téléphone")
    try {
        val out = resolver.openOutputStream(uri) ?: throw ApiError("Impossible d'enregistrer sur le téléphone")
        out.use { write(it) }
        resolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
        uri
    } catch (e: Exception) {
        resolver.delete(uri, null, null)
        throw if (e is IOException) ApiError("Impossible d'enregistrer sur le téléphone") else e
    }
}
