package com.kyzer.slicer

import android.util.Base64
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import com.kyzer.slicer.net.ApiError
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.util.UUID
import java.util.concurrent.TimeUnit

/** Les modèles récupérés sur un site ; seul le dernier est gardé. */
class SiteDownloads(private val folder: File) {
    private val http = OkHttpClient.Builder().connectTimeout(15, TimeUnit.SECONDS).readTimeout(60, TimeUnit.SECONDS)
        .followRedirects(false).followSslRedirects(false).build()

    private fun fresh(): File = folder.apply {
        deleteRecursively()
        mkdirs()
    }

    /**
     * Récupère le fichier que le site vient de proposer, comme l'aurait fait le navigateur.
     *
     * Les redirections sont suivies une à une : chaque adresse ne reçoit que ses propres cookies.
     */
    suspend fun fetch(url: String, agent: String, page: String?, announced: String?, onProgress: (Int?) -> Unit): File = withContext(Dispatchers.IO) {
        val scope = currentCoroutineContext()
        var address = url
        try {
            repeat(MAX_REDIRECTS) {
                val target = address.toHttpUrlOrNull()?.takeIf { it.isHttps } ?: throw ApiError("Adresse de téléchargement refusée")
                val request = Request.Builder().url(target).header("User-Agent", agent)
                CookieManager.getInstance().getCookie(address)?.let { request.header("Cookie", it) }
                page?.let { referer(it, address) }?.let { request.header("Referer", it) }
                http.newCall(request.build()).execute().use { r ->
                    if (r.isRedirect) {
                        address = r.header("Location")?.let(target::resolve)?.toString() ?: throw ApiError("Le site n'a pas donné le fichier")
                        return@repeat
                    }
                    if (!r.isSuccessful) throw ApiError("Le site a refusé le téléchargement (erreur ${r.code})")
                    val body = r.body ?: throw ApiError("Le site n'a pas donné le fichier")
                    if (body.contentType()?.subtype == "html") throw ApiError("Le site a renvoyé une page au lieu du fichier. Vérifie que tu es connecté.")
                    val file = File(fresh(), downloadName(r.header("Content-Disposition") ?: announced, address))
                    val size = body.contentLength()
                    body.byteStream().use { input ->
                        file.outputStream().use { out ->
                            copyLimited({ scope.ensureActive(); input.read(it) }, out, MAX_MODEL) { done ->
                                onProgress(if (size > 0) (done * 100 / size).toInt() else null)
                            }
                        }
                    }
                    return@withContext file
                }
            }
            throw ApiError("Le site n'a pas donné le fichier")
        } catch (_: IOException) {
            throw ApiError("Le téléchargement a échoué. Vérifie la connexion, puis réessaie.")
        }
    }

    /** L'image d'un modèle, telle que le site la donne ; null s'il la refuse. */
    suspend fun picture(url: String, agent: String, page: String): ByteArray? = withContext(Dispatchers.IO) {
        val target = url.toHttpUrlOrNull()?.takeIf { it.isHttps } ?: return@withContext null
        val request = Request.Builder().url(target).header("User-Agent", agent)
        referer(page, url)?.let { request.header("Referer", it) }
        try {
            http.newCall(request.build()).execute().use { r ->
                val body = r.body
                if (!r.isSuccessful || body == null || body.contentType()?.type != "image") return@withContext null
                ByteArrayOutputStream().also { out -> body.byteStream().use { copyLimited(it::read, out, MAX_PICTURE) } }.toByteArray()
            }
        } catch (_: IOException) {
            null
        } catch (_: ApiError) {
            null
        }
    }

