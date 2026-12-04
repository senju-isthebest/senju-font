import sys
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path
from matplotlib.patches import PathPatch

FONT = sys.argv[1] if len(sys.argv) > 1 else 'SenjusFont-Regular.ttf'
tt = TTFont(FONT)
gs = tt.getGlyphSet()
blob = hb.Blob.from_file_path(FONT)
face = hb.Face(blob)
hbfont = hb.Font(face)
_cache = {}


def glyph_path(name):
    if name in _cache:
        return _cache[name]
    rp = RecordingPen()
    gs[name].draw(rp)
    verts, codes = [], []
    for op, args in rp.value:
        if op == 'moveTo':
            verts.append(args[0]); codes.append(Path.MOVETO)
        elif op == 'lineTo':
            verts.append(args[0]); codes.append(Path.LINETO)
        elif op == 'closePath':
            verts.append((0, 0)); codes.append(Path.CLOSEPOLY)
    _cache[name] = (verts, codes)
    return _cache[name]


def shape(text, rtl=False):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.direction = 'rtl' if rtl else 'ltr'
    buf.script = 'Arab' if rtl else 'Latn'
    buf.language = 'ar' if rtl else 'en'
    hb.shape(hbfont, buf, {})
    return buf.glyph_infos, buf.glyph_positions


def text_width(text, rtl, size):
    infos, pos = shape(text, rtl)
    return sum(p.x_advance for p in pos) * size / 1000.0


def draw_text(ax, text, x, y, size, rtl=False, color='#e6dfe6', glow='#c0102a', align='left'):
    infos, pos = shape(text, rtl)
    names = tt.getGlyphOrder()
    total = sum(p.x_advance for p in pos) * size / 1000.0
    if align == 'center':
        x = x - total / 2
    elif align == 'right':
        x = x - total
    pen = x
    s = size / 1000.0
    for info, p in zip(infos, pos):
        name = names[info.codepoint]
        verts, codes = glyph_path(name)
        if verts:
            ox = pen + p.x_offset * s
            oy = y + p.y_offset * s
            vv = [(ox + vx * s, oy + vy * s) for vx, vy in verts]
            if glow:
                ax.add_patch(PathPatch(Path([(a + 1.2, b - 1.6) for a, b in vv], codes), fc=glow, ec='none', alpha=0.55, zorder=2))
            ax.add_patch(PathPatch(Path(vv, codes), fc=color, ec='none', zorder=3))
        pen += p.x_advance * s


def specimen(path, accent='#b30f26', bg='#08060a'):
    W, H = 1536, 1024
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis('off')
    ax.add_patch(plt.Rectangle((0, 0), W, H, fc=bg, zorder=0))
    # soft red vignette
    import numpy as np
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    glow = np.clip(d - 0.55, 0, 1) ** 1.6
    img = np.zeros((H, W, 4)); img[..., 0] = 0.55; img[..., 1] = 0.03; img[..., 2] = 0.08; img[..., 3] = glow * 0.75
    ax.imshow(img, extent=[0, W, 0, H], zorder=1, origin='lower', aspect='auto')
    ax.set_xlim(0, W); ax.set_ylim(0, H)

    draw_text(ax, "Senju's Font", W / 2, 820, 190, color='#efe8ee', glow=accent, align='center')
    draw_text(ax, 'CUSTOM HANDWRITTEN FONT', W / 2, 745, 0, color='#aaa')
    L = 'ABCDEFGHIJKLM'; L2 = 'NOPQRSTUVWXYZ'
    draw_text(ax, 'ABCDEFGHIJKLM', 70, 600, 100, glow=accent)
    draw_text(ax, 'NOPQRSTUVWXYZ', 70, 480, 100, glow=accent)
    draw_text(ax, 'abcdefghijklm', 70, 370, 100, glow=accent)
    draw_text(ax, 'nopqrstuvwxyz', 70, 260, 100, glow=accent)
    draw_text(ax, '0123456789', 70, 150, 100, glow=accent)
    Z='\u200c'
    def sp(t): return Z.join(list(t.replace(' ','')))
    draw_text(ax, sp('أبتثجحخدذرز'), 1480, 600, 76, rtl=True, glow=accent, align='right')
    draw_text(ax, sp('سشصضطظعغفق'), 1480, 480, 76, rtl=True, glow=accent, align='right')
    draw_text(ax, sp('كلمنهوية')+' '+sp('ىءؤئ'), 1480, 370, 76, rtl=True, glow=accent, align='right')
    draw_text(ax, '٠ ١ ٢ ٣ ٤ ٥ ٦ ٧ ٨ ٩', 1480, 260, 70, rtl=False, glow=accent, align='right')
    draw_text(ax, ' '.join('،؛؟٪٫٬٭﴿﴾'), 1480, 150, 76, rtl=False, glow=accent, align='right')
    fig.savefig(path, dpi=100, facecolor=bg)
    plt.close(fig)


def sheet(path, lines, size=110, bg='#0b090d', W=1536, H=1024):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis('off')
    ax.add_patch(plt.Rectangle((0, 0), W, H, fc=bg))
    y = H - size * 1.1
    for text, rtl, sz in lines:
        sz = sz or size
        if rtl:
            draw_text(ax, text, W - 50, y, sz, rtl=True, glow=None, align='right')
        else:
            draw_text(ax, text, 50, y, sz, glow=None)
        y -= sz * 1.2
    fig.savefig(path, dpi=100, facecolor=bg); plt.close(fig)


if __name__ == '__main__':
    mode = sys.argv[2] if len(sys.argv) > 2 else 'sheet'
    if mode == 'specimen':
        specimen(sys.argv[3] if len(sys.argv) > 3 else 'specimen.png')
    else:
        sheet('sheet_latin.png', [
            ('ABCDEFGHIJKLMNOPQRSTUVWXYZ', False, 95),
            ('abcdefghijklmnopqrstuvwxyz', False, 95),
            ('0123456789  .,:;!?-_()[]{}', False, 95),
            ('/\\|+=<>*#@$%&^~\'"`«»¡¿€£¥©®', False, 95),
            ("The quick brown fox jumps over", False, 95),
            ("Senju's Font — Lyrix 2026", False, 95)])
        sheet('sheet_arabic.png', [
            ('أبتثجحخدذرز', True, 105),
            ('سشصضطظعغفق', True, 105),
            ('كلمنهوية ىءؤئ لا', True, 105),
            ('بسم الله الرحمن الرحيم', True, 105),
            ('مرحبا بك، هل تعرف؟ نعم؛ ٣٫١٤', True, 105),
            ('مَكْتَبٌ كِتَابٌ شَدَّ ﴿نص﴾ ٠١٢٣٤٥٦٧٨٩', True, 105)])

def isolated(path):
    Z='\u200c'
    rows=['ا'+Z+'ب'+Z+'ت'+Z+'ث'+Z+'ج'+Z+'ح'+Z+'خ'+Z+'د'+Z+'ذ'+Z+'ر'+Z+'ز',
          'س'+Z+'ش'+Z+'ص'+Z+'ض'+Z+'ط'+Z+'ظ'+Z+'ع'+Z+'غ'+Z+'ف'+Z+'ق',
          'ك'+Z+'ل'+Z+'م'+Z+'ن'+Z+'ه'+Z+'و'+Z+'ي'+Z+'ة'+Z+'ى'+Z+'ء'+Z+'أ'+Z+'ؤ'+Z+'ئ'+Z+'پ'+Z+'چ'+Z+'گ']
    sheet(path,[(r,True,150) for r in rows])
isolated('sheet_iso.png')
