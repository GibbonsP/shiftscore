"""Build the site's logo files from the three transparent cutouts (run brand/cutout.py first):
header mark (embedded in the page), favicon, home-screen icon, and the 1200x630 link-preview image."""
import base64, io
from PIL import Image, ImageDraw

mark = Image.open("brand/shiftscore-mark.png")
lockup = Image.open("brand/shiftscore-lockup.png")

def lift_navy(im, rgb=(52, 112, 200)):
    """The S is navy, which disappears on the site's dark navy header, the home-screen icon and dark browser tabs: recolor the navy to a
    royal blue that holds up on dark and light backgrounds (the black puck is left alone)."""
    import numpy as np
    a = np.asarray(im.convert("RGBA")).astype(float)
    d = np.sqrt(((a[..., :3] - np.array([1, 43, 90])) ** 2).sum(axis=2))
    w = np.clip(1 - (d - 25) / 45, 0, 1) * (a[..., 3] > 0)
    h, wd = w.shape
    w[int(h * 0.66):, int(wd * 0.68):] = 0           # the puck
    for c in range(3):
        a[..., c] = a[..., c] * (1 - w) + rgb[c] * w
    return Image.fromarray(a.astype("uint8"), "RGBA")

def fit(im, w, h):
    s = min(w / im.width, h / im.height)
    return im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)

def square(im, size, bg=None, pad=0.08):
    canvas = Image.new("RGBA", (size, size), bg or (0, 0, 0, 0))
    m = fit(im, int(size * (1 - 2 * pad)), int(size * (1 - 2 * pad)))
    canvas.paste(m, ((size - m.width) // 2, (size - m.height) // 2), m)
    return canvas

dark_mark = lift_navy(mark)       # for the dark navy header, the icons and tabs; the link preview keeps the original on its light card
header = fit(dark_mark, 400, 300)
header.save("brand/header-mark.png", optimize=True)
square(dark_mark, 64, pad=0.02).save("brand/favicon.png")
square(dark_mark, 180, bg=(10, 31, 61, 255), pad=0.1).convert("RGB").save("brand/apple-touch-icon.png")
square(mark, 512, pad=0.04).save("brand/logo-mark-512.png")

W, H = 1200, 630
og = Image.new("RGB", (W, H), (10, 31, 61))
px = og.load()
for y in range(H):
    for x in range(W):
        t = min(1.0, max(0.0, (x / W) * 0.55 + (y / H) * 0.45))
        px[x, y] = (int(10 + 20 * t), int(31 + 50 * t), int(61 + 90 * t))
l = fit(lockup, 700, 470)
px0, py0 = (W - l.width) // 2, (H - l.height) // 2
ImageDraw.Draw(og).rounded_rectangle((px0 - 60, py0 - 36, px0 + l.width + 60, py0 + l.height + 36), radius=44, fill=(243, 248, 253))
og.paste(l, (px0, py0), l)
og.save("brand/og-image.png")
print("header-mark", header.size, len(open("brand/header-mark.png", "rb").read()) // 1024, "KB")
