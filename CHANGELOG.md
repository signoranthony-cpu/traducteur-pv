# Historique

## 0.21.4
- Premier démarrage : modèles et OCR précis téléchargés en priorité depuis le miroir.

## 0.21.3
- Modèles de traduction disponibles sur le miroir (déjà convertis, contrôlés par empreinte
  SHA-256) : premier démarrage plus rapide, sans étape de conversion.

## 0.21.2
- Extension OCR précis construite de façon reproductible : même fichier, même empreinte d'une
  version à l'autre tant que ses bibliothèques ne changent pas (copie sur le miroir durable).

## 0.21.1
- Textes du programme et de la documentation : plus aucune mention de l'adresse du serveur
  miroir ; celle-ci est fournie au paquet lors de sa construction (variable du dépôt).

## 0.21
- Téléchargement des modèles suivi en détail dans la barre d'état : élément en cours, Mo reçus
  sur le total, pourcentage, Mo restants, débit et temps restant estimé (barre de progression
  réelle, y compris via le proxy Windows).
- Fin de traduction : petite fenêtre « Traduction terminée » avec « Ouvrir le dossier »
  (et « Ouvrir la traduction » pour un seul document), nombre de passages à relire et
  documents en erreur.

## 0.20.1
- Taille annoncée de l'OCR précis corrigée (environ 200 Mo) ; extension nettoyée.
- Paquet léger : environ 120 Mo (contre 340 Mo en 0.19).

## 0.20
- Paquet léger allégé : l'OCR précis (OnnxTR, relecture des scans difficiles) devient une
  extension séparée « OCR-precis.zip », téléchargée au premier démarrage avec les modèles de
  traduction (depuis GitHub), vérifiée par empreinte SHA-256. Sans elle, les
  scans sont lus par l'OCR rapide (Tesseract). Le paquet complet l'inclut.
- Fenêtre Options : état et installation de l'OCR précis.

## 0.19
- Premier démarrage : si les modèles de traduction manquent, le programme propose de les
  télécharger une seule fois (serveurs de l'Université d'Helsinki),
  avec suivi dans la barre d'état et message clair en cas d'échec (PC sans Internet).
- Paquet « léger » (sans modèles) téléchargeable depuis la page GitHub ; paquet complet
  avec modèles publié séparément à chaque version majeure.

