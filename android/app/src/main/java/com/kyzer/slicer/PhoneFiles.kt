package com.kyzer.slicer

import android.content.Context
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

/** Un STL, un 3MF ou un ZIP qui en contient, trouvé sur le téléphone. */
data class PhoneFile(val file: File, val modified: Long, val size: Long) {
    val kind get() = file.extension.uppercase()
    val folder get() = file.parentFile?.name.orEmpty()
}

/**
 * Les modèles rangés n'importe où sur le téléphone.
 *
 * Android ne sait trier que par type de fichier, et le 3MF n'en a pas : la liste
 * se fait donc par extension, ce qui demande l'accès à tous les fichiers.
 */
object PhoneFiles {
    /** Cette autorisation n'existe que depuis Android 11 ; avant, on garde le sélecteur du téléphone. */
    val supported get() = Build.VERSION.SDK_INT >= 30

    fun allowed() = Build.VERSION.SDK_INT >= 30 && Environment.isExternalStorageManager()

    suspend fun list(context: Context): List<PhoneFile> = withContext(Dispatchers.IO) {
        val path = MediaStore.MediaColumns.DATA
        val name = MediaStore.MediaColumns.DISPLAY_NAME
        val paths = mutableListOf<String>()
        context.contentResolver.query(
            MediaStore.Files.getContentUri("external"), arrayOf(path),
            "$name LIKE ? OR $name LIKE ? OR $name LIKE ?", arrayOf("%.stl", "%.3mf", "%.zip"), null,
        )?.use { while (it.moveToNext()) it.getString(0)?.let(paths::add) }
        phoneModels(paths.map(::File))
    }

    /** Un fichier partagé dont l'adresse ne s'ouvre pas : celui de ce chemin, sinon tous ceux de ce nom. */
    suspend fun find(context: Context, shared: String, name: String): List<PhoneFile> {
        if (!allowed()) return emptyList()
        @Suppress("DEPRECATION") val root = Environment.getExternalStorageDirectory().path
        val exact = withContext(Dispatchers.IO) { phonePath(shared, root)?.let { phoneModels(listOf(File(it))) } }
        return exact?.ifEmpty { null } ?: list(context).filter { it.file.name.equals(name, ignoreCase = true) }
    }
}

/** Le vrai chemin, que beaucoup d'applis laissent dans l'adresse qu'elles donnent. Jamais en dehors du stockage partagé. */
fun phonePath(shared: String, root: String): String? {
    val path = when {
        "/storage/" in shared -> "/storage/" + shared.substringAfter("/storage/")
        "primary:" in shared -> "$root/" + shared.substringAfterLast("primary:")
        else -> return null
    }
    return path.takeIf { ".." !in it.split('/') }
}

/** Les plus récents d'abord. Un ZIP n'est gardé que s'il contient un modèle. */
fun phoneModels(files: List<File>): List<PhoneFile> = files.distinct()
    .filter { it.isFile && !it.name.startsWith(".") && (it.extension.lowercase() in listOf("stl", "3mf") || holdsModel(it)) }
    .map { PhoneFile(it, it.lastModified(), it.length()) }
    .sortedByDescending { it.modified }

private fun holdsModel(file: File): Boolean = file.extension.lowercase() == "zip" && try {
    // Null : l'archive est elle-même un 3MF, renommé par un navigateur.
    file.inputStream().use { it.read() == 'P'.code } && modelsIn(file)?.isNotEmpty() != false
} catch (_: Exception) {
    false // archive abîmée ou illisible
}
