package com.kyzer.slicer

import androidx.annotation.DrawableRes
import androidx.annotation.StringRes
import com.kyzer.slicer.net.ApiError
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.net.URLDecoder
import java.util.zip.ZipFile

/** Les sites de modèles ouverts dans l'appli. C'est l'utilisateur qui y navigue : rien n'y est automatisé. */
enum class Site(val label: String, val home: String, @StringRes private val about: Int, @DrawableRes val picture: Int, @DrawableRes val logo: Int) {
    MakerWorld("MakerWorld", "https://makerworld.com/", R.string.the_bambu_lab_community, R.drawable.site_makerworld, R.drawable.logo_makerworld),

    /** Le site de modèles d'Elegoo, dont il porte le logo. */
    Nexprint("Nexprint", "https://www.nexprint.com/", R.string.the_elegoo_community, R.drawable.site_nexprint, R.drawable.logo_elegoo);

    val detail get() = tr(about)
}

/** Le premier lien vers un de ces sites dans un texte partagé, comme « Regarde : https://makerworld.com/… ». */
fun sharedLink(text: String): String? = Regex("https?://[^\\s<>\"«»]+", RegexOption.IGNORE_CASE).findAll(text)
    .map { "https://" + it.value.substringAfter("://").trimEnd('.', ',', ';', ':', '!', '?', ')', ']', '\'', '’', '…') }
    .firstOrNull { siteOf(it) != null }

/** Ce que l'appli fait d'un lien touché dans un site. */
sealed interface Link {
    /** Une page : le navigateur intégré la suit. */
    data object Page : Link

    /** « Ouvrir dans un slicer » : le lien donne le fichier, autant le prendre. */
    data class Model(val url: String) : Link

    /** « Ouvrir dans Bambu Handy » : retenu ici, l'imprimante n'étant pas une Bambu. */
    data class Handy(val format: String) : Link

    /** Une autre appli (messagerie, boutique...) : on ne quitte pas le site pour elle. */
    data object Other : Link
}

private const val HANDY = "bbl.intl.bambulab.com"
private val Slicers = listOf("bambustudio", "elegooslicer", "orcaslicer", "prusaslicer", "cura")

fun follow(url: String): Link {
    val scheme = url.substringBefore(':', "").lowercase()
    return when {
        HANDY in url -> Link.Handy(masked(url))
        scheme == "https" || scheme == "http" || scheme == "about" || scheme == "blob" || scheme == "data" -> Link.Page
        scheme == "bambustudioopen" -> model(decode(url.substringAfter("://")), url)
        scheme in Slicers -> model(decode(url.substringAfter("file=", "").substringBefore('&')), url)
        "bambu" in scheme || (scheme == "intent" && "scheme=bambu" in url) -> Link.Handy(masked(url))
        else -> Link.Other
    }
}

private fun model(file: String, link: String): Link = if (file.startsWith("https://")) Link.Model(file) else Link.Handy(masked(link))

private fun decode(text: String): String = try {
    URLDecoder.decode(text.replace("+", "%2B"), "UTF-8")
} catch (_: IllegalArgumentException) {
    text
}

/**
 * La forme d'un lien, sans ce qui pourrait identifier le compte : on garde les noms, les numéros courts
 * et l'appli visée ; tout le reste devient « … ».
 */
fun masked(url: String): String {
    val number = Regex("(\\d{1,12})(-.*)?")
    val path = url.substringBefore('#').substringBefore('?').split('/').joinToString("/") { part ->
        when {
            number.matches(part) -> number.replace(part) { it.groupValues[1] }
            part.length > 24 && '.' !in part -> "…"
            else -> part
        }
    }
    val query = url.substringBefore('#').substringAfter('?', "").split('&').filter { it.isNotEmpty() }.joinToString("&") { pair ->
        val value = pair.substringAfter('=', "")
        pair.substringBefore('=') + if (value.isEmpty()) "" else "=" + if (Regex("\\d{1,12}").matches(value)) value else "…"
    }
    val app = url.substringAfter("#Intent;", "").split(';').filter { it.startsWith("scheme=") || it.startsWith("package=") }.joinToString(";")
    return path + (if (query.isEmpty()) "" else "?$query") + if (app.isEmpty()) "" else "#Intent;$app"
}

