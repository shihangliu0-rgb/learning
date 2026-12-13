"""Slide builders for the waste-sorting robot deck."""
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from theme import *   # noqa

IMG = "assets/img/"


# ------------------------------------------------------------------ helpers
def marker(slide, cx, cy, n, d=0.30):
    """Numbered pin used to label the illustration."""
    ring = rect(slide, cx - d / 2 - 0.045, cy - d / 2 - 0.045, d + 0.09, d + 0.09,
                fill=None, line=WHITE, lw=1.6, shape=MSO_SHAPE.OVAL)
    set_alpha_ring(ring, 70)
    sh = rect(slide, cx - d / 2, cy - d / 2, d, d, fill=NAVY, shape=MSO_SHAPE.OVAL)
    sh.line.color.rgb = WHITE
    sh.line.width = Pt(1.0)
    tf = sh.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = str(n)
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.name = FONT_B
    r.font.color.rgb = WHITE


def set_alpha_ring(shape, pct):
    set_line_alpha(shape, pct)


def bullets(slide, x, y, w, items, size=15, gap=0.52, color=INK_SOFT,
            dot=GREEN, bold_head=""):
    """Simple bullet list with small square dots."""
    for i, s in enumerate(items):
        yy = y + i * gap
        rect(slide, x, yy + 0.10, 0.10, 0.10, fill=dot, shape=MSO_SHAPE.OVAL)
        text(slide, x + 0.26, yy, w - 0.26, gap, s, size=size, color=color,
             line_spacing=1.18)


def crumb(slide, n):
    text(slide, M, H - 0.52, 1.6, 0.26, "SEC. 0%d" % n, size=9, color=MUTED,
         bold=True, tracking=1.4)


# ------------------------------------------------------------------ slide 1
def slide_title(prs):
    s = blank(prs)
    bg(s, NAVY)
    # right-hand hero image, full bleed
    x0 = 7.55
    pic_cover(s, IMG + "hero.png", x0, 0, W - x0, H)
    # soft edge: thin gradient-like strip
    rect(s, x0 - 0.030, 0, 0.030, H, fill=GREEN)

    text(s, M, 1.18, 6.2, 0.30, "ROBOTICS ENGINEERING  ·  PROFESSIONAL ENGLISH",
         size=11.5, color=RGBColor(0x7F, 0xD6, 0xB4), bold=True, tracking=2.0)
    text(s, M, 1.62, 6.10, 2.10, "Linux-Based\nIntelligent Waste\nSorting Robot",
         size=40, color=WHITE, bold=True, line_spacing=1.06)
    rect(s, M, 3.86, 0.72, 0.045, fill=GREEN)
    text(s, M, 4.10, 5.85, 0.82, "An Automated Solution for Waste Classification",
         size=18, color=RGBColor(0xC5, 0xD6, 0xE8), line_spacing=1.25)

    text(s, M, 5.32, 5.9, 0.62,
         "A robot that sees waste, recognises its type, and sorts it\nautomatically on a conveyor belt.",
         size=13, color=RGBColor(0x8F, 0xA8, 0xC2), line_spacing=1.35)

    # meta row
    line(s, M, 6.28, 6.62, 6.28, color=RGBColor(0x2B, 0x45, 0x63), lw=0.9)
    text(s, M, 6.45, 3.0, 0.3, "Course: Professional English", size=10.5,
         color=RGBColor(0x9F, 0xB4, 0xC9))
    text(s, 3.95, 6.45, 2.7, 0.3, "Presented by:  ______________", size=10.5,
         color=RGBColor(0x9F, 0xB4, 0xC9))
    return s


