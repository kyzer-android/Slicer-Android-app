package com.kyzer.slicer

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.LruCache
import com.kyzer.slicer.net.Api
import com.kyzer.slicer.net.ApiError
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.security.MessageDigest

/**
 * Des images demandées une seule fois, puis gardées sur le téléphone : celles des pièces de l'imprimante, ou des favoris.
 *
 * Un fichier remplacé garde son nom mais change de date de création : c'est elle qui fait redemander l'image.
 */
class Pieces(private val folder: File, private val ask: suspend (Api, String) -> ByteArray = { api, name -> api.filePicture(name) }) {
    private val memory = object : LruCache<String, Bitmap>(24 * 1024) {
        override fun sizeOf(key: String, value: Bitmap): Int = (value.byteCount / 1024).coerceAtLeast(1)
    }

    /** Fichiers dont l'imprimante a dit ne pas avoir d'image : inutile de redemander avant le prochain lancement. */
    private val absent = HashSet<String>()

    /** L'imprimante répond à une demande à la fois. */
    private val turn = Mutex()

    /** L'image si elle est déjà en mémoire, pour l'afficher sans attendre. */
    fun ready(name: String): Bitmap? = memory.get(name)

    /** [created] : date du fichier si elle est connue. Lève [ApiError] si l'imprimante ne répond pas. */
    suspend fun get(api: Api, name: String, created: Long?): Bitmap? = turn.withLock {
        withContext(Dispatchers.IO) {
            val stored = storedFor(folder, name)
            if (stored != null && isCurrent(stored, name, created)) {
                return@withContext memory.get(name) ?: read(stored.readBytes())?.also { memory.put(name, it) }
            }
            val asked = fileName(name, created)
            if (asked in absent) return@withContext null
            val bytes = try {
                ask(api, name)
            } catch (e: ApiError) {
                if (e.code != 404) throw e
                absent += asked
                return@withContext null
            }
            val picture = read(bytes)
            if (picture == null) {
                absent += asked
                return@withContext null
            }
            keep(asked, stored, bytes)
            memory.put(name, picture)
            picture
        }
    }

    /** Un fichier vient d'être envoyé sous ce nom : l'image gardée est peut-être celle d'une autre pièce. */
    suspend fun forget(name: String) = turn.withLock {
        withContext(Dispatchers.IO) {
            memory.remove(name)
            absent.removeAll { it.startsWith(fingerprint(name)) }
            storedFor(folder, name)?.delete()
            Unit
        }
    }

    private fun read(bytes: ByteArray): Bitmap? = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)

    /** Un téléphone plein n'empêche pas d'afficher l'image : elle sera simplement redemandée. */
    private fun keep(asked: String, old: File?, bytes: ByteArray) {
        try {
            folder.mkdirs()
            val temporary = File(folder, "en-cours")
            temporary.writeBytes(bytes)
            old?.delete()
            temporary.renameTo(File(folder, asked))
        } catch (_: IOException) {
            File(folder, asked).delete()
        }
    }

    companion object {
        fun fileName(name: String, created: Long?) = "${fingerprint(name)}-${created ?: 0}"

        fun storedFor(folder: File, name: String): File? {
            val start = fingerprint(name) + "-"
            return folder.listFiles()?.firstOrNull { it.name.startsWith(start) }
        }

        /** Sans date connue (historique, impression en cours), l'image déjà gardée convient. */
        fun isCurrent(stored: File, name: String, created: Long?) = created == null || stored.name == fileName(name, created)
    }
}

/** Un nom de fichier sûr, tiré d'un texte quelconque. */
fun fingerprint(text: String): String =
    MessageDigest.getInstance("SHA-256").digest(text.toByteArray()).take(16).joinToString("") { "%02x".format(it) }
