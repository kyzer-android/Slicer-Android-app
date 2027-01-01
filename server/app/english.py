"""Les textes anglais du serveur, par texte français.

Un test vérifie que chaque `tr(…)` du code a le sien, avec les mêmes valeurs à remplir.
"""

ENGLISH = {
    "Impression terminée":
        "Print finished",
    "« {1} » est prête.":
        "“{1}” is ready.",
    "Impression arrêtée":
        "Print stopped",
    "« {1} » n'est plus en cours, elle en était à {2} %.":
        "“{1}” is no longer printing, it was at {2}%.",
    "Imprimante injoignable":
        "Printer unreachable",
    "Elle ne répond plus depuis 5 minutes, pendant « {1} ».":
        "It hasn't answered for 5 minutes, during “{1}”.",
    "Bobine vide":
        "Empty spool",
    "« {1} » est en pause. Recharge la bobine au même emplacement, puis touche Reprendre.":
        "“{1}” is paused. Load the spool in the same slot, then tap Resume.",
    "Problème d'impression":
        "Printing problem",
    "{1} (code {2})":
        "{1} (code {2})",
    "Paroi extérieure":
        "Outer wall",
    "Paroi intérieure":
        "Inner wall",
    "Remplissage":
        "Infill",
    "Surface du dessus":
        "Top surface",
    "Première couche":
        "First layer",
    "Accélération":
        "Acceleration",
    "Déplacements à vide":
        "Travel moves",
    "Débit du dessus":
        "Top surface flow",
    "Le plateau de ce projet est illisible":
        "This project's plate can't be read",
    "Caméra indisponible":
        "Camera unavailable",
    "Flux caméra illisible":
        "Camera stream unreadable",
    "La caméra a coupé le flux":
        "The camera cut the stream",
    "Caméra injoignable":
        "Camera unreachable",
    "Matière inconnue":
        "Unknown material",
    "Mode vase : les parois et le remplissage ne changent pas.":
        "Vase mode: walls and infill don't change.",
    "Fils entre les parties":
        "Stringing between parts",
    "déplacements dans la pièce":
        "travel moves inside the part",
    "Taille de la pièce non lue : si elle dépasse 10 cm, elle risque de se décoller.":
        "Part size not read: if it is over 10 cm, it may come off the bed.",
    "Garde le capot et la porte fermés, et aère la pièce : l'ABS et l'ASA dégagent des vapeurs.":
        "Keep the top cover and the door closed, and air the room: ABS and ASA give off fumes.",
    "Une seule couleur, sans le CANVAS : l'appli t'indiquera les branchements au moment d'imprimer.":
        "A single color, without the CANVAS: the app will show you how to connect everything when you print.",
    "Bordure anti-décollement":
        "Brim",
    "automatique":
        "automatic",
    "Paroi de protection":
        "Draft shield",
    "oui":
        "yes",
    "non":
        "no",
    "Écart des supports":
        "Support gap",
    "Déplacements de la buse":
        "Nozzle travel moves",
    "dans la pièce":
        "inside the part",
    "directs":
        "direct",
    "Vitesses":
        "Speeds",
    "celles du TPU":
        "those for TPU",
    "profil Elegoo":
        "Elegoo profile",
    "Motif de remplissage":
        "Infill pattern",
    "La pièce occupe presque tout le plateau : pas de place pour une bordure, elle risque de se décoller.":
        "The part takes up almost the whole bed: there is no room for a brim, it may come off.",
    "aucune":
        "none",
    "partielle":
        "partial",
    "Tu as déjà {1} favoris : enlève-en avant d'en ajouter":
        "You already have {1} favorites: remove some before adding more",
    "Ce dossier n'existe plus":
        "This folder no longer exists",
    "Ce favori n'existe plus":
        "This favorite no longer exists",
    "Donne un nom à ce dossier":
        "Give this folder a name",
    "Tu as déjà un dossier « {1} »":
        "You already have a folder named “{1}”",
    "Tu as déjà {1} dossiers : supprimes-en avant d'en créer":
        "You already have {1} folders: delete some before creating more",
    "Ce favori n'a pas d'image":
        "This favorite has no picture",
    "Image du favori illisible":
        "The favorite's picture can't be read",
    "Taille de l'envoi absente":
        "Missing upload size",
    "Fichier trop gros ({1} Mo maximum)":
        "File too big ({1} MB maximum)",
    "Jeton absent ou incorrect":
        "Missing or wrong token",
    "Cette version du serveur ne contient pas l'appli":
        "This server version doesn't contain the app",
    "Connexion en cours":
        "Connecting",
    "Image introuvable":
        "Picture not found",
    "Choisis une matière":
        "Choose a material",
    "Aucun profil connu pour cette matière : {1}. Convertis la pièce dans une autre.":
        "No known profile for this material: {1}. Convert the part to another one.",
    "Le modèle de cette pièce n'est plus sur le serveur. Ouvre de nouveau son 3MF ou son STL.":
        "This part's model is no longer on the server. Open its 3MF or STL again.",
    "Choisis une bobine":
        "Choose a spool",
    "Ce tranchage vient de la page de test":
        "This slicing comes from the test page",
    "Aperçu illisible":
        "Preview can't be read",
    "Pas de vue 3D pour cette pièce : elle a été tranchée avant cette version, ou ailleurs que dans l'appli.":
        "No 3D view for this part: it was sliced before this version, or outside the app.",
    "Pièce trop lourde pour être affichée en 3D":
        "Part too heavy to be shown in 3D",
    "Cette pièce ne peut pas être affichée en 3D":
        "This part can't be shown in 3D",
    "Connexion à Home Assistant en cours":
        "Connecting to Home Assistant",
    "Home Assistant refuse la connexion. Vérifie l'identifiant et le mot de passe.":
        "Home Assistant refuses the connection. Check the username and the password.",
    "Home Assistant est injoignable. Vérifie son adresse, et que Mosquitto est démarré.":
        "Home Assistant is unreachable. Check its address, and that Mosquitto is running.",
    "Connexion à Home Assistant perdue":
        "Connection to Home Assistant lost",
    "La prise choisie n'existe plus dans Zigbee2MQTT.":
        "The chosen plug no longer exists in Zigbee2MQTT.",
    "La prise ne répond plus sur le réseau Zigbee.":
        "The plug no longer answers on the Zigbee network.",
    "Zigbee2MQTT ne répond pas. Vérifie qu'il est démarré et relié à ce serveur MQTT.":
        "Zigbee2MQTT isn't answering. Check that it is running and connected to this MQTT server.",
    "L'imprimante ne répond pas : la température de la buse est inconnue.":
        "The printer isn't answering: the nozzle temperature is unknown.",
    "Extinction annulée : {1}.":
        "Turning off canceled: {1}.",
    "L'imprimante travaille ({1}). Attends la fin.":
        "The printer is working ({1}). Wait until it finishes.",
    "L'imprimante ne donne pas la température de la buse. Réessaie.":
        "The printer doesn't give the nozzle temperature. Try again.",
    "La prise n'est pas encore prête. Réessaie dans un instant.":
        "The plug isn't ready yet. Try again in a moment.",
    "La prise n'a pas confirmé. Vérifie son état dans Home Assistant.":
        "The plug didn't confirm. Check its state in Home Assistant.",
    "l'imprimante s'est remise au travail":
        "the printer started working again",
    "la buse a été remise en chauffe":
        "the nozzle is being heated again",
    "la buse n'a pas refroidi à temps":
        "the nozzle didn't cool down in time",
    "Profil {1} introuvable : {2}":
        "{1} profile not found: {2}",
    "Héritage en boucle dans le profil {1}":
        "Circular inheritance in profile {1}",
    "Le profil « {1} » n'est pas prévu pour {2}":
        "Profile “{1}” isn't made for {2}",
    "Le type doit être process ou filament":
        "The type must be process or filament",
    "Profil trop volumineux":
        "Profile too large",
    "Ce fichier n'est pas un profil JSON valide":
        "This file isn't a valid JSON profile",
    "Ce fichier n'est pas un profil ElegooSlicer (champ « name » absent)":
        "This file isn't an ElegooSlicer profile (the “name” field is missing)",
    "« {1} » est déjà le nom d'un profil officiel : renomme le tien":
        "“{1}” is already the name of an official profile: rename yours",
    "Initialisation":
        "Starting up",
    "Prête":
        "Ready",
    "Impression":
        "Printing",
    "Chargement du filament":
        "Loading filament",
    "Déchargement du filament":
        "Unloading filament",
    "Nivellement":
        "Leveling",
    "Calibration des températures":
        "Calibrating temperatures",
    "Calibration des vibrations":
        "Calibrating vibrations",
    "Autotest":
        "Self-test",
    "Mise à jour":
        "Updating",
    "Retour à l'origine":
        "Homing",
    "Réception d'un fichier":
        "Receiving a file",
    "Création du timelapse":
        "Creating the timelapse",
    "Arrêt d'urgence":
        "Emergency stop",
    "Reprise après coupure":
        "Resuming after a power cut",
    "Chauffe de la buse":
        "Heating the nozzle",
    "Chauffe du plateau":
        "Heating the bed",
    "Vérification du filament":
        "Checking the filament",
    "Coupe du filament":
        "Cutting the filament",
    "Retrait du filament":
        "Pulling out the filament",
    "Arrivée du nouveau filament":
        "Feeding the new filament",
    "Purge":
        "Purging",
    "Filament chargé":
        "Filament loaded",
    "Échec du chargement du filament":
        "Filament loading failed",
    "Filament déchargé":
        "Filament unloaded",
    "Échec du déchargement":
        "Unloading failed",
    "Terminée":
        "Completed",
    "Reprise":
        "Resuming",
    "Mise en pause":
        "Pausing",
    "En pause":
        "Paused",
    "En pause : bobine vide":
        "Paused: empty spool",
    "Arrêt en cours":
        "Stopping",
    "Arrêtée":
        "Stopped",
    "L'adresse de l'imprimante n'est pas réglée":
        "The printer's address isn't set",
    "Réglages modifiés":
        "Settings changed",
    "Imprimante injoignable ({1}) : {2}":
        "Printer unreachable ({1}): {2}",
    "Connexion refusée par l'imprimante":
        "Connection refused by the printer",
    "L'imprimante ne répond pas (mode « LAN Only » activé ?)":
        "The printer isn't answering (is “LAN Only” mode on?)",
    "Connexion à l'imprimante perdue":
        "Connection to the printer lost",
    "Imprimante introuvable à cette adresse. Vérifie l'IP, ou saisis son numéro de série.":
        "No printer found at this address. Check the IP, or enter its serial number.",
    "Connexion refusée par l'imprimante, vérifie le code d'accès ({1})":
        "Connection refused by the printer, check the access code ({1})",
    "Trop d'applications sont connectées à l'imprimante. Ferme-en une et patiente une minute.":
        "Too many apps are connected to the printer. Close one and wait a minute.",
    "Enregistrement refusé par l'imprimante : {1}":
        "Registration refused by the printer: {1}",
    "Imprimante hors ligne":
        "Printer offline",
    "L'imprimante n'a pas répondu":
        "The printer didn't answer",
    "État inconnu ({1})":
        "Unknown state ({1})",
    "L'imprimante n'est pas prête : {1}":
        "The printer isn't ready: {1}",
    "L'imprimante n'a pas reçu le fichier en entier":
        "The printer didn't receive the whole file",
    "Envoi interrompu : {1}":
        "Sending interrupted: {1}",
    "Envoi refusé par l'imprimante (HTTP {1})":
        "Sending refused by the printer (HTTP {1})",
    "Fichier absent de l'imprimante : {1}":
        "File not on the printer: {1}",
    "Ce fichier a plusieurs couleurs, mais aucune bobine n'est détectée":
        "This file has several colors, but no spool is detected",
    "Vérifie son écran.":
        "Check its screen.",
    "Commande acceptée, mais l'imprimante n'a pas démarré. {1}":
        "Command accepted, but the printer didn't start. {1}",
    "Le CANVAS est encore branché. Éteins l'imprimante, débranche son câble, puis rallume-la.":
        "The CANVAS is still plugged in. Turn off the printer, unplug its cable, then turn it back on.",
    "Aucun filament dans la tête. Charge le TPU depuis l'écran de l'imprimante.":
        "No filament in the head. Load the TPU from the printer's screen.",
    "Ce fichier a plusieurs couleurs : sans le CANVAS, il ne peut pas s'imprimer.":
        "This file has several colors: without the CANVAS, it can't be printed.",
    "Aucune bobine choisie pour la couleur {1}":
        "No spool chosen for color {1}",
    "La bobine {1} n'existe pas":
        "Spool {1} doesn't exist",
    "L'emplacement {1} est vide":
        "Slot {1} is empty",
    "La couleur {1} est tranchée pour du {2}, mais {3} contient du {4}":
        "Color {1} is sliced for {2}, but {3} contains {4}",
    "Aucune impression à mettre en pause":
        "No print to pause",
    "Aucune impression en pause":
        "No paused print",
    "Température entre 0 et {1} °C":
        "Temperature between 0 and {1} °C",
    "Lance d'abord le retour à l'origine":
        "Home the printer first",
    "Pas d'aperçu pour ce fichier":
        "No preview for this file",
    "Ce fichier est en cours d'impression":
        "This file is being printed",
    "L'imprimante a gardé le fichier":
        "The printer kept the file",
    "Interrompue":
        "Stopped",
    "En cours":
        "In progress",
    "Inconnu":
        "Unknown",
    "Ce timelapse n'est pas à créer":
        "This timelapse doesn't need to be created",
    "L'imprimante ne donne aucune vidéo pendant qu'elle travaille. Réessaie ensuite.":
        "The printer gives no video while it is working. Try again afterwards.",
    "Timelapse introuvable":
        "Timelapse not found",
    "L'imprimante ne donne aucun fichier pendant qu'elle travaille. Réessaie ensuite.":
        "The printer gives no file while it is working. Try again afterwards.",
    "Ce fichier n'est plus sur l'imprimante":
        "This file is no longer on the printer",
    "La vidéo n'est plus sur l'imprimante":
        "The video is no longer on the printer",
    "Une autre opération est en cours sur l'imprimante":
        "Another operation is in progress on the printer",
    "Ce fichier 3MF est illisible ou abîmé":
        "This 3MF file can't be read or is damaged",
    "Ce fichier 3MF est trop volumineux une fois décompressé":
        "This 3MF file is too large once decompressed",
    "{1} est anormalement gros dans ce 3MF":
        "{1} is abnormally large in this 3MF",
    "Ce 3MF vient de PrusaSlicer : ses réglages ne sont pas repris. Télécharge plutôt le STL du modèle.":
        "This 3MF comes from PrusaSlicer: its settings aren't used. Download the model's STL instead.",
    "Ce 3MF ne contient pas de réglages ElegooSlicer. Utilise le STL, ou ouvre-le dans ElegooSlicer et enregistre-le comme projet.":
        "This 3MF contains no ElegooSlicer settings. Use the STL, or open it in ElegooSlicer and save it as a project.",
    "Les réglages de ce 3MF sont illisibles":
        "This 3MF's settings can't be read",
    "Ce projet ne dit pas pour quelle imprimante il est prévu. Utilise le STL.":
        "This project doesn't say which printer it is made for. Use the STL.",
    "Ce projet est prévu pour une buse de {1} mm, la tienne est réglée sur {2} mm.":
        "This project is made for a {1} mm nozzle, yours is set to {2} mm.",
    "Il faut choisir {1} filament(s), un par couleur du projet":
        "You must choose {1} filament(s), one per project color",
    "Le G-code personnalisé ajouté par l'auteur à certaines couches a été retiré":
        "The custom G-code added by the author to some layers was removed",
    "Ce 3MF ne contient aucune pièce à imprimer":
        "This 3MF contains no part to print",
    "la pièce est trop grande ou mal placée pour le plateau de 256 × 256 mm":
        "the part is too big or badly placed for the 256 × 256 mm bed",
    "la pièce dépasse du plateau de 256 × 256 mm":
        "the part goes over the edge of the 256 × 256 mm bed",
    "deux pièces, ou une pièce et la tour de purge, se touchent":
        "two parts, or a part and the prime tower, touch each other",
    "les températures de ces filaments sont trop différentes":
        "the temperatures of these filaments are too different",
    "ce filament ne va pas avec cette face du plateau":
        "this filament doesn't suit this side of the build plate",
    "un réglage du projet est refusé par le slicer":
        "the slicer refuses one of the project's settings",
    "un réglage ne va pas avec le mode vase":
        "a setting doesn't suit vase mode",
    "le modèle est trop détaillé pour la mémoire du serveur":
        "the model is too detailed for the server's memory",
    "le modèle est trop détaillé":
        "the model is too detailed",
    "le fichier est illisible":
        "the file can't be read",
    "Serveur redémarré pendant le tranchage":
        "Server restarted during slicing",
    "Seuls les fichiers STL et 3MF sont acceptés":
        "Only STL and 3MF files are accepted",
    "Ce fichier n'est pas un STL valide":
        "This file isn't a valid STL",
    "Pas d'aperçu pour ce modèle":
        "No preview for this model",
    "Ce projet contient {1} plateau(x)":
        "This project contains {1} plate(s)",
    "Choisis un profil d'impression pour ce STL":
        "Choose a print profile for this STL",
    "Il faut choisir {1} filament(s), un par couleur":
        "You must choose {1} filament(s), one per color",
    "Un projet 3MF garde ses propres réglages d'impression":
        "A 3MF project keeps its own print settings",
    "Un STL s'imprime avec un seul filament":
        "An STL is printed with a single filament",
    "Réglage non modifiable : {1}":
        "Setting can't be changed: {1}",
    "Valeur refusée pour {1} : {2}":
        "Value refused for {1}: {2}",
    "Le G-code n'est pas prêt":
        "The G-code isn't ready",
    "Pas d'aperçu pour ce tranchage":
        "No preview for this slicing",
    "Ce tranchage est en cours":
        "This slicing is in progress",
    "Erreur interne, voir le journal du serveur":
        "Internal error, see the server log",
    "Le slicer oublie la tour de purge de cette pièce multicolore. Réessaie.":
        "The slicer leaves out the prime tower of this multicolor part. Try again.",
    "Le slicer a gardé plusieurs couleurs dans cette pièce : elle ne peut pas s'imprimer en TPU.":
        "The slicer kept several colors in this part: it can't be printed in TPU.",
    "Départ du G-code inattendu : la bobine directe n'a pas pu être préparée":
        "Unexpected G-code start: the direct spool couldn't be prepared",
    "La zone de la pièce ne sera pas nivelée : lignes de nivellement introuvables dans le G-code":
        "The part's area won't be leveled: leveling lines not found in the G-code",
    "Tranchage trop long, abandonné":
        "Slicing took too long, stopped",
    "code {1}":
        "code {1}",
    "raison inconnue":
        "unknown reason",
    "G-code produit pour {1}, refusé":
        "G-code produced for {1}, refused",
    "{1} : {2} demandé, {3} dans le G-code":
        "{1}: {2} requested, {3} in the G-code",
    "Pas d'aperçu dans le G-code":
        "No preview in the G-code",
    "Adresse de l'imprimante incorrecte : une IP comme 192.168.1.50 suffit":
        "Wrong printer address: an IP such as 192.168.1.50 is enough",
    "Numéro de série incorrect":
        "Wrong serial number",
    "Adresse de Home Assistant incorrecte : une IP comme 192.168.1.20 suffit":
        "Wrong Home Assistant address: an IP such as 192.168.1.20 is enough",
    "La buse doit être parmi : {1}":
        "The nozzle must be one of: {1}",
    "Directe":
        "Direct",
    "Ce profil est pour du {1}, mais {2} contient du {3}":
        "This profile is for {1}, but {2} contains {3}",
    "L'imprimante ne connaît pas « {1} {2} »":
        "The printer doesn't know “{1} {2}”",
    "Choisis d'abord un profil pour la bobine {1} ({2})":
        "First choose a profile for spool {1} ({2})",
    "Cette pièce est convertie en {1}, mais {2} contient du {3}":
        "This part is converted to {1}, but {2} contains {3}",
    "La bobine directe s'imprime seule, sans celles du CANVAS":
        "The direct spool prints on its own, without those of the CANVAS",
    "Tranché pour une buse de {1} mm, la tienne est réglée sur {2} mm. Il faut retrancher.":
        "Sliced for a {1} mm nozzle, yours is set to {2} mm. Slice it again.",
    "Cette pièce utilise une couleur sans bobine choisie. Il faut retrancher.":
        "This part uses a color with no spool chosen. Slice it again.",
    "La bobine {1} a changé depuis le tranchage ({2} avant, {3} maintenant). Il faut retrancher.":
        "Spool {1} has changed since slicing ({2} before, {3} now). Slice it again.",
    "La couleur de {1} a changé depuis le tranchage":
        "The color of {1} has changed since slicing",
    "Cette pièce mélange plusieurs matières : elles risquent de ne pas coller entre elles":
        "This part mixes several materials: they may not stick to each other",
    "L'envoi du fichier a échoué. Réessaie.":
        "The upload failed. Try again.",
    "L'imprimante a un problème de données. Réessaie plus tard ou redémarre-la.":
        "The printer has a data problem. Try again later or restart it.",
    "L'aperçu de cette pièce est introuvable.":
        "This part's preview can't be found.",
    "Aucun filament détecté. Charge une bobine avant d'imprimer.":
        "No filament detected. Load a spool before printing.",
    "Le code d'accès de l'imprimante est refusé. Vérifie-le dans les réglages.":
        "The printer's access code is refused. Check it in the settings.",
    "L'imprimante ne connaît pas cette commande. Son firmware est peut-être trop ancien ou trop récent.":
        "The printer doesn't know this command. Its firmware may be too old or too recent.",
    "L'imprimante n'arrive pas à ouvrir le dossier. Redémarre-la, puis réessaie.":
        "The printer can't open the folder. Restart it, then try again.",
    "L'imprimante refuse un des réglages envoyés. Réessaie.":
        "The printer refuses one of the settings sent. Try again.",
    "L'imprimante n'arrive pas à enregistrer le fichier. Redémarre-la, puis réessaie.":
        "The printer can't save the file. Restart it, then try again.",
    "Le code d'accès n'a pas pu être mis à jour. Réessaie.":
        "The access code couldn't be updated. Try again.",
    "L'imprimante n'arrive pas à supprimer le fichier. Redémarre-la, puis réessaie.":
        "The printer can't delete the file. Restart it, then try again.",
    "L'imprimante est occupée. Attends qu'elle ait fini, puis réessaie.":
        "The printer is busy. Wait until it finishes, then try again.",
    "Aucune impression n'est en cours.":
        "No print is in progress.",
    "La copie du fichier a échoué. Réessaie plus tard ou redémarre l'imprimante.":
        "Copying the file failed. Try again later or restart the printer.",
    "Cette impression n'existe plus dans l'historique. Actualise la liste.":
        "This print is no longer in the history. Refresh the list.",
    "Ce G-code n'est pas valide pour l'imprimante. Tranche à nouveau la pièce.":
        "This G-code isn't valid for the printer. Slice the part again.",
    "Clé USB non détectée. Rebranche-la ou redémarre l'imprimante.":
        "USB drive not detected. Plug it in again or restart the printer.",
    "La clé USB a été retirée. Remets-la, puis réessaie.":
        "The USB drive was removed. Put it back, then try again.",
    "La vidéo du timelapse n'a pas pu être créée. Réessaie plus tard ou redémarre l'imprimante.":
        "The timelapse video couldn't be created. Try again later or restart the printer.",
    "La vidéo du timelapse est introuvable. Actualise la liste.":
        "The timelapse video can't be found. Refresh the list.",
    "Le fichier à imprimer est introuvable sur l'imprimante. Actualise la liste.":
        "The file to print can't be found on the printer. Refresh the list.",
    "Le plateau n'a pas encore été nivelé.":
        "The bed hasn't been leveled yet.",
    "Un module de l'imprimante n'est pas détecté. Regarde sur son écran si sa mise à jour est terminée.":
        "One of the printer's modules isn't detected. Check on its screen whether its update is finished.",
    "Le fichier a été abîmé pendant l'envoi. Réessaie.":
        "The file was damaged while being sent. Try again.",
    "Il n'y a rien à annuler.":
        "There is nothing to cancel.",
    "L'annulation a échoué. Réessaie.":
        "Canceling failed. Try again.",
    "Bobine vide. Recharge-la dans le même emplacement, puis touche Reprendre.":
        "Empty spool. Reload it in the same slot, then tap Resume.",
    "Éteins l'imprimante et vérifie son branchement. Si ça revient, contacte Elegoo.":
        "Turn off the printer and check its wiring. If it happens again, contact Elegoo.",
    "Redémarre l'imprimante. Si ça revient, contacte Elegoo.":
        "Restart the printer. If it happens again, contact Elegoo.",
    "Le filament est resté coincé dans la tête. Retire-le à la main, buse froide et imprimante à l'arrêt.":
        "The filament is stuck in the head. Remove it by hand, with the nozzle cold and the printer stopped.",
    "Le filament n'avance plus dans la tête. Vérifie qu'il n'est ni coincé ni emmêlé, et que la buse n'est pas bouchée.":
        "The filament no longer moves in the head. Check that it is neither stuck nor tangled, and that the nozzle isn't clogged.",
    "La façade de la tête est mal fixée. Remets-la bien en place.":
        "The head's front cover is badly fitted. Put it back in place properly.",
    "Le levier du coupe-filament est resté enfoncé. Libère-le.":
        "The filament cutter lever has stayed pressed. Release it.",
    "Le plateau ne chauffe pas comme prévu. {1}":
        "The bed isn't heating as expected. {1}",
    "La sonde de température du plateau est débranchée. {1}":
        "The bed temperature sensor is disconnected. {1}",
    "La buse ne chauffe pas comme prévu. {1}":
        "The nozzle isn't heating as expected. {1}",
    "La sonde de température de la buse est débranchée. {1}":
        "The nozzle temperature sensor is disconnected. {1}",
    "La sonde de température de la buse est en court-circuit. {1}":
        "The nozzle temperature sensor is short-circuited. {1}",
    "La sonde de température du plateau est en court-circuit. {1}":
        "The bed temperature sensor is short-circuited. {1}",
    "La tête a trop chauffé et s'est mise en sécurité. Éteins l'imprimante et laisse-la refroidir.":
        "The head overheated and shut down for safety. Turn off the printer and let it cool down.",
    "Le plateau a trop chauffé et s'est mis en sécurité. Éteins l'imprimante et laisse-la refroidir.":
        "The bed overheated and shut down for safety. Turn off the printer and let it cool down.",
    "La sonde de température du caisson est débranchée. {1}":
        "The chamber temperature sensor is disconnected. {1}",
    "La sonde de température du caisson est en court-circuit. {1}":
        "The chamber temperature sensor is short-circuited. {1}",
    "La mise à zéro de la hauteur a échoué. Vérifie que le plateau est bien posé et que rien ne gêne la tête.":
        "Z homing failed. Check that the build plate is properly in place and that nothing blocks the head.",
    "Le capteur de vibrations ne répond pas. {1}":
        "The vibration sensor isn't answering. {1}",
    "Le capteur de pression donne des mesures anormales. {1}":
        "The pressure sensor gives abnormal readings. {1}",
    "Le ventilateur de la carte mère ne tourne pas normalement. Vérifie que rien ne le bloque.":
        "The mainboard fan isn't spinning normally. Check that nothing is blocking it.",
    "Le ventilateur de refroidissement de la tête ne tourne pas normalement. Vérifie que rien ne le bloque.":
        "The head cooling fan isn't spinning normally. Check that nothing is blocking it.",
    "Le ventilateur de la pièce ne tourne pas normalement. Vérifie que rien ne le bloque.":
        "The part fan isn't spinning normally. Check that nothing is blocking it.",
    "Le nivellement a échoué. Vérifie que le plateau est propre et bien posé, et que la buse est propre, puis réessaie.":
        "Leveling failed. Check that the build plate is clean and properly in place, and that the nozzle is clean, then try again.",
    "Le ventilateur auxiliaire ne tourne pas normalement. Vérifie que rien ne le bloque.":
        "The auxiliary fan isn't spinning normally. Check that nothing is blocking it.",
    "Le ventilateur du caisson ne tourne pas normalement. Vérifie que rien ne le bloque.":
        "The chamber fan isn't spinning normally. Check that nothing is blocking it.",
    "La carte mère ne communique plus avec la tête. {1}":
        "The mainboard no longer communicates with the head. {1}",
    "Le capteur de nivellement ne communique plus. {1}":
        "The leveling sensor no longer communicates. {1}",
    "Erreur système de l'imprimante. Si une bobine est vide, recharge-la ; sinon, redémarre l'imprimante.":
        "Printer system error. If a spool is empty, reload it; otherwise, restart the printer.",
    "Il fait trop chaud dans le caisson. Ouvre la porte ou retire le capot.":
        "It's too hot in the chamber. Open the door or remove the top cover.",
    "Le caisson a trop chauffé et s'est mis en sécurité. Éteins l'imprimante et laisse-la refroidir.":
        "The chamber overheated and shut down for safety. Turn off the printer and let it cool down.",
    "L'électronique des moteurs a trop chauffé. Éteins l'imprimante et laisse-la refroidir.":
        "The motor electronics overheated. Turn off the printer and let it cool down.",
    "La clé USB est pleine. Fais de la place ou change-la.":
        "The USB drive is full. Free some space or replace it.",
    "La clé USB est illisible. Rebranche-la ou change-la.":
        "The USB drive can't be read. Plug it in again or replace it.",
    "La mise à jour de l'imprimante a échoué. Redémarre-la, puis réessaie.":
        "The printer update failed. Restart it, then try again.",
    "La grille d'aération ne s'ouvre pas. Vérifie que rien ne la bloque.":
        "The air vent doesn't open. Check that nothing is blocking it.",
    "La grille d'aération ne se ferme pas. Vérifie que rien ne la bloque.":
        "The air vent doesn't close. Check that nothing is blocking it.",
    "Le moteur de l'axe X est en défaut. {1}":
        "The X axis motor has failed. {1}",
    "Le moteur de l'axe Y est en défaut. {1}":
        "The Y axis motor has failed. {1}",
    "Le moteur de l'axe Z est en défaut. {1}":
        "The Z axis motor has failed. {1}",
    "Le moteur qui pousse le filament est en défaut. {1}":
        "The filament feeding motor has failed. {1}",
    "Le CANVAS ne communique plus. Vérifie son câble, puis redémarre l'imprimante.":
        "The CANVAS no longer communicates. Check its cable, then restart the printer.",
    "Le moteur qui pousse le filament a un problème. Vérifie que le filament n'est pas coincé.":
        "The filament feeding motor has a problem. Check that the filament isn't stuck.",
    "Le filament n'a pas été coupé. Vérifie le coupe-filament.":
        "The filament wasn't cut. Check the filament cutter.",
    "Le filament n'a pas pu être chargé. Vérifie qu'il n'est pas emmêlé et que son bout est bien coupé.":
        "The filament couldn't be loaded. Check that it isn't tangled and that its end is cut cleanly.",
    "La tête détecte mal le filament. Retire celui qui reste dans la tête et dans le tube, puis reprends.":
        "The head detects the filament badly. Remove what is left in the head and in the tube, then resume.",
    "Aucun filament dans la tête. Il est peut-être cassé dans le tube : vérifie avant de reprendre.":
        "No filament in the head. It may have broken in the tube: check before resuming.",
    "Le fichier en cours d'impression n'est plus lisible. Relance l'impression.":
        "The file being printed can no longer be read. Start the print again.",
    "texturée":
        "textured",
    "lisse":
        "smooth",
    "La face {1} du plateau n'a pas encore été nivelée. (code {2})":
        "The {1} side of the plate hasn't been leveled yet. (code {2})",
    "L'imprimante a refusé, sans raison connue. Regarde son écran.":
        "The printer refused, for no known reason. Look at its screen.",
    "L'imprimante signale un problème. Regarde son écran.":
        "The printer reports a problem. Look at its screen.",
    "gyroïde":
        "gyroid",
    "grille":
        "grid",
    "rectiligne":
        "rectilinear",
    "zigzag":
        "zigzag",
    "lignes":
        "lines",
    "cubique":
        "cubic",
    "cubique adaptatif":
        "adaptive cubic",
    "triangles":
        "triangles",
    "trihexagonal":
        "tri-hexagonal",
    "nid d'abeille":
        "honeycomb",
    "nid d'abeille 3D":
        "3D honeycomb",
    "éclair":
        "lightning",
    "concentrique":
        "concentric",
    "hachures croisées":
        "crosshatch",
    "rectiligne aligné":
        "aligned rectilinear",
    "Changement de couleur : {1}":
        "Color change: {1}",
    "Tranchage introuvable":
        "Slicing not found",
    "Modèle introuvable":
        "Model not found",
    "Le slicer n'a produit aucun G-code : {1}":
        "The slicer produced no G-code: {1}",
    "Le slicer a échoué : {1}":
        "The slicer failed: {1}",
    "Arrêt demandé":
        "Stop requested",
    "L'imprimante s'arrêtera à la fin du nivellement.":
        "The printer will stop once leveling is done.",
    "L'imprimante s'arrêtera après l'étape en cours.":
        "The printer will stop after the current step.",
    "une impression a été lancée":
        "a print was started",
}
