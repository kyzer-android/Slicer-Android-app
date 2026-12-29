package com.kyzer.slicer

import org.json.JSONException
import org.json.JSONObject

/** Un modèle mis de côté. [key] nomme le site et le modèle, comme « makerworld-2593518 ». */
data class Favourite(
    val key: String, val url: String, val title: String, val hasPicture: Boolean, val added: Long,
    /** Le dossier où il est rangé, s'il l'est. */
    val folder: String? = null,
) {
    val site get() = siteOf(url)
}

/** Un dossier de favoris, créé par l'utilisateur. */
data class Folder(val id: String, val name: String)

/** Ce que contient un dossier ; pour null, les favoris non rangés, dont ceux d'un dossier supprimé depuis un autre téléphone. */
fun List<Favourite>.inside(folder: Folder?, folders: List<Folder>): List<Favourite> =
    filter { favourite -> folders.firstOrNull { it.id == favourite.folder } == folder }

/** Une page de modèle, quelle que soit sa langue : « makerworld.com/fr/models/2593518-vase », « nexprint.com/models/G7901686 ». */
private val ModelPage = Regex("https://(?:www\\.)?(makerworld|nexprint)\\.com/(?:[a-z]{2}(?:-[A-Za-z]{2,4})?/)?models/([A-Za-z]{0,3}\\d{1,20})(?:[-/?#].*)?")

/** Le modèle que montre cette adresse, ou null si ce n'est pas la page d'un modèle. */
fun modelKey(url: String?): String? = url?.let(ModelPage::matchEntire)?.let { "${it.groupValues[1]}-${it.groupValues[2]}" }

fun siteOf(url: String): Site? {
    // Un « ? » ou un « \ » termine aussi le nom du site : « https://ailleurs.com?.makerworld.com » n'est pas MakerWorld.
    val host = url.substringAfter("https://", "").takeWhile { it !in "/?#\\" }.lowercase()
    return Site.entries.firstOrNull { site -> site.home.substringAfter("https://").removePrefix("www.").trimEnd('/').let { host == it || host.endsWith(".$it") } }
}

/** L'adresse d'une page sans ce qui suit : provenance, suivi, profil d'impression choisi. */
fun plainAddress(url: String): String = url.substringBefore('#').substringBefore('?')

/** Ce qu'on garde de la page d'un modèle. */
data class PageModel(val title: String, val picture: String?)

/**
 * Lit la page affichée, au moment où l'utilisateur touche l'étoile : ce qu'elle annonce d'elle-même
 * (titre, image principale), et ce qu'elle montre, au cas où l'annonce manque.
 */
val ModelScript = """
(function () {
  const meta = (name) => { const e = document.querySelector('meta[property="' + name + '"],meta[name="' + name + '"]'); return (e && e.content) || ''; };
  const link = document.querySelector('link[rel="canonical"]');
  const large = Array.from(document.images).find((i) => {
    const box = i.getBoundingClientRect();
    return i.naturalWidth >= 300 && box.width >= 200 && box.height >= 150;
  });
  return {
    address: meta('og:url') || (link && link.href) || '',
    title: meta('og:title'),
    picture: meta('og:image'),
    tab: document.title || '',
    headings: Array.from(document.querySelectorAll('h1,h2,h3')).map((e) => (e.innerText || '').replace(/\s+/g, ' ').trim()).filter((t) => t.length > 1).slice(0, 30),
    shown: (large && (large.currentSrc || large.src)) || ''
  };
})()
""".trim()

/**
 * Le titre et l'image du modèle affiché à [url], d'après la réponse de [ModelScript].
 *
 * Ces sites changent de page sans la recharger : l'annonce peut encore être celle du modèle précédent.
 * On ne la croit donc que si elle parle bien du modèle affiché.
 */
fun readPage(url: String, answer: String?): PageModel {
    val j = try {
        JSONObject(answer.orEmpty())
    } catch (_: JSONException) {
        JSONObject()
    }
    val current = modelKey(url) != null && modelKey(j.optString("address")) == modelKey(url)
    val headings = j.optJSONArray("headings").let { a -> if (a == null) emptyList() else (0 until a.length()).map { a.optString(it) } }
    val picture = (if (current) j.optString("picture") else "").ifEmpty { j.optString("shown") }
    return PageModel(
        title = modelTitle(siteOf(url), (if (current) j.optString("title") else "").ifEmpty { j.optString("tab") }, headings),
        picture = picture.takeIf { it.startsWith("https://") },
    )
}

/**
 * Le nom du modèle, sans ce que le site ajoute autour :
 * « Vase - Free 3D Print Model - MakerWorld », « Vase - auteur | Nexprint: Free 3D Model Downloads ».
 */
private fun modelTitle(site: Site?, announced: String, headings: List<String>): String {
    val text = announced.replace(Regex("\\s+"), " ").trim()
    // Le plus sûr : le titre écrit dans la page, s'il commence bien celui qui est annoncé.
    headings.filter { text.startsWith(it) }.maxByOrNull { it.length }?.let { return it.take(MAX_TITLE) }
    val own = when (site) {
        Site.MakerWorld -> if (text.endsWith(" - MakerWorld")) text.removeSuffix(" - MakerWorld").substringBeforeLast(" - ") else text
        Site.Nexprint -> if (" | Nexprint" in text) text.substringBeforeLast(" | Nexprint").substringBeforeLast(" - ") else text
        null -> text
    }.trim()
    val general = own.isEmpty() || (site != null && own.startsWith(site.label, ignoreCase = true))
    return (if (general) headings.firstOrNull() else own).orEmpty().ifEmpty { tr(R.string.model, site?.label.orEmpty()).trim() }.take(MAX_TITLE)
}

private const val MAX_TITLE = 200
