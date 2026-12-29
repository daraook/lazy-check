import json, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import atelier, bot, veille as v
BON = [dict(type="astuce", nom="n", categorie="", depot=None, utilite="u", dit_par_la_video="", limites="", etapes=[])]
class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.d = Path(self.t.name) / "abcdef"; self.d.mkdir()
        v.ecrire(self.d / "meta.json", dict(id="abcdef", url="https://www.tiktok.com/@a/video/1", auteur="a", texte="Super outil 24/7", duree=9))
        v.ecrire(self.d / "voix.json", "bonjour"); v.ecrire(self.d / "ecran.json", [dict(image="images/1.jpg", lignes=["proprio/depot"])])
        self.p = mock.patch.object(v, "DONNEES", Path(self.t.name)); self.p.start()
        r = mock.patch.dict(v.REGLAGES, api_perso={}, agent=[]); r.start(); self.addCleanup(r.stop)  # jamais la vraie IA de l'utilisateur
    def tearDown(self): self.p.stop(); self.t.cleanup()
    def sortie(self, **k): return json.dumps(k)
    def test_limite_opencode_reconnue(self):
        with self.assertRaises(v.QuotaEpuise): v.opencode_reponse(self.sortie(type="error", error=dict(type="provider.free-limit", message="Free usage limit reached.")))
    def test_reponse_opencode(self):
        self.assertEqual(v.opencode_reponse("bruit\n" + self.sortie(type="text", part=dict(text="{}"))), "{}")
    def test_limite_met_opencode_en_pause(self):
        with mock.patch.object(v, "opencode_modeles", return_value=["m-free", "n-free"]), mock.patch.object(v, "preparer", return_value=("t", [])), \
             mock.patch.object(v, "opencode_lancer", return_value=self.sortie(type="error", error=dict(type="provider.free-limit"))) as l:
            for _ in range(2):
                with self.assertRaises(v.QuotaEpuise): v.opencode(self.d)
            self.assertEqual(l.call_count, 1)
    def test_tout_en_panne_donne_une_fiche_provisoire_puis_remplacee(self):
        with mock.patch.object(v, "openrouter", side_effect=RuntimeError("x"), __name__="openrouter"), mock.patch.object(v, "opencode", side_effect=RuntimeError("y"), __name__="opencode"), \
             mock.patch.object(v, "google", side_effect=RuntimeError("z"), __name__="google"), \
             mock.patch.object(v, "github", return_value=dict(full_name="proprio/depot", stargazers_count=500, description="d")):
            v.rediger(self.d)
        b = v.lire(self.d / "brut.json"); self.assertTrue(b["provisoire"]); self.assertEqual([f["nom"] for f in b["fiches"]], ["Super outil 24/7", "depot"])
        self.assertFalse(v.redige(self.d))
        v.ecrire(self.d / "brut.json", dict(modele="m", fiches=BON)); self.assertTrue(v.redige(self.d))
    def test_pas_de_double_envoi(self):
        v.ecrire(self.d / "fiches.json", [dict(BON[0], source="https://x", createur="a", modele="m", provisoire=True)])
        with mock.patch.object(bot, "envoyer", return_value=True) as e:
            bot.envoyer_fiches(self.d, 5); bot.envoyer_fiches(self.d, 5); self.assertEqual(e.call_count, 1)
            v.ecrire(self.d / "fiches.json", [dict(BON[0], source="https://x", createur="a", modele="m")])
            bot.envoyer_fiches(self.d, 5); bot.envoyer_fiches(self.d, 5); self.assertEqual(e.call_count, 2)
    def test_identifiant_piege(self):
        for i in ("../../etc", "", "zzzzzzzz", None):
            with self.assertRaises(ValueError): atelier.etape("voix", dict(id=i), None)
        with self.assertRaises(ValueError): atelier.etape("rm", dict(id="abcdef"), None)
    def test_adresses_autorisees(self):
        for u in ("https://play.googleapis.com/log", "https://www.google-analytics.com/collect", "http://openrouter.ai/x", "https://openrouter.ai.evil.io/"):
            with self.assertRaises(ValueError): v.http_json(u)
    def test_google_ne_recoit_que_la_video(self):
        rep = dict(candidates=[dict(content=dict(parts=[dict(text=json.dumps(dict(fiches=BON)))]))])
        with mock.patch.object(v, "http_json", return_value=rep) as h, mock.patch.object(v, "choisir_images", return_value=[]), mock.patch.object(v, "cle", return_value="SECRET"):
            v.google(self.d)
        envoye = h.call_args[0][1].decode()
        for interdit in ("SECRET", str(Path.home()), "/home", "tiktok.com/@a"): self.assertNotIn(interdit, envoye)
        self.assertEqual(v.lire(self.d / "brut.json")["modele"], "google/" + v.REGLAGES["google_modeles"][0])
    def test_cle_en_double(self):
        p = Path(self.t.name) / "env"; p.write_text("A=vieux\nA='neuf'\n")
        with mock.patch.dict(v.REGLAGES, fichier_cles=str(p)): self.assertEqual(v.cle("A"), "neuf")
    def test_liens_facebook(self):
        for u, i in (("https://www.facebook.com/reel/1195289147628387?s=x&mibextid=y", "1195289147628387"), ("https://m.facebook.com/watch/?v=274175099429670&ref=z", "274175099429670"),
                     ("https://www.facebook.com/page/videos/un-titre/106560053808006/", "106560053808006"), ("https://www.facebook.com/page/posts/pfbid0AbC", "pfbid0AbC")):
            r = v.resoudre(u); self.assertEqual(v.identifiant(r), i); self.assertNotIn("mibextid", r)
        for u in ("https://facebook.com.evil.io/reel/1", "https://notfacebook.com/reel/1", "http://facebook.com/reel/1"): self.assertFalse(v.lien_autorise(u))
    def test_partage_facebook_redirige_vers_connexion(self):
        rep = mock.MagicMock(); rep.__enter__.return_value.geturl.return_value = "https://www.facebook.com/login/?next=https%3A%2F%2Fwww.facebook.com%2Freel%2F123456789%2F%3Frdid%3Dq"
        with mock.patch("urllib.request.urlopen", return_value=rep): self.assertEqual(v.resoudre("https://www.facebook.com/share/r/abc/"), "https://www.facebook.com/reel/123456789/")
        rep.__enter__.return_value.geturl.return_value = "https://www.facebook.com/login/?next=https%3A%2F%2Fevil.io%2Freel%2F1"
        with mock.patch("urllib.request.urlopen", return_value=rep), self.assertRaises(ValueError): v.resoudre("https://fb.watch/abc/")
    def test_lien_refuse_garde(self):
        with mock.patch.object(bot, "autorise", return_value=True), mock.patch.object(bot, "envoyer"):
            bot.recevoir(dict(message_id=3, text="https://exemple.org/x"))
        self.assertEqual(v.lire(Path(self.t.name) / "liens_refuses.json")[0]["lien"], "https://exemple.org/x")
    def test_prochain_quota(self):
        self.assertTrue(0 < bot.prochain_quota() - time.time() <= 86400 + 600)
if __name__ == "__main__": unittest.main()
