"""Big-type, one-idea-per-slide deck (13 slides)."""
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from theme import *   # noqa

IMG = "assets/img/"
M = 0.90
CW = W - 2 * M


# ------------------------------------------------------------------ furniture
def kicker(s, txt, color=GREEN, y=0.62):
    text(s, M, y, CW, 0.28, txt.upper(), size=13, color=color, bold=True,
         font=FONT_B, tracking=2.0)


def title(s, txt, size=40, y=1.00, color=INK, w=None):
    text(s, M, y, w or CW, 0.72, txt, size=size, color=color, bold=True,
         font=FONT_B, line_spacing=1.05)


def page(s, n, total=13, dark=False):
    c = RGBColor(0x6E, 0x86, 0x9D) if dark else MUTED
    text(s, W - M - 1.0, H - 0.56, 1.0, 0.26, f"{n:02d}", size=11, color=c,
         align=PP_ALIGN.RIGHT, bold=True, tracking=1.2)


def section(prs, num, name, line_txt, n, total=13):
    """Dark divider slide with a huge section number."""
    s = blank(prs)
    bg(s, NAVY)
    # oversized ghost number
    text(s, W - 4.4, 1.05, 4.4, 5.0, num, size=300, color=RGBColor(0x11, 0x30, 0x4E),
         bold=True, font=FONT_B, align=PP_ALIGN.RIGHT)
    rect(s, M, 3.30, 0.90, 0.055, fill=GREEN)
    text(s, M, 2.72, 6.0, 0.34, "SECTION " + num, size=14, color=GREEN,
         bold=True, tracking=2.4)
    text(s, M, 3.62, 7.8, 0.95, name, size=54, color=WHITE, bold=True,
         font=FONT_B, line_spacing=1.0)
    text(s, M, 4.78, 7.4, 0.60, line_txt, size=21, color=RGBColor(0xA9, 0xC0, 0xD6),
         line_spacing=1.28)
    page(s, n, total, dark=True)
    return s


# ------------------------------------------------------------------ 01 title
def s_title(prs):
    s = blank(prs)
    bg(s, NAVY)
    x0 = 7.30
    pic_cover(s, IMG + "hero.png", x0, 0, W - x0, H)
    rect(s, x0 - 0.035, 0, 0.035, H, fill=GREEN)

    text(s, M, 1.32, 6.0, 0.30, "PROFESSIONAL ENGLISH  ·  ROBOTICS", size=12.5,
         color=RGBColor(0x7F, 0xD6, 0xB4), bold=True, tracking=2.2)
    text(s, M, 1.78, 6.05, 2.60, "Linux-Based\nIntelligent Waste\nSorting Robot",
         size=44, color=WHITE, bold=True, line_spacing=1.05)
    rect(s, M, 4.32, 0.80, 0.05, fill=GREEN)
    text(s, M, 4.60, 5.60, 0.80, "An Automated Solution for Waste Classification",
         size=21, color=RGBColor(0xC5, 0xD6, 0xE8), line_spacing=1.25)

    line(s, M, 6.22, 6.30, 6.22, color=RGBColor(0x2B, 0x45, 0x63), lw=0.9)
    text(s, M, 6.40, 3.4, 0.30, "Course: Professional English", size=12,
         color=RGBColor(0x9F, 0xB4, 0xC9))
    text(s, 4.10, 6.40, 2.9, 0.30, "Presented by: ______________", size=12,
         color=RGBColor(0x9F, 0xB4, 0xC9))
    return s


# ------------------------------------------------------------------ 02 contents
def s_contents(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "Contents")
    title(s, "What We Will Talk About", size=42)

    items = [("01", "Introduction", "What the machine is, and what it can do", BLUE),
             ("02", "Structure", "Robotic arm, camera and the other parts", GREEN),
             ("03", "Technology", "Inverse kinematics, vision AI, grasping", NAVY),
             ("04", "Summary", "The problems it solves", GREEN_DK)]
    y = 2.05
    for i, (num, name, desc, col) in enumerate(items):
        yy = y + i * 1.14
        text(s, M, yy - 0.10, 1.5, 0.80, num, size=44, color=col, bold=True,
             font=FONT_B)
        text(s, M + 1.35, yy - 0.02, 4.3, 0.50, name, size=29, color=INK,
             bold=True, font=FONT_B)
        text(s, M + 5.30, yy + 0.06, CW - 5.30, 0.45, desc, size=19,
             color=INK_SOFT)
        if i < 3:
            line(s, M, yy + 0.86, W - M, yy + 0.86, color=LINE, lw=1.0)

    page(s, 2)
    return s


