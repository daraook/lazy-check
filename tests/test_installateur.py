"""Installateur : aucun accès à Internet, aux vraies clés ni au vrai service. Telegram, l'IA et les fichiers viennent d'un faux serveur."""
import hashlib, json, os, re, shutil, stat, subprocess, sys, tarfile, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "installateur"))
import installer as i

JETON = "123456789:" + "A" * 35
CLE = "sk-or-" + "b" * 40
FICHIER = bytes(range(256)) * 800


class Faux(BaseHTTPRequestHandler):
    messages, recus, coupures, essai_ia, code_maj = [], [], 0, (200, {}), 200

    def log_message(self, *a):
        pass

    def json(self, code, d):
        c = json.dumps(d).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(c))); self.end_headers(); self.wfile.write(c)

    def do_GET(self):
        if self.path == "/fichier":
            debut = int(self.headers["Range"].split("=")[1].split("-")[0])
            Faux.recus.append(("range", debut))
            self.send_response(206); self.send_header("Content-Length", str(len(FICHIER) - debut)); self.end_headers()
            fin = len(FICHIER)
            if Faux.coupures:
                Faux.coupures -= 1; fin = min(debut + 70000, fin)
            self.wfile.write(FICHIER[debut:fin]); self.close_connection = True
        elif self.path == "/or/key":
            self.json(200 if self.headers["Authorization"] == "Bearer " + CLE else 401, {})
        elif self.path.startswith("/g/models"):
            self.json(200 if self.headers["x-goog-api-key"] == CLE else 400, {})

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        methode = self.path.rsplit("/", 1)[1]
        Faux.recus.append((methode, d))
        if self.path.startswith("/or/"):
            return self.json(*Faux.essai_ia)
        if "/bot" + JETON + "/" not in self.path:
            return self.json(401, {"ok": False})
        if methode == "getMe":
            return self.json(200, {"result": {"username": "essai_bot"}})
        if methode == "getUpdates":
            return self.json(Faux.code_maj, {"result": [u for u in Faux.messages if u["update_id"] >= d.get("offset", 0)][:100]})
        self.json(200, {"result": {}})


def message(n, texte, ident=42, genre="private", chat=None):
    return {"update_id": n, "message": {"text": texte, "from": {"id": ident, "first_name": "Ada"}, "chat": {"id": chat or ident, "type": genre}}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        for f in ("reglages.json", ".env.example", "requirements.txt"):
            (self.d / f).write_bytes((RACINE / f).read_bytes())
        self.s = ThreadingHTTPServer(("127.0.0.1", 0), Faux); self.s.daemon_threads = True
        threading.Thread(target=self.s.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.s.server_close); self.addCleanup(self.s.shutdown)
        self.u = "http://127.0.0.1:%d" % self.s.server_address[1]
        Faux.messages, Faux.recus, Faux.coupures, Faux.essai_ia, Faux.code_maj = [], [], 0, (200, {"choices": []}), 200
        for n, v in dict(PROJET=self.d, ATELIER=self.d / ".installation", PY=self.d / ".venv/bin/python", TELEGRAM=self.u, OPENROUTER=self.u + "/or", GOOGLE=self.u + "/g").items():
            p = mock.patch.object(i, n, v); p.start(); self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, XDG_CONFIG_HOME=str(self.d / "config")); p.start(); self.addCleanup(p.stop)


class Telechargement(Base):
    def charger(self, attendue=None, **k):
        i.telecharger(self.u + "/fichier", self.d / "f", len(FICHIER), attendue or hashlib.sha256(FICHIER).hexdigest(), **k)

    def test_reprend_apres_des_coupures(self):
        Faux.coupures = 2
        self.charger()
        self.assertEqual((self.d / "f").read_bytes(), FICHIER)
        self.assertEqual([r[1] for r in Faux.recus], [0, 70000, 140000])
        self.assertFalse((self.d / "f.part").exists())

    def test_fichier_remplace_refuse(self):
        with self.assertRaisesRegex(i.Souci, "pas celui attendu"):
            self.charger("0" * 64)
        self.assertFalse((self.d / "f").exists() or (self.d / "f.part").exists())

    def test_sans_reseau_garde_ce_qui_est_recu(self):
        (self.d / "f.part").write_bytes(FICHIER[:5000])
        with mock.patch.object(i.urllib.request, "urlopen", side_effect=urllib.error.URLError("x")), mock.patch.object(i.time, "sleep"), self.assertRaisesRegex(i.Souci, "gardé"):
            self.charger(patience=3)
        self.assertEqual((self.d / "f.part").stat().st_size, 5000)