## 0.18.3
- Sens de traduction par défaut : néerlandais -> français (au lieu d'automatique), dans
  l'onglet Documents comme dans l'onglet Texte libre ; « Automatique » reste disponible.

## 0.18.2
- Interface : boutons secondaires au style Windows (sans cadre noir), liste sans bordure,
  « ou un dossier… » à côté de « Parcourir… », flèches de l'aperçu plus lisibles et masquées
  sans PDF choisi, liste du sens de traduction élargie.

## 0.18.1
- Correctif : la fenêtre ne s'ouvrait plus (une fonction de l'interface portait le même nom
  qu'une fonction interne de tkinter). Test ajouté pour que cela ne se reproduise pas.
- Une erreur au démarrage de l'interface est désormais affichée et notée dans erreurs.log.

## 0.18
- Nouvelle interface « liste + aperçu » : zone de dépôt, liste des documents avec résumé
  (pages, langue reconnue, pages scannées) et état, aperçu de la page (original / traduction)
  avec indication de la reconnaissance du texte scanné, actions « Ouvrir la traduction »,
  « Voir le rapport », « Ouvrir le dossier », gros bouton Traduire / Arrêter.
- Options spéciales rangées dans une fenêtre « Options » (libellés expliqués) ; journal
  technique masqué (« Afficher le journal détaillé ») ; bandeau des modèles seulement s'ils manquent.
- Programme en français ou en néerlandais (pastille FR | NL, choix retenu dans parametres.json).

## 0.17
- Archives .zip : tous les PDF et .docx contenus (sous-dossiers, zip imbriqués) sont
  traduits ; résultats rassemblés dans « NOM_traductions.zip » avec la même arborescence.
  Noms de fichiers accentués des zip de l'Explorateur Windows correctement lus ; chemins
  dangereux et archives protégées par mot de passe refusés ; dossier temporaire effacé à la fin.
- Glisser-déposer de fichiers, dossiers et zip dans la fenêtre (extension tkdnd).
- Ligne de commande et « Traduire (glisser les PDF ici).bat » : zip acceptés.

## 0.16
- Adjectifs de nationalité et de langue (« Belgische », « Franse », « Nederlandse ») traduits :
  ils ne sont plus pris pour des noms propres.
- « en Charleroi », « en Gand » -> « à Charleroi », « à Gand » (les pays gardent « en »).
- Terminologie fixée : melder / meldster -> le requérant / la requérante ; « Bron » -> Source ;
  « Schrapping van ambtswege » -> radiation d'office ; « staat geseind » -> est signalé ;
  « Aan aanvankelijk PV » -> au PV initial ; « Wijze van identificatie » reconnu en milieu de ligne.
- Personne lésée : formules usuelles (se déclarer personne lésée, déclaration / qualité /
  statut de personne lésée, « Wenst na te denken om zich benadeelde te stellen »…), dans les
  deux sens.
- Noms de pays courants (Tchéquie, Albanie, Roumanie, Maroc, Turquie…), dans les deux sens.

## 0.15
- Mises à jour réellement prises en compte : le paquet 0.12 contenait le code précompilé
  (« unchecked-hash »), que Python réutilisait même après remplacement des fichiers .py.
  Les lanceurs vident désormais ce cache à chaque démarrage et l'application n'est plus
  précompilée. Conséquence : les corrections 0.10 à 0.14 n'étaient pas actives chez les
  utilisateurs ayant mis à jour par-dessus la 0.12 (dont la réduction de taille des PDF).
- Détection des pages à passer à l'OCR : une page dont le texte réel est trop peu abondant
  par rapport à ce qui y est dessiné est lue par OCR (image collée accompagnée d'un simple
  code-barres, lettres converties en tracés vectoriels).

## 0.14
- Rubriques en capitales traduites (GEZINSSITUATIE, INLICHTINGEN, VRIJHEIDSBEROVING…) :
  un mot en capitales n'est plus pris d'office pour un nom. Décision par lexique NL/FR
  (mots courants et mots composés) et par les noms relevés dans le document (« VERSTRAETEN
  Jan » -> VERSTRAETEN reste un nom partout) ; valeur d'un intitulé « Naam : » jamais traduite.
- Numéros protégés (registre national, téléphones, n° de PV, plaques), adresses web et
  e-mail jamais traduites ; un long nombre altéré par le modèle est remis à l'identique.
- Lignes à plusieurs intitulés (« Nationaliteit: Belg Beroep: Burgerlijke stand: ongehuwd »)
  traduites intitulé par intitulé.
- Passages déjà dans la langue cible (signalement en français dans un PV néerlandais) laissés
  tels quels, même en capitales.
- Mémoire : rubriques et formules des PV (Salduz, « persiste et signe », « Relatons que »,
  « coups et/ou blessures volontaires », attestation de dépôt de plainte…).
- OCR : traits de cadre lus comme « [ ( | » retirés ; taille du texte estimée par morceau
  (titres encadrés moins grands) ; « PRO JUSTITIA » corrigé.
- Correctif : erreur d'arrondi de PyMuPDF lors de l'ajustement du texte.

## 0.13
- Paquet complet avec modèles.
- Installation des modèles : miroir (modèles déjà convertis, vérifiés par empreinte
  SHA-256) avant les serveurs d'Helsinki ; archive convertie acceptée aussi en dépôt manuel.
- Export des modèles installés pour le miroir (outils/).
- Mention « Conception : Anthony Signor » ; avertissement sur la traduction jurée obligatoire
  pour les pièces officielles.
- OCR forcé hors ligne (aucune télémétrie, aucun téléchargement).

## 0.12
- Détection des colonnes (documents bilingues NL | FR, texte justifié « mot par mot ») :
  paragraphes reconstitués par colonne ; colonne déjà dans la langue cible laissée intacte.
- Mémoire : juridictions et institutions (Hof van Cassatie, raadkamer, Openbaar Ministerie…).

## 0.11
- Terminologie du nouveau Code pénal (textes officiels bilingues).
- Titres de structure (Chapitre 1er, Section 1re…), sommaires avec pointillés, numéros de
  note, montants « 2.080.000 » conservés.
- Moins de fausses alertes (préfixes niet-/non-, répétitions normales d'un texte juridique).
- Taille des PDF produits : polices fusionnées (41 Mo -> 1,3 Mo sur 70 pages).

## 0.10
- Noms propres protégés (majuscule en cours de phrase, localité avant une date, après un
  code postal) ; noms usuels des villes et provinces (Brugge -> Bruges…) ; formules de PV.

## 0.9
- OCR hybride : Tesseract, puis OnnxTR si la lecture est médiocre ; détection des pages
  blanches corrigée.

## 0.8
- OCR Tesseract (≈ 10× plus rapide) ; pages blanches ignorées ; textes tournés écartés.

## 0.7
- Opus-MT seul (NLLB retiré) ; lignes d'identité non fusionnées ; prénoms protégés ;
  `noms_proteges.txt` ; plusieurs intitulés par ligne ; masquage complet sur les scans.

## 0.6
- Moteur NLLB-200 en option (retiré en 0.7 : inventions sur les segments courts).

## 0.5
- TranslateGemma retiré ; onglet Texte ; documents Word ; langue par zone ; mémoire de
  traduction des intitulés ; protection des noms de rue ; contrôles des dates et des jours.

## 0.4
- Réutilisation de la couche OCR existante des PDF océrisés.

## 0.3
- Moteur TranslateGemma (llama.cpp) en option (retiré en 0.5 : trop lent, faits modifiés).

## 0.2
- OCR des pages scannées (OnnxTR).

## 0.1
- Première version : PDF natifs, Opus-MT, mise en page conservée, rapport, version bilingue.
