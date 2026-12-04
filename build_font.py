import sys
from shapely.geometry import Polygon, MultiPolygon
from shapely.geometry.polygon import orient
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from engine import Glyph
import latin, arabic

PAD = 30
AR_SCALE = 1.3
import math
from shapely import affinity
LAT_SLANT = 12
AR_SLANT = 9
UPM = 1000


def polys(g):
    if g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if isinstance(g, MultiPolygon):
        return list(g.geoms)
    return [p for p in getattr(g, 'geoms', []) if isinstance(p, Polygon)]


def to_ttglyph(geom):
    pen = TTGlyphPen(None)
    for p in polys(geom):
        p = p.simplify(1.2)
        if p.is_empty or not isinstance(p, Polygon):
            continue
        p = orient(p, sign=-1.0)
        for ring in [p.exterior] + list(p.interiors):
            pts = [(int(round(x)), int(round(y))) for x, y in ring.coords[:-1]]
            ded = [pts[0]]
            for q in pts[1:]:
                if q != ded[-1]:
                    ded.append(q)
            if len(ded) < 3:
                continue
            pen.moveTo(ded[0])
            for q in ded[1:]:
                pen.lineTo(q)
            pen.closePath()
    return pen.glyph()


def shift(geom, dx):
    from shapely import affinity
    return affinity.translate(geom, xoff=dx)


glyphs = {}      # name -> (geom, advance)
cmap = {}
order = ['.notdef']
bases = []       # arabic base glyph names (for mark anchors)
ar_marks = []

def add(name, geom, adv, code=None):
    glyphs[name] = (geom, adv)
    if name not in order:
        order.append(name)
    if code is not None:
        cmap[code] = name


# .notdef : simple box
box = Polygon([(60, 0), (440, 0), (440, 700), (60, 700)]).difference(Polygon([(110, 50), (390, 50), (390, 650), (110, 650)]))
add('.notdef', box, 500)
add('space', Polygon(), 280, 0x20)
cmap[0xA0] = 'space'
for c in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F):
    add('uni%04X' % c, Polygon(), 0, c)

# ---------- Latin ----------
L = latin.build_latin()
for ch, g in L.items():
    code = ord(ch)
    geom = g.geom(seed=code, slant=LAT_SLANT)
    if geom.is_empty:
        continue
    minx, miny, maxx, maxy = geom.bounds
    dx = 38 - minx
    geom = shift(geom, dx)
    adv = max(150, int(maxx + dx + 38))
    add('uni%04X' % code, geom, adv, code)

# ---------- Latin discretionary ligatures ----------
# Compose compact fi/fl/ffi/ffl forms from authored outlines.
from shapely.ops import unary_union
from shapely import make_valid
_f = glyphs['uni0066'][0]; _fi = glyphs['uni0069'][0]; _fl = glyphs['uni006C'][0]
_fadv = glyphs['uni0066'][1]; _iadv = glyphs['uni0069'][1]; _ladv = glyphs['uni006C'][1]
_ov = 72
_fi_geom = unary_union([_f, shift(_fi, _fadv - _ov)]).buffer(0)
_fl_geom = unary_union([_f, shift(_fl, _fadv - _ov)]).buffer(0)
add('f_i', _fi_geom, _fadv + _iadv - _ov)
add('f_l', _fl_geom, _fadv + _ladv - _ov)
_ffx = _fadv - _ov
_ff_geom = unary_union([_f, shift(_f, _ffx)]).buffer(0)
_ffi_geom = unary_union([_ff_geom, shift(_fi, 2*_ffx - _ov)]).buffer(0)
_ffl_geom = unary_union([_ff_geom, shift(_fl, 2*_ffx - _ov)]).buffer(0)
add('f_f_i', _ffi_geom, 2*_fadv + _iadv - 2*_ov)
add('f_f_l', _ffl_geom, 2*_fadv + _ladv - 2*_ov)

