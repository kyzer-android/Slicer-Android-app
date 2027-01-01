# Slicer Android app

[Français](README.md) · **English**

**My Elegoo**: slice and print from a phone on an **Elegoo Centauri Carbon 2**, over Wi-Fi, with no cloud.

- `android/`: the app (Android 10 or later).
- `server/`: the server (ElegooSlicer without its interface, printer control, camera) and a test page.

## What V1 does

| File | What happens |
|---|---|
| STL | Sliced with a Carbon 2 profile; infill, walls and supports can be changed |
| ElegooSlicer 3MF for the Carbon 2 | Project settings kept |
| Elegoo or OrcaSlicer 3MF for another machine | Converted for the Carbon 2 (see below) |
| Bambu 3MF (MakerWorld) | Converted for the Carbon 2 (see below) |
| PrusaSlicer 3MF | Refused, with the reason: use the STL |

A model has two buttons:

- **Slice and print**: you choose the spools, and the server slices with the profile of what is actually loaded. For a color model, the closest spool to each color is suggested. At the end, the app shows the bed through the camera and asks whether it is ready.
- **Slice and save**: no spool to choose or load. The material is the model's, or asked for if the model doesn't say; the profile is that of a loaded spool of this material, otherwise the standard Elegoo profile. The G-code is stored on the printer, or on the phone if the printer is off or busy.

A G-code in the Files tab is printed by choosing its spools at that moment. The app warns you if their profile isn't the one used for slicing.

On the printer side: start with a choice of spools, pause, resume, stop, temperatures, fans, speed, light, movements, filament change, files, history, timelapses and camera.

Setting the Z offset, running calibrations or updating the firmware is done on the machine's screen.

### MakerWorld and Nexprint

The app opens the real sites in a built-in browser: you sign in and browse yourself, nothing is automated. A downloaded 3MF or STL goes straight to the print screen. A ZIP is opened, with a choice if it contains several models.

Your sign-ins stay in the app's private storage, on the phone; the server only receives the model. The globe at the top opens the page in the phone's browser: if a site refuses the built-in browser, download the file there, then share it with the app.

**Sharing a link**: from Brave or another app, “Share” then “My Elegoo” opens the page in the built-in browser, where the star adds it to the favorites. Only links to the app's sites (`Site`, in `Sites.kt`) are accepted. Android filters by content type and not by site, so the app is offered for every text and link.

While you prepare the part, the site's page stays open in the background: the part's cross takes you back to it, at the same place.

**Favorites**: on a model's page, the star at the top adds it to the list, with the title and picture of the page shown. The list opens from the home screen or from the browser. It is kept on the server, in `/data/favourites`.

Press and hold a favorite to move it to a folder, create one or take it out. The same gesture on a folder renames or deletes it; its favorites then go back to the main list. A button at the top switches from the list to a grid of pictures. No folder is created in advance.

The pictures and logos of the home tiles are in the app: nothing is requested from the sites. Nexprint carries Elegoo's logo.

### Files on the phone

“Open a file from the phone” lists the STL files, the 3MF files and the ZIP files that contain some, most recent first. Android can't filter by extension, so the app asks once for “All files access” and only uses it for this list and for the fallback below. “Look elsewhere” opens Android's file picker (Drive, other apps). Before Android 11, only that picker exists.

**Opening or sharing a file** from another app (Solid Explorer...): if the address received can't be opened, the app looks for the same file on the phone, by its path and then by its name. Otherwise, the message gives Android's reason and the app it came from. An app that Android hides from this one goes in `<queries>` in the manifest.

### Projects made for another printer

Applies to Bambu Studio, ElegooSlicer (Centauri, Neptune...) and OrcaSlicer.

All of the creator's choices are kept: layers, walls, infill, supports, brim, seams, line widths, plates, painted colors, pauses and color changes, including settings specific to one part.

