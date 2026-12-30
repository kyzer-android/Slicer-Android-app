package com.kyzer.slicer

import com.kyzer.slicer.ui.Zoom
import org.junit.Assert.assertEquals
import org.junit.Test

class ZoomTest {
    /** Un écran de 1000 × 2000 et une image de 1000 × 500, en bandes noires au-dessus et au-dessous. */
    private fun Zoom.on(by: Float = 1f, fromX: Float = 0f, fromY: Float = 0f, panX: Float = 0f, panY: Float = 0f) =
        moved(by, fromX, fromY, panX, panY, 1000f, 2000f, 2f)

    @Test
    fun `le point pince reste sous les doigts`() = assertEquals(Zoom(2f, -300f, 0f), Zoom().on(by = 2f, fromX = 300f))

    @Test
    fun `le zoom reste entre la taille normale et cinq fois`() {
        assertEquals(5f, Zoom().on(by = 20f).scale)
        assertEquals(Zoom(), Zoom(2f, 400f, 0f).on(by = 0.1f))
    }

    @Test
    fun `l'image ne sort pas de l'ecran`() {
        assertEquals(Zoom(2f, 500f, 0f), Zoom(2f).on(panX = 9000f, panY = 9000f))
        assertEquals(Zoom(5f, -2000f, -250f), Zoom(5f).on(panX = -9000f, panY = -9000f))
    }

    @Test
    fun `sans zoom, l'image ne bouge pas`() = assertEquals(Zoom(), Zoom().on(panX = 80f, panY = 80f))
}
