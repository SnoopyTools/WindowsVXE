"""Draw an `ios_render.Frame` with Pillow (PNG export, tests) or Tk (the app)."""
import os
from pathlib import Path
from ios_render import symbol_shapes

_FONT_CANDIDATES = {
    'regular': ['C:/Windows/Fonts/segoeui.ttf', '/usr/share/fonts/opentype/inter/Inter-Regular.otf',
                '/System/Library/Fonts/SFNS.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'],
    'semibold': ['C:/Windows/Fonts/seguisb.ttf', '/usr/share/fonts/opentype/inter/Inter-SemiBold.otf',
                 '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'],
    'bold': ['C:/Windows/Fonts/segoeuib.ttf', '/usr/share/fonts/opentype/inter/Inter-Bold.otf',
             '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'],
}
_WEIGHT_MAP = {'medium': 'regular', 'heavy': 'bold', 'black': 'bold', 'light': 'regular', 'thin': 'regular',
               'ultraLight': 'regular'}


def _hex(c, default=None):
    if not c:
        return default
    c = c.lstrip('#')
    if len(c) == 8:       # RRGGBBAA
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4, 6))
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
    except ValueError:
        return default


def _sym_points(shape, x, y, s):
    return [(x + px * s, y + py * s) for px, py in shape]


class PILBackend:
    def __init__(self):
        from PIL import ImageFont
        self.ImageFont = ImageFont
        self.cache = {}

    def font(self, size, weight):
        w = _WEIGHT_MAP.get(weight, weight)
        if w not in _FONT_CANDIDATES:
            w = 'regular'
        key = (round(size), w)
        if key not in self.cache:
            for path in _FONT_CANDIDATES[w] + _FONT_CANDIDATES['regular']:
                if os.path.exists(path):
                    try:
                        self.cache[key] = self.ImageFont.truetype(path, max(6, round(size)))
                        break
                    except OSError:
                        continue
            else:
                self.cache[key] = self.ImageFont.load_default()
        return self.cache[key]

    def draw(self, frame, scale=2.0, crop_height=None):
        from PIL import Image, ImageDraw
        H = frame.height if crop_height is None else min(frame.height, crop_height)
        img = Image.new('RGB', (int(frame.width * scale), int(H * scale)), (255, 255, 255))
        overlay_layers = []
        d = ImageDraw.Draw(img, 'RGBA')
        S = scale
        for it in frame.items:
            if it.y * S > img.height + 10:
                continue
            fill = _hex(it.fill)
            stroke = _hex(it.stroke)
            if it.op == 'rect':
                box = [it.x * S, it.y * S, (it.x + it.w) * S, (it.y + it.h) * S]
                r = min(it.radius, it.w / 2, it.h / 2) * S if it.radius else 0
                if r:
                    d.rounded_rectangle(box, r, fill=fill, outline=stroke, width=max(1, int(it.width * S)) if stroke else 0)
                else:
                    d.rectangle(box, fill=fill, outline=stroke, width=max(1, int(it.width * S)) if stroke else 0)
                if it.dash and stroke is None and fill:
                    pass
            elif it.op == 'oval':
                d.ellipse([it.x * S, it.y * S, (it.x + it.w) * S, (it.y + it.h) * S], fill=fill, outline=stroke)
            elif it.op == 'line':
                d.line([it.x * S, it.y * S, (it.x + it.w) * S, (it.y + it.h) * S], fill=stroke, width=max(1, int(it.width * S)))
            elif it.op == 'text':
                f = self.font(it.size * S, it.weight)
                text = it.text
                maxw = it.w * S
                while text and d.textlength(text, font=f) > maxw * 1.12 + 4 and len(text) > 1:
                    text = text[:-2] + '…'
                tw = d.textlength(text, font=f)
                x = it.x * S
                if it.align == 'center':
                    x += (maxw - tw) / 2
                elif it.align == 'right':
                    x += maxw - tw
                d.text((x, it.y * S), text, font=f, fill=fill or (0, 0, 0, 255))
            elif it.op == 'symbol':
                self.symbol(d, it.text, it.x * S, it.y * S, it.w * S, stroke or (0, 122, 255, 255))
            elif it.op == 'image':
                try:
                    from PIL import Image as _I
                    pic = _I.open(it.image).convert('RGBA')
                    pic.load()
                    pic.thumbnail((int(it.w * S), int(it.h * S)))
                    img.paste(pic, (int(it.x * S + (it.w * S - pic.width) / 2), int(it.y * S + (it.h * S - pic.height) / 2)), pic)
                except Exception:
                    d.rectangle([it.x * S, it.y * S, (it.x + it.w) * S, (it.y + it.h) * S], fill=(229, 229, 234, 255))
        return img

    def symbol(self, d, name, x, y, s, color):
        shapes = symbol_shapes(name)
        lw = max(1, int(s / 11))
        if not shapes:
            d.rounded_rectangle([x + s * .1, y + s * .1, x + s * .9, y + s * .9], s * .2, outline=color, width=lw)
            f = self.font(s * .5, 'semibold')
            ch = (name or '?')[0].upper()
            tw = d.textlength(ch, font=f)
            d.text((x + (s - tw) / 2, y + s * .2), ch, font=f, fill=color)
            return
        for sh in shapes:
            if sh[0] == 'l':
                d.line([x + sh[1] * s, y + sh[2] * s, x + sh[3] * s, y + sh[4] * s], fill=color, width=lw)
            elif sh[0] == 'o':
                d.ellipse([x + sh[1] * s, y + sh[2] * s, x + (sh[1] + sh[3]) * s, y + (sh[2] + sh[4]) * s], outline=color, width=lw)
            elif sh[0] == 'd':
                r = max(1.5, s * .07)
                d.ellipse([x + sh[1] * s - r, y + sh[2] * s - r, x + sh[1] * s + r, y + sh[2] * s + r], fill=color)
            elif sh[0] == 'p':
                d.line(_sym_points(sh[1], x, y, s), fill=color, width=lw, joint='curve')