- **Speeds, accelerations and flow ratios**: the creator's, never above the printer's Elegoo profile. Nothing is ever increased, travel moves and top surface flow included.
- **Cooling**: the creator's, if the chosen spool is the same material as the project's.
- **Always Elegoo**: machine G-code and limits, temperatures, filament flow, retraction, pressure advance and jerk. If the creator planned a different nozzle temperature from your spool's, the app points it out.

The app shows the speeds and cooling used before slicing. Parts are centered on the bed and flushing volumes are recalculated for your spools. The project's custom G-code is removed, with a warning.

### Converting to another material

“Convert”, above “Slice”, adapts a part to PLA, PETG, ABS/ASA or TPU. Temperatures, flow and cooling come from the spool's Elegoo profile. The server also changes the part's settings, depending on the material and on the size of what sits on the bed (`server/app/conversion.py`):

| Material | Settings |
|---|---|
| PLA | The model's own |
| PETG | At least 3 walls, gyroid, travel moves inside the part, supports 1.5 times further away |
| ABS/ASA | Gyroid, 50% and 6 walls at most. Over 10 cm: 25% at most and an 8 mm brim |
| TPU | Gyroid. Soft: 2 walls and 10%. Normal: 3 and 20%. Firm: 4 and 30% |

Before that, what the creator had set for the old material goes back to the Elegoo values: brim and draft shield of an ABS/ASA project, support gap and travel moves of a PETG project, speeds of a TPU project (with at least 2 walls and 15%).

The rest, including reinforcements specific to one area of the part, doesn't change. Infill and walls can still be changed before slicing.

### TPU

TPU doesn't go through the CANVAS: it goes straight to the head, with Elegoo's adapter, and prints in a single color. You must **unplug the CANVAS connector, with the printer turned off**. The app refuses to start TPU while the printer sees the CANVAS, or if there is no filament in the head.

The printer remembers the spools of the last print and would try to use them again. The server therefore adds to the G-code the command that the printer's own screen sends before a print without the CANVAS (`CANVAS_SET_COLOR_TABLE T= CHANNEL=`).

### Spools

The part being prepared follows the printer's spools, every 2 seconds. Only those of the right material are offered, ABS and ASA together; all of them are for an STL or a project that doesn't state its material. For each color, the closest match is chosen, and that choice is made again when the spools change, unless it was made by hand or the part is already sliced.

A spool is described as on the printer's screen (brand, material, color), and it is saved in the printer. The slicing profile is deduced from it. An RFID tag is read with the CANVAS reader, then confirmed on the machine's screen: the app picks up what the printer kept.

During a filament change, the server logs the printer's messages (“filament” lines), to find out whether reading a tag is announced on the network.

### Smart plug

Optional: a Zigbee2MQTT plug lets you turn the printer on and off from Monitor. In the app's settings, enter the address of Home Assistant, a Home Assistant user reserved for the app and its password, then choose the plug. The server connects to Home Assistant's MQTT (Mosquitto add-on, port 1883) and keeps the password in its volume.

If the nozzle is hot, the server turns off the heating and waits for 50 °C, because stopping its fan can clog it. When requested during a print, turning off waits for the end, then for the nozzle to be at 50 °C and the chamber at 40 °C (90 minutes at most for the chamber). Starting another print cancels it. Restarting the server forgets a pending request.

### Files

- **Slice again** reopens the model of a G-code. The server therefore keeps this model, with its plate, as long as one of its G-codes is on the printer (`server/app/originals.py`). It goes away with the last one, deleted in the app or, the next time the list is read, on the printer's own screen. An empty or incomplete list deletes nothing.
- Touch and hold a file to select several, and download or delete them at once. The one being printed is not deleted; a download that stops keeps the remaining ones ticked.
- At the top, the space used on the printer (command 1048, only documented by the community; without an answer, the weight of the G-codes) and on the server.
- Grid or list, sorted by date, name or size: the choice is kept on the phone. The size counts the G-code and the model kept on the server.
- Tapping a part's name opens its page, with “Print” and “Slice again”: space used, slicing settings and, if its model is still there, what the creator wrote in the 3MF (author, description, license, photos...), with the dimensions of everything placed on the plate (`server/app/details.py`).

