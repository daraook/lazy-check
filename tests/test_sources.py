import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import veille as v

X = "https://x.com/a/status/1234567890123456789"


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        p = mock.patch.object(v, "DONNEES", Path(t.name)); p.start(); self.addCleanup(p.stop)

    def test_sites_reconnus(self):
        for u, site in ((X, "twitter"), ("https://www.reddit.com/r/netsec/comments/abc123/titre/", "Reddit"), ("https://vimeo.com/123456789", "vimeo"), ("https://exemple.org/x", None), ("https://github.com/a/b", None)):
            self.assertEqual((v.site_connu(u) or {}).get("site"), site, u)

    def test_processus_a_part(self):
        self.assertTrue(v.lien_autorise(X)); self.assertEqual(v.identifiant(X), "twitter-1234567890123456789")

    def test_adresses_locales_refusees(self):
        with mock.patch.object(v.subprocess, "run") as r:
            for u in ("https://192.168.1.1/v.mp4", "https://127.0.0.1/", "https://[::1]/", "https://localhost/x", "https://nas.local/x", "https://box.lan/x", "http://x.com/a/status/1", "https://x.com:8443/a", "https://moi:mdp@x.com/a", "file:///etc/passwd"):
                self.assertFalse(v.lien_autorise(u), u)
            r.assert_not_called()

    def test_identifiant_accepte_par_l_atelier(self):
        for s in (dict(site="un site: bizarre/é", id=None), dict(site="long", id="x" * 80), dict(site="a", id="../../etc")):
            with mock.patch.object(v, "reconnaitre", return_value=s): self.assertRegex(v.identifiant("https://exemple.com/v"), r"\A[A-Za-z0-9_-]{5,40}\Z")

    def test_suivi_retire(self):
        for u, attendu in ((X + "?s=20&t=abc", X), ("https://www.youtube.com/watch?v=abcdefghijk&si=xyz&utm_source=q", "https://www.youtube.com/watch?v=abcdefghijk"), ("https://www.instagram.com/reel/Cab/?igsh=zz", "https://www.instagram.com/reel/Cab/")):
            self.assertEqual(v.resoudre(u), attendu)

    def test_lien_court_vers_un_site_inattendu(self):
        rep = mock.MagicMock()
        with mock.patch("urllib.request.urlopen", return_value=rep):
            rep.__enter__.return_value.geturl.return_value = "https://192.168.1.1/admin"
            with self.assertRaises(ValueError): v.resoudre("https://t.co/abc")
            rep.__enter__.return_value.geturl.return_value = X + "?s=20"
            self.assertEqual(v.resoudre("https://t.co/abc"), X)

    def echec(self, message):
        def run(c, **k):
            if "gallery-dl" in c[0]: raise v.subprocess.CalledProcessError(1, c)
            return mock.Mock(returncode=1, stderr="ERROR: " + message)
        with mock.patch.object(v, "lien_autorise", return_value=True), mock.patch.object(v, "identifiant", return_value="twitter-1"), mock.patch.object(v.subprocess, "run", side_effect=run): v.recuperer(X)

    def test_compte_demande_abandon_immediat(self):
        with self.assertRaisesRegex(ValueError, "compte"): self.echec("[Reddit] x: Account authentication is required. Use --cookies")
        with self.assertRaisesRegex(RuntimeError, "not a bot"): self.echec("Sign in to confirm you're not a bot. login required")
        with self.assertRaises(RuntimeError): self.echec("Unable to download: timed out")

    def test_publication_en_images(self):
        def run(c, **k):
            m = v.DONNEES / "twitter-1/media"
            if "yt-dlp" in c[0]: return mock.Mock(returncode=1, stderr="No video could be found in this tweet")
            (m / "01.jpg").write_bytes(b"x"); (m / "01.jpg.json").write_text(json.dumps(dict(author=dict(name="moi"), content="texte du post")))
        with mock.patch.object(v, "lien_autorise", return_value=True), mock.patch.object(v, "identifiant", return_value="twitter-1"), mock.patch.object(v.subprocess, "run", side_effect=run): d = v.recuperer(X)
        self.assertEqual({k: v.lire(d / "meta.json")[k] for k in ("auteur", "texte", "duree")}, dict(auteur="moi", texte="texte du post", duree=0))

    def test_cookies_seulement_si_regles(self):
        for regle, attendu in ((None, False), ("cookies.txt", True)):
            with mock.patch.dict(v.REGLAGES, fichier_cookies=regle), mock.patch.object(v.subprocess, "run", return_value=mock.Mock(returncode=1, stderr="x")) as r:
                with self.assertRaises(RuntimeError): v.telecharger_video(v.DONNEES, X)
                self.assertEqual("--cookies" in r.call_args[0][0], attendu)


if __name__ == "__main__":
    unittest.main()