class Cles(Base):
    def test_ne_change_que_la_bonne_ligne(self):
        env = self.d / ".env"
        env.write_text("# à moi\nAUTRE=1\nexport ID_TELEGRAM=1\nID_TELEGRAM=2\n"); env.chmod(0o644)
        i.ecrire_cle("ID_TELEGRAM", "42")
        self.assertEqual(env.read_text(), "# à moi\nAUTRE=1\nexport ID_TELEGRAM=1\nID_TELEGRAM=42\n")
        self.assertEqual(stat.S_IMODE(env.stat().st_mode), 0o600)
        self.assertEqual(i.lire_cle("ID_TELEGRAM"), "42")

    def test_part_du_modele_et_suit_le_reglage(self):
        (self.d / "reglages.local.json").write_text(json.dumps({"fichier_cles": str(self.d / "ailleurs")}))
        i.ecrire_cle("OPENROUTER_API_KEY", CLE)
        self.assertIn("OPENROUTER_API_KEY=" + CLE, (self.d / "ailleurs").read_text())
        self.assertFalse((self.d / ".env").exists())

    def test_lien_symbolique_conserve(self):
        (self.d / "vrai").write_text("A=1\n"); (self.d / ".env").symlink_to(self.d / "vrai")
        i.ecrire_cle("B", "2")
        self.assertTrue((self.d / ".env").is_symlink()); self.assertEqual((self.d / "vrai").read_text(), "A=1\nB=2\n")

    def test_valeur_piegee_refusee(self):
        for v in ("a\nAUTRE=1", "a b", "a'b", 'a"b', "", "é"):
            with self.assertRaises(i.Souci):
                i.ecrire_cle("X", v)

    def test_meme_lecture_que_le_programme(self):
        sys.path.insert(0, str(RACINE))
        import veille
        i.ecrire_cle("OPENROUTER_API_KEY", CLE)
        with mock.patch.object(veille, "ICI", self.d), mock.patch.dict(veille.REGLAGES, fichier_cles=".env"):
            self.assertEqual(veille.cle("OPENROUTER_API_KEY"), CLE)


class Telegram(Base):
    def test_jeton(self):
        e = i.Jeton()
        with self.assertRaisesRegex(i.Souci, "pas un jeton"):
            e.faire({"jeton": "bonjour"})
        with self.assertRaisesRegex(i.Souci, "ne reconnaît pas") as c:
            e.faire({"jeton": "999999999:" + "A" * 35})
        self.assertNotIn("999999999", str(c.exception)); self.assertEqual(i.lire_cle("TELEGRAM_BOT_TOKEN"), "")
        e.faire({"jeton": " " + JETON + "\n"})
        self.assertEqual(e.verifier(), (True, "Bot relié : @essai_bot"))

    def compte(self, preparer):
        i.ecrire_cle("TELEGRAM_BOT_TOKEN", JETON)
        e = i.Compte(); e.attente_max = 6
        with mock.patch.object(i.secrets, "randbelow", return_value=1234567):
            threading.Timer(0.2, preparer).start()
            e.faire({})
        return e

    def test_seul_le_bon_code_en_prive_compte(self):
        def arrivent():
            Faux.messages = [message(1, "salut", 7), message(2, "/start 99999999", 8), message(3, "/start 01234567", 9, "group", -5), message(4, "/start 01234567", 42)]
        e = self.compte(arrivent)
        self.assertEqual(e.extra["trouve"]["id"], 42)
        self.assertEqual(i.lire_cle("ID_TELEGRAM"), "", "rien n'est gardé avant la confirmation")
        e.faire({"confirme": True})
        self.assertEqual(i.lire_cle("ID_TELEGRAM"), "42")
        self.assertIn(("getUpdates", {"offset": 5}), Faux.recus)

    def test_confirmer_sans_code_refuse(self):
        with self.assertRaises(i.Souci):
            i.Compte().faire({"confirme": True})

    def test_code_derriere_cent_vieux_messages(self):
        def arrivent():
            Faux.messages = [message(n, "vieux", 7) for n in range(1, 131)] + [message(131, "01234567")]
        self.assertEqual(self.compte(arrivent).extra["trouve"]["id"], 42)

    def test_bot_deja_utilise(self):
        Faux.code_maj = 409
        with self.assertRaisesRegex(i.Souci, "Un autre programme"):
            self.compte(lambda: None)


