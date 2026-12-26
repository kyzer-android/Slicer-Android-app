# Slicer Android app

Trancher et imprimer depuis un téléphone sur une **Elegoo Centauri Carbon 2**, en Wi-Fi, sans cloud.

- `server/` : le serveur (ElegooSlicer sans interface, pilotage de l'imprimante, caméra) et une page de test.
- L'appli Android viendra ensuite. Elle utilisera la même API.

## Ce que fait la V1

| Fichier | Traitement |
|---|---|
| STL | Tranché avec un profil Carbon 2, remplissage, parois et supports modifiables |
| 3MF ElegooSlicer pour Carbon 2 | Réglages du projet conservés, filaments au choix |
| 3MF Bambu, PrusaSlicer ou autre machine | Refusé, avec la raison |

Côté imprimante : lancement avec choix des bobines, pause, reprise, arrêt, températures, ventilateurs, vitesse, lumière, déplacements, fichiers, historique, timelapses et caméra.

Aucune commande réseau n'est connue pour charger ou décharger le filament, régler le Z offset, lancer les calibrations ou mettre à jour le firmware : cela reste sur l'écran de la machine.

## Installation

Il faut une machine **x86-64** avec Docker (ElegooSlicer n'existe pas pour ARM) et environ 3 Go d'espace disque.

1. Sur l'écran de l'imprimante, active **LAN Only** dans les réglages réseau et note l'adresse IP et le code d'accès. Ce mode coupe l'appli Elegoo Matrix.
2. Copie `.env.example` en `.env` et remplis-le.
3. Lance :

   ```bash
   docker compose up -d
   ```

4. Ouvre `http://IP-DU-SERVEUR:8480` et saisis ton `API_TOKEN`.

Avec Portainer : colle `docker-compose.yml` dans une nouvelle stack et saisis les mêmes variables dans « Environment variables ».

L'image est construite et testée par GitHub Actions, puis publiée sur `ghcr.io/kyzer-android/slicer-android-app`. Pour la construire toi-même : `docker build -t slicer-centauri server`.

> **Réseau local uniquement.** L'API est en HTTP simple et commande une machine qui chauffe. Ne l'expose pas sur Internet.

## Premier essai conseillé

1. Un petit STL en une couleur.
2. Une petite pièce en deux couleurs, en surveillant que chaque couleur sort de la bonne bobine : l'association couleur/bobine n'a pas été confirmée sur une vraie machine.
3. Les longues impressions ensuite.

L'imprimante accepte environ quatre connexions en même temps. ElegooSlicer, Home Assistant et ce serveur en prennent chacun une.

## API

Toutes les routes `/api` demandent l'en-tête `Authorization: Bearer API_TOKEN`. Les lectures (`GET`) acceptent aussi `?token=`, pour les images. Une erreur renvoie `{"error": "message"}`.

| Route | Rôle |
|---|---|
| `GET /api/presets` | Profils d'impression et de filament compatibles |
| `POST /api/presets` | Ajoute un profil exporté d'ElegooSlicer (`kind`, `file`) |
| `POST /api/models` | Dépose un STL ou un 3MF (`file`) et décrit son contenu |
| `GET /api/models/{id}/preview` | Aperçu du projet |
| `POST /api/jobs` | Lance un tranchage |
| `GET /api/jobs`, `GET` ou `DELETE /api/jobs/{id}` | Suivi des tranchages |
| `GET /api/jobs/{id}/gcode`, `/thumbnail` | Résultat |
| `POST /api/jobs/{id}/upload` | Envoie le G-code à l'imprimante |
| `GET /api/printer/status` | État complet |
| `POST /api/printer/print` | Lance un fichier (`filename`, `slot_map`, `plate`, `confirm`) |
| `POST /api/printer/pause`, `resume`, `stop` | Impression en cours |
| `POST /api/printer/temperature`, `fan`, `light`, `speed`, `auto-refill` | Réglages |
| `POST /api/printer/home`, `move` | Déplacements, machine au repos seulement |
| `GET /api/printer/files`, `DELETE /api/printer/files/{nom}` | Fichiers |
| `GET /api/printer/history`, `timelapse` | Historique et vidéos |
| `GET /api/camera/stream`, `snapshot` | Caméra (MJPEG, JPEG) |

## Tests

```bash
cd server
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Les tests utilisent une imprimante simulée. Avec `SLICER_DIR` (ElegooSlicer extrait) et `PROJECT_3MF` (un projet multicolore), ils tranchent aussi pour de vrai.

## Code tiers

Voir [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
