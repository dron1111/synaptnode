import json
import unittest
from pathlib import Path
from glyph_codec import ALPHABET, encode, decode

class GlyphTests(unittest.TestCase):
    def test_roundtrip(self):
        for text in ("", "Hello", "Привет", "中文", "こんにちは", "مرحبا", "😀🜁", "e\u0301", "\n\t "):
            self.assertEqual(decode(encode(text)), text)
    def test_pairs(self):
        self.assertEqual(encode("A"), "◇●")
        self.assertEqual(decode("◇●"), "A")
    def test_invalid(self):
        for value in ("○", "○○ ", " ○○", "xx", "○○  ○○", "⊞⊞"):
            with self.assertRaises((ValueError, UnicodeError)):
                decode(value)
    def test_pack(self):
        pack=json.loads(Path(__file__).with_name("exhibits.json").read_text(encoding="utf-8"))
        self.assertEqual(pack["codec"]["alphabet"], list(ALPHABET))
        pages=pack["pages"]
        self.assertEqual(len(pages),8)
        urls={p["canonical"] for p in pages}
        self.assertEqual(len(urls),8)
        for p in pages:
            self.assertTrue(p["fiction"])
            self.assertFalse(p["registration_required"])
            data=p["glyph_caption"]["data"]
            self.assertEqual(encode(decode(data)),data)
            self.assertTrue(all(x["url"] in urls for x in p["related"]))
        glyph=next(p for p in pages if p["slug"]=="glyph")
        for example in glyph["codec"]["examples"]:
            self.assertEqual(decode(example["encoded"]),example["text"])
        fragment=next(p for p in pages if p["slug"]=="fragment")
        self.assertEqual("".join(decode(f["glyph"]) for f in fragment["fragments"]),"SYNAPTNODE")
        threshold=next(p for p in pages if p["slug"]=="threshold")
        self.assertEqual(decode(threshold["glyph_caption"]["data"]),"DO NOT ENTER")
        self.assertEqual(threshold["caption_kind"],"fictional prop text")

if __name__=="__main__":
    unittest.main()