class TkBackend:
    """Draws onto a tkinter Canvas. Returns {canvas_item_id: hit_index} for click mapping."""

    FAMILY = 'Segoe UI'

    def __init__(self, canvas):
        self.c = canvas
        self.images = []

    def draw(self, frame, ox=0, oy=0, scale=1.0, tag='screen'):
        c = self.c
        self.images = []
        S = scale
        for it in frame.items:
            x, y = ox + it.x * S, oy + it.y * S
            if it.op == 'rect' and it.fill and len(it.fill) == 9 and it.fill[1:7] == '000000':
                c.create_rectangle(x, y, x + it.w * S, y + it.h * S, fill='black', stipple='gray25', outline='', tags=tag)
                continue
            if it.op == 'rect':
                fill = _tk_color(it.fill)
                outline = _tk_color(it.stroke) or ''
                if it.radius and it.w > 2 and it.h > 2:
                    _round_rect(c, x, y, x + it.w * S, y + it.h * S, min(it.radius, it.w / 2, it.h / 2) * S,
                                fill=fill or '', outline=outline, width=it.width, dash=(3, 2) if it.dash and outline else None, tags=tag)
                else:
                    c.create_rectangle(x, y, x + it.w * S, y + it.h * S, fill=fill or '', outline=outline,
                                       width=it.width if outline else 0, dash=(3, 2) if it.dash and outline else None, tags=tag)
            elif it.op == 'oval':
                c.create_oval(x, y, x + it.w * S, y + it.h * S, fill=_tk_color(it.fill) or '', outline=_tk_color(it.stroke) or '', tags=tag)
            elif it.op == 'line':
                c.create_line(x, y, x + it.w * S, y + it.h * S, fill=_tk_color(it.stroke) or '#000000', width=max(1, it.width * S), tags=tag)
            elif it.op == 'text':
                weight = 'bold' if it.weight in ('bold', 'semibold', 'heavy', 'black') else 'normal'
                slant = 'italic' if it.italic else 'roman'
                anchor = {'left': 'nw', 'center': 'n', 'right': 'ne'}[it.align]
                tx = x if it.align == 'left' else (x + it.w * S / 2 if it.align == 'center' else x + it.w * S)
                font = (self.FAMILY, -max(6, int(it.size * S)), weight, slant)
                text = _ellipsize(it.text, it.w * S, it.size * S, self._measurer(font))
                c.create_text(tx, y, text=text, anchor=anchor, fill=_tk_color(it.fill) or '#000000', font=font, tags=tag)
            elif it.op == 'symbol':
                self.symbol(it.text, x, y, it.w * S, _tk_color(it.stroke) or '#007AFF', tag)
            elif it.op == 'image':
                try:
                    import tkinter as tk
                    img = tk.PhotoImage(file=it.image)
                    factor = max(1, int(max(img.width() / max(1, it.w * S), img.height() / max(1, it.h * S)) + 0.999))
                    img = img.subsample(factor, factor)
                    self.images.append(img)
                    c.create_image(x + it.w * S / 2, y + it.h * S / 2, image=img, tags=tag)
                except Exception:
                    c.create_rectangle(x, y, x + it.w * S, y + it.h * S, fill='#E5E5EA', outline='', tags=tag)

    def _measurer(self, font):
        """Real text width from Tk font metrics, or None when unavailable."""
        cache = self.__dict__.setdefault('_fonts', {})
        if font not in cache:
            try:
                from tkinter import font as tkfont
                f = tkfont.Font(root=self.c, family=font[0], size=font[1], weight=font[2], slant=font[3])
                f.measure('x')
                cache[font] = f.measure
            except Exception:
                cache[font] = None
        return cache[font]

    def symbol(self, name, x, y, s, color, tag):
        c = self.c
        shapes = symbol_shapes(name)
        lw = max(1, s / 11)
        if not shapes:
            _round_rect(c, x + s * .1, y + s * .1, x + s * .9, y + s * .9, s * .2, fill='', outline=color, width=lw, tags=tag)
            c.create_text(x + s / 2, y + s / 2, text=(name or '?')[0].upper(), fill=color,
                          font=(self.FAMILY, -max(6, int(s * .5)), 'bold'), tags=tag)
            return
        for sh in shapes:
            if sh[0] == 'l':
                c.create_line(x + sh[1] * s, y + sh[2] * s, x + sh[3] * s, y + sh[4] * s, fill=color, width=lw, capstyle='round', tags=tag)
            elif sh[0] == 'o':
                c.create_oval(x + sh[1] * s, y + sh[2] * s, x + (sh[1] + sh[3]) * s, y + (sh[2] + sh[4]) * s, outline=color, width=lw, tags=tag)
            elif sh[0] == 'd':
                r = max(1.5, s * .07)
                c.create_oval(x + sh[1] * s - r, y + sh[2] * s - r, x + sh[1] * s + r, y + sh[2] * s + r, fill=color, outline='', tags=tag)
            elif sh[0] == 'p':
                pts = []
                for px, py in sh[1]:
                    pts += [x + px * s, y + py * s]
                c.create_line(*pts, fill=color, width=lw, joinstyle='round', capstyle='round', tags=tag)


