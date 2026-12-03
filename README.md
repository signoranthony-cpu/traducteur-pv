# Traducteur PV — FR ⇄ NL, 100 % local, sans aucune donnée transmise

Traduction automatique **français ⇄ néerlandais** de documents judiciaires (PV, pièces de
procédure, circulaires) **sans aucune connexion Internet**, en conservant la mise en page.
Distribué sous forme d'un **zip portable pour Windows** : rien à installer, pas de droits
administrateur, aucun document ne quitte le PC.

Conception : **Anthony Signor**.

<p align="center">
  <a href="https://github.com/signoranthony-cpu/traducteur-pv/releases/latest/download/TraducteurPV.zip">
    <img src="https://img.shields.io/badge/T%C3%89L%C3%89CHARGER-la%20derni%C3%A8re%20version%20(Windows%2C%20zip)-2ea44f?style=for-the-badge&logo=windows&logoColor=white" alt="Télécharger la dernière version" height="48">
  </a>
</p>

<p align="center"><sub>Décompresser le zip, puis double-cliquer sur <b>Traducteur PV.bat</b>. Aucune installation.
Au premier démarrage, les modèles de traduction sont téléchargés une seule fois.<br>
<a href="https://github.com/signoranthony-cpu/traducteur-pv/releases">Toutes les versions</a>
(dont le paquet complet, modèles inclus, pour les PC sans Internet)</sub></p>

> ⚠️ **Traduction automatique destinée à la compréhension d'un document, sans valeur officielle.**
> Elle ne remplace pas une traduction par un traducteur juré. **Toute pièce de procédure
> officielle à joindre au dossier ou à communiquer à une partie doit toujours faire l'objet
> d'une traduction par un traducteur juré.** Chaque document produit porte une mention en ce sens.

## Confidentialité et protection des données