/** Ce qu'un navigateur dit de la page d'origine : elle entière sur le même site, seulement le site ailleurs. */
fun referer(page: String, target: String): String? {
    if (!page.startsWith("https://")) return null
    fun origin(url: String) = url.split('/').take(3).joinToString("/")
    return if (origin(page) == origin(target)) page.substringBefore('#') else origin(page) + "/"
}

/** Le nom annoncé par le site, sinon celui qui termine l'adresse. */
fun downloadName(disposition: String?, url: String): String {
    val header = disposition.orEmpty()
    val encoded = Regex("filename\\*\\s*=\\s*[\\w-]*''([^;]+)", RegexOption.IGNORE_CASE).find(header)?.groupValues?.get(1)?.let { decode(it.trim().trim('"')) }
    val plain = Regex("filename\\s*=\\s*(\"([^\"]*)\"|[^;]+)", RegexOption.IGNORE_CASE).find(header)
        ?.let { it.groupValues[2].ifEmpty { it.groupValues[1] } }?.trim()?.let(::decode)
    val last = decode(url.substringBefore('?').substringBefore('#').trimEnd('/').substringAfterLast('/'))
    return safeName(encoded ?: plain ?: last)
}

/** Un nom de fichier sans chemin ni caractère gênant. */
fun safeName(name: String): String =
    name.replace('\\', '/').substringAfterLast('/').replace(Regex("[\\x00-\\x1f:*?\"<>|]"), "_").trim().trim('.').takeLast(120).ifEmpty { "modele" }

// ---------------------------------------------------------------- Archives

/** Une archive qui contient plusieurs modèles : l'utilisateur choisit lequel ouvrir. */
data class Archive(val file: File, val models: List<String>)

private val Readable = listOf(".3mf", ".stl")

/**
 * Les modèles d'un ZIP, ou null si le fichier est lui-même un modèle.
 *
 * Un 3MF est aussi un ZIP : c'est la pièce qu'il contient, dans « 3D/ », qui le distingue.
 */
fun modelsIn(file: File): List<String>? {
    val zip = try {
        ZipFile(file)
    } catch (_: IOException) {
        return null
    }
    zip.use {
        val names = it.entries().asSequence().filterNot { entry -> entry.isDirectory }.map { entry -> entry.name }.toList()
        if (names.any { name -> name.endsWith(".model", ignoreCase = true) }) return null
        return names.filter { name -> Readable.any { end -> name.endsWith(end, ignoreCase = true) } && !name.startsWith("__MACOSX") }
            .sortedWith(compareBy({ name -> !name.endsWith(".3mf", ignoreCase = true) }, String::lowercase))
    }
}

/** Sort un modèle d'une archive, sous un nom sans chemin. */
fun extract(archive: File, model: String, folder: File, limit: Long = MAX_MODEL): File {
    folder.mkdirs()
    val out = File(folder, safeName(model))
    try {
        ZipFile(archive).use { zip ->
            val entry = zip.getEntry(model) ?: throw ApiError(tr(R.string.this_model_is_no_longer_in_the_archive))
            zip.getInputStream(entry).use { input -> out.outputStream().use { copyLimited(input::read, it, limit) } }
        }
    } catch (_: IOException) {
        out.delete()
        throw ApiError(tr(R.string.cant_read_this_archive))
    }
    return out
}

/** La limite du serveur : inutile de remplir le téléphone au-delà. */
const val MAX_MODEL = 300L * 1024 * 1024

/** Copie sans jamais dépasser [limit]. [onProgress] reçoit le nombre d'octets copiés. */
fun copyLimited(read: (ByteArray) -> Int, out: OutputStream, limit: Long, onProgress: (Long) -> Unit = {}) {
    val buffer = ByteArray(64 * 1024)
    var total = 0L
    while (true) {
        val n = read(buffer)
        if (n < 0) return
        total += n
        if (total > limit) throw ApiError(tr(R.string.this_model_is_too_big_300_mb_maximum))
        out.write(buffer, 0, n)
        onProgress(total)
    }
}
