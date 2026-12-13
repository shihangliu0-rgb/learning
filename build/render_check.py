"""Rough renderer: pptx -> PNG, good enough to check layout.
Renders shapes in document order with fills, lines, text (wrapped with PIL),
pictures (cropped), rounded rects, ovals, triangles, chevrons and alpha."""
import sys, os, math, io
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))

from pptx import Presentation
from pptx.util import Emu
from PIL import Image, ImageDraw, ImageFont
from pptx.oxml.ns import qn

DPI = 110
EMU_IN = 914400.0
FONT_DIR = "/usr/share/fonts/truetype/dejavu/"

def fnt(size_pt, bold=False):
    # PIL size in px = pt * dpi/72
    px = max(6, int(round(size_pt * DPI / 72.0)))
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(FONT_DIR + name, px)

def emu2px(v):
    return float(v) / EMU_IN * DPI

def color_of(el, tag):
    """find a:solidFill under given element -> (r,g,b,a)"""
    if el is None:
        return None
    sf = el.find(qn('a:solidFill'))
    if sf is None:
        return None
    srgb = sf.find(qn('a:srgbClr'))
    if srgb is None:
        return None
    v = srgb.get('val')
    a = 255
    al = srgb.find(qn('a:alpha'))
    if al is not None:
        a = int(int(al.get('val')) / 100000 * 255)
    return tuple(int(v[i:i+2], 16) for i in (0, 2, 4)) + (a,)

def shape_geom(shp):
    return emu2px(shp.left), emu2px(shp.top), emu2px(shp.width), emu2px(shp.height)

def rrect_points(x, y, w, h, r):
    return None

def draw_shape(draw, img, shp, prs_scale):
    st = shp.shape_type
    x, y, w, h = shape_geom(shp)
    spPr = shp._element.spPr
    fill = color_of(spPr, 'solidFill')
    ln = spPr.find(qn('a:ln'))
    lcol, lw = None, 1
    if ln is not None:
        lcol = color_of(ln, 'solidFill')
        if ln.get('w'):
            lw = max(1, int(round(int(ln.get('w')) / 12700 * DPI / 72)))
    name = str(shp._element.find(qn('p:nspPr'))) if False else None
    prst = shp._element.spPr.find(qn('a:prstGeom'))
    geom = prst.get('prst') if prst is not None else 'rect'

    if geom == 'roundRect':
        rad = 0.1
        avl = prst.find(qn('a:avLst'))
        if avl is not None:
            gd = avl.find(qn('a:gd'))
            if gd is not None:
                rad = int(gd.get('fmla').split()[-1]) / 100000.0
        r = min(w, h) * min(0.5, rad)
        # polygon approximation
        box = [x, y, x + w, y + h]
        draw.rounded_rectangle(box, radius=r, fill=fill, outline=lcol, width=lw)
        return
    if geom in ('ellipse', 'oval'):
        draw.ellipse([x, y, x + w, y + h], fill=fill, outline=lcol, width=lw)
        return
    if geom == 'triangle':
        draw.polygon([(x + w/2, y), (x + w, y + h), (x, y + h)], fill=fill,
                     outline=lcol)
        return
    if geom in ('rightArrow',):
        pts = [(x, y+h*0.3), (x+w*0.55, y+h*0.3), (x+w*0.55, y), (x+w, y+h/2),
               (x+w*0.55, y+h), (x+w*0.55, y+h*0.7), (x, y+h*0.7)]
        draw.polygon(pts, fill=fill, outline=lcol)
        return
    if geom == 'chevron':
        pts = [(x, y), (x+w*0.7, y), (x+w, y+h/2), (x+w*0.7, y+h), (x, y+h),
               (x+w*0.3, y+h/2)]
        draw.polygon(pts, fill=fill, outline=lcol)
        return
    draw.rectangle([x, y, x+w, y+h], fill=fill, outline=lcol, width=lw)


def render_pic(img, shp):
    x, y, w, h = shape_geom(shp)
    part = shp.part.related_part(shp._element.blipFill.blip.rEmbed)
    data = part.blob
    src = Image.open(io.BytesIO(data)).convert("RGBA")
    iw, ih = src.size
    cl, cr = shp.crop_left, shp.crop_right
    ct, cb = shp.crop_top, shp.crop_bottom
    box = (int(iw * cl), int(ih * ct), int(iw * (1 - cr)), int(ih * (1 - cb)))
    src = src.crop(box)
    src = src.resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS)
    img.alpha_composite(src, (int(x), int(y)))


