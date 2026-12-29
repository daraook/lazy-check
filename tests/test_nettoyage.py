import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bot, veille as v

URL = "https://www.tiktok.com/@c/video/7000000000000000001"
TEXTES = {"meta.json", "voix.json", "ecran.json", "brut.json", "fiches.json", "envois.json"}


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        p = mock.patch.object(v, "DONNEES", Path(t.name)); p.start(); self.addCleanup(p.stop)

    def dossier(self, nom="7000000000000000001", age=8, provisoire=False, sauf=()):
        d = v.DONNEES / nom
        (d / "media").mkdir(parents=True); (d / "images").mkdir()
        for f in ("media/video.mp4", "media/01.jpg", "media/son.mp3", "images/0001.jpg"):
            (d / f).write_bytes(b"x" * 1000)
        (d / "media/video.info.json").write_text("{}")
        contenu = {"meta": dict(id=nom, url=URL, texte="t", auteur="c", duree=5), "voix": "bonjour", "brut": dict(fiches=[]),
                   "ecran": [dict(image="images/0001.jpg", lignes=["texte"])], "fiches": [dict(nom="x", provisoire=provisoire)], "envois": {"1": "final"}}
        for k, c in contenu.items():
            if k not in sauf:
                p = d / f"{k}.json"; p.write_text(json.dumps(c)); os.utime(p, (time.time() - age * 86400,) * 2)
        return d

    def medias(self, d):
        return len(v.fichiers_lourds(d / "media") + v.fichiers_lourds(d / "images"))

    def test_vieux_nettoye_textes_gardes(self):
        d = self.dossier()
        self.assertEqual(v.nettoyer(7), (1, 4000))
        self.assertEqual(self.medias(d), 0)
        self.assertEqual({p.name for p in d.glob("*.json")}, TEXTES)
        self.assertTrue((d / "media/video.info.json").exists())
        self.assertEqual(v.nettoyer(7), (0, 0))

    def test_intouchables(self):
        L = [self.dossier("recent1", age=6), self.dossier("provis1", provisoire=True), *(self.dossier("sans" + e, sauf=(e,)) for e in ("fiches", "brut", "voix", "ecran", "meta"))]
        self.assertEqual(v.nettoyer(7), (0, 0))
        self.assertTrue(all(self.medias(d) == 4 for d in L))

    def test_envoi_recent_repousse(self):
        d = self.dossier(); os.utime(d / "envois.json")
        self.assertEqual(v.nettoyer(7), (0, 0))

    def test_sans_envoi_date_des_fiches(self):
        self.dossier(sauf=("envois",)); self.assertEqual(v.nettoyer(7)[0], 1)

    def test_manuel_zero(self):
        self.dossier(age=0); self.dossier("provis1", age=0, provisoire=True)
        self.assertEqual(v.nettoyer(0)[0], 1)

    def test_redaction_apres_nettoyage(self):
        d = self.dossier()
        self.assertEqual(len(v.preparer(d)[1]), 1)
        v.nettoyer(7)
        texte, images = v.preparer(d)
        self.assertEqual(images, []); self.assertIn("bonjour", texte)

    def test_recuperer_apres_nettoyage(self):
        d = self.dossier(); v.nettoyer(7)
        def telecharger(*a, **k):
            (d / "media/video.mp4").write_bytes(b"neuf"); (d / "media/video.info.json").write_text('{"uploader": "c", "duration": 5}')
            return mock.Mock(returncode=0)
        with mock.patch.object(v, "resoudre", lambda u: u), mock.patch.object(v, "identifiant", lambda u: d.name), \
             mock.patch.object(v, "texte_publication", lambda u, i: "t"), mock.patch.object(v.subprocess, "run", side_effect=telecharger) as run:
            self.assertEqual(v.recuperer(URL), d); run.assert_not_called()
            (d / "ecran.json").unlink()
            self.assertEqual(v.recuperer(URL), d); run.assert_called_once()
            self.assertTrue((d / "meta.json").exists() and v.video(d))

    def test_bot_une_fois_par_jour_et_survit(self):
        with mock.patch.object(v, "nettoyer", side_effect=OSError("disque")) as n:
            t = bot.nettoyage_quotidien(0); self.assertGreater(t, 0)
            self.assertEqual(bot.nettoyage_quotidien(t), t); n.assert_called_once()
        with mock.patch.dict(v.REGLAGES, garder_medias_jours=None), mock.patch.object(v, "nettoyer") as n:
            bot.nettoyage_quotidien(0); n.assert_not_called()


if __name__ == "__main__":
    unittest.main()
