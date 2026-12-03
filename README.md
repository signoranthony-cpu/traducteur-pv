# Traducteur PV — FR ⇄ NL, 100 % local

Traduction automatique **français ⇄ néerlandais** de documents judiciaires (PV, pièces de
procédure, circulaires) **sans aucune connexion Internet**, en conservant la mise en page.
Distribué sous forme d'un **zip portable pour Windows** : rien à installer, pas de droits
administrateur, aucun document ne quitte le PC.

> ⚠️ Traduction automatique destinée à la **compréhension** d'un document. Elle ne remplace
> pas une traduction par un traducteur juré. Chaque document produit porte une mention en ce sens.

## Fonctions

- **PDF natifs et scannés** : le texte est remplacé par sa traduction à la même place
  (cadres, tableaux, cachets et images conservés). Version bilingue côte à côte en option.
- **OCR hybride** pour les scans : Tesseract (rapide) ; relecture automatique par OnnxTR
  (plus précis) quand la lecture est médiocre. Réutilise la couche OCR existante d'un PDF
  « océrisé ». Pages blanches, photos et textes tournés laissés intacts.
- **Documents Word (.docx)** : corps, tableaux, en-têtes/pieds de page, zones de texte.
- **Onglet « Texte »** : traduction de texte libre (copier-coller), comme un traducteur en ligne.
- **Dossiers mixtes / documents bilingues** : les pages, colonnes et passages déjà dans la
  langue cible sont laissés tels quels.
- **Terminologie belge** : mémoire de traduction (intitulés de formulaires de police, état
  civil, grades, juridictions, terminologie du nouveau Code pénal tirée des versions
  officielles FR/NL de la COL 02/2026), corrections NL → BE, noms propres protégés.
- **Contrôles** : nombres et dates, jours de la semaine, négations, omissions, répétitions —
  passages suspects listés dans un rapport (et surlignés en option).

Moteur de traduction : [Opus-MT / Tatoeba-MT](https://github.com/Helsinki-NLP/Tatoeba-Challenge)
(Université d'Helsinki) via [CTranslate2](https://github.com/OpenNMT/CTranslate2), int8, CPU.

## Utilisation (utilisateur final)

1. Décompresser le zip de la version (onglet *Releases* ou `scripts/build_windows.py`).
2. **Une seule fois**, sur un PC avec Internet : `Installer les modeles.bat`
   (télécharge et convertit les modèles Opus-MT FR→NL et NL→FR, ~2 × 300 Mo).
3. Copier le dossier complet sur les PC de travail, puis lancer `Traducteur PV.bat`.

Détails : [`LISEZMOI.txt`](LISEZMOI.txt).

## Structure

```
app/pvtrad/        code de l'application
  gui.py           interface (tkinter) : onglets Documents et Texte
  pdfproc.py       PDF : extraction des zones, colonnes, réécriture, rapport
  docxproc.py      Word (.docx)
  ocr.py           OCR hybride Tesseract + OnnxTR
  engine.py        traduction : Opus-MT, mémoire, protections, glossaire
  textutils.py     langue, découpage en phrases, contrôles qualité
  models.py        installation/conversion des modèles Opus-MT
  cli.py           ligne de commande
app/glossaires/    mémoire de traduction, corrections, noms protégés (éditables)
modeles/           emplacement des modèles (non versionnés)
scripts/           construction du paquet Windows portable
tests/             PV fictifs et tests sans modèle (traduction simulée)
*.bat              lanceurs Windows
```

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

## Licences

- Code de l'application : utilise **PyMuPDF (AGPL-3.0)** — en cas de diffusion de l'outil,
  son code source doit être mis à disposition sous une licence compatible AGPL.
- Python (PSF), CTranslate2 (MIT), SentencePiece (Apache-2.0), python-docx (MIT), lxml (BSD),
  Tesseract (Apache-2.0) / tesserocr (MIT) / tessdata_fast (Apache-2.0), OnnxTR / docTR
  (Apache-2.0), ONNX Runtime (MIT), OpenCV (Apache-2.0).
- Modèles Opus-MT / Tatoeba-MT : CC-BY 4.0 (Helsinki-NLP).
