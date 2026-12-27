package com.kyzer.slicer

import com.kyzer.slicer.net.Catalogue
import com.kyzer.slicer.net.Tray

enum class SpoolStep { Unloading, Remove, Describe }

/** Ce qu'on déclare d'une bobine. [detected] : fil tout juste inséré. [read] : puce lue par l'imprimante. */
data class SpoolForm(
    val tray: Int,
    val brand: String,
    val name: String,
    val colour: String,
    val detected: Boolean = false,
    val read: Boolean = false,
)

/**
 * Un changement de filament, ou une simple correction, suivi sur ce que l'imprimante dit de ses bobines.
 *
 * [emptied] : emplacements vides depuis le début ou depuis qu'on a retiré le fil. Le premier qui se remplit
 * est celui qu'on vient de changer. [scanned] : emplacement auquel l'imprimante a attribué une puce entre-temps.
 */
data class SpoolChange(
    val step: SpoolStep,
    val trays: List<Tray>,
    val emptied: Set<Int> = trays.filterNot { it.loaded }.map { it.id }.toSet(),
    val scanned: Int? = null,
    val form: SpoolForm? = null,
    /** Fiches au départ : les retrouver à l'identique n'est pas la lecture d'une puce. */
    private val origin: Map<Int, List<String>> = trays.associate { it.id to it.identity },
    /** L'imprimante a commencé à décharger, puis nombre de fois où on l'a trouvée au repos. */
    private val moved: Boolean = false,
    private val rests: Int = 0,
) {
    val active get() = trays.firstOrNull { it.active }

    /** Au repos avec le fil toujours dans la buse : elle n'y est pas arrivée. On laisse le temps à son état d'arriver. */
    val stuck get() = step == SpoolStep.Unloading && rests >= if (moved) 4 else 10

    /** L'imprimante vient de redonner l'état de ses bobines. */
    fun seen(now: List<Tray>, idle: Boolean, catalogue: Catalogue?): SpoolChange {
        val before = trays.associate { it.id to it.identity }
        val fresh = now.firstOrNull { it.material.isNotBlank() && it.identity != before[it.id] && it.identity != origin[it.id] }?.id
        val empty = emptied + now.filterNot { it.loaded }.map { it.id }
        val next = copy(
            trays = now, emptied = empty, scanned = fresh ?: scanned,
            moved = moved || !idle, rests = if (idle) rests + 1 else 0,
        )
        if (form != null) {
            val tray = now.firstOrNull { it.id == form.tray }
            return when {
                tray?.loaded != true -> next.copy(step = SpoolStep.Remove, form = null)
                fresh == tray.id -> next.copy(form = describe(tray, catalogue, form.detected, read = true))
                else -> next
            }
        }
        val inserted = now.firstOrNull { it.loaded && it.id in empty }
        return when {
            inserted != null -> next.copy(
                step = SpoolStep.Describe, emptied = empty - inserted.id,
                form = describe(inserted, catalogue, detected = true, read = next.scanned == inserted.id),
            )
            step == SpoolStep.Unloading && next.active == null -> next.copy(step = SpoolStep.Remove)
            else -> next
        }
    }

    /** Ce qui est affiché est-il déjà ce que l'imprimante a retenu ? */
    fun saved(form: SpoolForm, catalogue: Catalogue?): Boolean {
        val tray = trays.firstOrNull { it.id == form.tray } ?: return false
        return tray.material.isNotBlank() && describe(tray, catalogue).let { it.brand == form.brand && it.name == form.name && it.colour == form.colour } &&
            tray.name.equals(form.name, ignoreCase = true)
    }
}

/** Ce que l'imprimante sait du contenu d'une bobine, sans son état. */
private val Tray.identity get() = listOf(brand, material, name, colour.uppercase())

private val Colour = Regex("#[0-9A-F]{6}")

/** Prépare la fiche d'une bobine à partir de ce que l'imprimante en sait. */
fun describe(tray: Tray, catalogue: Catalogue?, detected: Boolean = false, read: Boolean = false): SpoolForm {
    val names = catalogue?.materials.orEmpty().map { it.name }
    return SpoolForm(
        tray = tray.id,
        brand = if (tray.brand.isBlank() || tray.brand.equals("ELEGOO", ignoreCase = true)) "ELEGOO" else "Generic",
        name = names.firstOrNull { it.equals(tray.name, ignoreCase = true) } ?: names.firstOrNull { it.equals(tray.material, ignoreCase = true) } ?: "PLA",
        colour = tray.colour.uppercase().take(7).takeIf(Colour::matches) ?: "#FFFFFF",
        detected = detected,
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
