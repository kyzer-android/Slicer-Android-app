package com.kyzer.slicer

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit

/** Ce qui habille la tuile d'un site ; null tant que l'image n'a pas été reçue. */
data class SiteArt(val banner: Bitmap? = null, val icon: Bitmap? = null)

/**
 * L'image d'aperçu et l'icône que les sites publient eux-mêmes, gardées sur le téléphone.
 *
 * Rien n'est bloquant : sans elles, la tuile garde l'image et la lettre fournies avec l'appli.
 */
class SitePictures(private val folder: File) {
    private val http = OkHttpClient.Builder().connectTimeout(10, TimeUnit.SECONDS).readTimeout(20, TimeUnit.SECONDS)
        .followSslRedirects(false).build()

    private fun banner(site: Site) = File(folder, "${site.name}-fond")

    private fun icon(site: Site) = File(folder, "${site.name}-icone")

    /** Ce qui est déjà sur le téléphone. */
    suspend fun stored(site: Site): SiteArt = withContext(Dispatchers.IO) {
        SiteArt(read(banner(site), BANNER_WIDTH), read(icon(site), ICON_WIDTH))
    }

    /** Redemande ce qui manque ou date de plus d'une semaine. Un échec laisse ce qu'on avait. */
    suspend fun refresh(site: Site): SiteArt = withContext(Dispatchers.IO) {
        if (old(banner(site))) keep(banner(site), listOf(site.banner))
        if (old(icon(site))) keep(icon(site), iconAddresses(site.iconPage))
        SiteArt(read(banner(site), BANNER_WIDTH), read(icon(site), ICON_WIDTH))
    }

    /** L'icône donnée par le navigateur intégré, pour un site qui la refuse à l'appli. Renvoie vrai si elle est gardée. */
    suspend fun received(site: Site, picture: Bitmap): Boolean = withContext(Dispatchers.IO) {
        val known = read(icon(site), ICON_WIDTH)
        if (known != null && known.width >= picture.width) return@withContext false
        val bytes = ByteArrayOutputStream().also { picture.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
        write(icon(site), bytes)
    }

    private fun old(file: File) = System.currentTimeMillis() - file.lastModified() > WEEK

    /** Garde la première adresse qui donne vraiment une image. */
    private fun keep(file: File, addresses: List<String>) {
        for (address in addresses) {
            val bytes = download(address, MAX_PICTURE)?.first ?: continue
            // Une image coupée en route s'afficherait à moitié.
            if (bytes.size < MAX_PICTURE && size(bytes) != null && write(file, bytes)) return
        }
    }

    private fun iconAddresses(page: String): List<String> {
        val (bytes, address) = download(page, MAX_PAGE) ?: return listOfNotNull(page.toHttpUrlOrNull()?.resolve("/favicon.ico")?.toString())
        val links = iconLinks(bytes.decodeToString()).flatMap(::withOriginal)
        return (links + "/favicon.ico").mapNotNull { address.resolve(it)?.toString() }.distinct()
    }

    /** Le contenu et l'adresse finale, ou null si le site refuse. Une page trop longue est coupée : ses icônes sont au début. */
    private fun download(address: String, limit: Long): Pair<ByteArray, HttpUrl>? {
        val target = address.toHttpUrlOrNull()?.takeIf { it.isHttps } ?: return null
        return try {
            http.newCall(Request.Builder().url(target).header("User-Agent", AGENT).build()).execute().use { r ->
                val body = r.body
                if (!r.isSuccessful || body == null) return null
                val source = body.source()
                source.request(limit)
                source.buffer.readByteArray(minOf(source.buffer.size, limit)) to r.request.url
            }
        } catch (_: IOException) {
            null
        }
    }

    private fun write(file: File, bytes: ByteArray): Boolean = try {
        folder.mkdirs()
        val temporary = File.createTempFile("image", null, folder)
        temporary.writeBytes(bytes)
        temporary.renameTo(file)
    } catch (_: IOException) {
        false
    }

    private fun size(bytes: ByteArray): Int? {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        return bounds.outWidth.takeIf { it > 0 }
    }

    /** Une image réduite au besoin pendant la lecture, pour ne pas encombrer la mémoire. */
    private fun read(file: File, width: Int): Bitmap? {
        val bytes = try {
            file.readBytes()
        } catch (_: IOException) {
            return null
        }
        val real = size(bytes) ?: return null
        var step = 1
        while (real / (step * 2) >= width) step *= 2
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = step })
    }

    private companion object {
        const val WEEK = 7 * 24 * 3600 * 1000L
        const val MAX_PICTURE = 8L * 1024 * 1024
        const val MAX_PAGE = 512L * 1024
        const val BANNER_WIDTH = 1000
        const val ICON_WIDTH = 192
        const val AGENT = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) MonElegoo"
    }
}

/** Les icônes déclarées par une page, la plus grande d'abord. Le SVG est laissé de côté : Android ne sait pas l'afficher seul. */
fun iconLinks(html: String): List<String> {
    fun attribute(tag: String, name: String) =
        Regex("\\s$name\\s*=\\s*(\"([^\"]*)\"|'([^']*)'|([^\\s>]+))", RegexOption.IGNORE_CASE).find(tag)
            ?.groupValues?.drop(2)?.firstOrNull { it.isNotEmpty() }.orEmpty().replace("&amp;", "&")
    return Regex("<link\\b[^>]*>", RegexOption.IGNORE_CASE).findAll(html).map { it.value }.mapNotNull { tag ->
        val kinds = attribute(tag, "rel").lowercase().split(' ')
        val href = attribute(tag, "href")
        val vector = "svg" in attribute(tag, "type") || href.substringBefore('?').endsWith(".svg", ignoreCase = true)
        if (href.isEmpty() || vector || kinds.none { it == "icon" || it.startsWith("apple-touch-icon") }) return@mapNotNull null
        val declared = Regex("(\\d+)x\\d+").findAll(attribute(tag, "sizes")).maxOfOrNull { it.groupValues[1].toInt() }
        href to (declared ?: if (kinds.any { it.startsWith("apple") }) 180 else 32)
    }.sortedByDescending { it.second }.map { it.first }.toList()
}

/** Les boutiques Shopify, comme celle d'Elegoo, annoncent une icône de 32 pixels ; sans les dimensions, on reçoit l'original. */
fun withOriginal(address: String): List<String> {
    if ("/cdn/shop/" !in address || '?' !in address) return listOf(address)
    val kept = address.substringAfter('?').split('&').filterNot { it.substringBefore('=') in setOf("width", "height", "crop") }
    return listOf(address.substringBefore('?') + if (kept.isEmpty()) "" else kept.joinToString("&", "?"), address)
}
