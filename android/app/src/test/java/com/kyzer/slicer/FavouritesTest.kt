package com.kyzer.slicer

import com.kyzer.slicer.net.readFavourites
import com.kyzer.slicer.net.readFolders
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

class FavouritesTest {
    @Before
    fun french() = Texts.speak(Language.French)

    private val vase = "https://makerworld.com/fr/models/2593518-modern-ribbed-planter-vase?from=search#profileId-1"
    private val support = "https://www.nexprint.com/models/G7901686"

    private fun answer(address: String, title: String, picture: String = "", tab: String = title, headings: List<String> = emptyList(), shown: String = "") =
        JSONObject().put("address", address).put("title", title).put("picture", picture).put("tab", tab)
            .put("headings", JSONArray(headings)).put("shown", shown).toString()

    @Test
    fun `une page de modele se reconnait dans toutes les langues`() {
        assertEquals("makerworld-2593518", modelKey(vase))
        assertEquals("makerworld-2593518", modelKey("https://makerworld.com/models/2593518"))
        assertEquals("makerworld-12", modelKey("https://www.makerworld.com/zh-CN/models/12"))
        assertEquals("nexprint-G7901686", modelKey(support))
        assertEquals("nexprint-C1361962", modelKey("https://www.nexprint.com/en/models/C1361962?x=1"))
        for (other in listOf(null, "about:blank", "https://makerworld.com/fr", "https://makerworld.com/fr/models", "https://makerworld.com/fr/@moi/upload",
            "https://faux.com/makerworld.com/models/12", "https://makerworld.com.faux.com/models/12", "https://www.nexprint.com/models/search")) assertNull(other, modelKey(other))
    }

    @Test
    fun `chaque adresse retrouve son site`() {
        assertEquals(Site.MakerWorld, siteOf(vase))
        assertEquals(Site.Nexprint, siteOf(support))
        assertNull(siteOf("https://accounts.google.com/x"))
        assertNull(siteOf("https://fauxnexprint.com/"))
        listOf("?", "#", "\\", "/").forEach { assertNull(siteOf("https://ailleurs.com$it.makerworld.com/")) }
        assertNull(siteOf("https://makerworld.com@ailleurs.com/"))
        assertEquals("https://makerworld.com/fr/models/2593518-modern-ribbed-planter-vase", plainAddress(vase))
    }

    @Test
    fun `le titre perd ce que le site ajoute`() {
        fun title(url: String, title: String, vararg headings: String) = readPage(url, answer(url, title, headings = headings.toList())).title
        assertEquals("Modern Ribbed Planter / Vase", title(vase, "Modern Ribbed Planter / Vase - Free 3D Print Model - MakerWorld"))
        assertEquals("Vase - grand", title(vase, "Vase - grand - Free 3D Print Model - MakerWorld"))
        assertEquals("Support Canvas_ CC2", title(support, "Support Canvas_ CC2 - Khimizoo | Nexprint: Free 3D Model Downloads"))
        // Le titre écrit dans la page tranche, même si l'auteur a un tiret dans son nom.
        assertEquals("Crochet", title(support, "Crochet - Jean - Marc | Nexprint: Free 3D Model Downloads", "Commentaires", "Crochet"))
        // Une page qui ne parle que du site.
        assertEquals("Crochet", title(support, "Nexprint - Free 3D Model Hub | Upload", "Crochet", "Commentaires"))
        assertEquals("Modèle Nexprint", title(support, ""))
    }

    @Test
    fun `l'annonce du modele precedent n'est pas crue`() {
        val stale = answer(
            "https://makerworld.com/en/models/1-ancien", "Ancien - Free 3D Print Model - MakerWorld", "https://a.com/ancien.png",
            tab = "Vase - Free 3D Print Model - MakerWorld", shown = "https://a.com/vase.png",
        )
        assertEquals(PageModel("Vase", "https://a.com/vase.png"), readPage(vase, stale))
        val current = answer("https://makerworld.com/en/models/2593518-x", "Vase - Free 3D Print Model - MakerWorld", "https://a.com/vase.png", shown = "https://a.com/autre.png")
        assertEquals(PageModel("Vase", "https://a.com/vase.png"), readPage(vase, current))
    }

    @Test
    fun `une page muette ne bloque pas l'ajout`() {
        for (answer in listOf(null, "null", "", "{}")) assertEquals(PageModel("Modèle MakerWorld", null), readPage(vase, answer))
        assertNull(readPage(vase, answer("", "x", shown = "data:image/png;base64,AA")).picture)
    }

    @Test
    fun `la liste du serveur se lit`() {
        val list = readFavourites(JSONArray("""[{"id":"makerworld-1","url":"https://makerworld.com/models/1","title":"Vase","added":1798000000,"image":true}]"""))
        assertEquals(listOf(Favourite("makerworld-1", "https://makerworld.com/models/1", "Vase", true, 1798000000)), list)
        assertEquals(Site.MakerWorld, list[0].site)
    }

    @Test
    fun `un lien partage est retrouve dans son texte`() {
        val vase = "https://makerworld.com/fr/models/2593518-vase?from=share#profileId-1"
        assertEquals(vase, sharedLink(vase))
        assertEquals(vase, sharedLink("Regarde ce modèle : $vase."))
        assertEquals("https://www.nexprint.com/models/G7901686", sharedLink("Voir https://ailleurs.com/a\n(http://www.nexprint.com/models/G7901686)"))
        assertEquals("makerworld-2593518", modelKey(sharedLink("« $vase »")))
        listOf("", "un vase", "https://www.thingiverse.com/thing:1", "https://ailleurs.com/?u=https://makerworld.com/").forEach { assertNull(sharedLink(it)) }
    }

    @Test
    fun `chaque dossier montre ses favoris et la liste principale montre les autres`() {
        val folders = readFolders(JSONArray("""[{"id":"0123456789ab","name":"Atelier"},{"id":"ba9876543210","name":"Déco"}]"""))
        assertEquals(listOf("Atelier", "Déco"), folders.map { it.name })
        fun line(id: String, folder: String?) = JSONObject().put("id", id).put("url", support).put("title", id).put("folder", folder ?: JSONObject.NULL)
        val all = readFavourites(JSONArray(listOf(line("a-1", null), line("a-2", "0123456789ab"), line("a-3", "ffffffffffff"))))
        assertEquals(listOf(null, "0123456789ab", "ffffffffffff"), all.map { it.folder })
        // Le dossier de « a-3 » a été supprimé : le favori revient dans la liste principale.
        assertEquals(listOf("a-1", "a-3"), all.inside(null, folders).map { it.key })
        assertEquals(listOf("a-2"), all.inside(folders[0], folders).map { it.key })
        assertEquals(emptyList<Favourite>(), all.inside(folders[1], folders))
    }
}
