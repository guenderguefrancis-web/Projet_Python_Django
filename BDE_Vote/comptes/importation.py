"""Import des étudiants depuis un fichier CSV ou Excel (.xlsx).

Principe : on LIT tout le fichier, on VALIDE toutes les lignes, et on n'écrit
dans la base que s'il n'y a aucune erreur (tout ou rien).
"""
import base64
import csv
import io
import unicodedata

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models.functions import Lower
from django.utils.crypto import get_random_string

from elections.models import InscriptionElectorale

from .models import Utilisateur

MAX_LIGNES_WEB = 300   # le hachage d'un mot de passe prend ~0,2 s : au-delà, utiliser la commande
ALPHABET_MDP = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # sans 0/O, 1/l/I

# Noms de colonnes acceptés (comparés sans accents, sans espaces, en minuscules)
COLONNES = {
    "matricule": {"matricule", "mat", "numeroetudiant"},
    "prenom": {"prenom", "prenoms"},
    "nom": {"nom", "nomprenom", "nomcomplet", "etudiant", "nometprenom"},
    "email": {"email", "mail", "courriel", "adresseemail", "adressemail"},
    "filiere": {"filiere", "classe", "niveau"},
}


# Titres de colonnes qui ressemblent à un mot de passe (jamais utilisés : voir message_colonnes_ignorees)
ALIAS_MOT_DE_PASSE = {"motdepasse", "motsdepasse", "mdp", "password", "passwd", "pwd", "motdepasseprovisoire"}


class ErreurFichier(Exception):
    """Fichier inutilisable (format, colonnes manquantes, trop de lignes...)."""


def normaliser(texte):
    texte = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode()
    return "".join(c for c in texte.lower() if c.isalnum())


def texte_cellule(valeur):
    """Convertit une cellule en texte propre (12345.0 -> « 12345 »)."""
    if valeur is None:
        return ""
    if isinstance(valeur, float) and valeur.is_integer():
        valeur = int(valeur)
    return str(valeur).strip()


def proteger_cellule(texte):
    """Empêche Excel d'exécuter une formule à l'ouverture d'un CSV."""
    texte = str(texte)
    return "'" + texte if texte[:1] in ("=", "+", "-", "@") else texte


# ---------- 1. Lecture ----------

def _lire_csv(fichier):
    contenu = fichier.read()
    try:
        texte = contenu.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = contenu.decode("cp1252")        # CSV enregistré par Excel (ANSI)
    premiere_ligne = texte.splitlines()[0] if texte.strip() else ""
    separateur = max(";,\t", key=premiere_ligne.count)
    return [list(ligne) for ligne in csv.reader(io.StringIO(texte), delimiter=separateur)]


def _lire_xlsx(fichier):
    from openpyxl import load_workbook
    try:
        classeur = load_workbook(fichier, read_only=True, data_only=True)
        return [list(ligne) for ligne in classeur.active.iter_rows(values_only=True)]
    except Exception:
        raise ErreurFichier("Fichier Excel illisible. Enregistrez-le au format .xlsx.")


def lire_lignes(fichier, limite=MAX_LIGNES_WEB):
    """Retourne une liste de (numéro de ligne, {matricule, nom, email, filiere})."""
    return lire_fichier(fichier, limite)[0]