# ---------- Latin diacritics (precomposed Unicode) ----------
# Build common Western European accented letters from the authored Latin base
# outlines plus explicit geometric accent marks, rather than silently falling
# back to the system font.
from shapely.ops import unary_union
from shapely import make_valid
def accent_polygon(kind, cx, y):
    if kind == 'acute':
        return Polygon([(cx-34,y),(cx+4,y+82),(cx+42,y+82),(cx+4,y)])
    if kind == 'grave':
        return Polygon([(cx-4,y+82),(cx+34,y+82),(cx-4,y),(cx-42,y)])
    if kind == 'circumflex':
        return Polygon([(cx-58,y),(cx-20,y+72),(cx,y+38),(cx+20,y+72),(cx+58,y),(cx+30,y),(cx,y+48),(cx-30,y)])
    if kind == 'diaeresis':
        return unary_union([Polygon([(cx-48,y),(cx-18,y),(cx-18,y+30),(cx-48,y+30)]), Polygon([(cx+18,y),(cx+48,y),(cx+48,y+30),(cx+18,y+30)])])
    if kind == 'tilde':
        return Polygon([(cx-58,y+10),(cx-35,y+42),(cx-10,y+25),(cx+12,y+10),(cx+35,y+42),(cx+58,y+25),(cx+50,y-2),(cx+30,y+17),(cx+10,y-8),(cx-12,y+8),(cx-34,y+17)])
    if kind == 'caron':
        return Polygon([(cx-58,y+72),(cx-28,y+72),(cx,y+34),(cx+28,y+72),(cx+58,y+72),(cx,y)])
    if kind == 'ring':
        return Polygon([(cx-48,y+4),(cx-34,y+42),(cx,y+58),(cx+34,y+42),(cx+48,y+4),(cx+32,y-10),(cx+18,y+22),(cx,y+30),(cx-18,y+22),(cx-32,y-10)])
    if kind == 'cedilla':
        return Polygon([(cx+12,y),(cx+46,y-26),(cx+36,y-66),(cx+4,y-82),(cx-20,y-66),(cx+8,y-52),(cx+18,y-32)])
    if kind == 'slash':
        return Polygon([(cx-8,y-4),(cx+20,y-4),(cx+58,y+84),(cx+30,y+84)])
    return Polygon()
accent_specs = {
    'acute':'áéíóúýÁÉÍÓÚÝćĆńŃ',
    'grave':'àèìòùÀÈÌÒÙ',
    'circumflex':'âêîôûÂÊÎÔÛ',
    'diaeresis':'äëïöüÿÄËÏÖÜŸ',
    'tilde':'ãõñÃÕÑ',
    'caron':'čďěňřšťžČĎĚŇŘŠŤŽ',
    'ring':'åÅ',
    'cedilla':'çÇşŞ',
    'slash':'øØ',
}
accent_base = {'á':'a','é':'e','í':'i','ó':'o','ú':'u','ý':'y','Á':'A','É':'E','Í':'I','Ó':'O','Ú':'U','Ý':'Y','ć':'c','Ć':'C','ń':'n','Ń':'N',
'à':'a','è':'e','ì':'i','ò':'o','ù':'u','À':'A','È':'E','Ì':'I','Ò':'O','Ù':'U',
'â':'a','ê':'e','î':'i','ô':'o','û':'u','Â':'A','Ê':'E','Î':'I','Ô':'O','Û':'U',
'ä':'a','ë':'e','ï':'i','ö':'o','ü':'u','ÿ':'y','Ä':'A','Ë':'E','Ï':'I','Ö':'O','Ü':'U','Ÿ':'Y',
'ã':'a','õ':'o','ñ':'n','Ã':'A','Õ':'O','Ñ':'N',
'č':'c','ď':'d','ě':'e','ň':'n','ř':'r','š':'s','ť':'t','ž':'z','Č':'C','Ď':'D','Ě':'E','Ň':'N','Ř':'R','Š':'S','Ť':'T','Ž':'Z',
'å':'a','Å':'A','ç':'c','Ç':'C','ş':'s','Ş':'S','ø':'o','Ø':'O'}
for kind, chars in accent_specs.items():
    for ch in chars:
        base = accent_base[ch]
        base_geom, base_adv = glyphs['uni%04X' % ord(base)]
        # Remove standalone dot from i/j before adding their accent.
        if base in ('i', 'j'):
            parts = polys(make_valid(base_geom))
            parts = [p for p in parts if p.centroid.y <= 560]
            base_geom = unary_union(parts) if parts else base_geom
        minx, miny, maxx, maxy = base_geom.bounds
        cx = (minx + maxx) / 2
        if kind == 'cedilla':
            mark = accent_polygon(kind, cx, miny - 8)
        elif kind == 'slash':
            # Ø/ø use a true diagonal stroke through the bowl, not a floating
            # accent above the letter. Keep it proportionate to each base glyph.
            width = maxx - minx
            mark = Polygon([
                (minx + width * 0.28, miny + (maxy-miny) * 0.12),
                (minx + width * 0.43, miny + (maxy-miny) * 0.12),
                (minx + width * 0.74, maxy - (maxy-miny) * 0.12),
                (minx + width * 0.59, maxy - (maxy-miny) * 0.12),
            ])
        else:
            mark = accent_polygon(kind, cx, maxy + 28)
        base_geom = make_valid(base_geom)
        mark = make_valid(mark)
        composed = unary_union([base_geom, mark]).buffer(0)
        add('uni%04X' % ord(ch), composed, base_adv, ord(ch))

