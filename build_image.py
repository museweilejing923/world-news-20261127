#!/usr/bin/env python3
"""Draw the 27 November 2026 world-news front page (1024x1024 PNG).

Pure PIL: no network, no clock, no randomness, so the same code always
renders the same bytes. Run it with:  python3 build_image.py
"""
import hashlib
import io
import math

from PIL import Image, ImageDraw, ImageFont

PAGE = 1024
MARGIN = 28
HEAD_H = 126
RULE_H = 4
GRID_TOP = 142
CARD_W = 472
CARD_H = 248
GAP = 16
RADIUS = 14
BAR_H = 14
PAD = 18
TEXT_TOP = 66
TEXT_BOTTOM = CARD_H - 26
HEAD_LEAD = 34
BODY_LEAD = 27
HEAD_BODY_GAP = 6
PILL_H = 22
PILL_R = 11
FOOT_TOP = 926
FOOT_BOTTOM = 1018
OUT = "entry.png"

FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
BOLD = FONT_DIR + "DejaVuSans-Bold.ttf"
REG = FONT_DIR + "DejaVuSans.ttf"


def load_font(path, size):
    return ImageFont.truetype(path, size)


# ---------------------------------------------------------------- palette
NAVY = (15, 31, 61)
NAVY_SOFT = (185, 196, 214)
GOLD = (232, 179, 60)
BG = (242, 244, 247)
CARD = (255, 255, 255)
INK = (18, 26, 38)
BODY = (58, 68, 82)
WHITE = (255, 255, 255)

# ---------------------------------------------------------------- stories
STORIES = [
    dict(
        tag="MIDDLE EAST", color=(214, 58, 47), icon="drone",
        headline="Drone strike kills 2 in Kuwait",
        body="A drone hits a Kuwaiti military site, killing two Italian "
             "technicians. Iran denies blame.",
        pill="2 Italians killed",
    ),
    dict(
        tag="UKRAINE", color=(234, 88, 12), icon="burst",
        headline="Russia fires 155 drones",
        body="Overnight barrage hits 27 sites across Ukraine; NATO jets "
             "scramble over Estonia.",
        pill="155 drones launched",
    ),
    dict(
        tag="EUROPE", color=(37, 99, 235), icon="flag",
        headline="EU summit ends in deadlock",
        body="Leaders fail to agree the 2028-34 budget or a 45bn euro "
             "loan for Ukraine.",
        pill="No deal in Brussels",
    ),
    dict(
        tag="ENERGY", color=(14, 116, 144), icon="refinery",
        headline="Houthis hit Saudi refinery",
        body="A strike on Aramco's Jazan refinery kills one worker; "
             "Brent crude nears $98.",
        pill="Oil near $98",
    ),
    dict(
        tag="AMERICAS", color=(108, 63, 181), icon="storm",
        headline="Thanksgiving storm cuts power",
        body="Storms knock out power to 900,000 homes across the US "
             "on Thanksgiving.",
        pill="900,000 in the dark",
    ),
    dict(
        tag="ASIA-PACIFIC", color=(30, 158, 90), icon="ballot",
        headline="New Zealand hung parliament",
        body="Final count leaves the ruling coalition one seat short "
             "of a majority.",
        pill="65 of 130 seats",
    ),
]

FOOTER = [
    ("Gaza strikes kill 10 Palestinians, including a senior Hamas official.",
     (214, 58, 47)),
    ("Shanghai stocks post their biggest gain in two years, up 3.7%.",
     (30, 158, 90)),
    ("UN warns hunger will worsen in 16 hotspots; famine risk in Sudan.",
     (37, 99, 235)),
]


# ---------------------------------------------------------------- text
def wrap_lines(draw, text, font, width):
    """Split text into lines that fit width, breaking only on spaces."""
    words = text.split(" ")
    lines = []
    start = 0
    while start < len(words):
        end = start + 1
        while end <= len(words):
            trial = " ".join(words[start:end])
            if draw.textlength(trial, font=font) <= width:
                end += 1
            else:
                break
        if end == start + 1:
            lines.append(words[start])
            start += 1
        else:
            lines.append(" ".join(words[start:end - 1]))
            start = end - 1
    return lines


def wrap_headline(draw, text, font, width):
    """Split a headline into at most two balanced lines.

    Greedy wrapping fills the first line, which leaves a single short
    word ("Kuwait", "power", "parliament") orphaned on line two in
    four of the six headlines. Trying every split and keeping the pair
    whose lengths are closest fixes the orphans without changing the
    font size or the wording.
    """
    words = text.split(" ")
    if draw.textlength(text, font=font) <= width:
        return [text]
    best = None
    for k in range(1, len(words)):
        first = " ".join(words[:k])
        second = " ".join(words[k:])
        if (draw.textlength(first, font=font) <= width
                and draw.textlength(second, font=font) <= width):
            diff = abs(draw.textlength(first, font=font)
                       - draw.textlength(second, font=font))
            if best is None or diff < best[0]:
                best = (diff, [first, second])
    if best is not None:
        return best[1]
    return wrap_lines(draw, text, font, width)