# ------------------------------------------------------------------ slide 2
def slide_intro(prs):
    s = blank(prs)
    bg(s)
    header(s, "01 · Introduction", "Why We Need Automated Waste Sorting",
           "Waste is growing quickly. Manual sorting is slow, tiring and not always safe.")

    items = [
        ("Environmental\nProtection", "Sorted waste is recycled instead of buried or burned.", GREEN, GREEN_TINT),
        ("Waste\nClassification", "The robot recognises paper, plastic, metal and glass.", BLUE, BLUE_TINT),
        ("Less Manual\nLabour", "Workers no longer stand beside dirty conveyor belts.", BLUE, BLUE_TINT),
        ("Higher Sorting\nEfficiency", "The machine works all day at a steady speed.", GREEN, GREEN_TINT),
    ]
    gap = 0.24
    cw = (W - 2 * M - 3 * gap) / 4
    for i, (t, d, c, tint) in enumerate(items):
        x = M + i * (cw + gap)
        card(s, x, 2.10, cw, 1.72)
        rect(s, x, 2.10, cw, 0.075, fill=c)
        text(s, x + 0.26, 2.34, cw - 0.5, 0.62, t, size=14.5, color=INK, bold=True,
             font=FONT_B, line_spacing=1.12)
        text(s, x + 0.26, 2.99, cw - 0.5, 0.72, d, size=11.5, color=INK_SOFT,
             line_spacing=1.28)

    # bottom: statement + photo
    card(s, M, 4.15, 7.55, 2.02, fill=NAVY, line=None, radius=0.09)
    text(s, M + 0.42, 4.42, 6.6, 0.26, "THE CORE IDEA", size=10, color=GREEN,
         bold=True, tracking=1.8)
    text(s, M + 0.42, 4.74, 6.75, 1.05,
         "“A robot can look at a piece of waste, decide what it is,\nand move it to the right bin — in about two seconds.”",
         size=15, color=WHITE, line_spacing=1.34)

    card(s, 8.62, 4.15, 3.94, 2.10, fill=WHITE, radius=0.09)
    pic_cover(s, IMG + "gripper.png", 8.72, 4.25, 3.74, 1.90)

    footer(s, 2)
    return s


# ------------------------------------------------------------------ slide 3
def slide_parts(prs):
    s = blank(prs)
    bg(s)
    header(s, "02 · Main Components", "What the Machine Is Made Of",
           "Six main parts work together as one sorting cell.")

    # illustration
    ix, iy, iw, ih = M, 2.02, 7.20, 3.93
    card(s, ix, iy, iw, ih, fill=WHITE, radius=0.05)
    pad = 0.06
    pic_cover(s, IMG + "diagram_cell.png", ix + pad, iy + pad, iw - 2 * pad, ih - 2 * pad)

    pins = [("Camera", 0.365, 0.150),
            ("Conveyor Belt", 0.205, 0.760),
            ("Robotic Arm", 0.618, 0.665),
            ("Sensors", 0.545, 0.275),
            ("Collection Bins", 0.848, 0.425)]
    for i, (_, rx, ry) in enumerate(pins):
        n = [1, 2, 4, 5, 6][i]
        marker(s, ix + rx * iw, iy + ry * ih, n)

    text(s, ix + 0.06, iy + ih + 0.10, iw - 0.12, 0.28,
         "Sorting cell overview  ·  the Linux controller sits in the control cabinet under the belt frame",
         size=9.5, color=MUTED, italic=True)

    # component list
    lx, ly, lw = 8.32, 2.02, W - M - 8.32
    rows = [(1, "Camera", "Captures images of every item on the belt."),
            (2, "Conveyor Belt", "Moves waste through the sorting area."),
            (3, "Linux Controller", "Runs the software and controls all parts."),
            (4, "Robotic Arm", "Picks up the item and places it in a bin."),
            (5, "Sensors", "Detect the position and arrival of objects."),
            (6, "Collection Bins", "Store each type of waste separately.")]
    for i, (n, t, d) in enumerate(rows):
        y = ly + i * 0.665
        hi = (n == 3)
        if hi:
            card(s, lx - 0.14, y - 0.10, lw + 0.14, 0.66,
                 fill=BLUE_TINT, line=BLUE_LINE, radius=0.16, shadow=False)
        circle_num(s, lx, y, 0.34, n, fill=(BLUE if hi else NAVY), size=12)
        text(s, lx + 0.47, y - 0.015, lw - 0.47, 0.26, t, size=13, color=INK,
             bold=True, font=FONT_B)
        text(s, lx + 0.47, y + 0.245, lw - 0.47, 0.34, d, size=10.5, color=INK_SOFT,
             line_spacing=1.2)

    footer(s, 3)
    return s


