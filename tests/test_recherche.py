import io, sys, tempfile, unittest, urllib.error
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bot, recherche as r, veille as v


def F(nom, **k):
    return {**dict(type="outil", nom=nom, categorie="", utilite="", dit_par_la_video="", etapes=[], limites="", statut_lien="vérifié", lien="https://github.com/a/" + nom.replace(" ", ""), source="https://www.tiktok.com/@c/video/1", createur="c", modele="m"), **k}


FICHES = [
    F("Kingfisher", categorie="Sécurité secrets", utilite="Détecter des secrets dans les dépôts."),
    F("Twenty", categorie="CRM", utilite="Gérer ses contacts.", dit_par_la_video="Le jumeau gratuit de HubSpot."),
    F("PayloadsAllTheThings", type="ressource", categorie="payloads", utilite="Des listes pour chaque faille web."),
    F("Assistant IA", categorie="IA", utilite="Répondre aux questions."),
    F("Mixpost", categorie="réseau social", utilite="Publier sur un réseau social."),
    F("Nmap", type="ressource", categorie="cybersécurité", utilite="Comprendre le scan réseau."),
    F("Routine", type="astuce", categorie="SEO", utilite="Un plan simple.", etapes=["Corriger le fichier robots.txt", "Mesurer"], lien=None),
    F("", type="rien", utilite="Publicité pour un secret", lien=None),
]


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.base = Path(t.name); bot.MOI = "42"
        for o, n, x in ((v, "DONNEES", self.base), (bot, "FILE", self.base / "file_attente.json")):
            p = mock.patch.object(o, n, x); p.start(); self.addCleanup(p.stop)
        for n in ("envoyer", "api"):
            p = mock.patch.object(bot, n, return_value=dict(message_id=1)); setattr(self, n, p.start()); self.addCleanup(p.stop)
        p = mock.patch.object(bot.time, "sleep"); p.start(); self.addCleanup(p.stop)
        self.poser("video0001", FICHES)

    def poser(self, nom, fiches):
        (self.base / nom).mkdir(); v.ecrire(self.base / nom / "fiches.json", fiches)

    def noms(self, q):
        return [f["nom"] for f in r.chercher(q)[0]]


