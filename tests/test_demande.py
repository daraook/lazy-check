import importlib.util, json, os, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import bot, veille as v
s = importlib.util.spec_from_file_location("a_la_demande", R / "n8n/a_la_demande.py"); ad = importlib.util.module_from_spec(s); s.loader.exec_module(ad)
FICHES = json.dumps(dict(fiches=[dict(type="astuce", nom="n", utilite="u", etapes=[])]))


class Docker:
    """Faux Docker : un conteneur, éteint ou allumé."""
    def __init__(self, debut=None, casse=False): self.debut, self.casse, self.appels = debut, casse, []
    def __call__(self, *a):
        self.appels.append(a[0])
        if a[0] == "start" and not self.casse: self.debut = "T1"
        if a[0] == "stop": self.debut = None
        return mock.Mock(stdout=f"true {self.debut}\n" if self.debut else "false x\n", stderr="panne", returncode=int(self.casse))


class Dossier(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = Path(t.name)
        for o, n, x in ((v, "DONNEES", self.t), (ad, "DRAPEAU", self.t / "d"), (ad, "ALLUME", self.t / "a"), (bot, "N8N_VOULU", self.t / "d")):
            p = mock.patch.object(o, n, x); p.start(); self.addCleanup(p.stop)


class Demande(Dossier):
    def lancer(self, d):
        (self.t / "d").touch()
        with mock.patch.object(ad, "docker", d), mock.patch.dict(v.REGLAGES, n8n_arret_min=0.005):
            r = ad.main(0.02)
        self.assertFalse((self.t / "d").exists())
        return r
    def test_allume_puis_eteint(self):
        d = Docker(); self.assertEqual(self.lancer(d), 0)
        self.assertIn("start", d.appels); self.assertEqual(d.appels[-1], "stop"); self.assertFalse((self.t / "a").exists())
    def test_lance_a_la_main_jamais_eteint(self):
        (self.t / "a").write_text("ancien")
        d = Docker("T0"); self.lancer(d); self.assertNotIn("stop", d.appels); self.assertNotIn("start", d.appels)
    def test_reprend_apres_un_plantage(self):
        (self.t / "a").write_text("T1"); d = Docker("T1"); self.lancer(d); self.assertEqual(d.appels[-1], "stop")
    def test_drapeau_oublie_ne_rallume_rien(self):
        (self.t / "d").touch(); os.utime(self.t / "d", (1, 1)); d = Docker()
        with mock.patch.object(ad, "docker", d): ad.main()
        self.assertEqual(d.appels, []); self.assertFalse((self.t / "d").exists())
    def test_panne_rend_la_main(self):
        self.assertEqual(self.lancer(Docker(casse=True)), 1)
    def test_bot_attend_que_n8n_soit_pret(self):
        (self.t / "d").write_text("pris")
        with mock.patch.object(bot, "n8n_pret", side_effect=[False, True]), mock.patch.object(bot.time, "sleep"): self.assertTrue(bot.reveiller_n8n())
    def test_bot_n_attend_pas_pour_rien(self):
        with mock.patch.object(bot, "n8n_pret", return_value=False), mock.patch.object(bot.time, "sleep"):
            self.assertFalse(bot.reveiller_n8n(prise=0)); self.assertFalse((self.t / "d").exists())
        with mock.patch.object(bot, "n8n_pret", return_value=False), mock.patch.object(bot.time, "sleep", side_effect=lambda _: (self.t / "d").unlink()):
            t = time.time(); self.assertFalse(bot.reveiller_n8n()); self.assertLess(time.time() - t, 2)


class IA(Dossier):
    def setUp(self):
        super().setUp(); self.d = self.t / "abcdef"; self.d.mkdir()
        v.ecrire(self.d / "meta.json", dict(url="https://x", auteur="a", texte="desc", duree=1)); v.ecrire(self.d / "voix.json", "bonjour"); v.ecrire(self.d / "ecran.json", [])
    def test_api_locale(self):
        recu = {}
        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                recu.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))), auth=self.headers.get("Authorization"))
                b = json.dumps(dict(choices=[dict(message=dict(content=FICHES))])).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            def log_message(self, *a): pass
        h = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=h.serve_forever, daemon=True).start(); self.addCleanup(h.server_close); self.addCleanup(h.shutdown)
        with mock.patch.dict(v.REGLAGES, api_perso=dict(url=f"http://127.0.0.1:{h.server_port}/v1/chat/completions", modele="local"), agent=[]): v.rediger(self.d)
        self.assertEqual(v.lire(self.d / "brut.json")["modele"], "local"); self.assertEqual(recu["model"], "local"); self.assertIsNone(recu["auth"]); self.assertIn("bonjour", recu["messages"][0]["content"])
    def test_agent(self):
        code = f"import sys,os; t=sys.stdin.read(); assert 'bonjour' in t and 'SECRET_X' not in os.environ; print({FICHES!r})"
        with mock.patch.dict(v.REGLAGES, api_perso={}, agent=[sys.executable, "-c", code]), mock.patch.dict(v.os.environ, SECRET_X="1"): v.perso(self.d)
        self.assertTrue(v.lire(self.d / "brut.json")["modele"].startswith("agent/python"))
    def test_adresses(self):
        for perso, url, ok in (("https://api.exemple.com/v1", "https://api.exemple.com/v1", True), ("https://api.exemple.com/v1", "https://autre.com/", False), ("", "http://127.0.0.1:1/", False),
                               ("http://api.exemple.com/v1", "http://api.exemple.com/v1", False), ("http://localhost:11434/v1", "http://localhost:11434/v1", True), ("http://localhost:11434/v1", "http://localhost:22/", False)):
            with mock.patch.dict(v.REGLAGES, api_perso=dict(url=perso)): self.assertEqual(v.adresse_permise(url), ok, (perso, url))
    def test_cle_absente_passe_au_suivant(self):
        (self.t / "vide").write_text("A=\n")
        with mock.patch.dict(v.REGLAGES, fichier_cles=str(self.t / "vide"), api_perso={}, agent=[]), mock.patch.object(v, "opencode", side_effect=RuntimeError("x"), __name__="opencode"), \
             mock.patch.object(v, "brute") as b:
            v.rediger(self.d); b.assert_called_once()
        self.assertFalse((self.d / "envoye_a_google.json").exists())


if __name__ == "__main__":
    unittest.main()