    /**
     * Pour les fichiers que la page fabrique elle-même (adresses « blob: ») : elle seule peut les lire.
     *
     * Les pages voient ce pont, mais il n'accepte que le fichier demandé, reconnu à son jeton.
     */
    inner class Bridge(private val onFile: (File) -> Unit, private val onError: (String) -> Unit) {
        private var token: String? = null
        private var file: File? = null
        private var out: OutputStream? = null
        private var total = 0L

        /** Le script qui demande le fichier à la page. */
        @Synchronized
        fun ask(url: String): String {
            close()
            val fresh = UUID.randomUUID().toString()
            token = fresh
            return "window.__slicer ? window.__slicer.send(${quoted(url)}, ${quoted(fresh)}) : SlicerFichier.fail(${quoted(fresh)})"
        }

        @JavascriptInterface
        @Synchronized
        fun begin(given: String, name: String) {
            if (given != token) return
            try {
                file = File(fresh(), safeName(name)).also { out = it.outputStream() }
            } catch (_: IOException) {
                stop("Impossible d'enregistrer sur le téléphone")
            }
        }

        @JavascriptInterface
        @Synchronized
        fun part(given: String, data: String) {
            val target = out
            if (given != token || target == null) return
            try {
                val bytes = Base64.decode(data, Base64.DEFAULT)
                total += bytes.size
                if (total > MAX_MODEL) return stop("Ce modèle est trop gros (300 Mo maximum)")
                target.write(bytes)
            } catch (_: IOException) {
                stop("Impossible d'enregistrer sur le téléphone")
            } catch (_: IllegalArgumentException) {
                stop("Le fichier donné par le site est illisible")
            }
        }

        @JavascriptInterface
        @Synchronized
        fun end(given: String) {
            val done = file
            if (given != token || done == null) return
            close()
            onFile(done)
        }

        @JavascriptInterface
        @Synchronized
        fun fail(given: String) {
            if (given == token) stop("Le site n'a pas donné le fichier. Réessaie, ou télécharge-le avec ton navigateur puis partage-le ici.")
        }

        private fun stop(message: String) {
            close()
            onError(message)
        }

        private fun close() {
            try {
                out?.close()
            } catch (_: IOException) {
                // Fichier abandonné de toute façon.
            }
            token = null
            file = null
            out = null
            total = 0
        }
    }

    private companion object {
        const val MAX_REDIRECTS = 8
        const val MAX_PICTURE = 8L * 1024 * 1024
    }
}

/** Un texte écrit dans un script, sans qu'il puisse en sortir. */
fun quoted(text: String): String = buildString {
    append('"')
    text.forEach { c -> if (c.isLetterOrDigit() && c.code < 128) append(c) else append("\\u%04x".format(c.code)) }
    append('"')
}

/**
 * Posé au début de chaque page. Certains sites fabriquent le fichier, puis effacent aussitôt son adresse :
 * on garde les derniers sous la main, avec le nom prévu.
 */
val PageScript = """
(function () {
  if (window.__slicer) return;
  const kept = new Map(), names = new Map();
  const make = URL.createObjectURL;
  URL.createObjectURL = function (object) {
    const url = make.call(URL, object);
    if (object instanceof Blob) {
      kept.set(url, object);
      if (kept.size > 4) kept.delete(kept.keys().next().value);
    }
    return url;
  };
  const note = (a) => { if (a && a.download) names.set(a.href, a.download); };
  document.addEventListener('click', (e) => note(e.target && e.target.closest && e.target.closest('a[download]')), true);
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () { note(this); return click.call(this); };
  const read = (part) => new Promise((ok, ko) => {
    const reader = new FileReader();
    reader.onload = () => ok(reader.result.substring(reader.result.indexOf(',') + 1));
    reader.onerror = ko;
    reader.readAsDataURL(part);
  });
  window.__slicer = {
    async send(url, token) {
      try {
        const blob = kept.get(url) || await (await fetch(url)).blob();
        SlicerFichier.begin(token, names.get(url) || blob.name || 'modele');
        for (let at = 0; at < blob.size; at += 393216) SlicerFichier.part(token, await read(blob.slice(at, at + 393216)));
        SlicerFichier.end(token);
      } catch (e) { SlicerFichier.fail(token); }
    }
  };
})();
""".trim()