# ------------------------------------------------------------------ slide 4
def slide_principle(prs):
    s = blank(prs)
    bg(s)
    header(s, "03 · Working Principle", "How the Robot Sorts Waste",
           "Six steps, repeated for every item on the belt.")

    steps = [
        ("Waste on the belt", "Mixed waste is placed on the conveyor."),
        ("Camera image", "The camera takes a picture of the item."),
        ("AI recognition", "The vision system names the waste type."),
        ("Linux decision", "The controller plans the arm movement."),
        ("Arm picks up", "The gripper lifts the item off the belt."),
        ("Correct bin", "The arm drops it into the right bin."),
    ]
    gap = 0.30
    cw = (W - 2 * M - 5 * gap) / 6
    y = 2.55
    ch = 1.94

    groups = [("SENSE", GREEN, [0, 1]), ("THINK", BLUE, [2, 3]), ("ACT", NAVY, [4, 5])]
    for label, col, idxs in groups:
        gx = M + idxs[0] * (cw + gap)
        gw = cw * 2 + gap
        text(s, gx, 2.08, gw, 0.24, label, size=10, color=col, bold=True, tracking=2.2)
        rect(s, gx, 2.34, gw, 0.045, fill=col)

    for i, (t, d) in enumerate(steps):
        x = M + i * (cw + gap)
        card(s, x, y, cw, ch, radius=0.09)
        circle_num(s, x + 0.20, y + 0.20, 0.36, i + 1,
                   fill=(BLUE if i in (2, 3) else (GREEN if i < 2 else NAVY)), size=12)
        text(s, x + 0.20, y + 0.70, cw - 0.40, 0.60, t, size=13, color=INK,
             bold=True, font=FONT_B, line_spacing=1.12)
        text(s, x + 0.20, y + 1.33, cw - 0.40, 0.66, d, size=10.5, color=INK_SOFT,
             line_spacing=1.24)
        if i < 5:
            ax = x + cw + 0.055
            ar = rect(s, ax, y + ch / 2 - 0.095, 0.19, 0.19, fill=BLUE_LINE,
                      shape=MSO_SHAPE.ISOSCELES_TRIANGLE)
            ar.rotation = 90

    # info strip
    card(s, M, 4.95, W - 2 * M, 1.30, fill=BLUE_TINT, line=BLUE_LINE, radius=0.10,
         shadow=False)
    rect(s, M, 4.95, 0.075, 1.30, fill=BLUE)
    text(s, M + 0.38, 5.14, 3.0, 0.26, "ONE FULL CYCLE", size=10, color=BLUE_DK,
         bold=True, tracking=1.6)
    text(s, M + 0.38, 5.42, 5.1, 0.62,
         "About 2 seconds per item.\nThe whole process runs automatically, 24 hours a day.",
         size=13, color=INK, line_spacing=1.3)

    rect(s, 6.95, 5.20, 0.018, 0.82, fill=BLUE_LINE)
    text(s, 7.25, 5.42, 4.9, 0.62,
         "If the item is hard to recognise, the system sends it\nto a “residual” bin instead of guessing.",
         size=13, color=INK_SOFT, line_spacing=1.3)

    footer(s, 4)
    return s


