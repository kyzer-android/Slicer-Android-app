package com.kyzer.slicer

import com.kyzer.slicer.net.ApiError
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

class SitesTest {
    @get:Rule
    val temporary = TemporaryFolder()

    private fun zip(name: String, vararg entries: String) = File(temporary.root, name).also { file ->
        ZipOutputStream(file.outputStream()).use { out ->
            entries.forEach { out.putNextEntry(ZipEntry(it)); out.write(it.toByteArray()); out.closeEntry() }
        }
    }

    @Test
    fun `une page se suit, un lien de slicer donne son fichier`() {
        assertEquals(Link.Page, follow("https://makerworld.com/fr/models/123"))
        val file = "https://cdn.exemple.com/a%20b.3mf?sig=x%2By"
        val encoded = java.net.URLEncoder.encode(file, "UTF-8")
        assertEquals(Link.Model(file), follow("bambustudio://open?file=$encoded&name=a"))
        assertEquals(Link.Model(file), follow("elegooslicer://open?file=$encoded"))
        assertEquals(Link.Model(file), follow("bambustudioopen://$encoded"))
        assertEquals(Link.Other, follow("mailto:a@b.fr"))
    }

    @Test
    fun `un lien vers Bambu Handy est retenu, sans donnee du compte`() {
        val link = follow("intent://model/1234567-un-nom?profile=42&token=abcdef#Intent;scheme=bambulab;package=bbl.intl.bambulab.com;S.user=moi;end")
        assertEquals(Link.Handy("intent://model/1234567?profile=42&token=…#Intent;scheme=bambulab;package=bbl.intl.bambulab.com"), link)
        assertTrue(follow("bambulab://bbl/design/model/detail?design_id=12") is Link.Handy)
        assertTrue(follow("https://play.google.com/store/apps/details?id=bbl.intl.bambulab.com") is Link.Handy)
        // Un lien de slicer sans adresse sûre n'est jamais téléchargé.
        assertTrue(follow("bambustudio://open?file=file%3A%2F%2F%2Fdata") is Link.Handy)
    }

    @Test
    fun `le site d'origine est annonce comme le ferait un navigateur`() {
        assertEquals("https://a.com/x?y=1", referer("https://a.com/x?y=1#z", "https://a.com/f"))
        assertEquals("https://a.com/", referer("https://a.com/x?y=1", "https://cdn.b.com/f"))
        assertNull(referer("about:blank", "https://a.com/f"))
    }

    @Test
    fun `le nom du fichier vient du site, sans chemin`() {
        assertEquals("Boîte à vis.3mf", downloadName("attachment; filename=\"x.3mf\"; filename*=UTF-8''Bo%C3%AEte%20%C3%A0%20vis.3mf", "https://a.com/f"))
        assertEquals("x y.stl", downloadName("attachment; filename=\"x y.stl\"", "https://a.com/f"))
        assertEquals("cube.3mf", downloadName(null, "https://a.com/b/cube.3mf?sig=1"))
        assertEquals("passwd", downloadName("attachment; filename=../../etc/passwd", "https://a.com/"))
        assertEquals("modele", safeName("///"))
    }

    @Test
    fun `une archive donne ses modeles, un 3MF n'en est pas une`() {
        assertNull(modelsIn(zip("piece.3mf", "[Content_Types].xml", "3D/3dmodel.model")))
        assertNull(modelsIn(File(temporary.root, "cube.stl").apply { writeText("solid") }))
        val archive = zip("lot.zip", "stl/b.STL", "lisezmoi.txt", "a.stl", "tout.3mf", "__MACOSX/a.stl", "../c.stl")
        assertEquals(listOf("tout.3mf", "../c.stl", "a.stl", "stl/b.STL"), modelsIn(archive))
        assertEquals(emptyList<String>(), modelsIn(zip("vide.zip", "lisezmoi.txt")))
        val folder = File(temporary.root, "extrait")
        val out = extract(archive, "../c.stl", folder)
        assertEquals(File(folder, "c.stl"), out)
        assertEquals("../c.stl", out.readText())
    }

    @Test
    fun `un fichier trop gros s'arrete en route`() {
        val out = ByteArrayOutputStream()
        copyLimited(ByteArrayInputStream(ByteArray(10))::read, out, 10)
        assertEquals(10, out.size())
        assertThrows(ApiError::class.java) { copyLimited(ByteArrayInputStream(ByteArray(11))::read, ByteArrayOutputStream(), 10) }
    }

    @Test
    fun `un format illisible est explique`() {
        val error = assertThrows(ApiError::class.java) { modelName("Pièce.STEP", "IS".toByteArray()) }
        assertTrue(".step" in error.message!!)
    }

    @Test
    fun `un texte ne peut pas sortir du script`() {
        assertEquals("\"a\\u0022\\u003bb1\"", quoted("a\";b1"))
        assertFalse('/' in quoted("blob:https://a.com/1"))
    }

    @Test
    fun `la plus grande icone d'une page passe en premier`() {
        val page = """<head><link rel="stylesheet" href="/a.css"><link rel="shortcut icon" href='/petite.png'>
            <LINK href="/vecteur.svg" rel="icon"><link rel=icon type="image/svg+xml" href=/autre>
            <link sizes="192x192" rel="icon" href="//cdn.a.com/grande.png?v=1&amp;b=2"/><link rel="apple-touch-icon" href="/pomme.png">
            <link rel="mask-icon" href="/masque.png"></head>"""
        assertEquals(listOf("//cdn.a.com/grande.png?v=1&b=2", "/pomme.png", "/petite.png"), iconLinks(page))
        assertEquals(emptyList<String>(), iconLinks("<html>rien</html>"))
    }

    @Test
    fun `l'icone d'une boutique est demandee en taille d'origine`() {
        val small = "//www.a.com/cdn/shop/files/i.png?crop=center&height=32&v=17&width=32"
        assertEquals(listOf("//www.a.com/cdn/shop/files/i.png?v=17", small), withOriginal(small))
        assertEquals(listOf("/i.png?width=32"), withOriginal("/i.png?width=32"))
    }

    @Test
    fun `Nexprint porte l'icone d'Elegoo`() {
        assertTrue(Site.MakerWorld.ownIcon)
        assertFalse(Site.Nexprint.ownIcon)
        assertTrue("elegoo.com" in Site.Nexprint.iconPage)
    }
}