# Polish slashed L (Ł/ł): draw a deliberate diagonal through the stem,
# merging it into the original outline so it remains a single authored glyph.
for ch, base in (('ł', 'l'), ('Ł', 'L')):
    base_geom, base_adv = glyphs['uni%04X' % ord(base)]
    minx, miny, maxx, maxy = base_geom.bounds
    h = maxy - miny
    slash = Polygon([
        (minx + (maxx-minx)*0.12, miny + h*0.43),
        (minx + (maxx-minx)*0.27, miny + h*0.43),
        (maxx - (maxx-minx)*0.08, miny + h*0.70),
        (maxx - (maxx-minx)*0.23, miny + h*0.70),
    ])
    composed = unary_union([make_valid(base_geom), slash]).buffer(0)
    add('uni%04X' % ord(ch), composed, base_adv, ord(ch))

# ---------- Arabic letters ----------
A = arabic.letters()
feat = {'init': [], 'medi': [], 'fina': []}
for code, (forms, joining) in A.items():
    base = 'uni%04X' % code
    for fk, (g, W) in forms.items():
        geom = g.geom(seed=code * 7 + len(fk), slant=0)
        geom = affinity.scale(geom, AR_SCALE, AR_SCALE, origin=(0, 0))
        geom = affinity.affine_transform(geom, [1, math.tan(math.radians(AR_SLANT)), 0, 1, 0, 0])
        W = int(W * AR_SCALE)
        if fk == 'iso':
            geom = shift(geom, PAD); adv = W + 2 * PAD
            name = base; add(name, geom, adv, code)
        elif fk == 'fina':
            geom = shift(geom, PAD); adv = W + PAD
            name = base + '.fina'; add(name, geom, adv); feat['fina'].append((base, name))
        elif fk == 'init':
            adv = W + PAD
            name = base + '.init'; add(name, geom, adv); feat['init'].append((base, name))
        else:
            adv = W
            name = base + '.medi'; add(name, geom, adv); feat['medi'].append((base, name))
        bases.append(name)

# lam-alef ligatures
def arg(g, seed):
    geom = g.geom(seed=seed, slant=0)
    geom = affinity.scale(geom, AR_SCALE, AR_SCALE, origin=(0, 0))
    return affinity.affine_transform(geom, [1, math.tan(math.radians(AR_SLANT)), 0, 1, 0, 0])
lg, lw = arabic.lamalef_iso(); lw = int(lw * AR_SCALE)
add('uniFEFB', shift(arg(lg, 991), PAD), lw + 2 * PAD, 0xFEFB); bases.append('uniFEFB')
lg, lw = arabic.lamalef_fina(); lw = int(lw * AR_SCALE)
add('uniFEFC', shift(arg(lg, 992), PAD), lw + PAD, 0xFEFC); bases.append('uniFEFC')
cmap[0x0644 + 0] = 'uni0644'

# tatweel
tg = Glyph().s([(204, 0), (-4, 0)], (40, 44, 40), scratch=False)
tgeom = arg(tg, 640)
add('uni0640', tgeom, 264, 0x0640)
for suf in ('init', 'medi', 'fina'):
    add('uni0640.' + suf, tgeom, 264); feat[suf].append(('uni0640', 'uni0640.' + suf))

# ---------- Arabic digits ----------
D = arabic.digits()
for i, g in D.items():
    geom = g.geom(seed=1632 + i, slant=AR_SLANT)
    minx, _, maxx, _ = geom.bounds
    dx = 36 - minx
    add('uni%04X' % (0x660 + i), shift(geom, dx), int(maxx + dx + 36), 0x660 + i)
# Persian/Extended Arabic-Indic digits share the designed digit shapes for now.
# Map the complete U+06F0..U+06F9 block; omitting 4, 5, and 6 caused tofu
# or fallback-font glyphs in Persian text despite the font claiming coverage.
for i in range(10):
    cmap[0x6F0 + i] = 'uni%04X' % (0x660 + i)

# ---------- Arabic punctuation ----------
P = arabic.arabic_punct()
for code, g in P.items():
    slant = 0 if code in (0xFD3E, 0xFD3F) else AR_SLANT
    geom = g.geom(seed=code, slant=slant)
    minx, _, maxx, _ = geom.bounds
    dx = 36 - minx
    add('uni%04X' % code, shift(geom, dx), int(maxx + dx + 36), code)

# ---------- Marks ----------
MK = arabic.marks()
top_marks, bot_marks = [], []
for code, g in MK.items():
    geom = g.geom(seed=code)
    n = 'uni%04X' % code
    add(n, geom, 0, code)
    ar_marks.append(n)
    (bot_marks if code in (0x0650, 0x064D) else top_marks).append(n)

# ---------- build ----------
fb = FontBuilder(UPM, isTTF=True)
fb.setupGlyphOrder(order)
fb.setupCharacterMap(cmap)
ttg = {}
metrics = {}
for n in order:
    geom, adv = glyphs[n]
    gl = to_ttglyph(geom)
    ttg[n] = gl
