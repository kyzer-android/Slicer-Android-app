package com.kyzer.slicer.ui

/** Au-delà, l'image de la caméra n'est plus qu'un flou. */
private const val MAX_ZOOM = 5f

/** Agrandissement d'une image centrée à l'écran. [x] et [y] : son décalage par rapport au centre, en pixels. */
data class Zoom(val scale: Float = 1f, val x: Float = 0f, val y: Float = 0f) {
    /**
     * Le point sous les doigts, à [fromX] et [fromY] du centre, y reste pendant le pincement.
     *
     * L'image, de proportions [ratio], tient entière dans l'écran ([width] sur [height]) sans zoom.
     * Agrandie, elle ne peut pas en sortir ; dans un sens où elle tient encore, elle reste centrée.
     */
    fun moved(by: Float, fromX: Float, fromY: Float, panX: Float, panY: Float, width: Float, height: Float, ratio: Float): Zoom {
        val next = (scale * by).coerceIn(1f, MAX_ZOOM)
        val grown = next / scale
        val farX = ((minOf(width, height * ratio) * next - width) / 2).coerceAtLeast(0f)
        val farY = ((minOf(height, width / ratio) * next - height) / 2).coerceAtLeast(0f)
        return Zoom(
            next,
            ((x - fromX) * grown + fromX + panX).coerceIn(-farX, farX),
            ((y - fromY) * grown + fromY + panY).coerceIn(-farY, farY),
        )
    }
}