def _tk_color(c):
    """Tk has no alpha: blend #RRGGBBAA over white."""
    if not c:
        return None
    c = c.strip()
    if len(c) == 9:
        r, g, b, a = (int(c[i:i + 2], 16) for i in (1, 3, 5, 7))
        f = a / 255
        r, g, b = (int(v * f + 255 * (1 - f)) for v in (r, g, b))
        return '#%02X%02X%02X' % (r, g, b)
    return c


def _ellipsize(text, maxw, size, measure=None):
    """Shorten text only when it clearly overflows its box (real font metrics when available)."""
    from ios_render import _text_w
    width = measure(text) if measure else _text_w(text, size)
    limit = maxw * (1.04 if measure else 1.2) + 4
    if width <= limit or len(text) < 4:
        return text
    lo, hi = 1, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        cand = text[:mid] + '…'
        if (measure(cand) if measure else _text_w(cand, size)) <= limit:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + '…'


def _round_rect(c, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2,
           x1, y2 - r, x1, y1 + r, x1, y1]
    dash = kw.pop('dash', None)
    if dash:
        kw['dash'] = dash
    return c.create_polygon(pts, smooth=True, **kw)


def render_png(frame, path, scale=2.0, crop_height=None):
    img = PILBackend().draw(frame, scale, crop_height)
    img.convert('RGB').save(path)
    return path