fb.setupGlyf(ttg)
for n in order:
    gl = fb.font['glyf'][n]
    gl.recalcBounds(fb.font['glyf'])
    lsb = getattr(gl, 'xMin', 0) if gl.numberOfContours else 0
    metrics[n] = (glyphs[n][1], lsb)
fb.setupHorizontalMetrics(metrics)
fb.setupHorizontalHeader(ascent=920, descent=-380, lineGap=0)
fb.setupNameTable({
    'familyName': "Senju's Font",
    'styleName': 'Regular',
    'uniqueFontIdentifier': 'SenjusFont-Regular-1.001',
    'fullName': "Senju's Font",
    'psName': 'SenjusFont-Regular',
    'version': 'Version 1.001',
    'copyright': "Copyright (c) 2026 Senju. All rights reserved.",
    'designer': 'Senju',
})
fb.setupOS2(sTypoAscender=920, sTypoDescender=-380, sTypoLineGap=0, usWinAscent=1000, usWinDescent=420,
            sxHeight=500, sCapHeight=710, achVendID='SENJ', fsType=0)
fb.setupPost()
fb.setupDummyDSIG() if False else None

# ---------- features ----------
def anchors(name):
    geom = glyphs[name][0]
    minx, miny, maxx, maxy = geom.bounds
    return int((minx + maxx) / 2), int(maxy) + 45, int(miny) - 45

fea = ["languagesystem DFLT dflt;", "languagesystem arab dflt;", "languagesystem latn dflt;"]
for f in ('init', 'medi', 'fina'):
    fea.append("feature %s {" % f)
    for b, n in feat[f]:
        fea.append("  sub %s by %s;" % (b, n))
    fea.append("} %s;" % f)
fea.append("feature rlig {\n  sub uni0644.init uni0627.fina by uniFEFB;\n  sub uni0644.medi uni0627.fina by uniFEFC;\n} rlig;")
fea.append("feature liga {\n  sub uni0066 uni0066 uni0069 by f_f_i;\n  sub uni0066 uni0066 uni006C by f_f_l;\n  sub uni0066 uni0069 by f_i;\n  sub uni0066 uni006C by f_l;\n} liga;")
# Optical kerning for expressive Latin display pairs. Values are in font units
# and intentionally conservative so the brush terminals never collide.
kern_pairs = {
    "AV": -58, "AW": -42, "AY": -48, "AT": -38, "AO": -18, "AC": -16,
    "FA": -28, "Fo": -35, "Fe": -24, "Fi": -18, "FL": -18, "LT": -24,
    "LV": -32, "LW": -24, "LY": -38, "PA": -18, "Pe": -20, "Ta": -36,
    "Te": -32, "To": -42, "Tr": -24, "Tu": -24, "Ty": -38, "Va": -42,
    "Ve": -36, "Vo": -42, "Wa": -28, "We": -26, "Wo": -32, "Ya": -44,
    "Yo": -44, "RA": -18, "RT": -22, "UA": -12, "VA": -52,
    "XA": -18, "ZA": -18, "JA": -26, "Jo": -30, "Je": -24, "PA": -24, "LA": -18, "DA": -18, "NA": -14,
}
fea.append("feature kern {")
for pair, value in kern_pairs.items():
    left, right = pair
    fea.append("  pos uni%04X uni%04X %d;" % (ord(left), ord(right), value))
fea.append("} kern;")
fea.append("markClass [%s] <anchor 0 0> @MTOP;" % ' '.join(top_marks))
fea.append("markClass [%s] <anchor 0 0> @MBOT;" % ' '.join(bot_marks))
fea.append("feature mark {")
for n in bases:
    x, yt, yb = anchors(n)
    fea.append("  pos base %s <anchor %d %d> mark @MTOP;" % (n, x, yt))
fea.append("  } mark;")
fea.append("feature mark {")
fea.append("  lookup MARKBOT {")
for n in bases:
    x, yt, yb = anchors(n)
    fea.append("    pos base %s <anchor %d %d> mark @MBOT;" % (n, x, yb))
fea.append("  } MARKBOT;")
fea.append("} mark;")
ligs = ['uniFEFB', 'uniFEFC', 'f_i', 'f_l', 'f_f_i', 'f_f_l']
basecls = [n for n in order if n not in ar_marks and n not in ligs and n != '.notdef']
fea.append("table GDEF {\n  GlyphClassDef [%s], [%s], [%s], ;\n} GDEF;" % (' '.join(basecls), ' '.join(ligs), ' '.join(ar_marks)))
fea = "\n".join(fea)
open('features.fea', 'w').write(fea)
addOpenTypeFeaturesFromString(fb.font, fea)
out = sys.argv[1] if len(sys.argv) > 1 else 'SenjusFont-Regular.ttf'
fb.save(out)
print('saved', out, len(order), 'glyphs')