# ------------------------------------------------------------------ slide 5
def slide_linux(prs):
    s = blank(prs)
    bg(s)
    header(s, "04 · The Role of Linux", "Linux: The Brain Behind the Robot",
           "Linux is the operating system that connects the software to the real machine.")

    # left dark panel
    card(s, M, 2.02, 5.55, 4.24, fill=NAVY, line=None, radius=0.08)
    text(s, M + 0.44, 2.30, 4.7, 0.30, "OPEN SOURCE  ·  STABLE  ·  FLEXIBLE", size=9.5,
         color=GREEN, bold=True, tracking=1.6)
    text(s, M + 0.44, 2.62, 4.7, 0.62, "Linux", size=34, color=WHITE, bold=True,
         font=FONT_B)
    text(s, M + 0.44, 3.24, 4.60, 0.55,
         "A free operating system used in robots, servers\nand industrial machines.",
         size=12, color=RGBColor(0xA9, 0xC0, 0xD6), line_spacing=1.3)

    duties = ["Controls hardware devices",
              "Processes sensor information",
              "Coordinates system components",
              "Supports image recognition",
              "Manages the robot's operation"]
    for i, d in enumerate(duties):
        y = 4.00 + i * 0.42
        rect(s, M + 0.46, y + 0.085, 0.11, 0.11, fill=GREEN, shape=MSO_SHAPE.OVAL)
        text(s, M + 0.72, y, 4.4, 0.34, d, size=12.5, color=WHITE)

    # right architecture stack
    x = 6.72
    w = W - M - x
    labels = [("APPLICATION LAYER", "Vision model  ·  sorting rules  ·  dashboard", BLUE_TINT, BLUE_LINE, BLUE_DK),
              ("LINUX OPERATING SYSTEM", "Task scheduling  ·  device drivers  ·  data handling", NAVY, None, WHITE),
              ("HARDWARE LAYER", "Camera  ·  conveyor motor  ·  robotic arm  ·  sensors", GREEN_TINT, GREEN_LINE, GREEN_DK)]
    y = 2.02
    for i, (t, d, fill, ln, col) in enumerate(labels):
        h = 1.06
        card(s, x, y, w, h, fill=fill, line=ln, radius=0.12, shadow=(i != 1))
        text(s, x + 0.30, y + 0.20, w - 0.6, 0.26, t, size=10.5,
             color=(col if i != 1 else GREEN), bold=True, tracking=1.5)
        text(s, x + 0.30, y + 0.50, w - 0.6, 0.32, d, size=12.5, color=col)
        if i < 2:
            cy = y + h + 0.155
            ar = rect(s, x + w / 2 - 0.12, cy - 0.085, 0.24, 0.24,
                      fill=BLUE_LINE if i == 0 else GREEN_LINE,
                      shape=MSO_SHAPE.ISOSCELES_TRIANGLE)
            ar.rotation = 180
        y += h + 0.56

    text(s, x, 6.34, w, 0.30,
         "Linux sits in the middle: it receives data and sends commands.",
         size=10, color=MUTED, italic=True)

    footer(s, 5)
    return s