### 3D view

Tapping the picture of a part, in “Print”, in Monitor or in the printer's files, opens it in 3D. The server prepares a small file (`server/app/mesh.py`) that the `android/app/src/main/assets/vue3d` page draws on the phone, without the Internet.

- Until the end of the print, the part is complete.
- Then the copy of the G-code is deleted. A light version remains, of about 1 MB at most, in `/data/shapes` (the last 100). Deleting the file from the printer in the app deletes it too.
- Every G-code sent has its own small text file in `/data/slicings` (`server/app/slicings.py`): filament, profile, layer, walls, infill, supports, temperatures. The app shows it before printing a file again. It stays after the print and goes away with the file deleted in the app.
- The G-code name ends with the material: `Support_TPU.gcode`, `Support_PLA+PETG.gcode`.
- The model is kept, among the last 20, if the print is stopped, if the project has several plates or if it has been sliced again since.

Parts sliced outside the app only have their picture.

### Timelapse

During the print, the machine only keeps pictures. When a print completes, the server immediately asks it to make a video, which keeps it busy for several minutes. A turn-off request waits for the video to finish. For a stopped print, “Create the video” stays in the history.

### Notifications

Optional: the server notifies the phones, even with the app closed, when a print finishes, runs out of filament, fails or stops answering for 5 minutes. A stop requested from the app or the screen sends nothing. The text, with the name of the part, goes through Google.

1. Firebase console: *Add app*, Android, package **`com.kyzer.slicer`**, then download `google-services.json`.
2. Encode it in base64 and put it in the GitHub secret `GOOGLE_SERVICES_JSON` (*Settings* > *Secrets and variables* > *Actions*).
   PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("$PWD\google-services.json")) | Set-Clipboard`
3. In the stack, put the service account key of the same Firebase project, encoded in base64, in `FIREBASE_CREDENTIALS_BASE64`.
4. Build again. The app's settings say whether notifications are on, or what is missing.

### Faults

During a print, the server logs each step announced by the printer (“étape” lines).

The printer's error codes are turned into clear messages (`server/app/codes.py`), based on the list shipped with ElegooSlicer. A current fault is shown at the top of the Monitor tab.

### Leveling

The part's area, prime tower included, is measured for every print. The printer also requires a full leveling, once for each side of the build plate: if it is missing, the app offers to do it and then print. The side suggested is the one used for the last print started from the app.

For this, the server removes `FROM_SLICER=1` from the measurement in the G-code and reloads the part's mesh after the purge line. With that flag, Elegoo's firmware ignores both when the full leveling isn't requested ([reported to Elegoo](https://github.com/elegooofficial/CentauriCarbon2/issues/14)).

### Languages

The app is in French and English. It follows the phone's language, and English is used for every language it doesn't have; “Language”, in the settings, lets you force one. The server log and its test page stay in French.

- **App**: `android/app/src/main/res/values/strings.xml` (English) and `values-fr/strings.xml` (French).
- **Server**: texts are in French in the code, inside `tr(…)`, and in English in `server/app/english.py`. The app states its language with every request (`Accept-Language`); the answer and the notifications follow.

Tests check that nothing is missing in either language.

## Installation

You need an **x86-64** machine with Docker (ElegooSlicer doesn't exist for ARM) and about 3 GB of disk space.

1. On the printer's screen, turn on **LAN Only** in the network settings and note the IP address and the access code. This mode disconnects the Elegoo Matrix app.
2. Start the server with `docker-compose.yml`, either in a Portainer stack with the `API_TOKEN` variable, or by copying `.env.example` to `.env`:

   ```bash
   docker compose up -d
   ```

3. On the phone, open `http://SERVER-IP:8480` and tap “Installer l'appli Android” (install the Android app).
4. In the app, enter the server's address and the token, then the printer's address, its access code and the installed nozzle.