def lire_fichier(fichier, limite=MAX_LIGNES_WEB):
    """Comme lire_lignes, mais retourne aussi les titres de colonnes NON reconnus (donc non importés).

    Retourne (lignes, colonnes_ignorees). Si le fichier a une colonne « prénom » en plus de « nom »,
    le nom enregistré est « prénom nom ».
    """
    nom = fichier.name.lower()
    if nom.endswith(".xlsx"):
        brutes = _lire_xlsx(fichier)
    elif nom.endswith(".csv"):
        brutes = _lire_csv(fichier)
    else:
        raise ErreurFichier("Format non pris en charge : utilisez un fichier .csv ou .xlsx.")

    # En-tête = première ligne non vide
    indices = [i for i, ligne in enumerate(brutes) if any(texte_cellule(c) for c in ligne)]
    if not indices:
        raise ErreurFichier("Le fichier est vide.")
    entete = brutes[indices[0]]
    colonne = {}
    for position, titre in enumerate(entete):
        for champ, alias in COLONNES.items():
            if normaliser(texte_cellule(titre)) in alias and champ not in colonne:
                colonne[champ] = position
    ignorees = [texte_cellule(t) for position, t in enumerate(entete)
                if texte_cellule(t) and position not in colonne.values()]
    manquantes = [c for c in ("matricule", "nom", "email") if c not in colonne]
    if manquantes:
        raise ErreurFichier("Colonne(s) manquante(s) : " + ", ".join(manquantes)
                            + ". En-têtes attendus : matricule, nom, email (et prenom, filiere, facultatifs).")

    lignes = []
    for i in indices[1:]:
        cellules = brutes[i]
        ligne = {champ: texte_cellule(cellules[pos]) if pos < len(cellules) else ""
                 for champ, pos in colonne.items()}
        prenom = ligne.pop("prenom", "")
        if prenom and ligne["nom"]:
            ligne["nom"] = f"{prenom} {ligne['nom']}"
        lignes.append((i + 1, ligne))       # i + 1 = numéro de ligne dans le tableur
    if not lignes:
        raise ErreurFichier("Le fichier ne contient aucun étudiant.")
    if limite and len(lignes) > limite:
        raise ErreurFichier(
            f"{len(lignes)} lignes : l'import web est limité à {limite}. "
            "Découpez le fichier ou utilisez la commande « python manage.py importer_etudiants »."
        )
    return lignes, ignorees


def est_colonne_mot_de_passe(titre):
    return normaliser(titre) in ALIAS_MOT_DE_PASSE


def message_colonnes_ignorees(ignorees):
    """Explique ce qui ne serait pas importé (texte affiché à l'administrateur)."""
    liste = ", ".join(f"« {t} »" for t in ignorees)
    message = f"Colonne(s) non reconnue(s), qui ne seraient PAS importées : {liste}. "
    if any(est_colonne_mot_de_passe(t) for t in ignorees):
        message += ("Les mots de passe ne sont jamais lus dans un fichier : le site en génère un par étudiant, "
                    "à télécharger après l'import. ")
    return message + ("Renommez la colonne (reconnues : matricule, prénom, nom, email, filière) "
                      "ou cochez « Ignorer les colonnes non reconnues » pour continuer.")


# ---------- 2. Validation (aucune écriture) ----------

def valider_lignes(lignes):
    """Retourne (lignes valides, erreurs). Une erreur = (numéro de ligne, message)."""
    erreurs, valides = [], []

    filieres = {}
    for valeur, libelle in Utilisateur.Filiere.choices:
        filieres[normaliser(valeur)] = valeur
        filieres[normaliser(libelle)] = valeur

    deja_vus_matricule, deja_vus_email = {}, {}
    for numero, ligne in lignes:
        matricule, nom, email = ligne["matricule"], ligne["nom"], ligne["email"].lower()
        filiere_brute = ligne.get("filiere", "")
        problemes = []

        if not matricule:
            problemes.append("matricule manquant")
        elif len(matricule) > 20:
            problemes.append("matricule trop long (20 caractères maximum)")
        if not nom:
            problemes.append("nom manquant")
        elif len(nom) > 100:
            problemes.append("nom trop long (100 caractères maximum)")
        try:
            validate_email(email)
        except ValidationError:
            problemes.append(f"e-mail invalide « {ligne['email']} »")

        filiere = None
        if filiere_brute:
            filiere = filieres.get(normaliser(filiere_brute))
            if filiere is None:
                problemes.append(f"filière inconnue « {filiere_brute} »")

        if matricule and matricule in deja_vus_matricule:
            problemes.append(f"matricule déjà présent à la ligne {deja_vus_matricule[matricule]}")
        if email and email in deja_vus_email:
            problemes.append(f"e-mail déjà présent à la ligne {deja_vus_email[email]}")
        deja_vus_matricule.setdefault(matricule, numero)
        deja_vus_email.setdefault(email, numero)

        if problemes:
            erreurs.append((numero, " ; ".join(problemes)))
        else:
            valides.append({"numero": numero, "matricule": matricule, "nom": nom,
                            "email": email, "filiere": filiere})

    # Contrôles avec la base : un e-mail ne peut pas appartenir à un autre matricule
    emails_en_base = {
        u["email_min"]: u["matricule"]
        for u in Utilisateur.objects.annotate(email_min=Lower("email"))
        .filter(email_min__in=[v["email"] for v in valides]).values("email_min", "matricule")
    }
    valides_ok = []
    for v in valides:
        proprietaire = emails_en_base.get(v["email"])
        if proprietaire is not None and proprietaire != v["matricule"]:
            erreurs.append((v["numero"], f"l'e-mail « {v['email']} » appartient déjà au matricule {proprietaire}"))
        else:
            valides_ok.append(v)
    erreurs.sort()
    return valides_ok, erreurs