# ------------------------------------------------------------------ 04 intro
def s_intro(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "01 · Introduction")
    title(s, "The Robot Sorts Waste by Itself", size=42)
    text(s, M, 1.86, 9.8, 0.50, "Waste moves on a belt. The robot looks, thinks and picks.",
         size=21, color=INK_SOFT)

    acts = [("SEE", "A camera takes a picture of every item.", BLUE, BLUE_TINT),
            ("THINK", "The Linux computer decides the type.", GREEN, GREEN_TINT),
            ("ACT", "The arm picks the item and drops it in a bin.", NAVY, RGBColor(0xEB, 0xEF, 0xF5))]
    gap = 0.34
    cw = (CW - 2 * gap) / 3
    for i, (word, desc, col, tint) in enumerate(acts):
        x = M + i * (cw + gap)
        card(s, x, 2.72, cw, 2.24, fill=WHITE, radius=0.07)
        rect(s, x, 2.72, cw, 0.075, fill=col)
        text(s, x + 0.40, 3.02, cw - 0.8, 0.62, word, size=34, color=col,
             bold=True, font=FONT_B, tracking=1.0)
        text(s, x + 0.40, 3.78, cw - 0.8, 0.90, desc, size=17, color=INK_SOFT,
             line_spacing=1.28)

    card(s, M, 5.34, CW, 1.02, fill=BLUE_TINT, line=BLUE_LINE, radius=0.16, shadow=False)
    rect(s, M, 5.34, 0.075, 1.02, fill=BLUE)
    text(s, M + 0.42, 5.58, CW - 0.8, 0.52,
         "One item takes about 2 seconds. The machine works day and night.",
         size=19.5, color=INK, bold=True, font=FONT_B)

    page(s, 4)
    return s


# ------------------------------------------------------------------ 05 structure
def s_structure(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "02 · Structure")
    title(s, "Six Parts, One Machine", size=42)

    parts = [("1", "Camera", "It sees every item on the belt.", BLUE),
             ("2", "Conveyor Belt", "It carries waste to the sorting area.", BLUE),
             ("3", "Linux PC", "The brain of the robot. It runs the software.", GREEN),
             ("4", "Robotic Arm", "It picks items and places them in bins.", NAVY),
             ("5", "Sensors", "They measure where each item is.", GREEN),
             ("6", "Collection Bins", "They store paper, plastic, metal, glass.", NAVY)]
    gap_x, gap_y = 0.30, 0.34
    cw = (CW - 2 * gap_x) / 3
    ch = 1.95
    for i, (n, name, desc, col) in enumerate(parts):
        r, c = divmod(i, 3)
        x = M + c * (cw + gap_x)
        y = 2.00 + r * (ch + gap_y)
        card(s, x, y, cw, ch, fill=WHITE, radius=0.09)
        circle_num(s, x + 0.32, y + 0.32, 0.44, n, fill=col, size=14)
        text(s, x + 0.32, y + 0.94, cw - 0.64, 0.38, name, size=24, color=INK,
             bold=True, font=FONT_B)
        text(s, x + 0.32, y + 1.36, cw - 0.60, 0.50, desc, size=16,
             color=INK_SOFT, line_spacing=1.24)

    page(s, 5)
    return s