L'outil a été conçu pour des pièces couvertes par le **secret de l'information (ou de l'instruction)** et le
**secret professionnel**, et contenant des **données à caractère personnel** (suspects,
victimes, témoins, numéros de registre national, comptes bancaires…). D'où un principe
unique : **aucune donnée ne quitte le poste de travail.**

| | Traducteur PV | Service de traduction en ligne |
|---|---|---|
| Où le document est traité | sur le PC de l'utilisateur, en mémoire | sur les serveurs du fournisseur |
| Transmission à un tiers | **aucune** | oui (fournisseur, souvent hors UE) |
| Sous-traitant au sens du RGPD | **aucun** | le fournisseur du service |
| Conservation / réutilisation par un tiers | **impossible** | selon les conditions du service |
| Connexion Internet nécessaire | **non** (sauf installation initiale des modèles) | oui |

Concrètement :

- **Traitement 100 % local.** Lecture du PDF/Word, reconnaissance de texte (OCR) et
  traduction s'exécutent sur le processeur du PC. Aucun service distant, aucune API, aucun
  compte, aucune télémétrie (les bibliothèques d'OCR sont forcées en mode hors ligne).
- **Modèles fournis avec le programme.** Le paquet complet (bouton ci-dessus) contient déjà
  les modèles de traduction : le poste de travail n'a jamais besoin d'Internet. Le paquet
  sans modèles peut les récupérer une fois avec `Installer les modeles.bat` (miroir
  signor.be, fichiers contrôlés par empreinte SHA-256, ou serveurs de l'Université
  d'Helsinki) : ce téléchargement va dans un seul sens et **ne transmet aucun document**.
  Dans le code, seul `app/pvtrad/models.py` contient un accès réseau ; il n'est appelé que
  par cette installation.
- **Rien n'est installé ni écrit ailleurs.** L'outil est un dossier portable : pas
  d'installation, pas de registre Windows, pas de service en arrière-plan. Les fichiers
  produits (document traduit, rapport, version bilingue) sont écrits **à côté du document
  source** (sous-dossier `traductions`) ou dans le dossier choisi par l'utilisateur, et
  relèvent donc des mêmes règles de classement et d'accès que la pièce d'origine. Le
  rapport cite les passages à vérifier : il contient des extraits du document.
- **Code ouvert et vérifiable.** L'ensemble du traitement est lisible dans ce dépôt ; le
  service informatique peut contrôler l'absence de flux sortants (par exemple en utilisant
  l'outil sur un poste sans réseau).

**Conséquences juridiques (à titre indicatif).** Parce qu'aucune donnée n'est communiquée
à un tiers, l'outil **n'emporte pas de violation du secret professionnel ni du secret de
l'information (ou de l'instruction)**, et **n'introduit ni transfert de données, ni sous-traitant, ni transfert
hors de l'Union européenne** au sens du RGPD et des règles applicables aux autorités
judiciaires (directive « police-justice » 2016/680, loi du 30 juillet 2018). Le traitement
des données reste celui que l'autorité effectue déjà sur ses propres dossiers, avec ses
propres moyens. L'usage de l'outil reste naturellement soumis aux règles internes de
sécurité informatique de l'organisation (poste, droits d'accès, classement des fichiers
produits).

## Fonctions

- **PDF natifs et scannés** : le texte est remplacé par sa traduction à la même place
  (cadres, tableaux, cachets et images conservés). Version bilingue côte à côte en option.
- **OCR hybride** pour les scans : Tesseract (rapide) ; relecture automatique par OnnxTR
  (plus précis) quand la lecture est médiocre. Réutilise la couche OCR existante d'un PDF
  « océrisé ». Pages blanches, photos et textes tournés laissés intacts.
- **Documents Word (.docx)** : corps, tableaux, en-têtes/pieds de page, zones de texte.
- **Archives .zip** : tous les PDF et .docx d'une archive (sous-dossiers, zip imbriqués) ;
  résultats rassemblés dans `NOM_traductions.zip` avec la même arborescence. Décompression
  dans un dossier temporaire local, effacé à la fin du traitement.
- **Glisser-déposer** : fichiers, dossiers et zip déposés depuis l'Explorateur dans la fenêtre.
- **Interface** en français ou en néerlandais (pastille FR | NL) : liste des documents avec
  aperçu de la page (original / traduction), options avancées rangées dans un menu.
- **Onglet « Texte »** : traduction de texte libre (copier-coller), comme un traducteur en ligne.
- **Dossiers mixtes / documents bilingues** : les pages, colonnes et passages déjà dans la
  langue cible sont laissés tels quels.
- **Terminologie belge** : mémoire de traduction (intitulés de formulaires de police, état
  civil, grades, juridictions, infractions, terminologie du nouveau Code pénal reprise des
  textes officiels publiés dans les deux langues), corrections NL → BE, noms propres protégés.
- **Contrôles** : nombres et dates, jours de la semaine, négations, omissions, répétitions —
  passages suspects listés dans un rapport (et surlignés en option).

Moteur de traduction : [Opus-MT / Tatoeba-MT](https://github.com/Helsinki-NLP/Tatoeba-Challenge)
(Université d'Helsinki) via [CTranslate2](https://github.com/OpenNMT/CTranslate2), int8, CPU.

## Comment ça marche : le pipeline de traduction

```mermaid
flowchart TD
    A[Document PDF ou Word] --> B{Type de page}
    B -->|texte natif| D[Analyse de la mise en page]
    B -->|scan avec couche OCR fiable| D
    B -->|scan sans texte| C[OCR Tesseract]
    C -->|lecture médiocre| C2[OCR précis OnnxTR]
    C --> D
    C2 --> D
    B -->|page blanche| Z[Page laissée telle quelle]
    D --> E[Langue par page, colonne et zone]
    E -->|déjà dans la langue cible| Z
    E --> F[Préparation des segments]
    F --> G[Traduction Opus-MT, phrase par phrase]
    G --> H[Remise en place et corrections]
    H --> I[Contrôles qualité]
    I --> J[Réécriture à la même place]
    J --> K[Document traduit, rapport, version bilingue]
```

1. **Classement des pages.** Chaque page est classée : texte natif, scan déjà « océrisé »
   (sa couche de texte est réutilisée si elle est de bonne qualité), scan à lire, page
   blanche (ignorée).
2. **Reconnaissance de texte (scans).** Tesseract lit la page en 1 à 2 secondes. Si la
   qualité mesurée est insuffisante (police difficile, fond gris…), la page est relue par
   OnnxTR, plus lent mais plus précis. Les lignes douteuses, les photos et les textes
   tournés sont écartés et restent visibles tels quels.
3. **Analyse de la mise en page.** Le texte est découpé en zones cohérentes : paragraphes,
   cellules de tableau, lignes de formulaire, colonnes (documents bilingues NL | FR). Les
   cadres et traits du document servent de limites.
4. **Langue.** La langue est déterminée pour le document, puis par page, par colonne et par
   zone : ce qui est déjà dans la langue cible n'est pas touché (dossiers mixtes).
5. **Préparation.** Avant le modèle :
   - les expressions connues sont remplacées par leur traduction imposée (**mémoire de
     traduction** : intitulés de PV, état civil, grades, juridictions, nouveau Code pénal…) ;
   - les **noms propres** (personnes, rues, localités, sociétés), les montants et les
     références sont protégés par des marqueurs que le modèle recopie sans les toucher ;
   - les titres (« Hoofdstuk 3. » → « Chapitre 3. »), sommaires et numéros de note sont
     traités à part.
6. **Traduction.** Opus-MT (réseau de neurones de traduction, ~300 Mo par sens) traduit
   phrase par phrase, en lot, sur le processeur.
7. **Remise en place.** Les marqueurs sont remplacés par les noms et expressions d'origine,
   puis les corrections de terminologie belge sont appliquées (ex. « officier van justitie »
   → « procureur des Konings »).
8. **Contrôles.** Chaque passage est comparé à l'original : nombres et dates, jour de la
   semaine, négations, longueur anormale (omission), répétitions. Les passages suspects
   sont listés dans le rapport (et surlignés en option).
9. **Réécriture.** Le texte d'origine est effacé sans toucher aux traits, cadres, images et
   cachets ; la traduction est écrite dans la même zone, en réduisant la police si
   nécessaire. Chaque page porte la mention « traduction automatique non officielle ».
10. **Sorties.** Document traduit, rapport de traduction, et en option version bilingue
    (original et traduction côte à côte).

Pour un document Word, les étapes 4 à 8 s'appliquent paragraphe par paragraphe et la
traduction reprend la mise en forme du paragraphe d'origine.

## Utilisation (utilisateur final)

1. Télécharger la [dernière version](https://github.com/signoranthony-cpu/traducteur-pv/releases/latest/download/TraducteurPV.zip) et la décompresser.
2. Lancer `Traducteur PV.bat`. Au premier démarrage, le programme propose de télécharger les
   modèles de traduction (une seule fois ; signor.be, sinon Université d'Helsinki).
3. PC de travail sans Internet : faire l'étape 2 sur un PC connecté, puis copier le dossier
   complet ; ou prendre le **paquet complet** (modèles inclus) dans les
   [versions publiées](https://github.com/signoranthony-cpu/traducteur-pv/releases).

Détails : [`LISEZMOI.txt`](LISEZMOI.txt).

## Structure

```
app/pvtrad/        code de l'application
  gui.py           interface (tkinter) : liste + aperçu, texte libre, options
  i18n.py          textes de l'interface en néerlandais
  pdfproc.py       PDF : extraction des zones, colonnes, réécriture, rapport
  docxproc.py      Word (.docx)
  ocr.py           OCR hybride Tesseract + OnnxTR
  engine.py        traduction : Opus-MT, mémoire, protections, glossaire
  textutils.py     langue, découpage en phrases, contrôles qualité
  models.py        installation des modèles (miroir signor.be vérifié par SHA-256, ou
                   conversion des modèles d'origine), export pour le miroir
  modeles_signor.json  empreintes SHA-256 des modèles publiés sur signor.be
  archive.py       archives .zip
  cli.py           ligne de commande
app/glossaires/    mémoire de traduction, corrections, noms protégés (éditables)
modeles/           emplacement des modèles (non versionnés)
scripts/           construction du paquet Windows portable
outils/            export des modèles installés pour le miroir signor.be
site/              page de téléchargement signor.be/traducteur-pv (voir site/LISEZMOI-serveur.md)
tests/             PV fictifs et tests sans modèle (traduction simulée)
*.bat              lanceurs Windows
```

## Publication des versions

À chaque changement du numéro de version (`app/pvtrad/__init__.py`) envoyé sur `main`, le
workflow `.github/workflows/publier.yml` construit sur GitHub le paquet Windows léger
(Python portable, bibliothèques, OCR ; modèles de traduction téléchargés au premier
démarrage) et le joint à la release de la version sous le nom `TraducteurPV.zip`, vers lequel
pointe le bouton de téléchargement. Relance manuelle : onglet *Actions* › « Publier la
version » › *Run workflow*. Le paquet complet (modèles inclus) est joint à la main, sous le nom
`TraducteurPV-complet.zip`.

## Développement

```bash
pip install pymupdf ctranslate2 sentencepiece pyyaml python-docx tesserocr pillow onnxtr onnxruntime
python tests/make_pv.py tests/data        # PV fictifs (FR, NL, Word)
python tests/run_tests.py                  # tests sans modèle
cd app && python -m pvtrad.cli fichier.pdf --simulation     # mise en page seule
cd app && python -m pvtrad.gui                               # interface
```

Paquet Windows portable (depuis Linux ou Windows, avec Internet) :

```bash
python scripts/build_windows.py            # -> dist/TraducteurPV-<version>.zip
```

## Auteur

Conception et développement : **Anthony Signor**.

## Licences

- Code de l'application : utilise **PyMuPDF (AGPL-3.0)** — en cas de diffusion de l'outil,
  son code source doit être mis à disposition sous une licence compatible AGPL.
- Python (PSF), CTranslate2 (MIT), SentencePiece (Apache-2.0), python-docx (MIT), lxml (BSD),
  Tesseract (Apache-2.0) / tesserocr (MIT) / tessdata_fast (Apache-2.0), OnnxTR / docTR
  (Apache-2.0), ONNX Runtime (MIT), OpenCV (Apache-2.0).
- tkinterdnd2 (MIT) / tkdnd (BSD) : glisser-déposer.
- Modèles Opus-MT / Tatoeba-MT : CC-BY 4.0 (Helsinki-NLP).
- Listes de mots `app/pvtrad/lexique/` : extraites de [wordfreq](https://github.com/rspeer/wordfreq),
  CC-BY-SA 4.0.