# ---------- 3. Écriture ----------

def importer(valides, election=None):
    """Crée les comptes manquants (mot de passe provisoire aléatoire) et inscrit à l'élection.

    Un matricule déjà connu n'est pas recréé : il est seulement inscrit (si une élection est choisie).
    """
    existants = {u.matricule: u for u in Utilisateur.objects.filter(matricule__in=[v["matricule"] for v in valides])}
    rapport = {"crees": [], "deja_existants": 0, "nouvelles_inscriptions": 0,
               "deja_inscrits": 0, "election": election}
    try:
        with transaction.atomic():
            for v in valides:
                utilisateur = existants.get(v["matricule"])
                if utilisateur is None:
                    mot_de_passe = get_random_string(10, ALPHABET_MDP)
                    utilisateur = Utilisateur.objects.create_user(
                        v["matricule"], v["email"], v["nom"], password=mot_de_passe,
                        filiere=v["filiere"], role=Utilisateur.Role.ETUDIANT,
                        doit_changer_mot_de_passe=True,
                    )
                    rapport["crees"].append(
                        {"matricule": v["matricule"], "nom": v["nom"], "email": v["email"],
                         "mot_de_passe": mot_de_passe})
                else:
                    rapport["deja_existants"] += 1
                if election is not None:
                    _, cree = InscriptionElectorale.objects.get_or_create(
                        election=election, electeur_inscrit=utilisateur)
                    rapport["nouvelles_inscriptions" if cree else "deja_inscrits"] += 1
    except IntegrityError:
        raise ErreurFichier("Conflit avec des comptes existants (matricule ou e-mail déjà utilisé). Aucun compte créé.")
    return rapport


# ---------- 3 bis. Nouveaux mots de passe ----------

def electeurs_jamais_connectes(election):
    """Comptes inscrits à l'élection qui ne se sont jamais connectés (administrateurs exclus)."""
    return (Utilisateur.objects
            .filter(inscriptions__election=election, last_login__isnull=True)
            .exclude(role=Utilisateur.Role.ADMIN)
            .distinct().order_by("nom", "pk"))


def reinitialiser_mots_de_passe(utilisateurs):
    """Donne un nouveau mot de passe provisoire aléatoire à chaque compte (l'ancien cesse de marcher).

    Retourne la liste à remettre aux étudiants. Tout ou rien (une seule transaction).
    """
    rapport = []
    with transaction.atomic():
        for utilisateur in utilisateurs:
            mot_de_passe = get_random_string(10, ALPHABET_MDP)
            utilisateur.set_password(mot_de_passe)
            utilisateur.doit_changer_mot_de_passe = True
            utilisateur.save(update_fields=["password", "doit_changer_mot_de_passe"])
            rapport.append({"matricule": utilisateur.matricule, "nom": utilisateur.nom,
                            "email": utilisateur.email, "mot_de_passe": mot_de_passe})
    return rapport


# ---------- 4. Fichier des identifiants ----------

def identifiants_csv(crees):
    """Texte CSV (séparateur « ; ») des comptes créés, à remettre aux étudiants."""
    flux = io.StringIO()
    ecrivain = csv.writer(flux, delimiter=";")
    ecrivain.writerow(["matricule", "nom", "email", "mot_de_passe_provisoire"])
    for c in crees:
        ecrivain.writerow([proteger_cellule(c["matricule"]), proteger_cellule(c["nom"]),
                           c["email"], c["mot_de_passe"]])
    return flux.getvalue()


def identifiants_base64(crees):
    """Même fichier encodé pour un lien de téléchargement (data:) ; BOM pour Excel."""
    return base64.b64encode(("\ufeff" + identifiants_csv(crees)).encode("utf-8")).decode("ascii")
