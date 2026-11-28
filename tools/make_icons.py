"""Generate the embedded icon set (icons.py). Run: python tools/make_icons.py
Icons are drawn at 8x and downsampled, giving clean anti-aliased 16/24/32 px PNGs."""
import base64, io, math, sys
from pathlib import Path
from PIL import Image, ImageDraw

FG = (214, 219, 226, 255)        # toolbar glyph colour (light on dark)
ACCENT = (10, 132, 255, 255)
SS = 8                            # supersampling


def canvas(px):
    S = px * SS
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im), S


def finish(im, px):
    return im.resize((px, px), Image.LANCZOS)


def P(S, *pts):                    # unit coords (0..1) -> pixels
    return [(x * S, y * S) for x, y in pts]


def stroke(px):
    return max(2, round(px * SS * 0.085))


def rr(d, S, box, r, **kw):
    x0, y0, x1, y1 = box
    d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], r * S, **kw)


def icon(name, px):
    im, d, S = canvas(px)
    w = stroke(px)
    c = FG
    if name == 'folder':
        col = (98, 170, 255, 255)
        d.polygon(P(S, (.08, .22), (.40, .22), (.48, .32), (.92, .32), (.92, .84), (.08, .84)), fill=col)
        d.rectangle([.08 * S, .38 * S, .92 * S, .84 * S], fill=(130, 190, 255, 255))
    elif name in ('file', 'json', 'plist', 'image', 'storyboard', 'xcodeproj', 'text', 'swift'):
        tint = {'swift': (255, 138, 61, 255), 'file': (170, 176, 184, 255), 'json': (241, 196, 15, 255), 'plist': (155, 89, 182, 255),
                'image': (46, 204, 113, 255), 'storyboard': (52, 152, 219, 255), 'xcodeproj': (10, 132, 255, 255),
                'text': (170, 176, 184, 255)}[name]
        d.polygon(P(S, (.2, .06), (.62, .06), (.82, .26), (.82, .94), (.2, .94)), fill=(236, 239, 243, 255))
        d.polygon(P(S, (.62, .06), (.62, .26), (.82, .26)), fill=(190, 196, 204, 255))
        rr(d, S, (.28, .52, .74, .84), .06, fill=tint)
    elif name == 'screen':
        rr(d, S, (.26, .06, .74, .94), .12, outline=(98, 170, 255, 255), width=w)
        d.line(P(S, (.42, .16), (.58, .16)), fill=(98, 170, 255, 255), width=w)
    elif name == 'open':
        d.polygon(P(S, (.08, .22), (.40, .22), (.48, .32), (.86, .32), (.86, .44), (.2, .44), (.08, .8)), outline=c, width=w)
        d.line(P(S, (.08, .8), (.2, .44), (.96, .44), (.82, .84), (.08, .84), (.08, .22)), fill=c, width=w, joint='curve')
    elif name == 'zip':
        rr(d, S, (.16, .08, .84, .92), .08, outline=c, width=w)
        for i, y in enumerate((.16, .26, .36, .46)):
            x = .44 if i % 2 == 0 else .56
            d.line(P(S, (x, y), (x + .0, y + .06)), fill=c, width=w)
        rr(d, S, (.40, .56, .60, .74), .04, outline=c, width=w)
    elif name == 'save':
        rr(d, S, (.12, .12, .88, .88), .1, outline=c, width=w)
        d.rectangle([.3 * S, .12 * S, .66 * S, .36 * S], outline=c, width=w)
        rr(d, S, (.28, .56, .72, .88), .04, outline=c, width=w)
    elif name == 'undo':
        d.arc([.2 * S, .26 * S, .88 * S, .86 * S], 180, 400, fill=c, width=w)
        d.line(P(S, (.2, .56), (.2, .3)), fill=c, width=w)
        d.line(P(S, (.2, .56), (.44, .56)), fill=c, width=w)
    elif name == 'export':
        d.line(P(S, (.5, .1), (.5, .62)), fill=c, width=w)
        d.line(P(S, (.3, .3), (.5, .1), (.7, .3)), fill=c, width=w, joint='curve')
        d.line(P(S, (.18, .5), (.18, .9), (.82, .9), (.82, .5)), fill=c, width=w, joint='curve')
    elif name == 'play':
        d.polygon(P(S, (.26, .12), (.86, .5), (.26, .88)), fill=(48, 209, 88, 255))
    elif name == 'design':
        d.line(P(S, (.16, .84), (.24, .6), (.68, .16), (.86, .34), (.42, .78), (.16, .84)), fill=c, width=w, joint='curve')
        d.line(P(S, (.58, .26), (.76, .44)), fill=c, width=w)
    elif name == 'build':
        d.line(P(S, (.18, .86), (.58, .46)), fill=c, width=round(w * 1.4))
        d.polygon(P(S, (.46, .3), (.66, .1), (.92, .36), (.72, .56)), fill=c)
    elif name == 'github':
        d.ellipse([.1 * S, .1 * S, .9 * S, .9 * S], outline=c, width=w)
        d.ellipse([.36 * S, .3 * S, .64 * S, .58 * S], fill=c)
        d.line(P(S, (.42, .56), (.38, .86)), fill=c, width=w)
        d.line(P(S, (.58, .56), (.62, .86)), fill=c, width=w)
    elif name == 'search':
        d.ellipse([.12 * S, .12 * S, .66 * S, .66 * S], outline=c, width=w)
        d.line(P(S, (.6, .6), (.88, .88)), fill=c, width=round(w * 1.2))
    elif name == 'trash':
        d.line(P(S, (.14, .24), (.86, .24)), fill=c, width=w)
        d.line(P(S, (.38, .24), (.42, .12), (.58, .12), (.62, .24)), fill=c, width=w, joint='curve')
        d.line(P(S, (.24, .24), (.3, .9), (.7, .9), (.76, .24)), fill=c, width=w, joint='curve')
    elif name == 'branch':
        for cx, cy in ((.3, .2), (.3, .8), (.72, .34)):
            d.ellipse([(cx - .1) * S, (cy - .1) * S, (cx + .1) * S, (cy + .1) * S], outline=c, width=w)
        d.line(P(S, (.3, .3), (.3, .7)), fill=c, width=w)
        d.arc([.3 * S, .2 * S, .72 * S, .76 * S], 0, 90, fill=c, width=w)
    elif name == 'eye':
        d.arc([.06 * S, .2 * S, .94 * S, 1.0 * S], 200, 340, fill=c, width=w)
        d.arc([.06 * S, .0 * S, .94 * S, .8 * S], 20, 160, fill=c, width=w)
        d.ellipse([.38 * S, .38 * S, .62 * S, .62 * S], fill=c)
    elif name == 'phone':
        rr(d, S, (.28, .06, .72, .94), .12, outline=c, width=w)
        d.line(P(S, (.44, .84), (.56, .84)), fill=c, width=w)
    elif name == 'refresh':
        d.arc([.14 * S, .14 * S, .86 * S, .86 * S], 30, 320, fill=c, width=w)
        d.polygon(P(S, (.94, .18), (.86, .44), (.64, .3)), fill=c)
    elif name == 'gear':
        cx = cy = .5
        for k in range(8):
            a = k * math.pi / 4
            d.line([(cx + .3 * math.cos(a)) * S, (cy + .3 * math.sin(a)) * S,
                    (cx + .44 * math.cos(a)) * S, (cy + .44 * math.sin(a)) * S], fill=c, width=round(w * 1.5))
        d.ellipse([.2 * S, .2 * S, .8 * S, .8 * S], outline=c, width=w)
        d.ellipse([.4 * S, .4 * S, .6 * S, .6 * S], outline=c, width=w)
    elif name == 'sidebar':
        rr(d, S, (.08, .14, .92, .86), .1, outline=c, width=w)
        d.line(P(S, (.38, .14), (.38, .86)), fill=c, width=w)
    elif name == 'inspector':
        rr(d, S, (.08, .14, .92, .86), .1, outline=c, width=w)
        d.line(P(S, (.62, .14), (.62, .86)), fill=c, width=w)
    elif name == 'logo':
        # app logo: rounded square, blue gradient, white phone + pen
        for i in range(S):
            t = i / S
            col = (int(10 + 60 * t), int(132 - 40 * t), int(255 - 30 * t), 255)
            d.line([(0, i), (S, i)], fill=col)
        mask = Image.new('L', (S, S), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], int(S * .23), fill=255)
        im.putalpha(mask)
        d = ImageDraw.Draw(im)
        rr(d, S, (.3, .16, .62, .84), .08, outline=(255, 255, 255, 255), width=max(2, round(S * .05)))
        d.line(P(S, (.5, .74), (.78, .32)), fill=(255, 255, 255, 255), width=max(2, round(S * .07)))
    else:
        raise KeyError(name)
    return finish(im, px)


NAMES = ['folder', 'swift', 'file', 'json', 'plist', 'image', 'storyboard', 'xcodeproj', 'text', 'screen',
         'open', 'zip', 'save', 'undo', 'export', 'play', 'design', 'build', 'github', 'search', 'trash',
         'branch', 'eye', 'phone', 'refresh', 'gear', 'sidebar', 'inspector', 'logo']


def main(out):
    data = {}
    for n in NAMES:
        for px in (16, 24, 32) if n != 'logo' else (16, 24, 32, 48, 64, 256):
            buf = io.BytesIO()
            icon(n, px).save(buf, 'PNG', optimize=True)
            data[f'{n}@{px}'] = base64.b64encode(buf.getvalue()).decode('ascii')
    lines = ['"""Embedded icons (generated by tools/make_icons.py; do not edit)."""', 'ICONS = {']
    for k in sorted(data):
        lines.append(f'    {k!r}: {data[k]!r},')
    lines.append('}')
    Path(out).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    # Windows .ico for the executable / window
    logo = icon('logo', 256)
    logo.save(Path(out).with_name('app.ico'), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / 'icons.py')