# ------------------------------------------------------------------ 06 arm
def s_arm(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "02 · Structure")
    title(s, "The Robotic Arm Does the Work", size=42)

    # image
    ix, iy, iw, ih = M, 2.02, 6.62, 4.02
    card(s, ix, iy, iw, ih, fill=WHITE, radius=0.05)
    pic_cover(s, IMG + "hero.png", ix + 0.07, iy + 0.07, iw - 0.14, ih - 0.14)

    # facts
    fx = 8.02
    facts = [("6", "joints", "Each joint has a motor and an angle sensor."),
             ("1.2 m", "reach", "It reaches the belt and all four bins."),
             ("3 kg", "payload", "Enough for a bottle, a can or a box.")]
    for i, (big, unit, desc) in enumerate(facts):
        y = 2.02 + i * 1.50
        text(s, fx, y, 1.55, 0.62, big, size=34, color=BLUE, bold=True,
             font=FONT_B, align=PP_ALIGN.LEFT)
        text(s, fx + 1.62, y + 0.16, 2.1, 0.36, unit, size=17, color=MUTED)
        text(s, fx, y + 0.66, W - M - fx, 0.50, desc, size=17, color=INK_SOFT,
             line_spacing=1.28)
        if i < 2:
            line(s, fx, y + 1.30, W - M, y + 1.30, color=LINE, lw=1.0)

    card(s, fx, 6.26, W - M - fx, 0.58, fill=GREEN_TINT, line=GREEN_LINE,
         radius=0.22, shadow=False)
    text(s, fx + 0.26, 6.39, W - M - fx - 0.5, 0.32, "Two-finger gripper.  Soft grip.",
         size=15, color=GREEN_DK, bold=True)

    page(s, 6)
    return s


# ------------------------------------------------------------------ 07 camera
def s_camera(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "02 · Structure")
    title(s, "The Camera Is the Eye", size=42)

    fx, fy = M, 2.10
    facts = [("One camera", "It is fixed above the conveyor belt."),
             ("30 frames", "It takes about thirty pictures every second."),
             ("One job", "Every picture goes to the Linux computer.")]
    for i, (big, desc) in enumerate(facts):
        y = fy + i * 1.36
        rect(s, fx, y + 0.10, 0.12, 0.12, fill=GREEN, shape=MSO_SHAPE.OVAL)
        text(s, fx + 0.34, y, 4.3, 0.42, big, size=25, color=INK, bold=True,
             font=FONT_B)
        text(s, fx + 0.34, y + 0.50, 4.4, 0.60, desc, size=17, color=INK_SOFT,
             line_spacing=1.28)

    ix, iy, iw, ih = 5.62, 2.02, W - M - 5.62, 4.56
    card(s, ix, iy, iw, ih, fill=WHITE, radius=0.05)
    pic_cover(s, IMG + "vision_cam.png", ix + 0.07, iy + 0.07, iw - 0.14, ih - 0.14)

    page(s, 7)
    return s


# ------------------------------------------------------------------ 09 inverse kinematics
def s_ik(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "03 · Technology")
    title(s, "Inverse Kinematics: Point → Angles", size=40)

    # left: three steps
    steps = [("1", "Vision gives one target point.", "For example: a bottle at x, y, z."),
             ("2", "The controller solves the angles.",
              "Shoulder, elbow and wrist angles come\nfrom one formula."),
             ("3", "The motors turn to these angles.",
              "The gripper arrives exactly above the bottle.")]
    for i, (n, head, sub) in enumerate(steps):
        y = 2.06 + i * 1.44
        circle_num(s, M, y + 0.02, 0.44, n, fill=BLUE, size=14)
        text(s, M + 0.66, y - 0.04, 5.5, 0.40, head, size=20, color=INK,
             bold=True, font=FONT_B, line_spacing=1.2)
        text(s, M + 0.66, y + 0.50, 5.5, 0.34, sub, size=15.5, color=INK_SOFT)

    # right: simple 2-link arm sketch
    px, py, pw, ph = 6.90, 1.96, W - M - 6.90, 4.72
    card(s, px, py, pw, ph, fill=RGBColor(0xF8, 0xFB, 0xFF), line=BLUE_LINE, radius=0.06,
         shadow=False)
    text(s, px + 0.34, py + 0.28, pw - 0.6, 0.26, "SIMPLIFIED ARM", size=11,
         color=BLUE_DK, bold=True, tracking=1.6)

    ox, oy = px + 0.72, py + 3.30          # shoulder
    ex, ey = px + 1.92, py + 1.72          # elbow
    gx, gy = px + 3.30, py + 2.42          # gripper target

    line(s, ox, oy, ex, ey, color=NAVY, lw=7)
    line(s, ex, ey, gx, gy, color=BLUE, lw=6)
    line(s, ox, oy, gx, gy, color=MUTED, lw=1.2, dash=MSO_LINE_DASH_STYLE.DASH)
    line(s, ox + 0.02, oy, ox + 1.55, oy, color=LINE, lw=1.2)

    rect(s, ox - 0.11, oy - 0.11, 0.22, 0.22, fill=WHITE, line=NAVY, lw=2.5,
         shape=MSO_SHAPE.OVAL)
    rect(s, ex - 0.10, ey - 0.10, 0.20, 0.20, fill=WHITE, line=BLUE, lw=2.5,
         shape=MSO_SHAPE.OVAL)
    rect(s, gx - 0.09, gy - 0.09, 0.18, 0.18, fill=GREEN, shape=MSO_SHAPE.OVAL)

    text(s, ox - 0.20, oy + 0.22, 1.5, 0.26, "shoulder", size=12, color=INK_SOFT)
    text(s, ex - 0.24, ey - 0.40, 1.5, 0.26, "elbow", size=12, color=INK_SOFT)
    text(s, gx + 0.18, gy - 0.10, 1.4, 0.26, "target", size=12, color=GREEN_DK,
         bold=True)
    text(s, ox + 0.44, oy - 0.42, 1.0, 0.26, "α", size=16, color=BLUE_DK, bold=True)

    # solved angles
    ang = [("Shoulder", "62°"), ("Elbow", "88°"), ("Wrist", "-21°")]
    bx = px + 0.34
    by = py + 3.72
    for i, (k, v) in enumerate(ang):
        x = bx + i * 1.28
        rect(s, x, by, 1.16, 0.72, fill=WHITE, line=BLUE_LINE, lw=1.0,
             shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.14, shadow=False)
        text(s, x, by + 0.11, 1.16, 0.26, k, size=10.5, color=MUTED,
             align=PP_ALIGN.CENTER, bold=True, tracking=1.0)
        text(s, x, by + 0.34, 1.16, 0.30, v, size=17, color=INK, bold=True,
             font=FONT_B, align=PP_ALIGN.CENTER)

    page(s, 9)
    return s


