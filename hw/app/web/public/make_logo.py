#!/usr/bin/env python3
"""Generate the VoiceOfCustomer flat chat logo (256x256 transparent PNG)."""
from PIL import Image, ImageDraw

SIZE = 256
SCALE = 4
im = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE), (0, 0, 0, 0))
d = ImageDraw.Draw(im)

def p(v):
    return int(round(v * SCALE))

def rounded(box, radius, fill, outline=None, width=1):
    d.rounded_rectangle(tuple(p(v) for v in box), radius=p(radius), fill=fill,
                        outline=outline, width=p(width) if outline else 1)

# Deep teal chat bubble with a small lower-left tail.
teal = (20, 116, 128, 255)
ink = (18, 56, 65, 255)
rounded((23, 28, 233, 184), 32, teal)
d.polygon([(p(55), p(170)), (p(46), p(218)), (p(99), p(181))], fill=teal)
# Three clear expressive faces, each with simple high-contrast features.
centers = (76, 128, 180)
face_y = 101
for cx in centers:
    d.ellipse((p(cx-19), p(face_y-19), p(cx+19), p(face_y+19)),
              fill=(255, 255, 255, 255))
    # Eyes
    for ex in (cx-7, cx+7):
        d.ellipse((p(ex-2.1), p(face_y-6), p(ex+2.1), p(face_y-1.8)), fill=ink)
# Happy: smile arc
# Draw arc outline as a thick line, with endpoints rounded by small circles.
d.arc((p(66), p(101), p(86), p(118)), start=15, end=165, fill=ink, width=p(2.5))
# Neutral: straight mouth
# Rounded ends keep the tiny mark legible at 32 px.
d.line((p(121), p(111), p(135), p(111)), fill=ink, width=p(2.7))
d.ellipse((p(119.7), p(109.7), p(122.3), p(112.3)), fill=ink)
d.ellipse((p(133.7), p(109.7), p(136.3), p(112.3)), fill=ink)
# Sad: frown arc
d.arc((p(170), p(108), p(190), p(125)), start=195, end=345, fill=ink, width=p(2.5))
# Downsample for crisp antialiased curves and save reproducibly.
im = im.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
im.save(__file__.rsplit("/", 1)[0] + "/logo.png", format="PNG", optimize=True)
