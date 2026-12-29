# Utiliser PostgreSQL (Windows)

Sans configuration, le projet utilise SQLite. Pour PostgreSQL :

1. Installez PostgreSQL depuis https://www.postgresql.org/download/windows/
   et notez le mot de passe choisi pour l'utilisateur `postgres`.
2. Ouvrez « SQL Shell (psql) », appuyez sur Entrée jusqu'au mot de passe, puis tapez :

   ```sql
   CREATE DATABASE bde_vote ENCODING 'UTF8';
   ```

3. Dans le terminal de VS Code (dossier `BDE_Vote`), à refaire à chaque nouveau terminal :

   ```powershell
   $env:POSTGRES_DB = "bde_vote"
   $env:POSTGRES_PASSWORD = "votre_mot_de_passe"
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   .\venv\Scripts\python.exe manage.py migrate
   .\venv\Scripts\python.exe manage.py createsuperuser
   .\venv\Scripts\python.exe manage.py runserver
   ```

La base PostgreSQL est neuve : les comptes créés dans SQLite n'y sont pas.
Ne mettez jamais le mot de passe dans le code ni sur GitHub.
