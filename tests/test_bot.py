import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bot, veille as v
F = dict(type="outil", nom="<b>x</b>", categorie="", utilite="a & b", etapes=["e"], limites="", statut_lien="vérifié", lien="https://github.com/a/x", etoiles=12345, source="https://www.tiktok.com/@c/video/1", createur="c")
class T(unittest.TestCase):
    def setUp(self): bot.MOI = "42"
    def test_autorise(self):
        self.assertTrue(bot.autorise(dict(chat=dict(id=42), **{"from": dict(id=42)})))
        self.assertFalse(bot.autorise(dict(chat=dict(id=42), **{"from": dict(id=7)})))
        self.assertFalse(bot.autorise(dict(chat=dict(id=-5), **{"from": dict(id=42)})))
        self.assertFalse(bot.autorise({}))
    def test_liens(self):
        m = dict(text="Regarde https://vm.tiktok.com/ab/ et (https://youtu.be/xyz123).", entities=[dict(type="text_link", url="https://www.instagram.com/reel/q/")])
        self.assertEqual(bot.liens_du_message(m), ["https://vm.tiktok.com/ab/", "https://youtu.be/xyz123", "https://www.instagram.com/reel/q/"])
    def test_html_neutralise(self):
        h = bot.fiche_html(F); self.assertIn("&lt;b&gt;x", h); self.assertIn("a &amp; b", h); self.assertIn("12.3k", h)
    def test_source_sur_chaque_fiche(self):
        self.assertEqual("".join(bot.messages([F] * 30)).count("🎬 https://www.tiktok.com/@c/video/1"), 30)
    def test_taille(self):
        B = bot.messages([dict(F, utilite="m" * 500) for _ in range(40)])
        self.assertTrue(len(B) > 1 and all(0 < len(b) < 4096 for b in B))
    def test_vraies_fiches(self):
        for p in v.DONNEES.glob("*/fiches.json"):
            for b in bot.messages(v.lire(p)): self.assertTrue(0 < len(b) < 4096)
if __name__ == "__main__": unittest.main()
