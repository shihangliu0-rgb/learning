"""Shared theme + low level helpers for the deck."""
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from lxml import etree
from PIL import Image

# ---------------------------------------------------------------- palette
INK        = RGBColor(0x0E, 0x23, 0x3A)   # deep navy text
INK_SOFT   = RGBColor(0x44, 0x57, 0x6B)   # secondary text
MUTED      = RGBColor(0x7D, 0x8B, 0x9B)
NAVY       = RGBColor(0x0A, 0x25, 0x42)   # dark panel
BLUE       = RGBColor(0x14, 0x6B, 0xD6)   # primary blue
BLUE_DK    = RGBColor(0x0E, 0x4F, 0xA0)
BLUE_TINT  = RGBColor(0xEC, 0xF3, 0xFC)
BLUE_LINE  = RGBColor(0xC9, 0xDD, 0xF5)
GREEN      = RGBColor(0x10, 0xA3, 0x6F)
GREEN_DK   = RGBColor(0x0B, 0x7C, 0x55)
GREEN_TINT = RGBColor(0xE8, 0xF7, 0xF0)
GREEN_LINE = RGBColor(0xC2, 0xE8, 0xD8)
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
PAPER      = RGBColor(0xFF, 0xFF, 0xFF)
BG         = RGBColor(0xF5, 0xF8, 0xFC)
LINE       = RGBColor(0xDF, 0xE6, 0xEF)

FONT   = "Segoe UI"
FONT_B = "Segoe UI Semibold"

W, H = 13.333, 7.5
M    = 0.78     # page margin


# ---------------------------------------------------------------- xml utils
def _sub(parent, tag, **attrs):
    el = etree.SubElement(parent, qn(tag))
    for k, v in attrs.items():
        el.set(k, v)
    return el


def _solid(parent):
    """Return the a:srgbClr of a solidFill inside parent, or None."""
    sf = parent.find(qn('a:solidFill'))
    if sf is None:
        return None
    return sf.find(qn('a:srgbClr'))


def set_alpha(shape, pct):
    """pct = 0..100 opacity applied to a solid filled shape."""
    srgb = _solid(shape.fill._xPr)
    if srgb is None:
        return
    for old in srgb.findall(qn('a:alpha')):
        srgb.remove(old)
    _sub(srgb, 'a:alpha', val=str(int(pct * 1000)))


def soft_shadow(shape, blur=18, dist=4, direction=5400000, alpha=14):
    """Subtle outer shadow (looks like a modern UI card)."""
    spPr = shape._element.spPr
    for old in spPr.findall(qn('a:effectLst')):
        spPr.remove(old)
    eff = _sub(spPr, 'a:effectLst')
    shd = _sub(eff, 'a:outerShdw', blurRad=str(int(blur * 12700)),
               dist=str(int(dist * 12700)), dir=str(direction),
               rotWithShape='0')
    clr = _sub(shd, 'a:srgbClr', val='0E233A')
    _sub(clr, 'a:alpha', val=str(int(alpha * 1000)))


def no_shadow(shape):
    spPr = shape._element.spPr
    for old in spPr.findall(qn('a:effectLst')):
        spPr.remove(old)
    _sub(spPr, 'a:effectLst')


# ---------------------------------------------------------------- shapes
def rect(slide, x, y, w, h, fill=None, line=None, lw=1.0, radius=None,
         shadow=False, shape=MSO_SHAPE.RECTANGLE):
    shp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        shp.adjustments[0] = radius
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(lw)
    shp.text_frame.word_wrap = True
    if shadow:
        soft_shadow(shp)
    else:
        no_shadow(shp)
    return shp


def card(slide, x, y, w, h, fill=WHITE, line=LINE, radius=0.10, shadow=True):
    return rect(slide, x, y, w, h, fill=fill, line=line, lw=1.0, radius=radius,
                shadow=shadow, shape=MSO_SHAPE.ROUNDED_RECTANGLE)


