import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from elections.journal import Action, noter


class Command(BaseCommand):
    help = ("Sauvegarde la base de données dans le dossier « sauvegardes/ » (SQLite : copie cohérente ; "
            "PostgreSQL : pg_dump). Les fichiers téléversés (dossier media/) sont à copier à part.")

    def add_arguments(self, parser):
        parser.add_argument("--dossier", default=str(settings.BASE_DIR / "sauvegardes"))
        parser.add_argument("--garder", type=int, default=0,
                            help="Ne garder que les N sauvegardes les plus récentes (0 = toutes)")

    def handle(self, *args, **options):
        dossier = Path(options["dossier"])
        dossier.mkdir(parents=True, exist_ok=True)
        horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
        moteur = connection.vendor

        if moteur == "sqlite":
            fichier = dossier / f"bde_vote_{horodatage}.sqlite3"
            destination = sqlite3.connect(fichier)
            try:
                connection.ensure_connection()
                connection.connection.backup(destination)     # copie cohérente, même si le site tourne
            finally:
                destination.close()
        elif moteur == "postgresql":
            if shutil.which("pg_dump") is None:
                raise CommandError("pg_dump est introuvable : installez les outils clients PostgreSQL.")
            base = connection.settings_dict
            fichier = dossier / f"bde_vote_{horodatage}.dump"
            environnement = {**os.environ, "PGPASSWORD": base.get("PASSWORD") or ""}
            resultat = subprocess.run(
                ["pg_dump", "-Fc", "-h", base.get("HOST") or "localhost", "-p", str(base.get("PORT") or 5432),
                 "-U", base.get("USER") or "postgres", "-f", str(fichier), base["NAME"]],
                env=environnement, capture_output=True, text=True)
            if resultat.returncode != 0:
                raise CommandError(f"pg_dump a échoué : {resultat.stderr.strip()}")
        else:
            raise CommandError(f"Sauvegarde non prévue pour « {moteur} » : utilisez l'outil de votre base.")

        os.chmod(fichier, 0o600)          # contient les comptes (mots de passe hachés)
        if options["garder"] > 0:
            anciennes = sorted(dossier.glob("bde_vote_*"), key=lambda f: f.stat().st_mtime, reverse=True)
            for ancienne in anciennes[options["garder"]:]:
                ancienne.unlink()
        noter(None, Action.SAUVEGARDE, fichier.name)
        self.stdout.write(self.style.SUCCESS(f"Sauvegarde créée : {fichier}"))
