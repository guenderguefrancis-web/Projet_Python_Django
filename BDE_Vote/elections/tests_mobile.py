"""Test de la vraie interface sur un téléphone simulé (Chromium piloté par Playwright).

Ces tests sont ignorés (et non en échec) si Playwright ou le navigateur n'est pas installé :
    pip install -r requirements-dev.txt
    python -m playwright install chromium
    python manage.py test elections.tests_mobile
"""
import datetime
import os
import unittest

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from comptes.models import Utilisateur
from elections.models import Election
from outils_tests import (DOSSIER_MEDIA, creer_admin, creer_candidature, creer_election, creer_utilisateur,
                          inscrire)

try:
    from playwright.sync_api import sync_playwright
except ImportError:          # Playwright absent : les tests sont simplement ignorés
    sync_playwright = None

LARGEURS_TELEPHONE = (360, 390)
LARGEUR_TABLETTE = 768

# Cibles tactiles : au moins 44 x 44 px (liens au milieu d'un texte exemptés, case cliquable par son libellé)
JS_AUDIT = """() => {
  const sel = 'a[href], button, input:not([type=hidden]), select, textarea, summary, label.choix';
  const petits = [];
  for (const e of document.querySelectorAll(sel)) {
    const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = e.getBoundingClientRect(); if (r.width === 0 || r.height === 0) continue;
    if (e.tagName === 'A' && cs.display === 'inline' && e.closest('p, li, td, span, div.small')) continue;
    if ((e.type === 'checkbox' || e.type === 'radio') && e.closest('label')) {
      if (e.closest('label').getBoundingClientRect().height >= 44) continue; }
    if (r.height < 44 || r.width < 44)
      petits.push(e.tagName.toLowerCase() + ' "' + (e.textContent || e.name || '').trim().slice(0, 25) + '" '
                  + Math.round(r.width) + 'x' + Math.round(r.height));
  }
  return {debord: document.documentElement.scrollWidth - window.innerWidth, petits: petits};
}"""


def _lancer_navigateur(playwright):
    """Chromium de Playwright, sinon un Chrome installé sur la machine ; None si rien n'est utilisable."""
    essais = [{}]
    for chemin in (os.environ.get("BDE_CHROME"), "/usr/bin/google-chrome", "/usr/bin/chromium"):
        if chemin and os.path.exists(chemin):
            essais.append({"executable_path": chemin})
    for options in essais:
        try:
            return playwright.chromium.launch(args=["--no-sandbox"], **options)
        except Exception:    # navigateur non installé
            continue
    return None


