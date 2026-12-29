package com.kyzer.slicer

import com.kyzer.slicer.net.Catalogue
import com.kyzer.slicer.net.Tray

/** On choisit la bobine, on sort son fil de la buse s'il y est, on la remplace, puis on la décrit. */
enum class SpoolStep { Choose, Unloading, Replace, Describe }

/** Ce qu'on déclare d'une bobine. [read] : sa puce vient d'être lue par l'imprimante. */
data class SpoolForm(val tray: Int, val brand: String, val name: String, val colour: String, val read: Boolean = false)

/** Un changement de filament, ou une simple correction, tenu à jour avec ce que l'imprimante dit de ses bobines. */
data class SpoolChange(
    val step: SpoolStep,
    val trays: List<Tray>,
    /** L'emplacement choisi. */
    val slot: Int? = null,
    /** L'imprimante a attribué une puce à cet emplacement depuis qu'on l'a choisi. */
    val scanned: Boolean = false,
    val form: SpoolForm? = null,
    /** Fiches au départ : les retrouver à l'identique n'est pas la lecture d'une puce. */
    private val origin: Map<Int, List<String>> = trays.associate { it.id to it.identity },
    /** L'imprimante a commencé à décharger, puis nombre de fois où on l'a trouvée au repos. */
    private val moved: Boolean = false,
    private val rests: Int = 0,
) {
    val tray get() = trays.firstOrNull { it.id == slot }

    /** Au repos avec le fil toujours dans la buse : elle n'y est pas arrivée. On laisse le temps à son état d'arriver. */
    val stuck get() = step == SpoolStep.Unloading && rests >= if (moved) 4 else 10

    /** Seul un fil engagé dans la buse doit en sortir d'abord ; les autres se retirent à la main. */
    fun pick(tray: Tray) = copy(step = if (tray.active) SpoolStep.Unloading else SpoolStep.Replace, slot = tray.id)

    fun inserted(catalogue: Catalogue?): SpoolChange =
        tray?.let { copy(step = SpoolStep.Describe, form = describe(it, catalogue, scanned)) } ?: this

    /** L'imprimante vient de redonner l'état de ses bobines. */
    fun seen(now: List<Tray>, idle: Boolean, catalogue: Catalogue?): SpoolChange {
        val old = tray?.identity
        val new = now.firstOrNull { it.id == slot }
        val fresh = new != null && new.material.isNotBlank() && new.identity != old && new.identity != origin[slot]
        return copy(
            step = if (step == SpoolStep.Unloading && new?.active == false) SpoolStep.Replace else step,
            trays = now,
            scanned = scanned || fresh,
            form = if (form != null && new != null && fresh) describe(new, catalogue, read = true) else form,
            moved = moved || !idle,
            rests = if (idle) rests + 1 else 0,
        )
    }

    /** Ce qui est affiché est-il déjà ce que l'imprimante a retenu ? */
    fun saved(form: SpoolForm, catalogue: Catalogue?): Boolean {
        val tray = trays.firstOrNull { it.id == form.tray } ?: return false
        return tray.material.isNotBlank() && describe(tray, catalogue).let { it.brand == form.brand && it.name == form.name && it.colour == form.colour } &&
            tray.name.equals(form.name, ignoreCase = true)
    }
}

/** Ce que l'imprimante sait du contenu d'une bobine, sans son état. */
/** Les mêmes bobines, aux mêmes emplacements ? La bobine directe, que l'imprimante ignore, ne compte pas. */
fun sameSpools(a: List<Tray>, b: List<Tray>): Boolean {
    fun seen(trays: List<Tray>) = trays.filterNot { it.direct }.associate { it.id to (it.loaded to it.identity) }
    return seen(a) == seen(b)
}

private val Tray.identity get() = listOf(brand, material, name, colour.uppercase())

private val Colour = Regex("#[0-9A-F]{6}")

/** Prépare la fiche d'une bobine à partir de ce que l'imprimante en sait. */
fun describe(tray: Tray, catalogue: Catalogue?, read: Boolean = false): SpoolForm {
    val names = catalogue?.materials.orEmpty().map { it.name }
    return SpoolForm(
        tray = tray.id,
        brand = if (tray.brand.isBlank() || tray.brand.equals("ELEGOO", ignoreCase = true)) "ELEGOO" else "Generic",
        name = names.firstOrNull { it.equals(tray.name, ignoreCase = true) } ?: names.firstOrNull { it.equals(tray.material, ignoreCase = true) } ?: "PLA",
        colour = tray.colour.uppercase().take(7).takeIf(Colour::matches) ?: "#FFFFFF",
        read = read,
    )
}

/** Change la marque ; une matière qu'elle n'a pas est remplacée par la plus proche. */
fun SpoolForm.withBrand(brand: String, catalogue: Catalogue): SpoolForm {
    val offered = catalogue.offered(brand)
    if (offered.any { it.name == name }) return copy(brand = brand)
    val material = catalogue.materials.firstOrNull { it.name == name }?.material
    val closest = offered.firstOrNull { it.material == material } ?: offered.first()
    return copy(brand = brand, name = closest.name)
}

/** Le nom des couleurs proposées par l'imprimante. */
private val ColourNames get() = mapOf(
    "#FFFFFF" to tr(R.string.white), "#FFF242" to tr(R.string.yellow), "#DBF47A" to tr(R.string.lime_green), "#09CC3A" to tr(R.string.green), "#077747" to tr(R.string.dark_green),
    "#0B6283" to tr(R.string.petrol_blue), "#0BE2A0" to tr(R.string.mint_green), "#74D9F3" to tr(R.string.sky_blue), "#48A7FA" to tr(R.string.light_blue), "#2850DF" to tr(R.string.dark_blue),
    "#433089" to tr(R.string.dark_purple), "#A03BF7" to tr(R.string.purple), "#F32FF8" to tr(R.string.magenta), "#D4B1DD" to tr(R.string.mauve), "#F95D77" to tr(R.string.pink), "#F72221" to tr(R.string.red),
    "#7C4C00" to tr(R.string.brown), "#F88D36" to tr(R.string.orange), "#FCEBD7" to tr(R.string.light_beige), "#D2C5A3" to tr(R.string.beige), "#AF7832" to tr(R.string.bronze),
    "#898989" to tr(R.string.gray), "#BCBCBC" to tr(R.string.light_gray), "#000000" to tr(R.string.black),
)

/** Son nom si l'imprimante la propose, sinon son code ; null si elle n'est pas renseignée. */
fun colourName(colour: String): String? = colour.uppercase().take(7).takeIf(Colour::matches)?.let { ColourNames[it] ?: it }
