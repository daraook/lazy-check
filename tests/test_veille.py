import sys, unittest
from unittest import mock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import veille as v
R = lambda n, s: dict(full_name=n, stargazers_count=s)
class T(unittest.TestCase):
    def test_domaines(self):
        self.assertTrue(v.lien_autorise("https://vm.tiktok.com/x/"))
        for u in ("http://tiktok.com/x", "https://eviltiktok.com/x", "https://tiktok.com.evil.io/x", "file:///etc/passwd", "https://127.0.0.1/"):
            self.assertFalse(v.lien_autorise(u), u)
    def test_depot_exact(self):
        self.assertEqual(v.choisir_depot("x", "a/x", R("a/x", 10), [])[1], "vérifié")
    def test_contrefacon(self):
        self.assertEqual(v.choisir_depot("x", "faux/x", R("faux/x", 2), [R("vrai/x", 9000)])[1], "à trancher")
    def test_proprietaire_faux(self):
        r, s, _ = v.choisir_depot("claude-ads", "AgenceClaude/claude-ads", None, [R("AgriciDaniel/claude-ads", 12131), R("b/claude-ads", 123)])
        self.assertEqual((r["full_name"], s), ("AgriciDaniel/claude-ads", "trouvé par recherche"))
    def test_doute(self):
        self.assertEqual(v.choisir_depot("x", None, None, [R("a/x", 300), R("b/x", 250)])[1], "à trancher")
    def test_introuvable(self):
        self.assertEqual(v.choisir_depot("x", None, None, [R("a/autre", 9)])[1], "introuvable")
    def test_homonyme_etoiles(self):
        e = [dict(image="x", lignes=["AgentReach", "★114.0k"])]
        self.assertEqual(v.etoiles_ecran("Agent Reach", e), 114000)
        self.assertEqual(v.choisir_depot("AgentReach", None, None, [R("b/agentreach", 263)], 114000)[1], "introuvable")
        self.assertEqual(v.choisir_depot("AgentReach", None, None, [R("b/agentreach", 263), R("p/Agent-Reach", 115000)], 114000)[0]["full_name"], "p/Agent-Reach")
    def test_peu_connu(self):
        self.assertEqual(v.choisir_depot("GSD", None, None, [R("n/gsd", 249)])[1], "à trancher")
    def test_imitation_jamais_proposee(self):
        self.assertEqual(v.choisir_depot("Cellebrite UFED", None, None, [R("inconnu/cellebrite-ufed", 1)]), (None, "introuvable", []))
    def test_depot_github_pages(self):
        self.assertEqual(v.choisir_depot("GTFOBins", None, None, [R("GTFOBins/GTFOBins.github.io", 14043)])[1], "trouvé par recherche")
    def test_ressource_cherchee_sur_github(self):
        d = dict(R("d/SecLists", 75000), html_url="https://github.com/d/SecLists", pushed_at="2026-12-01T", archived=False)
        e = lambda *l: [dict(image="x", lignes=list(l))]
        with mock.patch.object(v, "chercher_depots", return_value=[d]):
            f = dict(type="ressource", nom="SecLists", depot=None, categorie="Pentest", utilite="")
            v.verifier_ressource_github(f, dict(texte="Top GitHub Repos"), "", e("SecLists"))
            self.assertEqual((f["lien"], f["statut_lien"]), (d["html_url"], "trouvé par recherche"))
            f = dict(type="ressource", nom="SecLists", depot=None, categorie="Cours", utilite="")
            v.verifier_ressource_github(f, dict(texte="Un cours"), "", e("SecLists"))
            self.assertEqual((f["lien"], f["statut_lien"], f["candidats"]), (None, "à trancher", [d["html_url"]]))
            self.assertNotIn("etoiles", f)
    def test_site_web(self):
        ftk, faux = ("https://www.exterro.com/ftk-imager", "FTK Imager - Exterro"), ("https://ftkimager.com/", "FTK Imager")
        self.assertEqual(v.choisir_site("FTK Imager", [ftk, faux], [ftk]), (ftk[0], []))
        self.assertEqual(v.choisir_site("FTK Imager", [faux, ftk], [ftk]), (None, [faux[0], ftk[0]]))
        self.assertEqual(v.choisir_site("FTK Imager", [("https://github.com/x/ftk-imager", "FTK Imager"), ("https://autre.com/", "Rien à voir")], []), (None, []))
        self.assertEqual(v.choisir_site("PortSwigger", [("https://portswigger.net/", "Web Application Security - PortSwigger")] * 2, [("https://portswigger.net/web-security", "PortSwigger")])[0], "https://portswigger.net/")
    def test_web_en_panne_ne_bloque_pas(self):
        with mock.patch.object(v, "chercher_web", side_effect=RuntimeError("HTTP 202")):
            f = dict(nom="X", categorie=""); v.verifier_web(f)
        self.assertIn("en panne", f["statut_lien"])
    def test_homonymes_departages_par_le_sens(self):
        r = lambda n, s, d, *t: dict(R(n, s), description=d, topics=list(t))
        images = r("onevcat/Kingfisher", 24432, "A lightweight, pure-Swift library for downloading and caching images from the web.", "kingfisher", "swift")
        secrets = r("mongodb/kingfisher", 1389, "Detect secrets. Validate them live.", "secret-scanning")
        sens = "Sécurité secrets Détecter des secrets dans les dépôts."
        self.assertEqual(v.choisir_depot("Kingfisher", None, None, [images, secrets], None, sens), (secrets, "trouvé par recherche", []))
        # le projet connu correspond : l'homonyme ne le détrône pas
        self.assertEqual(v.choisir_depot("Kingfisher", None, None, [images, secrets], None, "Télécharger des images du web")[0], images)
        # un indice trop mince, ou un homonyme trop peu connu : on ne tranche pas, le plus proche du sens en tête
        petit = dict(secrets, stargazers_count=638)
        self.assertEqual(v.choisir_depot("Kingfisher", None, None, [images, petit], None, sens), (None, "à trancher", [petit, images]))
        # aucun ne correspond et deux sont connus
        self.assertEqual(v.choisir_depot("Kingfisher", None, None, [images, secrets], None, "Cuisine")[1], "à trancher")
        # seul de son nom, description vide ou étoiles vues à l'écran : comme avant
        self.assertEqual(v.choisir_depot("Kingfisher", None, None, [r("a/kingfisher", 5000, None)], None, sens)[1], "trouvé par recherche")
        self.assertEqual(v.choisir_depot("Kingfisher", None, None, [images, secrets], 24000, sens)[0], images)
    def test_nom_voisin(self):
        self.assertEqual(v.choisir_depot("UI UX Pro Max", None, None, [R("n/ui-ux-pro-max-skill", 90000)])[1], "à trancher")
    def test_texte_facebook_sans_compteurs(self):
        i = dict(title="54K views | Sept outils | X", description="Sept outils")
        self.assertEqual(v.texte_publication("https://www.facebook.com/reel/123456/", i), "Sept outils")
        self.assertEqual(v.texte_publication("https://www.facebook.com/reel/123456/", dict(title="Seul")), "Seul")
        self.assertEqual(v.texte_publication("https://www.tiktok.com/@a/video/1", dict(title="A", description="B")), "A\nB")
    def test_site_seulement_si_ecrit(self):
        e = [dict(lignes=["xss-game.appspot.com/level1", "stationx.net/courses/complete-"])]
        desc = "HackHub: https://store.steampowered.com/app/2487070/ et www.exemple.org."
        self.assertEqual(v.site_ecrit("store.steampowered.com/app/2487070", desc, e), ("https://store.steampowered.com/app/2487070", "écrit dans la description"))
        self.assertEqual(v.site_ecrit("https://xss-game.appspot.com/level1", desc, e), ("https://xss-game.appspot.com/level1", "lu à l'écran"))
        for faux in ("https://hackhub.com", "store.steampowered.com", "stationx.net/courses/complete-", "javascript:alert(1)", None, ""):
            self.assertEqual(v.site_ecrit(faux, desc, e), (None, None))
    def test_site_garde_a_la_lecture(self):
        f = v.extraire_json('{"fiches":[{"type":"outil","nom":"X","site":"https://x.org/a"},{"type":"outil","nom":"Y","site":null}]}')
        self.assertEqual([x["site"] for x in f], ["https://x.org/a", None])
    def test_json_sale(self):
        f = v.extraire_json('Voici:\n```json\n{"fiches":[{"type":"outil","nom":"S","depot":"ETHAN / SELL","etapes":null},{"type":"pirate","nom":"z"}]}\n```')
        self.assertEqual((len(f), f[0]["depot"], f[0]["etapes"]), (2, "ETHAN/SELL", [])); self.assertEqual(f[1]["type"], "ressource")  # type inconnu : mal rangé vaut mieux que perdu
class Consigne(unittest.TestCase):
    def test_outils_d_une_astuce_gardent_leur_fiche(self):  # l'IA les fondait dans "etapes" : ni fiche, ni lien
        self.assertIn("AUSSI sa propre fiche outil", v.CONSIGNE)


if __name__ == "__main__": unittest.main()