# ------------------------------------------------------------------ slide 6
def slide_apps(prs):
    s = blank(prs)
    bg(s)
    header(s, "05 · Applications & Advantages", "Where It Is Used and Why It Helps",
           "One machine can serve many places — and it makes sorting faster and safer.")

    # Applications
    ax, aw = M, 5.95
    text(s, ax, 2.00, aw, 0.26, "APPLICATIONS", size=10.5, color=BLUE_DK,
         bold=True, tracking=1.8)
    apps = [("Recycling Centers", "Sort mixed waste from homes and offices."),
            ("Smart Cities", "Add automatic sorting to city waste systems."),
            ("Public Waste Collection", "Serve stations, campuses and parks."),
            ("Industrial Waste Management", "Separate factory and packaging waste.")]
    for i, (t, d) in enumerate(apps):
        y = 2.34 + i * 1.10
        card(s, ax, y, aw, 0.96, radius=0.13)
        rect(s, ax, y + 0.14, 0.055, 0.68, fill=BLUE)
        text(s, ax + 0.30, y + 0.15, aw - 0.5, 0.28, t, size=13.5, color=INK,
             bold=True, font=FONT_B)
        text(s, ax + 0.30, y + 0.46, aw - 0.5, 0.36, d, size=11, color=INK_SOFT,
             line_spacing=1.15)

    # Advantages
    bx, bw = 7.05, W - M - 7.05
    text(s, bx, 2.00, bw, 0.26, "ADVANTAGES", size=10.5, color=GREEN_DK,
         bold=True, tracking=1.8)
    adv = [("Saves labour", "One robot replaces several sorting workers."),
           ("Improves efficiency", "Non-stop operation with a steady speed."),
           ("Reduces manual errors", "The vision system is consistent every time."),
           ("Supports environmental protection", "More waste is recycled, less is buried.")]
    for i, (t, d) in enumerate(adv):
        y = 2.34 + i * 1.10
        card(s, bx, y, bw, 0.96, radius=0.13, fill=GREEN_TINT, line=GREEN_LINE)
        chk = rect(s, bx + 0.24, y + 0.33, 0.34, 0.34, fill=GREEN, shape=MSO_SHAPE.OVAL)
        tfx = chk.text_frame
        tfx.margin_left = tfx.margin_right = tfx.margin_top = tfx.margin_bottom = 0
        tfx.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tfx.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = "✓"
        r.font.size = Pt(12)
        r.font.bold = True
        r.font.color.rgb = WHITE
        r.font.name = FONT
        text(s, bx + 0.74, y + 0.14, bw - 0.95, 0.30, t, size=13.5, color=GREEN_DK,
             bold=True, font=FONT_B)
        text(s, bx + 0.74, y + 0.47, bw - 0.95, 0.36, d, size=11, color=INK_SOFT,
             line_spacing=1.15)

    footer(s, 6)
    return s


# ------------------------------------------------------------------ slide 7
def slide_challenges(prs):
    s = blank(prs)
    bg(s)
    header(s, "06 · Challenges & Future", "What Is Still Hard, and What Comes Next",
           "The robot works well today, but there is still room to improve.")

    AMBER = RGBColor(0xC4, 0x7A, 0x12)
    AMBER_T = RGBColor(0xFD, 0xF4, 0xE3)
    AMBER_L = RGBColor(0xF2, 0xDC, 0xB4)

    lx, lw = M, 5.75
    card(s, lx, 2.02, lw, 4.22, fill=WHITE, radius=0.08)
    rect(s, lx, 2.02, lw, 0.075, fill=AMBER)
    text(s, lx + 0.34, 2.26, lw - 0.6, 0.28, "CHALLENGES", size=10.5, color=AMBER,
         bold=True, tracking=1.8)
    chal = [("Difficult recognition", "Dirty or damaged items are hard to identify."),
            ("Different shapes and sizes", "Waste is not uniform like factory parts."),
            ("Sorting accuracy", "A wrong decision means a wasted item."),
            ("Maintenance cost", "Cameras and robot arms need regular care.")]
    for i, (t, d) in enumerate(chal):
        y = 2.68 + i * 0.88
        ic = rect(s, lx + 0.34, y + 0.06, 0.40, 0.40, fill=AMBER_T, line=AMBER_L,
                  lw=1.0, shape=MSO_SHAPE.OVAL)
        itf = ic.text_frame
        itf.margin_left = itf.margin_right = itf.margin_top = itf.margin_bottom = 0
        itf.vertical_anchor = MSO_ANCHOR.MIDDLE
        ip = itf.paragraphs[0]
        ip.alignment = PP_ALIGN.CENTER
        ir = ip.add_run()
        ir.text = "!"
        ir.font.size = Pt(14)
        ir.font.bold = True
        ir.font.name = FONT_B
        ir.font.color.rgb = AMBER
        text(s, lx + 0.84, y + 0.02, lw - 1.1, 0.28, t, size=12.5, color=INK,
             bold=True, font=FONT_B)
        text(s, lx + 0.84, y + 0.33, lw - 1.1, 0.44, d, size=10.5, color=INK_SOFT,
             line_spacing=1.2)

    rx, rw = 6.85, W - M - 6.85
    card(s, rx, 2.02, rw, 4.22, fill=GREEN_TINT, line=GREEN_LINE, radius=0.08,
         shadow=False)
    rect(s, rx, 2.02, rw, 0.075, fill=GREEN)
    text(s, rx + 0.34, 2.26, rw - 0.6, 0.28, "FUTURE DEVELOPMENT", size=10.5,
         color=GREEN_DK, bold=True, tracking=1.8)
    fut = [("Smarter AI recognition", "Deep learning trained on real waste images."),
           ("Faster sorting speed", "A higher belt speed and quicker arm motion."),
           ("Better robotic control", "Smoother, safer grasping for fragile items."),
           ("Smarter waste management", "Robots connected to city data systems.")]
    for i, (t, d) in enumerate(fut):
        y = 2.68 + i * 0.88
        circle_num(s, rx + 0.32, y + 0.08, 0.36, i + 1, fill=GREEN, size=11)
        text(s, rx + 0.84, y + 0.02, rw - 1.1, 0.28, t, size=12.5, color=INK,
             bold=True, font=FONT_B)
        text(s, rx + 0.84, y + 0.33, rw - 1.1, 0.44, d, size=10.5, color=INK_SOFT,
             line_spacing=1.2)

    footer(s, 7)
    return s


