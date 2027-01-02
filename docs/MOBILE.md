# Interface sur téléphone

Le sujet demande : « Bootstrap 5 pour une interface utilisable sur smartphone ». Voici comment c'est fait et comment le vérifier.

## Ce qui est en place

- **Bootstrap 5.3 (CSS)** : grille, cartes, formulaires, boutons, tableaux ; `viewport` avec `viewport-fit=cover`.
- **Barre du bas** construite avec les classes Bootstrap `nav nav-justified fixed-bottom d-lg-none` : visible sous 992 px, cachée sur ordinateur (le menu est alors en haut). Un visiteur y voit « Accueil », « Calendrier » et « Connexion ».
- **Tableaux** : dans `.table-responsive` ; sous 768 px ils deviennent des fiches (classe `table-fiches`, attribut `data-titre`).
- **Connexion** : pas de majuscule ni de correction automatique sur le matricule, clavier adapté (`enterkeyhint`), bouton « Afficher / Masquer » du mot de passe (`static/js/interface.js`, sans lui le champ reste normal).
- **Cibles tactiles** d'au moins 44 x 44 px sur téléphone (boutons, cases à cocher, liens isolés).
- **Images** : photos en WebP, logo allégé (12 Ko).

## Test automatique

```powershell
pip install -r requirements-dev.txt
python -m playwright install chromium
python manage.py test elections.tests_mobile
```

Le test ouvre Chromium avec un écran de 360, 390 et 768 px et vérifie : pas de défilement horizontal, cibles tactiles, barre du bas, onglet Connexion, bouton « Afficher », boutons des fiches. Sans Playwright, ces tests sont ignorés (pas d'échec). Sur GitHub, le job `mobile` les exécute.

## Audit Lighthouse (Chrome)

1. Lancer le site : `python manage.py runserver`.
2. Chrome > `F12` > onglet **Lighthouse** > mode **Mobile** > cocher Performance, Accessibilité, Bonnes pratiques, SEO > « Analyze page load ».
3. Ou en ligne de commande : `npx lighthouse http://127.0.0.1:8000/ --preset=desktop` (sans `--preset` : mode mobile).

Les mesures en local (serveur de développement, sans compression) donnent environ 93 à 96 en performance et 100 en accessibilité, bonnes pratiques et SEO.

## Essai sur un vrai téléphone (à faire avant le scrutin)

1. Ordinateur et téléphone sur le même Wi-Fi.
2. `python manage.py runserver 0.0.0.0:8000` (autoriser Python dans le pare-feu Windows si demandé). Ajouter l'adresse de l'ordinateur à `DJANGO_ALLOWED_HOSTS` dans `.env`.
3. Sur le téléphone : `http://ADRESSE-IP-DE-L-ORDINATEUR:8000/`.
4. Parcours à faire en vrai : connexion d'un étudiant, lecture des listes, vote en trois écrans, reçu ; puis connexion admin, liste des électeurs, scrutin.
5. Tester en portrait et en paysage, sur Android (Chrome) et iPhone (Safari) si possible.

Sans téléphone : dans Chrome, `F12` puis l'icône « appareil mobile » (Ctrl+Shift+M).
