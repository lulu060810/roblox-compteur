"""Icône Discord animée (GIF en boucle) à partir des calques du logo de Noël United Games."""
import math, os, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(HERE, '..', 'annonce-logo', 'assets')
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'frames')
os.makedirs(OUT, exist_ok=True)

N, SZ, SS = 100, 1254, 512           # images par boucle, taille de travail, taille finale
L = lambda n: Image.open(os.path.join(A, n)).convert('RGBA')
base, hat, gift, holly, final = L('noel-base.png'), L('noel-bonnet.png'), L('noel-cadeau.png'), L('noel-houx.png'), L('noel-final.png')
art_alpha = final.getchannel('A')
glow_src = art_alpha.filter(ImageFilter.GaussianBlur(28))

rnd = random.Random(7)
flakes = []
for i in range(70):
    front = i >= 52
    flakes.append(dict(x=rnd.uniform(0, SZ), y0=rnd.uniform(0, SZ + 80), k=rnd.choice([1, 1, 2]) if not front else 2,
                       r=rnd.uniform(5, 9) if front else rnd.uniform(2.2, 4.8), amp=rnd.uniform(6, 22), ph=rnd.uniform(0, 6.28),
                       m=rnd.choice([1, 2]), op=rnd.uniform(.55, .95) if not front else .8, front=front))
sparkles = [(300, 238, .0, 1.0), (560, 280, .35, .8), (880, 478, .6, .9), (950, 688, .15, .8), (305, 838, .8, .9),
            (958, 975, .5, .7), (1066, 432, .25, .9), (735, 160, .7, .8), (190, 1035, .9, .7)]

def star(draw, x, y, s, op):
    if s <= .02: return
    c = (255, 255, 255, int(255 * op))
    w = max(1.5, s * 4)
    draw.polygon([(x, y - s * 34), (x + w, y - w), (x + s * 34, y), (x + w, y + w), (x, y + s * 34), (x - w, y + w), (x - s * 34, y), (x - w, y - w)], fill=c)
    draw.ellipse([x - s * 7, y - s * 7, x + s * 7, y + s * 7], fill=c)

for f in range(N):
    p = f / N; ph = 2 * math.pi * p
    img = Image.new('RGBA', (SZ, SZ), (0, 0, 0, 255))
    # halo qui respire
    gi = .22 + .1 * math.sin(ph)
    glow = Image.new('RGBA', (SZ, SZ), (150, 190, 255, 0)); glow.putalpha(glow_src.point(lambda v: int(v * gi)))
    img.alpha_composite(glow)
    # neige derrière
    snow_b = Image.new('RGBA', (SZ, SZ), (255, 255, 255, 0)); snow_f = snow_b.copy()
    db, df = ImageDraw.Draw(snow_b), ImageDraw.Draw(snow_f)
    for fl in flakes:
        y = (fl['y0'] + fl['k'] * (SZ + 80) * p) % (SZ + 80) - 40
        x = fl['x'] + fl['amp'] * math.sin(fl['m'] * ph + fl['ph'])
        d = df if fl['front'] else db
        d.ellipse([x - fl['r'], y - fl['r'], x + fl['r'], y + fl['r']], fill=(255, 255, 255, int(255 * fl['op'])))
    img.alpha_composite(snow_b.filter(ImageFilter.GaussianBlur(1.2)))
    # logo : base, cadeau et houx (léger rebond), bonnet qui se balance
    img.alpha_composite(base)
    for lay, pv, phase in ((gift, (384, 1080), 0), (holly, (882, 1082), math.pi)):
        s = 1 + .018 * max(0, math.sin(2 * ph + phase))
        w = Image.new('RGBA', (SZ, SZ), (0, 0, 0, 0))
        sc = lay.resize((round(SZ * s), round(SZ * s)), Image.BICUBIC)
        w.alpha_composite(sc, (round(pv[0] - pv[0] * s), round(pv[1] - pv[1] * s)))
        img.alpha_composite(w)
    ang = 3.2 * math.sin(ph)
    img.alpha_composite(hat.rotate(ang, resample=Image.BICUBIC, center=(760, 330)))
    # reflet qui passe sur le logo (une fois par boucle)
    k = (p - .15) / .35
    if 0 < k < 1:
        band = Image.new('L', (SZ, SZ), 0); bd = ImageDraw.Draw(band)
        cx = -400 + k * (SZ + 800)
        bd.polygon([(cx - 70, -100), (cx + 70, -100), (cx + 70 - 600, SZ + 100), (cx - 70 - 600, SZ + 100)], fill=150)
        band = band.filter(ImageFilter.GaussianBlur(30))
        shine = Image.new('RGBA', (SZ, SZ), (255, 255, 255, 0)); shine.putalpha(ImageChops.multiply(band, art_alpha))
        img.alpha_composite(shine)
    # scintillements
    sp = Image.new('RGBA', (SZ, SZ), (255, 255, 255, 0)); ds = ImageDraw.Draw(sp)
    for (x, y, o, sz) in sparkles:
        v = max(0.0, math.sin(2 * math.pi * (p * 2 + o))) ** 6
        star(ds, x, y, v * sz, .95)
    img.alpha_composite(sp.filter(ImageFilter.GaussianBlur(.8)))
    img.alpha_composite(sp)
    img.alpha_composite(snow_f.filter(ImageFilter.GaussianBlur(2.2)))
    img.convert('RGB').resize((SS, SS), Image.LANCZOS).save(os.path.join(OUT, f'f{f:03d}.png'))
print('ok', N)