def wrap_runs(p, maxw, base_font):
    """Return list of lines, each a list of (text,font,color)"""
    runs = []
    for r in p.runs:
        sz = r.font.size.pt if r.font.size else 14
        bold = bool(r.font.bold)
        col = (30, 40, 60, 255)
        try:
            if r.font.color and r.font.color.type is not None:
                c = r.font.color.rgb
                col = (c[0], c[1], c[2], 255)
        except Exception:
            pass
        f = fnt(sz, bold)
        runs.append((r.text, f, col, sz))
    if not runs:
        return [], 14
    lines, cur, curw = [], [], 0
    space_w_fn = lambda f: f.getlength(" ")
    for txt, f, col, sz in runs:
        for i, word in enumerate(txt.split(" ")):
            if word == "":
                continue
            wwords = " " + word if cur else word
            ww = f.getlength(wwords)
            if curw + ww > maxw and cur:
                lines.append(cur)
                cur, curw = [(word, f, col, sz)], f.getlength(word)
            else:
                cur.append((wwords, f, col, sz))
                curw += ww
    if cur:
        lines.append(cur)
    return lines, (runs[0][3] if runs else 14)


def render_text(img, shp):
    x, y, w, h = shape_geom(shp)
    tf = shp.text_frame
    tfm = tf._txBody.find(qn('a:bodyPr'))
    l = int(tfm.get('lIns') or 91440); r = int(tfm.get('rIns') or 91440)
    t = int(tfm.get('tIns') or 45720); b = int(tfm.get('bIns') or 45720)
    maxw = w - emu2px(l) - emu2px(r)
    anchor = tfm.get('anchor') or 't'
    all_lines = []
    for p in tf.paragraphs:
        lines, sz = wrap_runs(p, maxw, None)
        for ln_ in lines:
            all_lines.append((p.alignment, ln_))
    # measure
    line_h = []
    for al, ln_ in all_lines:
        if not ln_:
            line_h.append(fnt(14).getmetrics()[0])
            continue
        mx = max(tok[1].getmetrics()[0] + tok[1].getmetrics()[1] for tok in ln_)
        sp = max(tok[3] for tok in ln_) * 1.2 * DPI / 72.0
        line_h.append(mx if False else sp)
    total = sum(line_h)
    cy = y + emu2px(t)
    if anchor == 'ctr':
        cy = y + (h - total) / 2
    elif anchor == 'b':
        cy = y + h - emu2px(b) - total
    for (al, ln_), lh in zip(all_lines, line_h):
        if not ln_:
            cy += lh
            continue
        lw = sum(tok[1].getlength(tok[0]) for tok in ln_)
        cx = x + emu2px(l)
        if al is not None and str(al).startswith('CENTER'):
            cx = x + (w - lw) / 2
        elif al is not None and str(al).startswith('RIGHT'):
            cx = x + w - emu2px(r) - lw
        for txt, f, col, sz in ln_:
            # draw with alpha onto overlay
            ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            asc, desc = f.getmetrics()
            base = cy + (lh - (asc + desc)) / 2 + asc
            d.text((cx, base), txt, font=f, fill=col, anchor='ls')
            img.alpha_composite(ov)
            cx += f.getlength(txt)
        cy += lh


def render(slide, out):
    W = emu2px(slide.part.package.presentation_part.presentation.slide_width)
    H = emu2px(slide.part.package.presentation_part.presentation.slide_height)
    img = Image.new("RGBA", (int(W), int(H)), (255, 255, 255, 255))
    for shp in list(slide.shapes):
        cn = shp.__class__.__name__
        if shp.shape_type == 13 or cn == 'Picture':
            render_pic(img, shp)
            continue
        if cn == 'TextBox' or shp.shape_type == 17:
            # textboxes are transparent, draw text only
            render_text(img, shp)
            continue
        if cn == 'Connector':
            x1, y1 = emu2px(shp.left), emu2px(shp.top)
            x2 = x1 + emu2px(shp.width); y2 = y1 + emu2px(shp.height)
            ln = shp._element.spPr.find(qn('a:ln'))
            lcol = color_of(ln, 'solidFill') or (0, 0, 0, 255)
            lw = max(1, int(round(int(ln.get('w') or 12700) / 12700 * DPI / 72)))
            ImageDraw.Draw(img).line([x1, y1, x2, y2], fill=lcol, width=lw)
            continue
        # regular autoshape
        try:
            draw_shape(ImageDraw.Draw(img), img, shp, 1)
        except Exception as e:
            print("shape err", e)
        if shp.has_text_frame and shp.text_frame.text.strip():
            render_text(img, shp)
    img.convert("RGB").save(out)
    return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "Linux-Based Intelligent Waste Sorting Robot.pptx"
    prs = Presentation(path)
    os.makedirs("build/preview", exist_ok=True)
    for i, s in enumerate(prs.slides):
        out = render(s, f"build/preview/s{i+1}.png")
        print(out)

if __name__ == "__main__":
    main()