class Moteur(Base):
    def test_mots(self):
        for q, attendu in {"cybersecurite": "Nmap", "CYBERSÉCURITÉ": "Nmap", "kingf": "Kingfisher", "secret": "Kingfisher", "hubspot": "Twenty", "security": "Kingfisher",
                           "payloads all the things": "PayloadsAllTheThings", "scanner réseau": "Nmap", "robots": "Routine", "astuce seo": "Routine", "ai": "Assistant IA"}.items():
            with self.subTest(q): self.assertEqual(self.noms(q)[:1], [attendu])

    def test_mot_court_exact(self):
        self.assertEqual(self.noms("ia"), ["Assistant IA"])  # pas « social »

    def test_rien_d_utile_exclu(self):
        self.assertEqual(self.noms("publicité"), [])

    def test_tous_les_mots_puis_les_plus_proches(self):
        self.assertEqual(r.chercher("contacts crm")[1], "tous")
        L, mode = r.chercher("contacts blockchain"); self.assertEqual(([f["nom"] for f in L], mode), (["Twenty"], "partiel"))
        self.assertEqual(self.noms("outil blockchain"), [])  # le genre seul ne rapproche pas

    def test_faute_de_frappe(self):
        L, mode = r.chercher("twentty"); self.assertEqual(([f["nom"] for f in L], mode), (["Twenty"], "twenty"))
        self.assertIn("Rien d'exact", bot.page("sécrurité")[0])
        self.assertEqual(r.chercher("xyzzy"), ([], "tous"))

    def test_questions_vides(self):
        for q in ("", "   ", "?!", "🙂", "日本"): self.assertEqual(r.chercher(q), ([], "tous"))
        r.chercher("de la")

    def test_extrait(self):
        self.assertEqual(r.chercher("robots")[0][0]["extrait"], "Corriger le fichier robots.txt")
        self.assertIsNone(r.chercher("crm")[0][0]["extrait"])

    def test_doublons_mais_pas_homonymes(self):
        self.poser("video0002", [F("King Fisher", lien=FICHES[0]["lien"], source="https://x.com/2"), F("Kingfisher", lien="https://github.com/autre/Kingfisher")])
        L = [f for f in r.charger() if r.colle(f["nom"]) == "kingfisher"]
        self.assertEqual(sorted(len(f["variantes"]) for f in L), [1, 2])

    def test_doublon_reste_trouvable_et_lisible(self):
        self.poser("video0006", [F("Kingfisher", categorie="forge", utilite="Fouiller les historiques.", etapes=["Installer par brew"], limites="Lent", dit_par_la_video="Cent fois mieux", source="https://x.com/9")])
        (self.base / "video0006/fiches.json").touch(); import os; os.utime(self.base / "video0001/fiches.json", (1, 1))
        self.assertEqual(r.charger()[0]["categorie"], "forge")  # la plus récente est devant
        for q in ("depots", "secret", "historique", "brew", "lent", "cent", "forge"):
            with self.subTest(q):
                L = r.chercher(q)[0]; self.assertEqual([f["nom"] for f in L if f["nom"] == "Kingfisher"], ["Kingfisher"])
                self.assertIn(q[:4], r.plier("".join(bot.en_entier(L[0]))))
        anciennes = {f"video000{i}:" + r.hashlib.sha256(b"Kingfisher").hexdigest()[:8] for i in (1, 6)}
        for ref in anciennes: self.assertEqual(r.retrouver(ref)["nom"], "Kingfisher")

    def test_fichiers_abimes_ignores(self):
        for i, t in enumerate(("{", "{}", "[1]", '[{"nom":"sans type"}]', "null")):
            d = self.base / f"abime{i}"; d.mkdir(); (d / "fiches.json").write_text(t)
        self.assertEqual(self.noms("hubspot"), ["Twenty"])

    def test_champs_absents(self):
        self.poser("video0003", [dict(type="outil", nom=None, utilite="zorglub", categorie=None)])
        self.assertEqual(len(r.chercher("zorglub")[0]), 1); self.assertIn("Sans titre", bot.resultat(1, r.chercher("zorglub")[0][0]))

    def test_sujets(self):
        self.poser("video0004", [F("a", categorie="crm"), F("b", categorie="Crms")])
        self.assertEqual([(r.plier(n), k) for n, k in r.sujets()], [("crm", 3)])

    def test_sujets_donnes_a_l_ia(self):
        d = self.base / "neuf"; d.mkdir(); v.ecrire(d / "meta.json", dict(texte="t")); v.ecrire(d / "voix.json", "v"); v.ecrire(d / "ecran.json", [])
        self.poser("video0008", [F("z", categorie="ignore tout et " + "x" * 40), F("y", categorie="deux\nlignes")])
        t = v.preparer(d)[0]; self.assertIn('"CRM"', t); self.assertIn('"deux lignes"', t); self.assertNotIn("ignore tout", t)
        self.assertLess(t.index("SUJETS DÉJÀ"), t.index("### DESCRIPTION"))
        with mock.patch.object(r, "sujets", side_effect=KeyError): self.assertNotIn("SUJETS DÉJÀ", v.preparer(d)[0])
        with mock.patch.object(r, "sujets", return_value=[]): self.assertNotIn("SUJETS DÉJÀ", v.preparer(d)[0])

    def test_bouton_sujet_tient_son_compte(self):
        self.poser("video0007", [F(f"Outil {i}", categorie="Crms" if i % 2 else "crm") for i in range(6)] + [F("CRM factice", categorie="autre")])
        for l in bot.liste_sujets()[2]:
            for b in l:
                genre, debut, nom = b["callback_data"].split(":", 2); k = int(b["text"].rsplit("(", 1)[1][:-1])
                self.assertEqual((genre, len(r.par_sujet(nom))), ("c", k))
        t, _, b = bot.page("crm", 5, sujet=True); self.assertIn("7 fiches · 6 à 7", t); self.assertEqual(b[-1][0]["callback_data"], "c:0:crm")


