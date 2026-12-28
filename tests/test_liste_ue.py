"""Liste européenne des espèces interdites (outils/liste_ue.py, 2026-12-28)."""
import json
import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import liste_ue as l  # noqa: E402


def ligne(nom, code="ex 0301 99 17"):
    return f"<tr><td><p>{nom}</p></td><td>{code}</td><td>—</td><td>—</td></tr>"


class TestListeUe(unittest.TestCase):
    def test_verifier(self):
        attendus = {"Gambusia holbrooki": "listee", "Trachemys scripta elegans": "listee", "Eichhornia crassipes": "synonyme",
                    "Lampropeltis californiae": "listee", "Procambarus fallax": "forme", "Procambarus virginalis": "listee",
                    "Castor canadensis": "listee", "Badis badis": "absente", "Lampropeltis triangulum": "absente"}
        self.assertEqual({n: l.verifier(n)["etat"] for n in attendus}, attendus)
        with self.assertRaises(ValueError):
            l.verifier("Gambusia")

    def test_lecture_de_l_annexe(self):
        page = "<table>" + ligne("►M2 Orconectes limosus Rafinesque, 1817 ( Faxonius limosus Rafinesque, 1817) ◄") \
            + ligne("Lithobates (Rana) catesbeianus Shaw, 1802") + "".join(ligne(f"Genus espece{'abcdefghij'[i % 10]}{'abcdefghijklmn'[i // 10]}") for i in range(115)) + "</table>"
        e = l.lire_texte(page)
        self.assertEqual((e[0]["nom"], e[0]["autres"]), ("Orconectes limosus", ["Faxonius limosus"]))
        self.assertEqual((e[1]["nom"], e[1]["autres"]), ("Lithobates catesbeianus", ["Rana catesbeianus"]))

    def test_page_incomplete_refusee(self):
        with self.assertRaises(ValueError):
            l.lire_texte("<table>" + ligne("Gambusia affinis (Baird, 1853)") + "</table>")

    def test_aucune_fiche_interdite_presentee_comme_legale(self):
        liste, oublis = l.charger(), []
        for f in (RACINE / "data" / "especes").glob("*/*.json"):
            if f.name.startswith("_"):
                continue
            fiche = json.loads(f.read_text(encoding="utf-8"))
            if l.verifier(fiche["nomScientifique"], liste)["etat"] in ("listee", "synonyme") and not any(
                    "Union" in str(r.get("pays")) for r in (fiche.get("legalite") or {}).get("restrictions") or []):
                oublis.append(fiche["nomScientifique"])
        self.assertEqual(oublis, [])


if __name__ == "__main__":
    unittest.main()