class CleIa(Base):
    def test_openrouter(self):
        e = i.Ia()
        with self.assertRaisesRegex(i.Souci, "refuse la clé"):
            e.faire({"service": "openrouter", "cle": "x" * 30})
        e.faire({"service": "openrouter", "cle": CLE})
        self.assertEqual(e.verifier(), (True, "La clé OpenRouter est acceptée."))

    def test_vieille_cle_morte_ne_bloque_pas_la_bonne(self):
        i.ecrire_cle("OPENROUTER_API_KEY", "x" * 40)
        with self.assertRaisesRegex(i.Souci, "refuse la clé"):
            i.Ia().verifier()
        i.ecrire_cle("GOOGLE_API_KEY", CLE)
        self.assertEqual(i.Ia().verifier(), (True, "La clé Google est acceptée."))

    def test_google_sature_reste_accepte(self):
        e = i.Ia()
        with mock.patch.object(e, "essai", return_value="saturée"):
            e.faire({"service": "google", "cle": CLE})
        self.assertEqual(i.lire_cle("GOOGLE_API_KEY"), CLE); self.assertEqual(e.extra["remarque"], "saturée")

    def test_modeles_gratuits_interdits_par_le_compte(self):
        Faux.essai_ia = (404, {"error": {"message": "No endpoints found matching your data policy"}})
        with self.assertRaisesRegex(i.Souci, "settings/privacy"):
            i.Ia().faire({"service": "openrouter", "cle": CLE})
        self.assertEqual(i.lire_cle("OPENROUTER_API_KEY"), "")


class Systeme(Base):
    def decodeurs(self, texte):
        e = i.Ffmpeg()
        with mock.patch.object(i.shutil, "which", return_value="/x"), mock.patch.object(i, "sortie", return_value=(0, texte)):
            return e.verifier()

    def test_ffmpeg_reduit_signale(self):
        complet = " V....D h264    H.264\n VFS..D hevc    HEVC\n A....D aac    AAC\n"
        self.assertTrue(self.decodeurs(complet)[0])
        ok, m = self.decodeurs(" V..... libopenh264 x (codec h264)\n A....D aac   AAC\n")
        self.assertFalse(ok); self.assertIn("sans H.265 :", m)

    def test_mot_de_passe_annule(self):
        with mock.patch.object(i, "dire_lignes", return_value=126), mock.patch.object(i.Ffmpeg, "gestionnaire", return_value="dnf"), self.assertRaisesRegex(i.Souci, "rien n'a été installé"):
            i.Ffmpeg().faire({})

    def test_disque_plein(self):
        with mock.patch.object(i.shutil, "disk_usage", return_value=mock.Mock(free=10 ** 9)), self.assertRaisesRegex(i.Souci, "Libère"):
            i.Ordinateur().verifier()

    def service(self, sorties, **k):
        i.ecrire_cle("TELEGRAM_BOT_TOKEN", JETON); i.ecrire_cle("ID_TELEGRAM", "42")
        e = i.Demarrage(); e.observation = 0
        lancees = []
        with mock.patch.object(i, "dire_lignes", side_effect=lambda c, j, **_: lancees.append(c) or 0), mock.patch.object(i, "sortie", side_effect=lambda c, **_: sorties(c)):
            e.faire(k)
        return lancees

    def test_demarrage_et_premier_message(self):
        lancees = self.service(lambda c: (0, "active" if "is-active" in c else "0"))
        self.assertNotIn(["loginctl", "enable-linger"], lancees)
        self.assertEqual([d["chat_id"] for m, d in Faux.recus if m == "sendMessage"], [42])

    def test_bot_qui_plante_est_vu(self):
        n = iter("01")
        with self.assertRaisesRegex(i.Souci, "s'arrête"):
            self.service(lambda c: (0, next(n) if "NRestarts" in c else "active"))

    def test_autre_installation_annoncee(self):
        i.unite().parent.mkdir(parents=True); i.unite().write_text("[Service]\nWorkingDirectory=/ailleurs/lazy\n")
        e = i.Demarrage()
        with mock.patch.object(i, "sortie", return_value=(0, "active")):
            self.assertFalse(e.verifier()[0])
        self.assertIn("/ailleurs/lazy", e.extra["avertissement"])


class Simple(i.Etape):
    def __init__(self, ident, pret):
        super().__init__(); self.id, self.pret, self.fait = ident, pret, 0

    def verifier(self):
        return self.pret, ""

    def faire(self, valeurs):
        self.fait += 1; self.pret = True