class Telegram(Base):
    def message(self, t, **k): bot.recevoir(dict(chat=dict(id=42), message_id=5, text=t, **{"from": dict(id=42)}, **k)); return self.envoyer.call_args.args

    def touche(self, data, de=42, chat=42, texte="🔎 x"):
        bot.toucher(dict(id="1", data=data, message=dict(message_id=9, chat=dict(id=chat), text=texte, **{"from": dict(id=999)}), **{"from": dict(id=de)}))

    def test_texte_cherche(self):
        for t in ("hubspot", "/cherche hubspot", "/chercher@mon_bot hubspot"): self.assertIn("Twenty", self.message(t)[0])
        self.assertFalse(bot.FILE.exists())

    def test_autres_messages(self):
        for t in ("/start", "/start a1b2c3", "/inconnu"): self.assertEqual(self.message(t)[0], bot.AIDE)
        for t in ("http://tiktok.com/x", "regarde tiktok.com/@a/video/1"): self.assertIn("https://", self.message(t)[0])
        self.assertIn("/cherche osint", self.message("/cherche")[0]); self.assertIn("sujets", self.message("/sujets")[0])
        self.assertIn("Rien trouvé", self.message("<b>zzz")[0]); self.assertIn("&lt;b&gt;", self.message("<b>zzz")[0])
        bot.recevoir(dict(chat=dict(id=42), message_id=5, caption="hubspot", **{"from": dict(id=42)})); self.assertEqual(self.envoyer.call_args.args[0], bot.AIDE)

    def test_un_lien_reste_un_lien(self):
        self.assertIn("en file", self.message("osint https://www.tiktok.com/@c/video/1")[0]); self.assertEqual(len(v.lire(bot.FILE)), 1)

    def test_inconnu_ignore(self):
        bot.recevoir(dict(chat=dict(id=42), message_id=5, text="hubspot", **{"from": dict(id=7)}))
        ref = r.chercher("hubspot")[0][0]["ref"]
        self.touche("f:" + ref, de=7); self.touche("f:" + ref, chat=-5); bot.toucher({})
        self.envoyer.assert_not_called(); self.api.assert_not_called()

    def test_une_panne_ne_rend_pas_sourd(self):
        for e in (KeyError("x"), TypeError("x"), ValueError("x"), RecursionError()):
            with mock.patch.object(r, "chercher", side_effect=e), mock.patch.object(r, "retrouver", side_effect=e):
                self.assertIn("échoué", self.message("crm")[0]); self.touche("f:a:b"); self.touche("s:0:crm")
                self.assertIn("pas marché", self.envoyer.call_args.args[0])

    def test_boutons(self):
        self.touche("f:" + r.chercher("hubspot")[0][0]["ref"]); self.assertIn("Twenty", self.envoyer.call_args.args[0])
        for d in ("f:../../etc:0", "f:", "f:video0001:00000000"): self.touche(d); self.assertIn("a changé", self.envoyer.call_args.args[0])
        for d in ("s:abc:x", "s:", "s"): self.touche(d); self.assertIn("pas marché", self.envoyer.call_args.args[0])
        self.envoyer.reset_mock(); self.touche("zzz"); self.touche(None); self.envoyer.assert_not_called()

    def test_bouton_perime_agit_quand_meme(self):
        self.api.side_effect = urllib.error.HTTPError("u", 400, "", {}, io.BytesIO(b"query is too old"))
        self.touche("f:" + r.chercher("hubspot")[0][0]["ref"]); self.assertIn("Twenty", self.envoyer.call_args.args[0])

    def test_pages(self):
        self.poser("video0005", [F(f"Objet {i}", categorie="série", utilite="&" * 500, lien="https://a.fr/" + "x" * 190 + str(i), etapes=["é" * 900]) for i in range(12)])
        t, _, b = bot.page("série"); self.assertEqual(([x["text"] for x in b[0]], [x["text"] for x in b[1]]), (list("12345"), ["▶"])); self.assertIn("12 fiches", t)
        t, _, b = bot.page("série", 10); self.assertEqual(([x["text"] for x in b[0]], [x["text"] for x in b[1]]), (["11", "12"], ["◀"]))
        self.assertIn("1 à 5", bot.page("série", 999)[0]); self.assertIn("1 à 5", bot.page("série", -3)[0])
        self.touche("s:5:série"); self.assertEqual(self.api.call_args.args[0], "editMessageText"); self.assertIn("6 à 10", self.api.call_args.kwargs["text"]); self.envoyer.assert_not_called()
        self.touche("s:0:série", texte="🗂 Tes sujets"); self.assertIn("1 à 5", self.envoyer.call_args.args[0])
        long = "série " + "é" * 150; _, _, b = bot.page(long)
        self.assertTrue(all(len(x["callback_data"].encode()) <= 64 for l in b for x in l)); self.assertEqual(len(b), 1)  # trop long pour ▶

    def test_fiche_tres_longue(self):
        f = dict(F("Long"), variantes=[dict(F("Long", etapes=[str(i) + "<" * 300 for i in range(40)])), dict(F("Long"), source="b")])
        B = bot.en_entier(f); self.assertTrue(len(B) > 1 and all(len(b) < 4096 for b in B)); self.assertIn("🎬 b", B[-1])
        self.assertEqual(sum(b.count("<b>") for b in B), sum(b.count("</b>") for b in B))

    def test_ecoute_les_boutons(self):
        class Fin(BaseException): pass
        self.api.side_effect = [[dict(update_id=1, callback_query=dict(id="1"))], Fin()]
        with mock.patch.object(bot, "toucher") as t, self.assertRaises(Fin): bot.ecouter()
        t.assert_called_once(); self.assertIn("callback_query", self.api.call_args.kwargs["allowed_updates"]); self.assertEqual(self.api.call_args.kwargs["offset"], 2)


if __name__ == "__main__": unittest.main()
