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

# Explicitly guard the newly composed Western/Latin Extended glyphs against
# accidental cmap regressions (not just generic ASCII coverage).
latin_extended = "čďěňřšťžČĎĚŇŘŠŤŽåÅçÇşŞøØłŁ"
missing_extended = [f"U+{ord(ch):04X} {ch}" for ch in latin_extended if ord(ch) not in cmap]
assert not missing_extended, "Missing Latin Extended mappings: " + ", ".join(missing_extended)

# Slashed-L glyphs must be real outlines, not empty cmap aliases.
for ch in "łŁ":
    glyph_name = cmap[ord(ch)]
    glyph = font["glyf"][glyph_name]
    assert glyph.numberOfContours > 0, f"Slashed-L {ch} has no outline"
    assert glyph.xMax > glyph.xMin and glyph.yMax > glyph.yMin, f"Invalid bounds for {ch}"

# All authored Latin Extended compositions must contain usable vector
# contours and non-degenerate bounds, not merely cmap entries.
for ch in latin_extended:
    glyph = font["glyf"][cmap[ord(ch)]]
    assert glyph.numberOfContours > 0, f"Latin Extended {ch} has no outline"
    assert glyph.xMax > glyph.xMin and glyph.yMax > glyph.yMin, (
        f"Latin Extended {ch} has degenerate bounds"
    )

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
for tag in ("init", "medi", "fina", "rlig", "liga"):
    assert tag in gsub, f"Missing GSUB feature {tag}"
assert "mark" in gpos, "Missing GPOS mark positioning feature"

print(f"PASS: {font_path} — {len(glyph_order)} glyphs, {len(cmap)} Unicode mappings")
print("PASS: Latin, Arabic, both numeral blocks, Arabic punctuation/marks, joining and mark feature presence")


# Exercise the font through HarfBuzz rather than merely checking that GSUB
# feature tags exist. This catches broken substitutions that a cmap-only test
# cannot detect.
try:
    import uharfbuzz as hb
except ImportError as exc:
    raise RuntimeError("Install uharfbuzz to run shaping regression tests") from exc

blob = hb.Blob.from_file_path(str(font_path))
face = hb.Face(blob)
hbfont = hb.Font(face)

def shaped_names(text, direction="rtl", script="Arab", language="ar"):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.direction = direction
    buf.script = script
    buf.language = language
    hb.shape(hbfont, buf, {})
    order = font.getGlyphOrder()
    return [order[info.codepoint] for info in buf.glyph_infos], [pos for pos in buf.glyph_positions]

# In Arabic logical order, joining beh-beh must use contextual forms.
names, _ = shaped_names("بب")
assert any(name.endswith(".init") for name in names), f"Initial form not shaped: {names}"
assert any(name.endswith(".fina") for name in names), f"Final form not shaped: {names}"

# Lam + alef should ligate in isolated and connected contexts.
names, _ = shaped_names("لا")
assert "uniFEFB" in names or "uniFEFC" in names, f"Lam-alef ligature absent: {names}"
names, _ = shaped_names("بلا")
assert "uniFEFC" in names, f"Connected lam-alef final ligature absent: {names}"

# Latin discretionary ligatures must actually shape through HarfBuzz.
for sample, expected in (("fi", "f_i"), ("fl", "f_l"), ("ffi", "f_f_i"), ("ffl", "f_f_l")):
    names, _ = shaped_names(sample, direction="ltr", script="Latn", language="en")
    assert expected in names, f"Latin ligature {sample!r} missing: {names}"

# A combining mark must remain in the shaped run and have zero advance.
names, positions = shaped_names("بَ")
assert any(name == "uni064E" for name in names), f"Fatha missing from shaped run: {names}"
mark_positions = [p for n, p in zip(names, positions) if n == "uni064E"]
assert mark_positions and all(p.x_advance == 0 and p.y_advance == 0 for p in mark_positions), (
    f"Combining mark unexpectedly advances: {mark_positions}"
)

# Every supported Arabic combining mark is a zero-advance glyph. Check the
# whole mark block rather than relying on one fatha sample.
for cp in range(0x064B, 0x0653):
    if cp not in cmap:
        continue
    name = cmap[cp]
    advance, _ = font["hmtx"].metrics[name]
    assert advance == 0, f"Arabic mark U+{cp:04X} has nonzero advance {advance}"

names, positions = shaped_names("بِّ")
for cp in (0x0650, 0x0651):
    expected = cmap[cp]
    assert expected in names, f"Stacked Arabic mark U+{cp:04X} lost in shaping: {names}"
    pos = positions[names.index(expected)]
    assert pos.x_advance == 0 and pos.y_advance == 0, (
        f"Stacked mark U+{cp:04X} unexpectedly advances: {pos}"
    )

def pair_advance(sample, features):
    buf = hb.Buffer()
    buf.add_str(sample)
    buf.direction = "ltr"
    buf.script = "Latn"
    buf.language = "en"
    hb.shape(hbfont, buf, features)
    return sum(pos.x_advance for pos in buf.glyph_positions)


# Latin pair kerning must be compiled into GPOS, not merely documented.
assert "kern" in gpos, "Missing optical Latin kerning feature"
kern_feature = next(rec.Feature for rec in font["GPOS"].table.FeatureList.FeatureRecord if rec.FeatureTag == "kern")
assert kern_feature.LookupListIndex, "Kerning feature has no lookups"

# Exercise representative optical pairs across the authored kern set. Every
# pair must tighten when GPOS kern is enabled; this detects silently omitted
# or malformed pair records beyond the historically checked AV.
for sample in ("AW", "To", "Yo", "JA", "VA", "LA", "NA"):
    plain = pair_advance(sample, {"kern": False})
    adjusted = pair_advance(sample, {"kern": True})
    assert adjusted < plain, (
        f"{sample} optical kerning did not tighten: {plain} -> {adjusted}"
    )

# Verify that the authored AV pair adjustment is actually applied by shaping.
unkerned_av = pair_advance("AV", {"kern": False})
kerned_av = pair_advance("AV", {"kern": True})
assert kerned_av < unkerned_av, (
    f"AV optical kerning did not tighten the pair: {unkerned_av} -> {kerned_av}"
)


# Full printable ASCII must be available; avoid silent fallback in UI/code samples.
for cp in range(0x21, 0x7F):
    assert cp in cmap, f"Missing printable ASCII U+{cp:04X} ({chr(cp)!r})"

# Validate essential metadata and table integrity.
assert "name" in font and "head" in font and "hhea" in font and "OS/2" in font
family = font["name"].getDebugName(1)
assert family == "Senju's Font", f"Unexpected family name: {family!r}"
assert font["head"].unitsPerEm == 1000, "Unexpected unitsPerEm"
assert font["maxp"].numGlyphs == len(glyph_order), "Glyph count mismatch"

# Every mapped glyph must exist and have sane nonnegative advance metrics.
metrics = font["hmtx"].metrics
for cp, name in cmap.items():
    assert name in metrics, f"cmap points to missing metric glyph: U+{cp:04X} -> {name}"
    advance, lsb = metrics[name]
    assert advance >= 0, f"Negative advance for {name}: {advance}"

# Reject empty outlines for printable ASCII (space is the only intentional blank).
for cp in range(0x21, 0x7F):
    name = cmap[cp]
    glyph = font["glyf"][name]
    assert glyph.numberOfContours != 0, f"Printable ASCII glyph has no outline: {chr(cp)!r}"

print("PASS: printable ASCII, family/version metadata, cmap/metrics integrity")