class Ordre(Base):
    def setUp(self):
        super().setUp()
        self.a, self.b, self.c = Simple("a", True), Simple("b", False), Simple("c", False)
        self.m = i.Moteur([self.a, self.b, self.c])

    def attendre(self):
        for _ in range(200):
            if not self.m.occupe:
                return
            time.sleep(0.01)
        self.fail("toujours occupé")

    def test_une_etape_apres_l_autre(self):
        self.m.avancer()
        self.assertEqual(self.m.courante().id, "b")
        self.assertFalse(self.m.demander("faire", "c", {}), "pas avant son tour")
        self.assertFalse(self.m.demander("passer", "b", {}), "étape obligatoire")
        self.assertTrue(self.m.demander("faire", "b", {})); self.attendre()
        self.assertEqual((self.b.fait, self.c.fait, self.m.courante().id), (1, 0, "c"))

    def test_erreur_puis_nouvel_essai(self):
        self.m.avancer()
        with mock.patch.object(self.b, "faire", side_effect=i.Souci("raison")):
            self.m.demander("faire", "b", {}); self.attendre()
        self.assertEqual((self.b.etat, self.b.message), ("erreur", "raison"))
        self.m.demander("faire", "b", {}); self.attendre()
        self.assertEqual(self.b.etat, "ok")

    def test_imprevu_ne_fige_pas(self):
        with mock.patch.object(self.b, "verifier", side_effect=OSError("x")):
            self.m.avancer()
        self.assertEqual(self.b.etat, "erreur"); self.assertFalse(self.m.occupe)

    def appeler(self, chemin="/etat", corps=None, **entetes):
        r = urllib.request.Request(self.base + chemin, json.dumps(corps).encode() if corps else None, {k.replace("_", "-"): v for k, v in entetes.items()})
        try:
            with urllib.request.urlopen(r, timeout=5) as f:
                return f.status, f.read(), f.headers
        except urllib.error.HTTPError as e:
            return e.code, b"", e.headers

    def test_page_reservee_a_ce_pc(self):
        s, adresse, fini = i.serveur(self.m); self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        self.assertEqual(s.server_address[0], "127.0.0.1")
        self.base, jeton = adresse.split("/#")
        self.m.avancer()
        self.assertEqual(self.appeler()[0], 403)
        self.assertEqual(self.appeler(X_Jeton="faux")[0], 403)
        self.assertEqual(self.appeler(X_Jeton=jeton, Host="pirate.example")[0], 403)
        self.assertEqual(self.appeler(X_Jeton=jeton, Origin="https://pirate.example")[0], 403)
        self.assertEqual(self.appeler("/", Host="pirate.example")[0], 403)
        self.assertEqual(self.appeler("/../installer.py", X_Jeton=jeton)[0], 404)
        self.assertEqual(self.appeler("/action", {"action": "faire", "etape": "b"})[0], 403)
        self.assertEqual(self.b.fait, 0)
        code, page, h = self.appeler("/")
        self.assertEqual(code, 200); self.assertNotIn(jeton.encode(), page); self.assertNotIn(b"@UNIQUE@", page)
        self.assertIn("default-src 'none'", h["Content-Security-Policy"])
        self.assertEqual(json.loads(self.appeler(X_Jeton=jeton)[1])["courante"], "b")
        self.assertEqual(self.appeler("/action", {"action": "rm -rf", "etape": "b"}, X_Jeton=jeton)[0], 409)
        self.assertEqual(self.appeler("/action", ["x"], X_Jeton=jeton)[0], 400)
        self.assertEqual(self.appeler("/action", {"action": "faire", "etape": "b"}, X_Jeton=jeton)[0], 200)
        self.attendre(); self.assertEqual(self.b.fait, 1)
        self.appeler("/action", {"action": "fin"}, X_Jeton=jeton); self.assertTrue(fini.wait(2))

    def test_aucun_secret_dans_l_etat(self):
        i.ecrire_cle("TELEGRAM_BOT_TOKEN", JETON); i.ecrire_cle("ID_TELEGRAM", "4242"); i.ecrire_cle("OPENROUTER_API_KEY", CLE)
        m = i.Moteur([i.Jeton(), i.Compte(), i.Ia(), i.Demarrage()])
        with mock.patch.object(i, "sortie", return_value=(1, "")):
            m.avancer()
        etat = json.dumps(m.image())
        self.assertEqual(m.courante().id, "service")
        self.assertNotIn(JETON, etat); self.assertNotIn(CLE, etat)

    def test_changer_puis_garder(self):
        m = i.Moteur([i.Jeton()]); m.avancer()
        self.assertFalse(m.image()["etapes"][0]["garde"], "rien à garder au premier passage")
        i.ecrire_cle("TELEGRAM_BOT_TOKEN", JETON); m.avancer()
        self.assertTrue(m.demander("changer", "bot", {}))
        self.assertEqual((m.courante().id, m.image()["etapes"][0]["garde"]), ("bot", True))
        m.avancer(); self.assertIsNone(m.courante())


