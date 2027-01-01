import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import atelier, bot, recherche as r, veille as v


def F(nom, **k):
    return {**dict(type="outil", nom=nom, categorie="", utilite="u", dit_par_la_video="", etapes=[], limites="", depot=None, site=None, statut_lien="vérifié", lien="https://github.com/a/" + nom, source="https://x.com/1", createur="c", modele="m"), **k}


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.base = Path(t.name); bot.MOI = "42"; bot.RATES.clear(); self.n = 0
        for o, n, x in ((v, "DONNEES", self.base), (v, "ICI", self.base), (bot, "FILE", self.base / "file_attente.json"), (v, "REGLAGES", dict(v.REGLAGES, api_perso={}, agent=[]))):
            p = mock.patch.object(o, n, x); p.start(); self.addCleanup(p.stop)
        def envoyer(*a, **k): self.n += 1; return dict(message_id=100 + self.n)
        for o, n, k in ((bot, "envoyer", dict(side_effect=envoyer)), (bot, "api", {}), (v, "verifier_outil", dict(side_effect=lambda f, e: f.update(lien="https://github.com/o/" + f["nom"], statut_lien="vérifié", candidats=[]))),
                        (v, "verifier_ressource_github", {}), (v, "verifier_web", {}), (v, "opencode", dict(side_effect=RuntimeError("non"))), (v, "google", dict(side_effect=RuntimeError("non"))), (v, "openrouter", dict(side_effect=self.ia))):
            p = mock.patch.object(o, n, **k); setattr(self, n, p.start()); self.addCleanup(p.stop)
        p = mock.patch.object(atelier, "suite", return_value=0); self.suite = p.start(); self.addCleanup(p.stop)
        for m in (v.openrouter, v.opencode, v.google): m.__name__ = "ia"
        self.reponse = dict(relecture=True, fiches=[dict(type="outil", nom="REMnux", utilite="Analyser.")], cites=[dict(nom="Ghidra", contexte="cité en exemple"), dict(nom="Inventé", contexte="?")])
        self.d = self.video("video0001", [F("Yara", type="tuto")])

    def ia(self, d): v.ecrire(d / "brut.json", dict(modele="m", fiches=v.extraire_json(json.dumps(self.reponse))))

    def video(self, nom, fiches, voix="Installe REMnux, puis Yara. Ghidra existe aussi.", envois=True, ecran=("malwarebazaar.com | bon site",)):
        d = self.base / nom; d.mkdir()
        v.ecrire(d / "meta.json", dict(url="https://x.com/" + nom, auteur="c", texte="Ma semaine", duree=9)); v.ecrire(d / "voix.json", voix); v.ecrire(d / "ecran.json", [dict(image="i", lignes=list(ecran))])
        v.ecrire(d / "brut.json", dict(modele="m", fiches=fiches)); v.ecrire(d / "fiches.json", fiches)
        if envois: v.ecrire(d / "envois.json", {"7": "final"})
        return d

    def noms(self, d=None): return [f["nom"] for f in v.lire((d or self.d) / "fiches.json")]

    def test_oublis_ajoutes_sans_rien_ecraser(self):
        avant = v.lire(self.d / "fiches.json"); bot.relire(self.d)
        L = v.lire(self.d / "fiches.json"); self.assertEqual(L[:1], avant); self.assertEqual(self.noms(), ["Yara", "REMnux", "Aussi cités"])
        self.assertEqual(L[-1]["etapes"], ["Ghidra : cité en exemple", "Inventé : ? (nom à vérifier)", "malwarebazaar.com : adresse lue à l'écran"])
        self.assertTrue(v.relu(self.d)); self.assertIsNone(bot.a_relire())
        for b in bot.messages(L): self.assertLess(len(b), 4096)
        v.verifier(self.d); self.assertEqual(self.noms(), ["Yara", "REMnux", "Aussi cités"])  # pas refait depuis brut.json

    def test_rien_ne_manque(self):
        self.reponse.update(fiches=[dict(type="outil", nom="YARA")], cites=[]); d = self.video("video0002", [F("Yara")], ecran=[]); bot.relire(d)
        self.assertEqual(self.noms(d), ["Yara"]); self.envoyer.assert_not_called(); self.assertTrue(v.relu(d))

    def test_panne_puis_reprise(self):
        with mock.patch.object(v, "openrouter", side_effect=RuntimeError("429"), __name__="ia"): bot.relire(self.d)
        self.assertFalse(v.relu(self.d)); self.assertIsNone(bot.a_relire()); self.assertEqual(self.noms(), ["Yara"])
        e = v.lire(self.d / "relecture.json"); self.assertEqual(e["essais"], 1); v.ecrire(self.d / "relecture.json", dict(e, apres=0))
        self.assertEqual(bot.a_relire(), self.d); bot.relire(self.d); self.assertIn("REMnux", self.noms())

    def test_lien_en_panne_ne_perd_pas_la_fiche(self):
        def ia(d):
            self.appels = getattr(self, "appels", 0) + 1
            if not v.redige(d): self.ia(d)
        with mock.patch.object(v, "verifier_outil", side_effect=OSError("réseau")), mock.patch.object(v, "openrouter", side_effect=ia, __name__="ia"):
            for _ in range(5): bot.relire(self.d)
        f = v.lire(self.d / "fiches.json")[1]; self.assertEqual((f["nom"], f["lien"]), ("REMnux", None)); self.assertIn("panne", f["statut_lien"]); bot.fiche_html(f)

    def test_limite_github_reprend_ou_elle_en_etait(self):
        self.reponse.update(fiches=[dict(type="outil", nom=n, utilite="u") for n in ("REMnux", "B", "C")]); vus = []
        def lien(f, e):
            vus.append(f["nom"])
            if vus == ["REMnux", "B"]: raise OSError("limite")
            f.update(lien="https://github.com/o/" + f["nom"], statut_lien="vérifié", candidats=[])
        with mock.patch.object(v, "verifier_outil", side_effect=lien), mock.patch.object(v, "openrouter", side_effect=lambda d: v.redige(d) or self.ia(d), __name__="ia"):
            bot.relire(self.d); self.assertEqual(self.noms(), ["Yara"]); bot.relire(self.d)
        self.assertEqual(vus, ["REMnux", "B", "B", "C"]); self.assertEqual(self.noms()[:4], ["Yara", "REMnux", "B", "C"])

    def test_telegram_en_panne_reannonce_sans_redemander(self):
        with mock.patch.object(bot, "envoyer", return_value=None): bot.relire(self.d)
        self.assertFalse(v.relu(self.d)); self.openrouter.reset_mock(); bot.relire(self.d)
        self.openrouter.assert_not_called(); self.assertTrue(v.relu(self.d)); self.assertIn("REMnux", self.envoyer.call_args_list[0].args[0]); self.assertEqual(self.noms().count("REMnux"), 1)

    def test_annonce(self):
        bot.relire(self.d); self.assertIn("🔁", self.envoyer.call_args_list[0].args[0]); self.assertNotIn("Yara", "".join(c.args[0] for c in self.envoyer.call_args_list))
        d = self.video("video0003", [F("Yara")], envois=False); bot.envoyer_fiches(d, 7); self.envoyer.reset_mock(); bot.relire(d)
        self.assertEqual(self.envoyer.call_count, 1); self.assertIn("REMnux", self.envoyer.call_args.args[0]); self.assertIn("➕", self.envoyer.call_args.args[0])
        os.utime(d / "fiches.json", (1, 1)); self.assertEqual(bot.a_modifier(), [d])  # la synchro complète le message d'origine

    def test_nouvelle_redaction_relue(self):
        bot.relire(self.d); os.utime(self.d / "brut.json", (time.time() + 9,) * 2); self.assertFalse(v.relu(self.d))

    def test_attend_l_envoi_et_la_fiche_finale(self):
        (self.d / "envois.json").unlink(); self.assertIsNone(bot.a_relire())
        d = self.video("video0004", [F("x", provisoire=True)]); self.assertIsNone(bot.a_relire()); (d / "fiches.json").write_text("{"); self.assertIsNone(bot.a_relire())

    def test_anciennes_videos_ignorees_une_seule_fois(self):
        bot.preparer_relecture(); self.assertIsNone(bot.a_relire()); d = self.video("video0005", [F("x")]); bot.preparer_relecture(); self.assertEqual(bot.a_relire(), d)

    def test_un_lien_en_attente_passe_devant(self):
        v.ecrire(bot.FILE, [dict(lien="l", message=1, essais=0, apres=0)]); bot.relire_si_libre(); self.assertIsNone(bot.RELECTEUR)

    def test_images_lues_par_lots_et_lien_prioritaire(self):
        self.suite.side_effect = [40, 20, 0]; v.ecrire(bot.FILE, [dict(lien="l", message=1, essais=0, apres=0)]); bot.relire(self.d)
        self.assertEqual(self.suite.call_count, 1); self.openrouter.assert_not_called(); v.ecrire(bot.FILE, [])
        bot.relire(self.d); self.assertEqual(self.suite.call_count, 3); self.assertTrue(v.relu(self.d))

    def test_images_illisibles_n_empechent_pas_la_relecture(self):
        self.suite.side_effect = RuntimeError("vidéo abîmée")
        for _ in range(3): bot.relire(self.d); self.assertFalse(v.relu(self.d))
        bot.relire(self.d); self.assertTrue(v.relu(self.d))

    def test_lire_suite(self):
        for i in range(1, 6): (self.d / "images").mkdir(exist_ok=True); (self.d / f"images/{i:04d}.jpg").write_text("x")
        v.ecrire(self.d / "ecran.json", [dict(image="images/0003.jpg", lignes=["déjà"])])
        with mock.patch.object(v, "video", return_value="v"), mock.patch.object(v, "vues_distinctes", return_value=[(9, self.d / f"images/{i:04d}.jpg") for i in (1, 2, 3, 5)]), \
             mock.patch.object(v, "lire_images", side_effect=lambda d, L: [dict(image=str(p.relative_to(d)), lignes=[p.stem]) for p in L]):
            self.assertEqual([v.lire_suite(self.d, 2), v.lire_suite(self.d, 2), v.lire_suite(self.d, 2)], [1, 0, 0])
        self.assertEqual([e["lignes"][0] for e in v.lire(self.d / "ecran.json")], ["0001", "0002", "déjà", "0005"])
        self.assertEqual([p.name for p in (self.d / "images").iterdir()], ["0003.jpg"])
        d = self.video("video0008", [F("x")])
        with mock.patch.object(v, "video", return_value=None): self.assertEqual(v.lire_suite(d), 0)  # diaporama, ou vidéo déjà effacée

    def test_anciennes_au_compte_goutte(self):
        bot.preparer_relecture()
        with mock.patch.object(sys, "argv", ["veille.py", "--relire-anciennes"]): self.assertEqual(v.main(), 0)
        with mock.patch.object(bot, "ANCIENNES_PAR_JOUR", 0): bot.relire(self.d)
        self.openrouter.assert_not_called(); self.assertIsNone(bot.a_relire()); self.assertGreater(v.lire(self.d / "relecture.json")["apres"], time.time())
        bot.relire(self.d); self.assertTrue(v.relu(self.d)); self.assertEqual(list(v.lire(self.base / "relectures_du_jour.json").values()), [1])

    def test_consigne_de_relecture(self):
        (self.d / "relecture").mkdir(); t = v.preparer(self.d / "relecture")[0]
        self.assertTrue(t.startswith(v.RELECTURE)); self.assertIn('["Yara"]', t); self.assertIn("Ghidra existe", t); self.assertFalse(v.preparer(self.d)[0].startswith(v.RELECTURE))

    def test_aussi_cites_ne_fusionne_pas_entre_videos(self):
        d = self.video("video0006", [F("Autre")]); bot.relire(self.d); bot.relire(d)
        self.assertEqual(len([f for f in r.charger() if f["type"] == "cites"]), 2); self.assertEqual(len(r.chercher("ghidra")[0]), 2)
        self.assertIn("Ghidra", bot.page("ghidra")[0]); v.rendu(); self.assertIn("Ghidra", (self.base / "fiches.md").read_text())

    def test_type_inconnu_et_longues_listes_gardes(self):
        L = v.extraire_json(json.dumps(dict(fiches=[dict(type="Site web", nom="A"), dict(type="OUTIL", nom="B", etapes=list(range(40))), dict(type="outil", utilite="Sans nom"), {}, "x"])))
        self.assertEqual([(f["type"], f["nom"]) for f in L], [("ressource", "A"), ("outil", "B"), ("outil", "Sans nom")]); self.assertEqual(len(L[1]["etapes"]), 40)
        with self.assertRaises(ValueError): v.extraire_json('{"fiches":[]}')
        self.assertEqual(v.extraire_json('{"relecture":true,"fiches":[],"cites":[]}'), [])

    def test_cites_gardes_sans_le_drapeau(self):
        self.assertEqual([f["nom"] for f in v.extraire_json('{"fiches":[{"type":"outil","nom":"A"}],"cites":[{"nom":"B"}]}')], ["A", "B"])

    def test_plateformes_et_doublons_de_lien_sans_recherche(self):
        self.reponse.update(fiches=[dict(type="outil", nom=n, utilite="u") for n in ("GitHub", "ANY.RUN", "Any Run Sandbox")])
        with mock.patch.object(v, "verifier_outil", side_effect=lambda f, e: f.update(lien="https://any.run", statut_lien="vérifié", candidats=[])) as m: bot.relire(self.d)
        self.assertEqual(m.call_count, 2); self.assertEqual(self.noms(), ["Yara", "ANY.RUN", "Aussi cités"])
        t = " ".join(v.lire(self.d / "fiches.json")[-1]["etapes"]); self.assertIn("GitHub", t); self.assertIn("Any Run Sandbox", t)

    def test_message_deja_envoye_ne_perd_rien(self):
        d = self.video("video0009", [F(f"o{i}", type="ressource", etapes=[f"contenu {i}"], limites=f"réserve {i}") for i in range(5)], envois=False); bot.envoyer_fiches(d, 7)
        self.reponse.update(fiches=[dict(type="outil", nom=n, utilite="u") for n in ("REMnux", "Zorglub", "Cutter", "Dalfox")]); bot.relire(d)
        self.envoyer.reset_mock(); self.api.reset_mock(); os.utime(d / "fiches.json", (1, 1))
        with mock.patch.object(bot.time, "sleep"): bot.synchroniser()
        t = "".join(c.kwargs["text"] for c in self.api.call_args_list) + "".join(c.args[0] for c in self.envoyer.call_args_list)
        for x in [f"contenu {i}" for i in range(5)] + [f"réserve {i}" for i in range(5)] + ["REMnux", "Nom à vérifier", "Ghidra"]: self.assertIn(x, t)

    def test_texte_brut_retrouve(self):
        d = self.video("video0007", [F("", type="rien", lien=None)], voix="Un jour. Essaie aussi Volatility pour la mémoire. Fin.")
        t, _, b = bot.page("volatility"); self.assertIn("Essaie aussi Volatility", t); self.assertIn("https://x.com/video0007", t); self.assertIsNone(b)
        self.assertEqual(r.dans_les_textes("volatility mémoire")[0][0], "video0007"); self.assertEqual(r.dans_les_textes("volatility tomate"), []); self.assertEqual(r.dans_les_textes("de la"), [])
        t = bot.page("remnux")[0]; self.assertIn("video0001", t); self.assertNotIn("Rien trouvé", t)
        self.assertNotIn("sans fiche", bot.page("yara")[0])  # la vidéo a déjà sa fiche
        (d / "voix.json").write_text("{"); self.assertEqual(r.dans_les_textes("volatility"), [])

    def test_etapes_d_une_astuce_toujours_visibles(self):
        L = [F(f"o{i}") for i in range(8)] + [F("Plan", type="tuto", etapes=[f"étape {i} " + "x" * 390 for i in range(15)])]
        B = bot.messages(L); self.assertEqual(sum(b.count("étape ") for b in B), 15); self.assertTrue(all(len(b) < 4096 for b in B))

    def test_lien_abandonne_note(self):
        class Fin(BaseException): pass
        v.ecrire(bot.FILE, [dict(lien="https://x.com/z", message=1, essais=0, apres=0)])
        with mock.patch.object(bot, "traiter", side_effect=ValueError("site inconnu")), mock.patch.object(bot, "synchroniser"), mock.patch.object(bot, "nettoyage_quotidien", side_effect=[0, Fin()]), self.assertRaises(Fin): bot.travailler()
        self.assertEqual([x["lien"] for x in v.lire(self.base / "liens_abandonnes.json")], ["https://x.com/z"])


if __name__ == "__main__": unittest.main()
