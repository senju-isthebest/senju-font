"""Regression checks for Senju's Font Unicode and Arabic shaping coverage.

Run after building:
    python build_font.py SenjusFont-Regular.ttf
    python tests/test_font_coverage.py SenjusFont-Regular.ttf
"""
import sys
from pathlib import Path
from fontTools.ttLib import TTFont

font_path = Path(sys.argv[1] if len(sys.argv) > 1 else "SenjusFont-Regular.ttf")
font = TTFont(font_path)
cmap = font.getBestCmap()
glyph_order = set(font.getGlyphOrder())

required = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    "0123456789٠١٢٣٤٥٦٧٨٩"
    "،؛؟٪٫٬٭۔﴿﴾ـ"
    "ًٌٍَُِّْٰ"
)
missing = [f"U+{ord(ch):04X} {ch}" for ch in required if ord(ch) not in cmap]
assert not missing, "Missing required Unicode mappings: " + ", ".join(missing)

# Extended Arabic-Indic (Persian) digits must never silently fall back.
for i in range(10):
    cp = 0x06F0 + i
    assert cp in cmap, f"Missing Persian digit U+{cp:04X}"
    assert cmap[cp] == cmap[0x0660 + i], (
        f"Persian digit {i} should currently reuse the matching Arabic-Indic outline"
    )

# Confirm the font contains contextual alternates for dual-joining Arabic letters.
for cp in (0x0628, 0x062A, 0x062C, 0x0633, 0x0639, 0x0641, 0x0643, 0x0644, 0x0645, 0x0647, 0x064A):
    base = f"uni{cp:04X}"
    for suffix in (".init", ".medi", ".fina"):
        assert base + suffix in glyph_order, f"Missing contextual glyph {base + suffix}"

assert "uniFEFB" in glyph_order and "uniFEFC" in glyph_order, "Missing lam-alef ligature glyphs"

def feature_tags(table_tag):
    if table_tag not in font:
        return set()
    fl = font[table_tag].table.FeatureList
    return {rec.FeatureTag for rec in fl.FeatureRecord} if fl else set()

gsub = feature_tags("GSUB")
gpos = feature_tags("GPOS")
for tag in ("init", "medi", "fina", "rlig"):
    assert tag in gsub, f"Missing GSUB feature {tag}"
assert "mark" in gpos, "Missing GPOS mark positioning feature"

print(f"PASS: {font_path} — {len(glyph_order)} glyphs, {len(cmap)} Unicode mappings")
print("PASS: Latin, Arabic, both numeral blocks, Arabic punctuation/marks, joining and mark feature presence")
