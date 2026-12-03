"""Textes de l'interface en néerlandais (la clé est le texte français).

Pour corriger une traduction : modifier la valeur à droite. Un texte absent de ce tableau
s'affiche en français.
"""

NL = {
    # bandeaux, en-tête
    "Traducteur PV — français ⇄ néerlandais": "Traducteur PV — Frans ⇄ Nederlands",
    "Tout est traité sur ce PC : aucun document n'est envoyé sur Internet. Traduction non officielle, à relire.":
        "Alles wordt op deze pc verwerkt: er wordt geen enkel document naar het internet verstuurd. "
        "Niet-officiële vertaling, na te lezen.",
    "Les modèles de traduction ne sont pas encore installés.": "De vertaalmodellen zijn nog niet geïnstalleerd.",
    "Installer les modèles": "Modellen installeren",
    "Documents": "Documenten",
    "Texte libre": "Vrije tekst",
    "Options": "Opties",
    "Aide": "Help",
    "Prêt": "Klaar",
    "Conception : Anthony Signor": "Ontwerp: Anthony Signor",
    "Langue du programme": "Taal van het programma",
    # barre du bas
    "Sens de traduction": "Vertaalrichting",
    "Automatique (selon chaque document)": "Automatisch (per document)",
    "Français → néerlandais": "Frans → Nederlands",
    "Néerlandais → français": "Nederlands → Frans",
    "Traductions enregistrées à côté de chaque document": "Vertalingen opgeslagen naast elk document",
    "Traductions enregistrées dans {path}": "Vertalingen opgeslagen in {path}",
    "Traduire": "Vertalen",
    "Traduire le document": "Document vertalen",
    "Traduire les {n} documents": "De {n} documenten vertalen",
    "Arrêter": "Stoppen",
    # aperçu
    "Aperçu": "Voorbeeld",
    "Page {p} / {n}": "Pagina {p} / {n}",
    "Original": "Origineel",
    "Traduction": "Vertaling",
    "Choisissez un document\npour voir sa première page.": "Kies een document\nom de eerste pagina te zien.",
    "Contenu de l'archive :": "Inhoud van het archief:",
    "Archive illisible : {e}": "Onleesbaar archief: {e}",
    "Aperçu impossible : {e}": "Voorbeeld onmogelijk: {e}",
    "(document vide)": "(leeg document)",
    "Aperçu du texte ; la mise en forme Word est conservée à la traduction.":
        "Voorbeeld van de tekst; de Word-opmaak blijft bij de vertaling behouden.",
    "Aperçu disponible\nà la fin du traitement en cours.": "Voorbeeld beschikbaar\nna de huidige verwerking.",
    "Page scannée avec texte déjà reconnu : ce texte sera réutilisé.":
        "Gescande pagina met reeds herkende tekst: die tekst wordt hergebruikt.",
    "Page scannée : le texte sera lu par reconnaissance du texte scanné (OCR).":
        "Gescande pagina: de tekst wordt gelezen met tekstherkenning (OCR).",
    "Page sans texte : laissée telle quelle.": "Pagina zonder tekst: ongewijzigd gelaten.",
    "Page en texte : traduite directement.": "Pagina met tekst: rechtstreeks vertaald.",
    "Traduction.": "Vertaling.",
    "Traduction. Les passages à relire sont surlignés en jaune.":
        "Vertaling. Na te lezen passages zijn geel gemarkeerd.",
    # liste
    "Glissez ici vos PDF, documents Word ou archives .zip": "Sleep uw pdf's, Word-documenten of zip-archieven hierheen",
    "Ajoutez vos PDF, documents Word ou archives .zip": "Voeg uw pdf's, Word-documenten of zip-archieven toe",
    "(un dossier entier aussi)": "(ook een volledige map)",
    "Utilisez « Parcourir… » pour ajouter des fichiers": "Gebruik „Bladeren…” om bestanden toe te voegen",
    "Parcourir…": "Bladeren…",
    "ou un dossier…": "of een map…",
    "Tout retirer": "Alles verwijderen",
    "Retirer": "Verwijderen",
    "Aucun document": "Geen documenten",
    "1 document à traduire": "1 document te vertalen",
    "{n} documents à traduire": "{n} documenten te vertalen",
    "Aucun document pour l'instant.\nGlissez-les dans la fenêtre ou cliquez sur « Parcourir… ».":
        "Nog geen documenten.\nSleep ze in het venster of klik op „Bladeren…”.",
    "Ouvrir la traduction": "Vertaling openen",
    "Ouvrir le zip des traductions": "Zip met vertalingen openen",
    "Voir le rapport": "Verslag bekijken",
    "Ouvrir le dossier": "Map openen",
    "Afficher le journal détaillé": "Gedetailleerd logboek tonen",
    "Traduit — {name}": "Vertaald — {name}",
    "{k} passage(s) à relire, détaillés dans le rapport.": "{k} passage(s) na te lezen, zie het verslag.",
    # résumé d'un document
    "analyse…": "analyse…",
    "{n} page": "{n} pagina",
    "{n} pages": "{n} pagina's",
    "néerlandais → français": "Nederlands → Frans",
    "français → néerlandais": "Frans → Nederlands",
    "langue reconnue à la traduction": "taal wordt bij het vertalen herkend",
    "langue non reconnue": "taal niet herkend",
    "{n} page scannée": "{n} gescande pagina",
    "{n} pages scannées": "{n} gescande pagina's",
    "Word": "Word",
    "Archive · {n} document(s) ({p} PDF, {w} Word)": "Archief · {n} document(en) ({p} pdf, {w} Word)",
    "illisible : {e}": "onleesbaar: {e}",
    # états
    "En cours…": "Bezig…",
    "En cours — {p} %": "Bezig — {p} %",
    "Traduit": "Vertaald",
    "Traduit — {k} à relire": "Vertaald — {k} na te lezen",
    "{ok} traduit(s)": "{ok} vertaald",
    "{ok} traduit(s), {bad} en erreur": "{ok} vertaald, {bad} met fout",
    "Arrêté": "Gestopt",
    "Erreur (voir le journal)": "Fout (zie logboek)",
    # messages
    "Document {i} sur {n} — {name} : {msg}": "Document {i} van {n} — {name}: {msg}",
    "Terminé : {n} document(s) traduit(s). Choisissez un document pour ouvrir sa traduction.":
        "Klaar: {n} document(en) vertaald. Kies een document om de vertaling te openen.",
    "Arrêt demandé : fin du passage en cours…": "Stoppen gevraagd: de huidige passage wordt afgewerkt…",
    "Installation des modèles… (voir le journal détaillé)": "Modellen worden geïnstalleerd… (zie het logboek)",
    "Ajoutez d'abord un ou plusieurs documents.": "Voeg eerst een of meer documenten toe.",
    "Tous les documents sont déjà traduits. Les traduire à nouveau ?":
        "Alle documenten zijn al vertaald. Opnieuw vertalen?",
    "Les modèles de traduction ne sont pas installés.\nOuvrez « Options » puis « Installer les modèles ».":
        "De vertaalmodellen zijn niet geïnstalleerd.\nOpen „Opties” en daarna „Modellen installeren”.",
    "Ancien format Word (.doc) non pris en charge : ouvrez-le dans Word et enregistrez-le en .docx.":
        "Oud Word-formaat (.doc) wordt niet ondersteund: open het in Word en sla het op als .docx.",
    "Choisir des documents": "Documenten kiezen",
    "PDF, Word et zip": "Pdf, Word en zip",
    "Archive zip": "Zip-archief",
    "Choisir un dossier contenant des PDF, des .docx ou des .zip": "Een map kiezen met pdf's, .docx- of .zip-bestanden",
    # options
    "Options avancées": "Geavanceerde opties",
    "Surligner en jaune les passages à relire": "Na te lezen passages geel markeren",
    "Dates, nombres ou négations à vérifier (ils figurent toujours dans le rapport)":
        "Datums, getallen of ontkenningen om na te kijken (ze staan altijd in het verslag)",
    "Créer aussi une version bilingue": "Ook een tweetalige versie maken",
    "Original et traduction côte à côte (PDF)": "Origineel en vertaling naast elkaar (pdf)",
    "Relire toutes les pages scannées": "Alle gescande pagina's opnieuw lezen",
    "Refaire la reconnaissance du texte scanné (OCR), même si le PDF contient déjà un texte reconnu":
        "Tekstherkenning (OCR) opnieuw uitvoeren, ook als de pdf al herkende tekst bevat",
    "Enregistrer les traductions": "Vertalingen opslaan",
    "À côté de chaque document (dossier « traductions »)": "Naast elk document (map „traductions”)",
    "Dans un dossier choisi…": "In een gekozen map…",
    "Dossier où enregistrer les traductions": "Map voor de vertalingen",
    "Modèles de traduction : installés": "Vertaalmodellen: geïnstalleerd",
    "Modèles de traduction : à installer": "Vertaalmodellen: te installeren",
    "Fermer": "Sluiten",
    "Journal détaillé": "Gedetailleerd logboek",
    "1. Ajoutez des documents (glisser-déposer ou « Parcourir… »).\n2. Cliquez sur « Traduire ».\n"
    "3. Ouvrez la traduction et relisez les passages signalés dans le rapport.":
        "1. Voeg documenten toe (slepen of „Bladeren…”).\n2. Klik op „Vertalen”.\n"
        "3. Open de vertaling en lees de passages na die in het verslag vermeld staan.",
    # texte libre
    "Sens :": "Richting:",
    "Automatique": "Automatisch",
    "⇄ Inverser": "⇄ Omwisselen",
    "Effacer": "Wissen",
    "Copier la traduction": "Vertaling kopiëren",
    "Traduire  (Ctrl+Entrée)": "Vertalen  (Ctrl+Enter)",
    "Texte à traduire": "Te vertalen tekst",
    "Texte à traduire ({lang})": "Te vertalen tekst ({lang})",
    "Traduction ({lang})": "Vertaling ({lang})",
    "Traduction copiée.": "Vertaling gekopieerd.",
    "Traduction {s} → {t} en cours…": "Vertaling {s} → {t} bezig…",
    "{w} ligne(s) surlignée(s) à relire": "{w} gemarkeerde regel(s) na te lezen",
    "Traduction terminée.": "Vertaling klaar.",
    "Erreur : {e}": "Fout: {e}",
    "français": "Frans",
    "néerlandais": "Nederlands",
    # premier démarrage
    "Premier démarrage : les modèles de traduction doivent être téléchargés une seule fois "
    "(quelques centaines de Mo, quelques minutes).\n\n"
    "Source : signor.be, à défaut les serveurs de l'Université d'Helsinki. Seuls les modèles "
    "sont téléchargés ; aucun document n'est envoyé.\n\nTélécharger maintenant ?":
        "Eerste start: de vertaalmodellen moeten eenmalig gedownload worden "
        "(enkele honderden MB, enkele minuten).\n\n"
        "Bron: signor.be, anders de servers van de Universiteit van Helsinki. Alleen de modellen "
        "worden gedownload; er wordt geen enkel document verstuurd.\n\nNu downloaden?",
    "Téléchargement des modèles de traduction…": "Vertaalmodellen worden gedownload…",
    "Modèles installés : prêt à traduire.": "Modellen geïnstalleerd: klaar om te vertalen.",
    "Les modèles n'ont pas pu être téléchargés (pas d'accès Internet ou proxy).\n\n"
    "Solution : lancer le programme une fois sur un PC connecté à Internet, puis "
    "copier le dossier « modeles » sur ce PC. Le détail est dans le journal.":
        "De modellen konden niet gedownload worden (geen internettoegang of proxy).\n\n"
        "Oplossing: start het programma één keer op een pc met internet en kopieer daarna "
        "de map „modeles” naar deze pc. De details staan in het logboek.",
    "Premier démarrage : les modèles de traduction et l'OCR précis doivent être téléchargés "
    "une seule fois (quelques centaines de Mo, quelques minutes).\n\n"
    "Source : signor.be, à défaut les serveurs d'origine (Université d'Helsinki, GitHub). "
    "Seuls ces fichiers sont téléchargés ; aucun document n'est envoyé.\n\n"
    "Télécharger maintenant ?":
        "Eerste start: de vertaalmodellen en de nauwkeurige OCR moeten eenmalig gedownload worden "
        "(enkele honderden MB, enkele minuten).\n\n"
        "Bron: signor.be, anders de oorspronkelijke servers (Universiteit van Helsinki, GitHub). "
        "Alleen deze bestanden worden gedownload; er wordt geen enkel document verstuurd.\n\n"
        "Nu downloaden?",
    "L'OCR précis (relecture des scans difficiles, environ 200 Mo) n'est pas encore "
    "installé. Sans lui, les scans sont lus par l'OCR rapide seul.\n\n"
    "Le télécharger maintenant ? (une seule fois ; aucun document n'est envoyé)":
        "De nauwkeurige OCR (herlezen van moeilijke scans, ongeveer 200 MB) is nog niet "
        "geïnstalleerd. Zonder deze OCR worden scans alleen met de snelle OCR gelezen.\n\n"
        "Nu downloaden? (eenmalig; er wordt geen enkel document verstuurd)",
    "OCR précis (scans difficiles) : installé": "Nauwkeurige OCR (moeilijke scans): geïnstalleerd",
    "OCR précis (scans difficiles) : non installé": "Nauwkeurige OCR (moeilijke scans): niet geïnstalleerd",
    "Installer": "Installeren",
    # téléchargement, fin de traduction
    "modèles": "modellen",
    "modèle français → néerlandais": "model Frans → Nederlands",
    "modèle néerlandais → français": "model Nederlands → Frans",
    "OCR précis": "nauwkeurige OCR",
    "Téléchargement — {what} : {done} Mo sur {total} Mo ({pct} %) · reste {rest} Mo":
        "Downloaden — {what}: {done} MB van {total} MB ({pct} %) · nog {rest} MB",
    " · {speed} Mo/s · environ {eta}": " · {speed} MB/s · ongeveer {eta}",
    "Téléchargement — {what} : {done} Mo reçus": "Downloaden — {what}: {done} MB ontvangen",
    "Traduction terminée": "Vertaling klaar",
    "1 document traduit : {name}": "1 document vertaald: {name}",
    "{n} documents traduits.": "{n} documenten vertaald.",
    "{n} document(s) en erreur (voir le journal).": "{n} document(en) met fout (zie logboek).",
    "En attente": "Wachtend",
}
