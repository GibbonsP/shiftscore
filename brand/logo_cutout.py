"""Transparent PNG from the supplied S logo (checkerboard baked into the pixels). The checker is two grays (~142, ~194) and the logo's white
strokes are pure white, so only the grays that connect to the image border are removed and every white stroke stays."""
import sys
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

def cutout(src, dst, pad=12):
    im = Image.open(src).convert("RGB"); a = np.asarray(im).astype(int)
    sat = a.max(2) - a.min(2); lo = a.min(2)
    checker = (sat < 24) & (lo > 100) & (lo < 228)
    lab, n = ndimage.label(checker)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    bg = np.isin(lab, list(border))
    # eat the one-pixel gray fringe next to the background, but never touch near-white pixels (the white strokes)
    ring = ndimage.binary_dilation(bg, iterations=2) & ~bg
    bg |= ring & (sat < 40) & (lo < 228)
    # pure checker-white squares (if any) touching the background
    # leftover gray specks inside the logo (a checker square trapped between the spikes) and stray pixels far from the logo
    bg |= checker & ~ndimage.binary_dilation(lo >= 228, iterations=1)
    keep = ~bg
    lab2, n2 = ndimage.label(ndimage.binary_closing(keep, iterations=2))
    if n2:
        sizes = ndimage.sum(keep, lab2, range(1, n2 + 1)); keep &= lab2 == (1 + int(np.argmax(sizes)))
    alpha = Image.fromarray((keep * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(0.5))
    out = im.convert("RGBA"); out.putalpha(alpha)
    box = out.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    out = out.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, out.width), min(box[3] + pad, out.height)))
    out.save(dst); return out.size

if __name__ == "__main__":
    print(cutout(sys.argv[1], sys.argv[2]))
