import json, sys, tempfile, threading, time, unittest, urllib.error
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import atelier, bot, veille as v
A, B = "https://www.tiktok.com/@a/video/111111", "https://www.tiktok.com/@a/video/222222"
FICHE = [dict(type="astuce", nom="n", categorie="", utilite="u", etapes=[], limites="", source="s", createur="c", modele="m")]
class T(unittest.TestCase):
    """Le vrai enchaînement, avec des étapes simulées."""
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.base = Path(t.name); self.trace = []
        self.ia = threading.Event(); atelier.PRETS.clear(); bot.AVANCE = None
        def recuperer(lien):
            self.trace.append(("recuperer", lien[-6:]))
            d = self.base / lien[-6:]; d.mkdir(exist_ok=True); v.ecrire(d / "meta.json", dict(url=lien, auteur="a", texte="", duree=1)); return d
        def lourde(nom, d):
            if not (d / f"{nom}.json").exists(): self.trace.append((nom, d.name)); v.ecrire(d / f"{nom}.json", [])
        def rediger(d):
            self.trace.append(("ia", d.name)); self.ia.wait(5); v.ecrire(d / "brut.json", dict(fiches=FICHE)); self.trace.append(("ia finie", d.name))
        for o, n, x in ((v, "DONNEES", self.base), (bot, "FILE", self.base / "f.json"), (v, "recuperer", recuperer), (atelier, "lourde", lourde), (v, "rediger", rediger),
                        (v, "verifier", lambda d: v.ecrire(d / "fiches.json", FICHE)), (v, "rendu", lambda: 0), (bot, "envoyer_fiches", lambda d, m: True)):
            p = mock.patch.object(o, n, x); p.start(); self.addCleanup(p.stop)
        r = mock.patch.dict(v.REGLAGES, n8n="", n8n_arret_min=None, api_perso={}, agent=[]); r.start(); self.addCleanup(r.stop)
        v.ecrire(bot.FILE, [dict(lien=l, message=1, essais=0, apres=0) for l in (A, B)])
    def attendre(self, e):
        for _ in range(300):
            if e in self.trace: return
            time.sleep(0.01)
        self.fail(f"{e} absent de {self.trace}")
    def test_suivant_prepare_pendant_l_ia(self):
        t = threading.Thread(target=bot.traiter, args=(bot.file_lire()[0],)); t.start()
        self.attendre(("ecran", "222222")); self.assertNotIn(("ia finie", "111111"), self.trace)
        self.ia.set(); t.join(5); bot.traiter(bot.file_lire()[1])
        self.assertEqual([x for x in self.trace if x[0] == "recuperer"], [("recuperer", "111111"), ("recuperer", "222222")])  # rien en double
    def test_pas_d_avance_si_ia_locale_ou_lien_en_attente(self):
        self.ia.set()
        with mock.patch.dict(v.REGLAGES, agent=["x"]): bot.traiter(bot.file_lire()[0])
        v.ecrire(bot.FILE, [dict(lien=A, message=1, essais=0, apres=0), dict(lien=B, message=1, essais=1, apres=time.time() + 99)]); bot.traiter(bot.file_lire()[0])
        self.assertIsNone(bot.AVANCE)
    def test_avance_ratee_ne_gene_pas(self):
        self.ia.set(); vrai = v.recuperer
        def casse(l):
            if l == B: raise RuntimeError("réseau")
            return vrai(l)
        with mock.patch.object(v, "recuperer", casse): self.assertFalse(bot.traiter(bot.file_lire()[0])); bot.AVANCE.join(5)
    def test_etape_faite_n_attend_pas_le_suivant(self):
        atelier.preparer(A); libre, fini = threading.Event(), []
        def occupe():
            with atelier.LOCAL: libre.wait(5)
        o = threading.Thread(target=occupe); o.start(); time.sleep(0.05)
        t = threading.Thread(target=lambda: fini.append([atelier.etape("recuperer", dict(lien=A), None), atelier.etape("voix", dict(id="111111"), None), atelier.etape("ecran", dict(id="111111"), None)]))
        t.start(); t.join(2); libre.set(); o.join(); self.assertTrue(fini)
    def test_lien_mort_signale_sans_attendre_n8n(self):
        with mock.patch.dict(v.REGLAGES, n8n="http://127.0.0.1:1", n8n_arret_min=15), mock.patch.object(bot, "reveiller_n8n", side_effect=lambda: time.sleep(3)), \
             mock.patch.object(v, "recuperer", side_effect=ValueError("lien mort")):
            t = time.time()
            with self.assertRaises(ValueError): bot.traiter(bot.file_lire()[0])
            self.assertLess(time.time() - t, 1)
    def test_analyse_pendant_le_reveil_de_n8n(self):
        self.ia.set(); vu = []
        def reveil(): self.attendre(("ecran", "111111")); return True
        with mock.patch.dict(v.REGLAGES, n8n="http://127.0.0.1:1", n8n_arret_min=15), mock.patch.object(bot, "reveiller_n8n", reveil), mock.patch.object(bot, "par_n8n", lambda x: vu.append(x["lien"])):
            bot.traiter(bot.file_lire()[0])
        self.assertEqual(vu, [A])
    def test_nettoyage_pendant_l_avance(self):
        self.ia.set(); bot.traiter(bot.file_lire()[0])
        t = threading.Thread(target=lambda: (bot.nettoyage_quotidien(0), bot.synchroniser())); t.start(); t.join(5); self.assertFalse(t.is_alive())
class Pause(unittest.TestCase):
    def test_modeles_de_secours_en_pause_mais_jamais_le_premier(self):
        appels = []
        def http(url, corps=None, *a, **k):
            if not corps: return dict(data={})
            appels.append(json.loads(corps)["model"]); raise urllib.error.HTTPError(url, 429, "", {}, None)
        with tempfile.TemporaryDirectory() as t, mock.patch.object(v, "DONNEES", Path(t)), mock.patch.object(v, "http_json", http), mock.patch.object(v, "cle", return_value="x"), \
             mock.patch.object(v, "preparer", return_value=("t", [])), mock.patch.dict(v.REGLAGES, modeles=["un", "deux", "trois"]), mock.patch.object(v, "coupe"):
            d = Path(t) / "abcdef"; d.mkdir()
            for _ in range(2):
                with self.assertRaises(RuntimeError): v.openrouter(d)
            self.assertEqual(appels, ["un", "deux", "trois", "un"])
            v.ecrire(Path(t) / "modeles_pause.json", dict(deux=0, trois=0))
            with self.assertRaises(RuntimeError): v.openrouter(d)
            self.assertEqual(appels[4:], ["un", "deux", "trois"])
if __name__ == "__main__": unittest.main()