# ------------------------------------------------------------------ slide 8
def slide_end(prs):
    s = blank(prs)
    bg(s, NAVY)
    # subtle decoration
    d1 = rect(s, 9.55, -1.6, 5.9, 5.9, fill=RGBColor(0x12, 0x35, 0x59), shape=MSO_SHAPE.OVAL)
    set_alpha(d1, 55)
    d2 = rect(s, 11.1, 3.4, 4.2, 4.2, fill=RGBColor(0x10, 0x4A, 0x4A), shape=MSO_SHAPE.OVAL)
    set_alpha(d2, 45)

    text(s, M, 0.92, 6.0, 0.28, "07 · CONCLUSION", size=11, color=GREEN, bold=True,
         tracking=2.0)
    text(s, M, 1.28, 7.6, 0.72, "Conclusion", size=36, color=WHITE, bold=True,
         font=FONT_B)

    recap = [("Camera, conveyor belt and robotic arm work as one cell.",
              "Three simple parts, one automatic sorting process."),
             ("Linux is the centre of the system.",
              "It runs the vision software and controls the hardware."),
             ("It turns sorting into a fast, safe and green process.",
              "Less manual labour, more recycled waste.")]
    for i, (t, d) in enumerate(recap):
        y = 2.42 + i * 1.02
        circle_num(s, M, y + 0.02, 0.34, i + 1, fill=GREEN, size=11)
        text(s, M + 0.52, y - 0.02, 7.4, 0.34, t, size=15, color=WHITE, bold=True,
             font=FONT_B)
        text(s, M + 0.52, y + 0.34, 7.4, 0.32, d, size=12, color=RGBColor(0xA9, 0xC0, 0xD6))

    line(s, M, 5.62, 8.9, 5.62, color=RGBColor(0x2B, 0x45, 0x63), lw=0.9)
    text(s, M, 5.82, 8.4, 0.70, "Thank You for Listening!", size=34, color=WHITE,
         bold=True, font=FONT_B)
    text(s, M, 6.52, 8.4, 0.32, "Questions and comments are welcome.", size=12.5,
         color=RGBColor(0x8F, 0xA8, 0xC2))
    return s


BUILDERS = [slide_title, slide_intro, slide_parts, slide_principle,
            slide_linux, slide_apps, slide_challenges, slide_end]
