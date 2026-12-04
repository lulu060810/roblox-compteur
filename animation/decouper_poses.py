"""Découpe la planche de poses (fond blanc) en PNG transparents.
Usage : python3 decouper_poses.py planche_poses.png poses/
"""
import sys, numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as nd
src, outdir = sys.argv[1], sys.argv[2]
im = Image.open(src).convert("RGB"); a = np.asarray(im).astype(int)
mn, mx = a.min(2), a.max(2)
cand = (mn > 232) & (mx - mn < 14)
lab, n = nd.label(cand)
border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
bg = np.isin(lab, list(border))
fg = ~bg
fg = nd.binary_opening(fg, iterations=2)
fg = nd.binary_fill_holes(fg)
lab, n = nd.label(fg)
sizes = nd.sum(fg, lab, range(1, n + 1))
objs = nd.find_objects(lab)
items = [(i + 1, objs[i]) for i in range(n) if sizes[i] > 8000]
# ordre de lecture : par ligne puis par colonne
items.sort(key=lambda it: (round(((it[1][0].start + it[1][0].stop) / 2) / 313), (it[1][1].start + it[1][1].stop) / 2))
print(len(items), "poses")
for k, (lid, sl) in enumerate(items, 1):
    m = (lab[sl] == lid)
    alpha = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
    rgba = im.crop((sl[1].start, sl[0].start, sl[1].stop, sl[0].stop)).convert("RGBA")
    rgba.putalpha(alpha)
    rgba.save(f"{outdir}/pose_{k:02d}.png")
    print(k, sl[1].start, sl[0].start, rgba.size)
