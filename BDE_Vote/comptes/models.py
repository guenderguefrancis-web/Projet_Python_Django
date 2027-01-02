from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UtilisateurManager(BaseUserManager):
    """Création des comptes : la connexion se fait avec le matricule."""

    def create_user(self, matricule, email, nom, password=None, **champs_supplementaires):
        if not matricule:
            raise ValueError("Le matricule est obligatoire.")
        utilisateur = self.model(
            matricule=matricule,
            email=self.normalize_email(email),
            nom=nom,
            **champs_supplementaires,
        )
        utilisateur.set_password(password)  # le mot de passe est toujours haché
        utilisateur.save(using=self._db)
        return utilisateur

    def create_superuser(self, matricule, email, nom, password=None, **champs_supplementaires):
        # Un superutilisateur est un administrateur de l'élection
        champs_supplementaires.setdefault("role", Utilisateur.Role.ADMIN)
        champs_supplementaires.setdefault("is_staff", True)
        champs_supplementaires.setdefault("is_superuser", True)
        return self.create_user(matricule, email, nom, password, **champs_supplementaires)


class Utilisateur(AbstractBaseUser, PermissionsMixin):
    class Filiere(models.TextChoices):
        L1BD = "L1BD", "L1 BD"
        L2BD = "L2BD", "L2 BD"
        L3BD = "L3BD", "L3 BD"
        L1MD = "L1MD", "L1 MD"
        L2MD = "L2MD", "L2 MD"
        L3MD = "L3MD", "L3 MD"
        M1 = "M1", "Master 1"
        M2 = "M2", "Master 2"

    class Role(models.TextChoices):
        ETUDIANT = "ETUDIANT", "Étudiant"
        DIRECTEUR = "DIRECTEUR", "Directeur de campagne"
        ADMIN = "ADMIN", "Administrateur"

    matricule = models.CharField(max_length=20, unique=True)
    nom = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    filiere = models.CharField(max_length=10, choices=Filiere.choices, null=True, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.ETUDIANT)

    # Vrai tant que l'étudiant utilise le mot de passe provisoire fourni par l'administration
    doit_changer_mot_de_passe = models.BooleanField(default=False)

    is_active = models.BooleanField(default=True)   # compte actif
    is_staff = models.BooleanField(default=False)   # accès au site /admin/

    objects = UtilisateurManager()

    USERNAME_FIELD = "matricule"            # identifiant de connexion
    REQUIRED_FIELDS = ["email", "nom"]      # demandés par createsuperuser

    def __str__(self):
        return f"{self.nom} ({self.matricule})"
