# Répétition générale (à faire avant le vrai scrutin)

À faire sur une copie du site (base vide ou de test), avec des comptes fictifs. Cochez chaque ligne.

## Préparation
- [ ] Créer l'administrateur ; se connecter sur `/gestion/`.
- [ ] Créer une élection « Test » avec une plage de vote de 1 à 2 heures.
- [ ] Importer `exemple_etudiants.csv` (10 à 30 lignes dont 2 avec e-mail à vous).
- [ ] Importer un fichier avec une colonne en trop : l'import est bloqué et la colonne est nommée.
- [ ] Les mots de passe s'affichent ; télécharger le CSV ; imprimer la page.
- [ ] Un étudiant se connecte : le site lui impose de changer son mot de passe.
- [ ] Import avec la case « lien de première connexion » : l'e-mail arrive (ou s'affiche dans le terminal), sans mot de passe ; le lien choisit le mot de passe, connecte, et mène au bulletin si le vote est ouvert.
- [ ] Le lien ne marche qu'une fois ; « Envoyer le lien » dans la liste électorale en renvoie un.
- [ ] « Première connexion ou mot de passe oublié » : l'e-mail arrive, même réponse pour une adresse inconnue.
- [ ] 6 mauvais mots de passe sur `/admin/` : bloqué 15 minutes aussi.
- [ ] 6 mauvais mots de passe de suite : le compte est bloqué 15 minutes.

## Campagne
- [ ] Un directeur dépose une liste (logo, membres) et un programme (PDF).
- [ ] L'administrateur valide la liste ; refuse un programme avec un commentaire ; le directeur le voit.
- [ ] Un programme non validé n'est pas visible des étudiants.

## Vote
- [ ] Ouverture refusée sans liste validée ; acceptée sinon.
- [ ] Un 2e scrutin ne peut pas être créé pendant le vote.
- [ ] Un programme n'est plus modifiable, vote ouvert.
- [ ] Un étudiant vote ; revenir en arrière ou rouvrir la page : impossible de revoter.
- [ ] Double-clic sur « Confirmer » : un seul bulletin.
- [ ] Un non-inscrit ne peut pas voter.
- [ ] Vote blanc fonctionne.
- [ ] Le tableau de bord montre la participation (globale et par filière), jamais les voix.
- [ ] `python manage.py rappeler_votants --simuler` liste les bons destinataires.

## Clôture et résultats
- [ ] `python manage.py cloturer_votes_expires` clôture après l'heure de fin (ou clôture manuelle).
- [ ] Aucun résultat visible par les étudiants avant publication.
- [ ] Dépouillement, publication, export CSV (s'ouvre dans Excel sans formule parasite).
- [ ] « Imprimer / enregistrer en PDF » : une page propre, sans menus.
- [ ] Le journal (`/gestion/journal/`) retrace les actions, sans mot de passe ni choix de vote.

## Technique
- [ ] `python manage.py test` : tout passe.
- [ ] `sauvegarder_base` produit un fichier ; essai de restauration sur une autre base.
- [ ] Test sur téléphone (390 px) : connexion, vote, résultats.
- [ ] `DJANGO_DEBUG=0` + `check --deploy` : aucune erreur.
- [ ] Remettre la base à zéro (supprimer l'élection de test) avant le vrai scrutin.
