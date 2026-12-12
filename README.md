# vols-france-maroc

Prix des vols France/Europe → Maroc pour le site Maroc Évasion, mis à jour
chaque jour par GitHub Actions avec l'API Aviasales (Travelpayouts).

- `bons-plans.json` : alertes prix de la section « Bons plans » de l'accueil
- `vols-prix.json` : prix habituels utilisés par le calculateur de budget

Le site lit ces fichiers sur `raw.githubusercontent.com` : pas besoin de
redéployer sur Netlify. Si le chargement échoue, il garde ses fichiers
`donnees/bons-plans.js` et `donnees/vols-prix.js`.

## Mise en place

1. Créer le dépôt **public** `vols-france-maroc` et y pousser ce dossier.
2. *Settings → Secrets and variables → Actions → New repository secret* :
   nom `AVIASALES_TOKEN`, valeur = votre jeton Travelpayouts.
3. *Actions → Mise à jour des vols → Run workflow* pour un premier lancement.

Ensuite la tâche tourne seule chaque jour à 5h17 UTC.

## Lancer à la main

```powershell
$env:AVIASALES_TOKEN = "votre-jeton"
python maj_vols.py
```

Ne jamais écrire le jeton dans un fichier du dépôt.