# ------------------------------------------------------------------ 10 vision
def s_vision(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "03 · Technology")
    title(s, "Vision AI: Picture → Waste Type", size=40)
    text(s, M, 1.84, 10.0, 0.44,
         "The computer compares each picture with four known waste classes.",
         size=19, color=INK_SOFT)

    steps = [("1", "Capture", "The camera sends one frame to the computer."),
             ("2", "Examine", "The image is checked for shape, colour and size."),
             ("3", "Classify", "A trained AI model picks the likely class."),
             ("4", "Report", "Class and confidence go to the controller.")]
    gap = 0.28
    cw = (CW - 3 * gap) / 4
    for i, (n, head, desc) in enumerate(steps):
        x = M + i * (cw + gap)
        card(s, x, 2.52, cw, 2.06, fill=WHITE, radius=0.08)
        circle_num(s, x + 0.28, 2.76, 0.40, n, fill=BLUE, size=13)
        text(s, x + 0.28, 3.30, cw - 0.56, 0.36, head, size=19, color=INK,
             bold=True, font=FONT_B)
        text(s, x + 0.28, 3.70, cw - 0.56, 0.72, desc, size=14.5, color=INK_SOFT,
             line_spacing=1.26)

    # result bar
    text(s, M, 4.94, 6.0, 0.28, "FOUR CLASSES", size=11, color=MUTED, bold=True,
         tracking=1.6)
    classes = [("PAPER", RGBColor(0xE8, 0xA3, 0x54)), ("PLASTIC", RGBColor(0x2E, 0x9F, 0xD8)),
               ("METAL", RGBColor(0x8B, 0x9A, 0xAA)), ("GLASS", RGBColor(0x10, 0xA3, 0x6F))]
    gap2 = 0.26
    cw2 = (CW - 3 * gap2) / 4
    for i, (name, col) in enumerate(classes):
        x = M + i * (cw2 + gap2)
        shp = rect(s, x, 5.30, cw2, 0.76, fill=WHITE, line=LINE, lw=1.0,
                   shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.16, shadow=False)
        rect(s, x + 0.26, 5.56, 0.24, 0.24, fill=col, shape=MSO_SHAPE.OVAL)
        text(s, x + 0.60, 5.53, cw2 - 0.7, 0.32, name, size=16.5, color=INK,
             bold=True, font=FONT_B, tracking=1.0)

    page(s, 10)
    return s


