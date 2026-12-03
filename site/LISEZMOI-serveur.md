# Publication sur signor.be

Arborescence à créer sur l'hébergement (dossier `traducteur-pv` à la racine du site) :

```
traducteur-pv/
├── index.html                      page de téléchargement (ce dossier)
├── .htaccess                       pas de listing du dossier, zip en téléchargement
├── TraducteurPV-complet.zip        paquet complet, modèles inclus (nom fixe = « dernière version »)
├── extensions/
│   └── OCR-precis.zip              OCR précis (facultatif : sinon téléchargé depuis GitHub)
└── modeles/
    ├── opusmt-fr-nl-ct2-int8.zip   modèles convertis (créés par « outils\Exporter les modeles pour signor.be.bat »)
    └── opusmt-nl-fr-ct2-int8.zip
```

## Mise à jour d'une version

1. Remplacer `TraducteurPV-complet.zip` (garder ce nom : le bouton pointe toujours dessus).
2. Mettre à jour le numéro de version dans `index.html` (`<span id="v">`).

## Modèles

Les fichiers de `modeles/` ne changent que si les modèles changent. Après un nouvel export,
le fichier `modeles_signor.json` produit par l'export remplace `app/pvtrad/modeles_signor.json`
dans le dépôt : il contient les empreintes SHA-256 que l'installateur vérifie avant d'accepter
un fichier téléchargé (un fichier modifié sur le serveur est refusé).
