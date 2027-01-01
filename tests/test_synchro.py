import io, os, sys, tempfile, time, unittest, urllib.error
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bot, veille as v
F = dict(type="outil", nom="x", categorie="", utilite="u", etapes=[], limites="", statut_lien="vérifié", lien="https://github.com/a/x", source="https://www.tiktok.com/@c/video/1", createur="c", modele="m")
class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.base = Path(t.name); bot.MOI = "42"; bot.RATES.clear()
        for c, n, x in ((v, "DONNEES", self.base), (bot, "FILE", self.base / "file_attente.json")):
            p = mock.patch.object(c, n, x); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(bot, "envoyer", return_value=dict(message_id=1)); self.envoi = p.start(); self.addCleanup(p.stop)
    def dossier(self, nom, age=3600, envois=None, **k):
        d = self.base / nom; d.mkdir(); v.ecrire(d / "fiches.json", [dict(F, **k)])
        os.utime(d / "fiches.json", (time.time() - age,) * 2)
        if envois is not None: v.ecrire(d / "envois.json", envois)
        return d
    def test_ancien_jamais_envoye(self):
        d = self.dossier("ancien01"); date = (d / "fiches.json").stat().st_mtime
        bot.preparer_synchro()
        self.assertEqual(bot.a_envoyer(), [])
        self.assertEqual((d / "envois.json").stat().st_mtime, date)  # le nettoyage à 7 jours n'est pas repoussé
        bot.synchroniser(); self.envoi.assert_not_called()
    def test_nouveau_envoye_une_fois(self):
        bot.preparer_synchro(); self.dossier("nouveau1")
        bot.preparer_synchro()  # un redémarrage ne l'écarte pas
        bot.synchroniser(); bot.synchroniser()
        self.assertEqual(self.envoi.call_count, 1); self.assertEqual(bot.a_envoyer(), [])
    def test_deja_envoye_ou_modifie(self):
        bot.preparer_synchro(); self.dossier("envoye01", envois={"96": "final"}, age=200)
        self.assertEqual(bot.a_envoyer(), [])
    def test_attend_la_file_le_calme_et_la_fiche_finale(self):
        bot.preparer_synchro(); d = self.dossier("neuf0001", age=5); self.dossier("provis01", provisoire=True)
        self.assertEqual(bot.a_envoyer(), [])
        os.utime(d / "fiches.json", (time.time() - 600,) * 2); self.assertEqual(bot.a_envoyer(), [d])
        v.ecrire(bot.FILE, [dict(lien="l", message=1, essais=1, apres=time.time() + 999)])
        self.assertEqual(bot.a_envoyer(), [])
    def test_echec_espace_et_sans_plantage(self):
        bot.preparer_synchro(); d = self.dossier("rate0001"); self.envoi.return_value = None
        bot.synchroniser(); bot.synchroniser()
        self.assertEqual(self.envoi.call_count, 1)
        self.assertFalse((d / "envois.json").exists())
    def test_fichier_abime_ne_bloque_pas(self):
        bot.preparer_synchro(); self.dossier("bon00001"); d = self.base / "abime001"; d.mkdir(); (d / "fiches.json").write_text("{")
        os.utime(d / "fiches.json", (0, 0)); bot.synchroniser(); self.assertEqual(self.envoi.call_count, 1)
    def test_sans_message_pas_de_doublon(self):
        d = self.dossier("sansmsg1")
        for m in (None, 0, None): bot.envoyer_fiches(d, m)
        self.assertEqual((self.envoi.call_count, v.lire(d / "envois.json")), (1, {"local": "final"}))
        bot.envoyer_fiches(d, 12); self.assertEqual(self.envoi.call_count, 2)  # lien repartagé : réponse du cache
    def envoye(self, blocs=1, **k):
        """Un dossier déjà envoyé en `blocs` messages, dont la fiche change ensuite."""
        d = self.dossier("modif001"); self.envoi.side_effect = [dict(message_id=100 + i) for i in range(20)]
        with mock.patch.object(bot, "messages", return_value=["b"] * blocs): bot.envoyer_fiches(d, 7)
        v.ecrire(d / "fiches.json", [dict(F, lien="https://github.com/bon/x")]); os.utime(d / "fiches.json", (0, 0))
        self.envoi.reset_mock(side_effect=False); return d
    def synchro(self, blocs=1, erreur=None):
        with mock.patch.object(bot, "api", side_effect=erreur) as a, mock.patch.object(bot.time, "sleep"), mock.patch.object(bot, "messages", return_value=["B%d" % i for i in range(blocs)]):
            for _ in range(2): bot.synchroniser()
        return [(c.args[0], c.kwargs["message_id"]) for c in a.call_args_list]
    def test_fiche_corrigee_modifie_le_message(self):
        self.envoye(); self.assertEqual(self.synchro(), [("editMessageText", 100)]); self.envoi.assert_not_called()
    def test_plus_ou_moins_de_messages(self):
        d = self.envoye(1); self.assertEqual(self.synchro(3), [("editMessageText", 100)])
        self.assertEqual((self.envoi.call_count, v.lire(d / "messages.json")["7"]["ids"]), (2, [100, 101, 102]))
        v.ecrire(d / "fiches.json", [F]); os.utime(d / "fiches.json", (0, 0)); self.envoi.reset_mock(side_effect=False)
        self.assertEqual(self.synchro(1), [("editMessageText", i) for i in (100, 101, 102)]); self.envoi.assert_not_called()
    def test_message_efface_ou_identique_n_insiste_pas(self):
        for texte in (b"message is not modified", b"message to edit not found"):
            with self.subTest(texte):
                d = self.envoye(); self.assertEqual(len(self.synchro(erreur=urllib.error.HTTPError("u", 400, "", {}, io.BytesIO(texte)))), 1)
                for p in d.iterdir(): p.unlink()
                d.rmdir()
    def test_reseau_coupe_reessaie_plus_tard(self):
        self.envoye(); self.assertEqual(len(self.synchro(erreur=OSError())), 1)
        bot.RATES.clear(); self.assertEqual(len(self.synchro()), 1)
    def test_presentation_seule_ne_modifie_rien(self):
        d = self.dossier("prese001"); bot.envoyer_fiches(d, 7); self.assertEqual(self.synchro(5), [])
    def test_ancien_message_sans_numero_ou_fiches_absentes(self):
        self.dossier("vieux001", envois={"96": "final"}); d = self.envoye(); (d / "fiches.json").unlink(); self.assertEqual(self.synchro(), [])
if __name__ == "__main__": unittest.main()