# ------------------------------------------------------------------ 11 grasping
def s_grasp(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "03 · Technology")
    title(s, "Grasping: How It Holds the Waste", size=40)

    ix, iy, iw, ih = M, 2.02, 6.30, 4.32
    card(s, ix, iy, iw, ih, fill=WHITE, radius=0.05)
    pic_cover(s, IMG + "gripper.png", ix + 0.07, iy + 0.07, iw - 0.14, ih - 0.14)

    gx = 7.70
    steps = [("1", "Position", "Sensors give the exact position of the item."),
             ("2", "Open", "The fingers open wider than the object."),
             ("3", "Close", "A force sensor stops at the right pressure.")]
    for i, (n, head, desc) in enumerate(steps):
        y = 2.06 + i * 1.46
        circle_num(s, gx, y + 0.02, 0.44, n, fill=GREEN, size=14)
        text(s, gx + 0.64, y - 0.04, W - M - gx - 0.64, 0.40, head, size=21,
             color=INK, bold=True, font=FONT_B)
        text(s, gx + 0.64, y + 0.48, W - M - gx - 0.64, 0.66, desc, size=15.5,
             color=INK_SOFT, line_spacing=1.26)

    card(s, gx, 6.22, W - M - gx, 0.60, fill=BLUE_TINT, line=BLUE_LINE,
         radius=0.22, shadow=False)
    text(s, gx + 0.26, 6.36, W - M - gx - 0.5, 0.32,
         "Light grip for soft waste. Strong for heavy.", size=13,
         color=BLUE_DK, bold=True)

    page(s, 11)
    return s


# ------------------------------------------------------------------ 12 summary
def s_summary(prs):
    s = blank(prs)
    bg(s)
    kicker(s, "04 · Summary")
    title(s, "What This Robot Solves", size=42)

    items = [("Less manual labour", "One robot can replace several sorting workers.", BLUE, BLUE_TINT),
             ("Higher efficiency", "Two seconds per item, day and night.", GREEN, GREEN_TINT),
             ("Fewer human errors", "The vision system judges in the same way every time.", BLUE, BLUE_TINT),
             ("Better recycling", "More waste is recycled, less is buried.", GREEN, GREEN_TINT)]
    gap = 0.30
    cw = (CW - gap) / 2
    ch = 1.86
    for i, (head, desc, col, tint) in enumerate(items):
        r, c = divmod(i, 2)
        x = M + c * (cw + gap)
        y = 2.06 + r * (ch + 0.30)
        card(s, x, y, cw, ch, fill=WHITE, radius=0.08)
        rect(s, x, y, 0.075, ch, fill=col)
        text(s, x + 0.40, y + 0.30, cw - 0.8, 0.42, head, size=25, color=INK,
             bold=True, font=FONT_B)
        text(s, x + 0.40, y + 0.86, cw - 0.8, 0.66, desc, size=17, color=INK_SOFT,
             line_spacing=1.28)

    page(s, 12)
    return s


# ------------------------------------------------------------------ 13 end
def s_end(prs):
    s = blank(prs)
    bg(s, NAVY)
    pic_cover(s, IMG + "diagram_cell.png", 8.55, 0, W - 8.55, H)
    rect(s, 8.55 - 0.035, 0, 0.035, H, fill=GREEN)

    text(s, M, 1.86, 6.4, 0.32, "THANK YOU", size=13, color=GREEN, bold=True,
         tracking=2.4)
    text(s, M, 2.24, 7.0, 1.50, "Thank You for\nListening!", size=50, color=WHITE,
         bold=True, font=FONT_B, line_spacing=1.06)
    rect(s, M, 4.14, 0.86, 0.05, fill=GREEN)
    text(s, M, 4.44, 6.4, 0.90,
         "A camera, a Linux computer and a robotic arm\ncan sort waste faster, safer and greener.",
         size=19, color=RGBColor(0xA9, 0xC0, 0xD6), line_spacing=1.34)
    text(s, M, 5.86, 6.4, 0.34, "Questions and comments are welcome.", size=14,
         color=RGBColor(0x8F, 0xA8, 0xC2))
    return s


BUILDERS = [s_title, s_contents,
            lambda p: section(p, "01", "Introduction", "What the machine is, and what it is made of.", 3),
            s_intro, s_structure, s_arm, s_camera,
            lambda p: section(p, "02", "Technology Inside", "How the robot decides, moves and grabs.", 8),
            s_ik, s_vision, s_grasp,
            lambda p: section(p, "03", "Summary", "What this robot can solve.", 11),
            s_summary, s_end]