def put_text(draw, pos, s, font, color):
    draw.text(pos, s, font=font, fill=color)


def block_shift(head_lines, body_lines):
    """Shift that centres a headline+body block inside a card's text area.

    Short blocks are pushed down so the gap above the body matches the
    gap below it, instead of bunching at the top of the card.
    """
    content = (len(head_lines) * HEAD_LEAD + HEAD_BODY_GAP
               + len(body_lines) * BODY_LEAD)
    area = TEXT_BOTTOM - TEXT_TOP
    return max(0, (area - content) // 2)


# ---------------------------------------------------------------- icons
def icon_drone(d, cx, cy, s):
    # top view of a quadcopter: diagonal arms out to four corner
    # rotors, all four rotors drawn the same way. The old version had
    # horizontal arms only (the vertical rotors were 2px slivers that
    # vanished) and a gold dot on the body that read as a smudge.
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        ax, ay = cx + dx * s * 0.62, cy + dy * s * 0.48
        d.line([(cx, cy), (ax, ay)], fill=WHITE, width=3)
        d.ellipse([ax - s * 0.32, ay - s * 0.09, ax + s * 0.32,
                   ay + s * 0.09], fill=WHITE)
    d.ellipse([cx - s * 0.38, cy - s * 0.26, cx + s * 0.38,
               cy + s * 0.26], fill=WHITE)


def icon_burst(d, cx, cy, s):
    # eight-point star: alternating long and short spikes
    pts = []
    for k in range(16):
        ang = math.pi * k / 8.0
        r = s * 0.95 if k % 2 == 0 else s * 0.45
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    d.polygon(pts, fill=WHITE)
    d.ellipse([cx - s * 0.28, cy - s * 0.28, cx + s * 0.28, cy + s * 0.28],
              fill=GOLD)


def icon_flag(d, cx, cy, s):
    # pole on the left, flag waving to the right
    d.line([(cx - s * 0.6, cy - s * 0.9), (cx - s * 0.6, cy + s * 0.95)],
           fill=WHITE, width=4)
    d.polygon([(cx - s * 0.6, cy - s * 0.9), (cx + s * 0.85, cy - s * 0.55),
               (cx + s * 0.45, cy - s * 0.15), (cx + s * 0.85, cy + s * 0.2),
               (cx - s * 0.6, cy + s * 0.2)], fill=WHITE)
    d.ellipse([cx - s * 0.72, cy - s * 1.02, cx - s * 0.48, cy - s * 0.78],
              fill=GOLD)


def icon_refinery(d, cx, cy, s):
    # round storage tank, two chimney stacks, flame tips. The tank
    # now overlaps the first stack instead of floating beside it as
    # a detached ball, and the flames are wider so they read as
    # flames rather than thin gold wicks.
    d.ellipse([cx - s * 0.9, cy + s * 0.05, cx + s * 0.08, cy + s * 0.7],
              fill=WHITE)
    d.rectangle([cx + s * 0.08, cy - s * 0.6, cx + s * 0.36, cy + s * 0.7],
                fill=WHITE)
    d.rectangle([cx + s * 0.52, cy - s * 0.35, cx + s * 0.8, cy + s * 0.7],
                fill=WHITE)
    d.polygon([(cx + s * 0.08, cy - s * 0.6), (cx + s * 0.22, cy - s * 1.05),
               (cx + s * 0.36, cy - s * 0.6)], fill=GOLD)
    d.polygon([(cx + s * 0.54, cy - s * 0.35), (cx + s * 0.66, cy - s * 0.75),
               (cx + s * 0.78, cy - s * 0.35)], fill=GOLD)


def icon_storm(d, cx, cy, s):
    # cloud made of two discs and a base, lightning bolt underneath
    d.ellipse([cx - s * 0.8, cy - s * 0.7, cx - s * 0.1, cy + s * 0.1],
              fill=WHITE)
    d.ellipse([cx - s * 0.25, cy - s * 0.85, cx + s * 0.6, cy - s * 0.05],
              fill=WHITE)
    d.rectangle([cx - s * 0.8, cy - s * 0.15, cx + s * 0.6, cy + s * 0.15],
                fill=WHITE)
    d.polygon([(cx + s * 0.05, cy + s * 0.25), (cx - s * 0.25, cy + s * 0.75),
               (cx - s * 0.02, cy + s * 0.75), (cx - s * 0.2, cy + s * 1.05),
               (cx + s * 0.25, cy + s * 0.5), (cx + s * 0.02, cy + s * 0.5)],
              fill=GOLD)


def icon_ballot(d, cx, cy, s):
    # ballot box with a slot, and a bold check mark across it
    d.rectangle([cx - s * 0.7, cy - s * 0.35, cx + s * 0.7, cy + s * 0.8],
                outline=WHITE, width=4)
    d.line([(cx - s * 0.35, cy - s * 0.35), (cx + s * 0.35, cy - s * 0.35)],
           fill=WHITE, width=4)
    d.line([(cx - s * 0.45, cy + s * 0.1), (cx - s * 0.1, cy + s * 0.5),
            (cx + s * 0.6, cy - s * 0.45)], fill=GOLD, width=5)


ICONS = {"drone": icon_drone, "burst": icon_burst, "flag": icon_flag,
         "refinery": icon_refinery, "storm": icon_storm,
         "ballot": icon_ballot}


# ---------------------------------------------------------------- card
def render_card(d, x, y, story):
    color = story["color"]
    w, h = CARD_W, CARD_H
    d.rounded_rectangle([x, y, x + w, y + h], radius=RADIUS, fill=CARD)
    d.rounded_rectangle([x, y, x + w, y + BAR_H], radius=RADIUS, fill=color)
    d.rectangle([x, y + BAR_H // 2, x + w, y + BAR_H], fill=color)
    # icon disc and tag label
    cx, cy, r = x + 40, y + 38, 20
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    ICONS[story["icon"]](d, cx, cy, 13)
    put_text(d, (x + 72, y + 29), story["tag"], load_font(BOLD, 21), color)
    # headline (at most two lines) and body (at most three)
    head = wrap_headline(d, story["headline"], load_font(BOLD, 29),
                         w - PAD * 2)
    assert len(head) <= 2, story["headline"]
    body = wrap_lines(d, story["body"], load_font(REG, 22), w - PAD * 2)
    assert len(body) <= 3, story["body"]
    yy = y + TEXT_TOP + block_shift(head, body)
    for line in head:
        put_text(d, (x + PAD, yy), line, load_font(BOLD, 29), INK)
        yy += HEAD_LEAD
    yy += HEAD_BODY_GAP
    for line in body:
        put_text(d, (x + PAD, yy), line, load_font(REG, 22), BODY)
        yy += BODY_LEAD
    # stat pill: pale tint of the story colour, bold text in full colour
    pill_font = load_font(BOLD, 17)
    pw = d.textlength(story["pill"], font=pill_font) + 26
    assert x + PAD + pw <= x + w - PAD, story["pill"]
    py = y + TEXT_BOTTOM
    tint = tuple(int(c + (255 - c) * 0.88) for c in color)
    d.rounded_rectangle([x + PAD, py, x + PAD + pw, py + PILL_H],
                        radius=PILL_R, fill=tint)
    put_text(d, (x + PAD + 13, py + 2), story["pill"], pill_font, color)


# ---------------------------------------------------------------- page
def render_page():
    """Draw the whole front page and return the finished image."""
    img = Image.new("RGB", (PAGE, PAGE), BG)
    d = ImageDraw.Draw(img, "RGBA")

    # header band
    d.rectangle([0, 0, PAGE, HEAD_H], fill=NAVY)
    put_text(d, (MARGIN, 12), "WORLD NEWS", load_font(BOLD, 48), WHITE)
    put_text(d, (MARGIN, 72), "FRIDAY, 27 NOVEMBER 2026",
             load_font(BOLD, 26), GOLD)
    d.text((PAGE - MARGIN, 16), "THE DAY IN", font=load_font(BOLD, 24),
           fill=WHITE, anchor="ra")
    d.text((PAGE - MARGIN, 48), "ONE PAGE", font=load_font(BOLD, 24),
           fill=WHITE, anchor="ra")
    d.text((PAGE - MARGIN, 84), "6 big stories + more",
           font=load_font(REG, 21), fill=NAVY_SOFT, anchor="ra")
    d.rectangle([0, HEAD_H, PAGE, HEAD_H + RULE_H], fill=GOLD)

    # story grid, two columns by three rows
    for i, story in enumerate(STORIES):
        x = MARGIN + (i % 2) * (CARD_W + GAP)
        y = GRID_TOP + (i // 2) * (CARD_H + GAP)
        render_card(d, x, y, story)

    # footer strip with three more headlines
    d.rounded_rectangle([MARGIN, FOOT_TOP, PAGE - MARGIN, FOOT_BOTTOM],
                        radius=RADIUS, fill=CARD)
    put_text(d, (48, 932), "ALSO TODAY", load_font(BOLD, 20), NAVY)
    yy = 956
    for s, c in FOOTER:
        d.ellipse([48, yy + 5, 60, yy + 17], fill=c)
        put_text(d, (70, yy), s, load_font(REG, 19), BODY)
        yy += 20

    return img


def png_bytes():
    """Render the page and return its PNG bytes."""
    buf = io.BytesIO()
    render_page().save(buf, format="PNG")
    return buf.getvalue()


def write_entry():
    """Render twice, check determinism and size, then write entry.png.

    Raises if the two renders differ, if the image is not exactly
    1024x1024, or if the PNG reaches 1 MiB.
    """
    first = png_bytes()
    second = png_bytes()
    if first != second:
        raise SystemExit("non-deterministic render: two draws differ")
    img = Image.open(io.BytesIO(first))
    assert img.size == (PAGE, PAGE), img.size
    assert len(first) < 1024 * 1024, len(first)
    with open(OUT, "wb") as f:
        f.write(first)
    return first


if __name__ == "__main__":
    data = write_entry()
    print("size", len(data), "sha256", hashlib.sha256(data).hexdigest())
