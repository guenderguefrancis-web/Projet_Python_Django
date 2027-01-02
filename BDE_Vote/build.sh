#!/usr/bin/env bash
# Construction du site sur Render (lancé par render.yaml : « bash build.sh », depuis le dossier BDE_Vote).
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt -r requirements-prod.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput

# Instance de démonstration : prépare l'élection de démo (ne fait rien si elle existe déjà).
# Mettre DEMO_REINITIALISER=1 dans Render puis « Manual Deploy » pour tout remettre à zéro (votes effacés).
if [ "${DJANGO_MODE_DEMO:-0}" = "1" ]; then
  if [ "${DEMO_REINITIALISER:-0}" = "1" ]; then
    python manage.py preparer_demo --reinitialiser
  else
    python manage.py preparer_demo
  fi
fi