Updating the stack also updates the app: when it opens, it stays blocked until the new version is installed.

The app and the image are built and tested by GitHub Actions, started by hand, then published from `main` to `ghcr.io/kyzer-android/slicer-android-app`. Another branch publishes under its own name (`:anglais`, for example), without touching `:latest`. To build it yourself: `docker build -t slicer-centauri server`.

> **Local network only.** The API uses plain HTTP and controls a machine that heats. Don't expose it to the Internet.

## Good to know

The printer accepts about four connections at the same time. ElegooSlicer, Home Assistant and this server each take one.

## API

Every `/api` route requires the `Authorization: Bearer API_TOKEN` header. Reads (`GET`) also accept `?token=`, for pictures. An error returns `{"error": "message"}`, in English if the request carries `Accept-Language: en`.

| Route | Purpose |
|---|---|
| `GET` or `PUT /api/settings`, `POST /api/settings/test` | Printer and nozzle |
| `GET /api/trays` (`follow=true`: read again right now), `PUT /api/trays/{id}/preset` | Spools and the profile of each |
| `GET /api/filaments`, `PUT /api/trays/{id}/filament` (`brand`, `name`, `colour`) | Materials known to the printer, and description of a spool |
| `GET /api/favourites`, `PUT` (`url`, `title`, `image` in base64) or `DELETE /api/favourites/{site-number}`, `GET …/image` | Favorite models |
| `GET /api/presets` | Compatible print and filament profiles |
| `POST /api/presets` | Adds a profile exported from ElegooSlicer (`kind`, `file`) |
| `POST /api/models` | Uploads an STL or a 3MF (`file`) and describes its content |
| `GET /api/models/{id}/preview` | Picture of the model; drawn in the requested color (`colour`) if the file contains none, like an STL |
| `GET /api/models/{id}/trays` | Spools suggested for this model |
| `POST /api/jobs` | Starts slicing (`model_id`, `plate`, and `trays`, or `save` with `material` to slice without a spool) |
| `GET /api/jobs`, `GET` or `DELETE /api/jobs/{id}` | Slicing progress |
| `GET /api/jobs/{id}/gcode`, `/thumbnail` | Result |
| `GET` or `POST /api/jobs/{id}/launch` | Advice before starting, then upload and start |
| `POST /api/jobs/{id}/upload` | Sends the G-code to the printer |
| `GET /api/printer/status` | Full state |
| `POST /api/printer/print` | Starts a file (`filename`, `slot_map`, `plate`, `confirm`) |
| `POST /api/printer/pause`, `resume`, `stop` | Current print |
| `POST /api/printer/temperature`, `fan`, `light`, `speed`, `auto-refill` | Settings |
| `POST /api/printer/home` (`axes`), `move`, `unload` | Homing, movements, removing the filament from the nozzle, only with the machine idle |
| `GET /api/printer/files`, `DELETE /api/printer/files/{name}` | Files |
| `POST /api/printer/files/delete` (`filenames`) | Deletes several files, returns those that remain |
| `GET /api/printer/files/{name}/model` | The original model, to slice again |
| `GET /api/printer/files/{name}/details`, `photos/{n}` | A part's page, and its creator's photos |
| `GET /api/storage` | Space used on the printer and the server |
| `GET /api/printer/files/{name}/gcode` | Gets a G-code back, only while the printer is idle |
| `GET /api/printer/history`, `timelapse` | History and videos |
| `GET /api/camera/stream`, `snapshot` | Camera (MJPEG, JPEG) |

## Tests

```bash
cd server
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

The tests use a simulated printer. With `SLICER_DIR` (ElegooSlicer extracted) and `PROJECT_3MF` (a multicolor project), they also slice for real. `python -m tests.demo` runs the real server in front of a simulated printer; the app's full test on an emulator, started by hand, uses it.

## Third-party code

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
