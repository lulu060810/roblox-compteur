"""Génère une vidéo où le personnage se baisse et remonte en rythme avec la musique.

Usage : python3 generer_video.py <video_source_avec_musique> <sortie.mp4>
Nécessite : ffmpeg, numpy, pillow, librosa
"""
import subprocess, sys, math
import numpy as np
import librosa
from PIL import Image, ImageDraw, ImageFilter

SRC = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else "personnage_danse.mp4"
HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
W, H, FPS = 1080, 1920, 30

# --- Audio : extraction + détection du tempo / des temps -------------------
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", SRC, "-vn", "-ac", "1",
                "-ar", "22050", "/tmp/_audio.wav"], check=True)
y, sr = librosa.load("/tmp/_audio.wav", sr=22050)
DUR = len(y) / sr
_, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
beats = librosa.frames_to_time(beat_frames, sr=sr)
DROP = 1.9  # moment où la musique repart après la pause (mesuré sur la vidéo)
beats = [b for b in beats if b >= DROP - 0.05]

# --- Personnage ------------------------------------------------------------
perso = Image.open(f"{HERE}/personnage.png").convert("RGBA")
bbox = perso.getchannel("A").point(lambda a: 255 if a > 10 else 0).getbbox()
perso = perso.crop(bbox)
BASE_H = 1400
perso = perso.resize((int(perso.width * BASE_H / perso.height), BASE_H), Image.LANCZOS)
FEET_Y = 1760  # position des pieds à l'écran

# --- Décor : arche blanche sur fond noir (comme la vidéo) -------------------
def make_bg():
    bg = Image.new("RGB", (W, H), (0, 0, 0))
    arch = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(arch)
    aw, top = 900, 280
    x0 = (W - aw) // 2
    d.ellipse([x0, top, x0 + aw, top + aw * 1.25], fill=255)
    d.rectangle([x0, top + aw * 0.62, x0 + aw, H], fill=255)
    arch = arch.filter(ImageFilter.GaussianBlur(6))
    # dégradé : plus lumineux en haut, sol légèrement gris
    grad = np.linspace(250, 215, H)[:, None].repeat(W, 1).astype(np.uint8)
    light = Image.merge("RGB", [Image.fromarray(grad)] * 3)
    bg.paste(light, (0, 0), arch)
    return bg
BG = make_bg()

def ease_in_out(t):
    t = min(max(t, 0), 1)
    return 0.5 - 0.5 * math.cos(math.pi * t)

def back_out(t, s=1.6):
    t = min(max(t, 0), 1) - 1
    return t * t * ((s + 1) * t + s) + 1

def pose(t):
    """Renvoie (descente_px, écrasement_vertical, zoom) au temps t."""
    sink, squash = 0.0, 1.0
    if t < DROP:
        # Intro : il se baisse jusqu'à sortir de l'arche puis remonte (comme la vidéo)
        if 0.2 <= t < 0.78:
            p = ease_in_out((t - 0.2) / 0.58)
            sink, squash = 1350 * p, 1 - 0.18 * min(p * 3, 1)
        elif 0.78 <= t < 1.22:
            p = back_out((t - 0.78) / 0.44)
            sink, squash = 1350 * (1 - p), 1 - 0.18 * (1 - min(p, 1))
        zoom = 1.0 + 0.12 * ease_in_out((t - 0.9) / 0.6)
        return sink, squash, zoom
    # Après le drop : il se baisse sur chaque temps et remonte avant le suivant
    zoom = 1.12 - 0.12 * ease_in_out((t - DROP) / 0.25)
    for i, b in enumerate(beats):
        nxt = beats[i + 1] if i + 1 < len(beats) else b + 0.48
        if b - 0.06 <= t < nxt - 0.06:
            period = nxt - b
            big = (i % 4 == 3)               # un grand plongeon tous les 4 temps
            depth = 0.38 if big else 0.22
            u = (t - (b - 0.06)) / period
            if u < 0.18:                     # descente rapide sur le temps
                p = ease_in_out(u / 0.18)
            else:                            # remontée avec petit rebond
                p = 1 - back_out((u - 0.18) / 0.55, 1.2)
            p = max(p, -0.15)
            squash = 1 - depth * p
            sink = (260 if big else 90) * max(p, 0)
            return sink, squash, zoom
    return 0, 1, zoom

# --- Rendu -----------------------------------------------------------------
ff = subprocess.Popen([
    "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
    "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", SRC,
    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium",
    "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
    "-shortest", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)

n = int(DUR * FPS)
for f in range(n):
    t = f / FPS
    sink, squash, zoom = pose(t)
    h = int(BASE_H * squash)
    w = int(perso.width * (1 + (1 - squash) * 0.35))  # s'élargit un peu en se baissant
    img = perso.resize((w, h), Image.BILINEAR)
    frame = BG.copy()
    frame.paste(img, ((W - w) // 2, int(FEET_Y - h + sink)), img)
    if zoom != 1.0:
        zw, zh = int(W / zoom), int(H / zoom)
        y0 = min(max((H - zh) // 2 - 60, 0), H - zh)  # cadre sur le haut du corps
        frame = frame.crop(((W - zw) // 2, y0, (W - zw) // 2 + zw, y0 + zh)).resize((W, H), Image.BILINEAR)
    ff.stdin.write(frame.tobytes())
ff.stdin.close()
ff.wait()
print("OK ->", OUT, f"({n} images, {len(beats)} temps)")