class Lanceur(unittest.TestCase):
    """installer.sh, avec un faux dossier personnel et un faux installateur qui dit seulement où il est."""
    def lancer(self, dossier, maison):
        return subprocess.run(["sh", str(dossier / "installer.sh")], env=dict(PATH=os.environ["PATH"], HOME=str(maison)), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, start_new_session=True)

    def projet(self, d):
        (d / "installateur").mkdir(parents=True)
        (d / "installer.sh").write_bytes((RACINE / "installer.sh").read_bytes())
        (d / "installateur/installer.py").write_text("import os; print('ICI', os.getcwd())")
        return d

    def test_dossier_avec_accent_copie_sans_toucher_l_original(self):
        with tempfile.TemporaryDirectory() as t:
            maison = Path(t).resolve() / "ada"; d = self.projet(maison / "Téléchargements/lazy-check-main")
            r = self.lancer(d, maison)
            self.assertIn("ICI " + str(maison / "lazy-check"), r.stdout, r.stderr)
            self.assertTrue((d / "installer.sh").exists())

    def test_dossier_simple_garde_sa_place(self):
        with tempfile.TemporaryDirectory() as t:
            maison = Path(t).resolve() / "ada"; d = self.projet(maison / "outils/lazy")
            self.assertIn("ICI " + str(d), self.lancer(d, maison).stdout)
            self.assertFalse((maison / "lazy-check").exists())

    def par_le_reseau(self, t, maison):
        """Comme « curl … | sh », avec une archive locale à la place de GitHub."""
        source = self.projet(Path(t) / "src/lazy-check-main")
        archive = Path(t) / "main.tar.gz"
        with tarfile.open(str(archive), "w:gz") as a:
            a.add(str(source), "lazy-check-main")
        script, n = re.subn(r'(?m)^ARCHIVE=.*$', 'ARCHIVE="file://{}"'.format(archive), (RACINE / "installer.sh").read_text())
        self.assertEqual(n, 1)
        return subprocess.run(["sh"], input=script, cwd=str(maison), env=dict(PATH=os.environ["PATH"], HOME=str(maison)), capture_output=True, text=True, timeout=30, start_new_session=True)

    def test_une_seule_ligne_installe_puis_reprend(self):
        with tempfile.TemporaryDirectory() as t:
            maison = Path(t).resolve() / "ada"; maison.mkdir()
            r = self.par_le_reseau(t, maison)
            self.assertEqual((r.returncode, r.stdout.splitlines()[-1]), (0, "ICI " + str(maison / "lazy-check")), r.stderr)
            self.assertEqual([p.name for p in maison.iterdir()], ["lazy-check"], "aucun reste de téléchargement")
            (maison / "lazy-check/.env").write_text("à garder")
            shutil.rmtree(str(Path(t) / "src"))
            r = self.par_le_reseau(t, maison)
            self.assertIn("je reprends là", r.stdout); self.assertEqual((maison / "lazy-check/.env").read_text(), "à garder")

    def test_une_seule_ligne_n_ecrase_rien(self):
        with tempfile.TemporaryDirectory() as t:
            maison = Path(t).resolve() / "ada"; (maison / "lazy-check").mkdir(parents=True); (maison / "lazy-check/perso.txt").write_text("à garder")
            r = self.par_le_reseau(t, maison)
            self.assertEqual(r.returncode, 1); self.assertIn("existe déjà", r.stderr)
            self.assertEqual([p.name for p in (maison / "lazy-check").iterdir()], ["perso.txt"])

    def test_dossier_deja_pris_jamais_ecrase(self):
        with tempfile.TemporaryDirectory() as t:
            maison = Path(t).resolve() / "ada"; d = self.projet(maison / "Téléchargements/x")
            (maison / "lazy-check").mkdir(); (maison / "lazy-check/perso.txt").write_text("à garder")
            r = self.lancer(d, maison)
            self.assertEqual(r.returncode, 1); self.assertEqual((maison / "lazy-check/perso.txt").read_text(), "à garder")


if __name__ == "__main__":
    unittest.main()