def text(slide, x, y, w, h, s, size=16, color=INK, bold=False, font=FONT,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.15,
         space_after=0, italic=False, caps=False, tracking=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    lines = s.split("\n")
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        run = p.add_run()
        run.text = ln
        f = run.font
        f.size = Pt(size)
        f.bold = bold
        f.italic = italic
        f.name = font
        f.color.rgb = color
        if caps:
            f._rPr.set('cap', 'all')
        if tracking:
            f._rPr.set('spc', str(int(tracking * 100)))
    return tb


def pic_cover(slide, path, x, y, w, h):
    """Place a picture cropped (centred) to exactly fill the box."""
    iw, ih = Image.open(path).size
    box_ar = w / h
    img_ar = iw / ih
    pic = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    if img_ar > box_ar:                 # image too wide -> crop sides
        keep = box_ar / img_ar
        c = (1 - keep) / 2
        pic.crop_left = c
        pic.crop_right = c
    else:                               # too tall -> crop top/bottom
        keep = img_ar / box_ar
        c = (1 - keep) / 2
        pic.crop_top = c
        pic.crop_bottom = c
    return pic


def line(slide, x1, y1, x2, y2, color=LINE, lw=1.0, dash=None, arrow=False):
    from pptx.enum.shapes import MSO_CONNECTOR
    ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1),
                                    Inches(x2), Inches(y2))
    ln.line.color.rgb = color
    ln.line.width = Pt(lw)
    if dash:
        ln.line.dash_style = dash
    if arrow:
        tail = ln.line._get_or_add_ln()
        _sub(tail, 'a:tailEnd', type='triangle', w='med', len='med')
    return ln


def chevron(slide, x, y, w, h, fill):
    return rect(slide, x, y, w, h, fill=fill, shape=MSO_SHAPE.CHEVRON)


def circle_num(slide, x, y, d, n, fill=BLUE, color=WHITE, size=13, bold=True):
    shp = rect(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    tf = shp.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = str(n)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = FONT_B
    r.font.color.rgb = color
    return shp


def pill(slide, x, y, w, h, label, fill=BLUE_TINT, color=BLUE_DK, size=11):
    shp = rect(slide, x, y, w, h, fill=fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
               radius=0.5)
    tf = shp.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.name = FONT_B
    r.font.color.rgb = color
    return shp


# ---------------------------------------------------------------- page furniture
def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def bg(slide, color=BG):
    rect(slide, 0, 0, W, H, fill=color)


def header(slide, kicker, title, sub=None, dark=False):
    """Standard inner-slide header: kicker pill + big title."""
    kc = GREEN if not dark else GREEN
    text(slide, M, 0.52, 6.0, 0.28, kicker.upper(), size=11.5, color=kc,
         bold=True, font=FONT_B, tracking=1.8)
    text(slide, M, 0.86, W - 2 * M, 0.62, title, size=33, color=WHITE if dark else INK,
         bold=True, font=FONT_B, line_spacing=1.0)
    if sub:
        text(slide, M, 1.56, W - 2 * M - 1.0, 0.4, sub, size=14.5,
             color=WHITE if dark else INK_SOFT, line_spacing=1.2)


def footer(slide, n, total=8, dark=False):
    c = RGBColor(0x8F, 0xA3, 0xB8) if dark else MUTED
    text(slide, M, H - 0.52, 8.0, 0.26,
         "Linux-Based Intelligent Waste Sorting Robot", size=9.5, color=c)
    text(slide, W - M - 1.2, H - 0.52, 1.2, 0.26, f"{n:02d} / {total:02d}",
         size=9.5, color=c, align=PP_ALIGN.RIGHT)
    line(slide, M, H - 0.72, W - M, H - 0.72, color=LINE if not dark else RGBColor(0x2B, 0x45, 0x63), lw=0.75)


def set_line_alpha(shape, pct):
    """Set transparency on a shape's outline colour."""
    ln = shape.line._get_or_add_ln()
    sf = ln.find(qn('a:solidFill'))
    if sf is None:
        return
    srgb = sf.find(qn('a:srgbClr'))
    if srgb is None:
        return
    for old in srgb.findall(qn('a:alpha')):
        srgb.remove(old)
    _sub(srgb, 'a:alpha', val=str(int(pct * 1000)))