@unittest.skipIf(sync_playwright is None, "Playwright n'est pas installé (pip install -r requirements-dev.txt)")
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"], MEDIA_ROOT=DOSSIER_MEDIA,
)
class InterfaceTelephoneTest(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        # L'API synchrone de Playwright laisse une boucle asyncio active : Django doit l'accepter pour ses requêtes SQL
        cls._ancien_async = os.environ.get("DJANGO_ALLOW_ASYNC_UNSAFE")
        os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
        super().setUpClass()
        cls.playwright = sync_playwright().start()
        cls.navigateur = _lancer_navigateur(cls.playwright)
        if cls.navigateur is None:
            cls.playwright.stop()
            super().tearDownClass()
            cls._restaurer_environnement()
            raise unittest.SkipTest("Aucun navigateur : python -m playwright install chromium")

    @classmethod
    def _restaurer_environnement(cls):
        if cls._ancien_async is None:
            os.environ.pop("DJANGO_ALLOW_ASYNC_UNSAFE", None)
        else:
            os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = cls._ancien_async

    @classmethod
    def tearDownClass(cls):
        cls.navigateur.close()
        cls.playwright.stop()
        super().tearDownClass()
        cls._restaurer_environnement()

    def setUp(self):
        cache.clear()
        election = creer_election(statut=Election.Statut.VOTE)
        creer_candidature(election, "Alpha")
        creer_candidature(election, "Bravo")
        self.etudiant = creer_utilisateur("ETU1", nom="Étudiant Très Long Nom De Famille")
        inscrire(election, self.etudiant)
        for i in range(3):
            inscrire(election, creer_utilisateur(f"STU{i:02d}", nom=f"Étudiant Numéro {i}"))
        self.admin = creer_admin("ADM")

    # --- outils ---
    def _page(self, largeur, utilisateur=None, hauteur=800):
        contexte = self.navigateur.new_context(
            viewport={"width": largeur, "height": hauteur}, is_mobile=largeur < 992, has_touch=largeur < 992)
        if utilisateur is not None:
            self.client.force_login(utilisateur)
            contexte.add_cookies([{
                "name": settings.SESSION_COOKIE_NAME, "value": self.client.cookies[settings.SESSION_COOKIE_NAME].value,
                "url": self.live_server_url,
            }])
        self.addCleanup(contexte.close)
        return contexte.new_page()

    def _ouvrir(self, page, nom_url):
        page.goto(self.live_server_url + reverse(nom_url))
        page.wait_for_load_state("networkidle")

    def _pages(self):
        return [
            (None, ["accueil", "calendrier", "comptes:connexion", "comptes:mot_de_passe_oublie"]),
            (self.etudiant, ["accueil", "campagnes:listes", "vote:voter", "comptes:profil"]),
            (self.admin, ["gestion:tableau", "gestion:elections", "gestion:electeurs", "gestion:candidatures",
                          "gestion:scrutin", "gestion:importer", "gestion:journal"]),
        ]

    # --- tests ---
    def test_aucun_debordement_horizontal(self):
        for largeur in LARGEURS_TELEPHONE + (LARGEUR_TABLETTE,):
            for utilisateur, pages in self._pages():
                page = self._page(largeur, utilisateur)
                for nom in pages:
                    with self.subTest(largeur=largeur, page=nom, role=getattr(utilisateur, "role", "visiteur")):
                        self._ouvrir(page, nom)
                        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)

    def test_cibles_tactiles_d_au_moins_44_px(self):
        for utilisateur, pages in self._pages():
            page = self._page(390, utilisateur)
            for nom in pages:
                with self.subTest(page=nom, role=getattr(utilisateur, "role", "visiteur")):
                    self._ouvrir(page, nom)
                    self.assertEqual(page.evaluate(JS_AUDIT)["petits"], [])

    def test_barre_du_bas_visible_sur_telephone_absente_sur_ordinateur(self):
        telephone = self._page(390)
        self._ouvrir(telephone, "accueil")
        self.assertTrue(telephone.locator("nav.onglets").is_visible())
        ordinateur = self._page(1280)
        self._ouvrir(ordinateur, "accueil")
        self.assertFalse(ordinateur.locator("nav.onglets").is_visible())
        self.assertTrue(ordinateur.locator("nav.menu-haut").is_visible())

    def test_visiteur_a_l_onglet_connexion_et_le_mene_au_formulaire(self):
        page = self._page(390)
        self._ouvrir(page, "accueil")
        onglet = page.locator("nav.onglets a", has_text="Connexion")
        self.assertTrue(onglet.is_visible())
        onglet.click()
        page.wait_for_load_state("networkidle")
        self.assertTrue(page.url.endswith(reverse("comptes:connexion")))
        self.assertTrue(page.locator("input[name=username]").is_visible())

    def test_connecte_n_a_pas_l_onglet_connexion(self):
        page = self._page(390, self.etudiant)
        self._ouvrir(page, "accueil")
        self.assertEqual(page.locator("nav.onglets a", has_text="Connexion").count(), 0)
        self.assertEqual(page.locator("nav.onglets a", has_text="Compte").count(), 1)

    def test_bouton_afficher_le_mot_de_passe(self):
        page = self._page(390)
        self._ouvrir(page, "comptes:connexion")
        champ = page.locator("input[name=password]")
        page.fill("input[name=password]", "secret")
        self.assertEqual(champ.get_attribute("type"), "password")
        page.click(".champ-mdp button")
        self.assertEqual(champ.get_attribute("type"), "text")
        page.click(".champ-mdp button")
        self.assertEqual(champ.get_attribute("type"), "password")

    def test_connexion_depuis_le_navigateur_avec_le_bouton_afficher(self):
        page = self._page(390)
        self._ouvrir(page, "comptes:connexion")
        page.fill("input[name=username]", "ETU1")
        page.fill("input[name=password]", "Mot-de-passe-123")
        page.click(".champ-mdp button")          # mot de passe visible au moment de l'envoi
        page.click("button[type=submit]")
        page.wait_for_load_state("networkidle")
        self.assertNotIn(reverse("comptes:connexion"), page.url)

    def test_liste_des_electeurs_les_boutons_restent_dans_la_fiche(self):
        page = self._page(360, self.admin)
        self._ouvrir(page, "gestion:electeurs")
        resultat = page.evaluate("""() => {
          const fiche = document.querySelector('table tbody tr'); const f = fiche.getBoundingClientRect();
          return [...fiche.querySelectorAll('button')].map(b => b.getBoundingClientRect().right - f.right);
        }""")
        self.assertTrue(resultat)
        for depassement in resultat:
            self.assertLessEqual(depassement, 1)
