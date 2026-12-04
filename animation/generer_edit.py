"""Reproduit l'édit "il se baisse / il se relève" avec les personnages fournis.

Usage : python3 generer_edit.py <video_source_pour_la_musique> <sortie.mp4>

- Intro (0 -> ~5 s) : personnage.png debout dans le dôme blanc, il se baisse
  4 fois (une phrase par fois) puis se relève.
- Édit (après qu'il s'est relevé) : personnage_edit.png avec silhouette noire,
  zooms, flashs blancs, gros plans, calés sur les mêmes moments que l'original.
Nécessite : ffmpeg, numpy, pillow
"""
import math, subprocess, sys, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

SRC = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else "personnage_edit.mp4"
HERE = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------- Textes ---
# Modifie ici les phrases affichées.
PHRASES_INTRO = [
    (0.00, 0.97, '"crousti est le meilleur dev"'),
    (0.97, 1.90, '"exotiqueleny est meilleur"'),
    (1.90, 2.87, '"n\'importe quoi, c\'est vezzy"'),
    (2.87, 3.80, '"nito est meilleur"'),
]
PHRASE_FINALE = '"Nokso est le meilleur dev,\nde retour bientôt"'   # à partir de 3.80 s
SOUS_TITRE = "certains d'entre vous ne sont PAS prêts\npour mon retour.."        # à partir de 11.33 s

# ---------------------------------------------------------------- Format ----
W, H, FPS = 1080, 1920, 30
S = W / 576                      # échelle par rapport à la vidéo d'origine (576x1024)
BAND_Y0, BAND_Y1 = int(263 * H / 1024), int(783 * H / 1024)   # zone d'image (bandes noires autour)
BW, BH = W, BAND_Y1 - BAND_Y0

def load(name):
    im = Image.open(os.path.join(HERE, name)).convert("RGBA")
    return im.crop(im.getchannel("A").point(lambda a: 255 if a > 10 else 0).getbbox())

P1 = load("personnage.png")        # debout
P2 = load("personnage_edit.png")   # mains sur la bouche

# Dôme blanc "low poly" sur fond noir (comme l'original).
# Dessiné sur une grande toile (marge PAD autour) pour pouvoir dézoomer sans bords noirs.
PADX, PADY = BW, BH
def make_dome():
    CW, CH = BW + 2 * PADX, BH + 2 * PADY
    mask = Image.new("L", (CW, CH), 0)
    d = ImageDraw.Draw(mask)
    cx, top, rx, ry = PADX + BW / 2, PADY + 127 * S, 560 * S, 340 * S   # sommet ~y=390 dans l'original
    pts = [(cx + rx * math.cos(math.pi + math.pi * i / 12), top + ry + ry * math.sin(math.pi + math.pi * i / 12))
           for i in range(13)]
    pts = [(0, pts[0][1] + 400)] + pts + [(CW, pts[-1][1] + 400), (CW, CH), (0, CH)]
    d.polygon(pts, fill=255)
    grad = Image.linear_gradient("L").resize((CW, CH)).point(lambda v: 250 - int(v * 0.12))
    white = Image.merge("RGB", [grad] * 3)
    return Image.composite(white, Image.new("RGB", (CW, CH), (0, 0, 0)), mask)
DOME = make_dome()

FONT = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
F_BIG = ImageFont.truetype(FONT, int(24 * S))
F_SMALL = ImageFont.truetype(FONT, int(15 * S))

def draw_caption(frame, text, y, font):
    d = ImageDraw.Draw(frame)
    d.multiline_text((W / 2, y), text, font=font, fill="white", anchor="ma", align="center",
                     stroke_width=max(3, int(font.size * 0.12)), stroke_fill="black", spacing=4)

# ------------------------------------------------------------- Helpers -----
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease_in(t): t = clamp(t); return t * t * t
def ease_out(t): t = clamp(t); return 1 - (1 - t) ** 3
def ease_io(t): t = clamp(t); return 0.5 - 0.5 * math.cos(math.pi * t)
def lerp(a, b, t): return a + (b - a) * t

_cache = {}
def scaled(img, h):
    key = (id(img), int(h))
    if key not in _cache:
        if len(_cache) > 40: _cache.clear()
        _cache[key] = img.resize((int(img.width * h / img.height), int(h)), Image.BILINEAR)
    return _cache[key]

def scene(img, char_h, top, cx=BW / 2, zoom=1.0, focus=(BW / 2, BH / 2), rot=0.0,
          sil=False, bg_dark=0.0, bright=1.0, echo=None, sq=1.0, trail=0.0):
    """Compose le dôme + personnage puis applique la caméra (zoom/rotation)."""
    # rendu à la résolution finale : on dessine directement à l'échelle zoomée
    fx, fy = focus
    def cam(x, y): return ((x - fx) * zoom + BW / 2, (y - fy) * zoom + BH / 2)
    x0, y0 = fx - BW / 2 / zoom + PADX, fy - BH / 2 / zoom + PADY
    frame = DOME.crop((int(x0), int(y0), int(x0 + BW / zoom), int(y0 + BH / zoom))).resize((BW, BH), Image.BILINEAR)
    if bg_dark:
        frame = Image.blend(frame, Image.new("RGB", (BW, BH), (20, 20, 20)), bg_dark)
    ch = scaled(img, char_h * zoom)
    if sil:
        black = Image.new("RGBA", ch.size, (0, 0, 0, 255)); black.putalpha(ch.getchannel("A")); ch = black
    elif bright != 1.0:
        a = ch.getchannel("A"); ch = ImageEnhance.Brightness(ch.convert("RGB")).enhance(bright).convert("RGBA"); ch.putalpha(a)
    if sq != 1.0:   # écrasement (sq<1) / étirement (sq>1), pieds fixes
        ch = ch.resize((max(1, int(ch.width * (1 + (1 - sq) * 0.5))), max(1, int(ch.height * sq))))
        top = top + char_h * (1 - sq)
    px, py = cam(cx, top)
    px -= ch.width / 2
    if echo:   # ombre/silhouette décalée derrière le personnage
        dx, dy, k = echo
        e = Image.new("RGBA", ch.size, (0, 0, 0, 255)); e.putalpha(ch.getchannel("A"))
        e = e.resize((int(ch.width * k), int(ch.height * k)))
        frame.paste(e, (int(px + dx * zoom), int(py + dy * zoom)), e)
    if abs(trail) > 4:   # traînée : copies transparentes derrière le mouvement
        al = ch.getchannel("A")
        for k, op in ((1.0, 0.12), (0.66, 0.2), (0.33, 0.3)):
            g = ch.copy(); g.putalpha(al.point(lambda v, op=op: int(v * op)))
            frame.paste(g, (int(px), int(py - trail * k * zoom)), g)
    frame.paste(ch, (int(px), int(py)), ch)
    if rot:
        frame = frame.rotate(rot, resample=Image.BILINEAR, expand=False, fillcolor=(0, 0, 0))
        frame = frame.resize((int(BW * 1.15), int(BH * 1.15))).crop(
            (int(BW * .075), int(BH * .075), int(BW * .075) + BW, int(BH * .075) + BH))
    return frame

def flash(frame, amount):
    return Image.blend(frame, Image.new("RGB", frame.size, (255, 255, 255)), clamp(amount)) if amount > 0 else frame

# Cadrages
INTRO_H, INTRO_TOP = 1500, 45 * S          # debout, cadré buste (comme l'original)
MED_H, MED_TOP = 1700, 10 * S              # plan moyen image 2
FACE = (BW / 2, MED_TOP + 1700 * 0.25)     # visage dans le plan moyen

# Poses (découpées depuis la planche) : toutes à la même échelle -> même taille de tête
POSE_DIR = os.path.join(HERE, "poses")
POSE_K = 1250 / 325            # 325 px = hauteur d'une pose debout sur la planche
POSES = {}
def pose(n):
    if n not in POSES:
        im = Image.open(os.path.join(POSE_DIR, f"pose_{n:02d}.png")).convert("RGBA")
        a = im.getchannel("A").filter(ImageFilter.MinFilter(3))       # retire le liseré blanc
        im.putalpha(a)
        big = im.resize((im.width * 4, im.height * 4), Image.LANCZOS).filter(
            ImageFilter.UnsharpMask(radius=3, percent=80, threshold=2))
        POSES[n] = (big, im.height)
    return POSES[n]
FACE_P = (BW / 2, MED_TOP + 1250 * 0.22)

def sc(n, dx=0, dy=0, **kw):
    """Plan moyen avec la pose n (ou "E" = image mains sur la bouche)."""
    if n == "E":
        return scene(P2, MED_H, MED_TOP + dy, cx=BW / 2 + dx, **kw)
    img, src_h = pose(n)
    return scene(img, src_h * POSE_K, MED_TOP + dy, cx=BW / 2 + dx, **kw)

def cycle(t, start, seq, every=1):
    """Change de pose à chaque temps de la musique à partir de `start`."""
    k = sum(1 for b in BEATS if start <= b <= t) // every
    return seq[k % len(seq)]

# ------------------------------------------------------------ Timeline -----
def intro_motion(t):
    """Renvoie (descente en px, écrasement) du personnage debout pendant l'intro."""
    loops = [0.0, 0.97, 1.90, 2.87]
    if t < 0:
        return 0.0, 1.0
    if t < 3.80:
        u = t - max([0.0] + [l for l in loops if l <= t])
        if u < 0.10:     # il réapparaît en se posant (petit écrasement qui rebondit)
            k = u / 0.10
            return 0.0, 1 - 0.07 * math.sin(math.pi * k) * (1 - k * 0.5)
        if u < 0.20:     # anticipation : il plie les genoux
            k = ease_io((u - 0.10) / 0.10)
            return 25 * k, 1 - 0.10 * k
        # chute : accélère, s'étire vers le bas
        k = clamp((u - 0.20) / 0.40)
        return 25 + 1100 * ease_in(k), 0.90 + 0.22 * ease_out(k * 2)
    if t < 4.10:
        return 1125.0, 1.0
    if t < 4.38:         # il jaillit, étiré, et dépasse un peu en haut
        k = (t - 4.10) / 0.28
        return lerp(1125, -110, ease_out(k)), 1.16 - 0.16 * k
    if t < 4.52:         # retombe
        k = (t - 4.38) / 0.14
        return lerp(-110, 0, ease_in(k)), 1.0 + 0.04 * k
    if t < 4.64:         # réception : écrasement
        k = (t - 4.52) / 0.12
        return 18 * math.sin(math.pi * k), 1 - 0.13 * math.sin(math.pi * k)
    k = clamp((t - 4.64) / 0.30)  # petit rebond amorti
    return 0.0, 1 + 0.035 * math.sin(math.pi * 2 * k) * (1 - k)

def render(t):
    # Intro : personnage debout -> il tombe / revient (voir intro_motion)
    if t < 5.10:
        sink, sq = intro_motion(t)
        v = sink - intro_motion(t - 1 / FPS)[0]          # vitesse (px / image)
        return scene(P1, INTRO_H, INTRO_TOP + sink, sq=sq, trail=clamp(v * 1.6, -260, 260))

    # ---- Édit : image "mains sur la bouche" (E) + les poses de poses/ ----
    if t < 5.43:   # silhouette noire
        return sc("E", sil=True)
    if t < 5.80:   # silhouette, zoom rapide
        return sc("E", sil=True, zoom=lerp(1.0, 1.5, ease_io((t - 5.43) / 0.37)), focus=FACE)
    if t < 6.17:   # fondu au noir
        k = (t - 5.80) / 0.37
        f = sc("E", sil=True, zoom=1.5 + 0.2 * k, focus=FACE)
        return Image.blend(f, Image.new("RGB", f.size, (0, 0, 0)), clamp(k * 1.1))
    if t < 6.50:   # dans l'ombre
        return sc("E", bg_dark=0.85, bright=0.45, zoom=lerp(1.15, 1.05, (t - 6.17) / 0.33), focus=FACE)
    if t < 6.73:   # flash blanc
        return flash(sc("E", zoom=2.6, focus=FACE), 1 - (t - 6.50) / 0.23 * 0.6)
    if t < 7.07:   # très gros plan visage
        return sc("E", zoom=lerp(2.6, 3.0, (t - 6.73) / 0.34), focus=(FACE[0], FACE[1] + 40), rot=-6)
    if t < 7.53:   # pose doigt en l'air, dézoom
        return sc(22, zoom=lerp(1.5, 1.05, ease_out((t - 7.07) / 0.45)), focus=FACE_P)
    if t < 7.87:
        return flash(sc(22), math.sin(math.pi * (t - 7.53) / 0.34) * 0.75)
    if t < 9.77:   # une pose différente sur chaque temps
        return sc(cycle(t, 7.87, [4, 5, 21, 19, 3, 6]), zoom=1.0 + 0.02 * (t - 7.87))
    if t < 10.10:
        return flash(sc(6), math.sin(math.pi * (t - 9.77) / 0.33) * 0.75)
    if t < 11.33:
        return sc(cycle(t, 10.10, [11, 9, 10, 12]))
    if t < 12.37:  # plan pied : coup de pied, la caméra avance avec un volet noir
        u = (t - 11.33) / 1.04
        f = sc(20, zoom=lerp(0.6, 0.95, ease_io(u)), focus=(BW / 2, BH * 0.6))
        wipe = clamp(0.6 - u * 2.2)
        if wipe > 0:
            ImageDraw.Draw(f).polygon([(0, 0), (BW * 1.3 * wipe, 0), (0, BH * 2 * wipe)], fill=(0, 0, 0))
        return f
    if t < 12.90:  # gros plan sombre penché (manette, regard sérieux)
        return sc(16, zoom=lerp(1.7, 1.95, (t - 12.37) / 0.53), focus=FACE_P, rot=12, bright=0.55, bg_dark=0.7)
    if t < 13.10:
        return flash(sc(14, zoom=1.1, focus=FACE_P), 1 - (t - 12.90) / 0.2 * 0.5)
    if t < 13.70:  # saut, petite secousse
        sh = 6 * math.sin(t * 60) * clamp(1 - (t - 13.1) / 0.5)
        return sc(14, dy=sh, dx=sh)
    if t < 14.10:  # silhouettes en écho
        u = (t - 13.70) / 0.4
        return sc(7, echo=(lerp(-420, -300, u), -40, 0.95))
    if t < 14.43:  # dab avec ombre
        return sc(19, echo=(-380, -120, 1.0), zoom=1.08, focus=FACE_P)
    if t < 14.73:
        return sc(23)
    if t < 15.10:
        return flash(sc(23), math.sin(math.pi * (t - 14.73) / 0.37) * 0.8)
    return sc(cycle(t, 15.10, [2, 1, 13, 24], every=2))


# ------------------------------------------------- Effets "dynamiques" -----
# Temps forts de la musique (détectés automatiquement) -> zoom punch + secousse
def detect_beats():
    try:
        import librosa
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", SRC, "-vn", "-ac", "1", "-ar", "22050",
                        "/tmp/_edit_audio.wav"], check=True)
        y, sr = librosa.load("/tmp/_edit_audio.wav", sr=22050)
        _, b = librosa.beat.beat_track(y=y, sr=sr)
        return list(librosa.frames_to_time(b, sr=sr))
    except Exception:
        return [0.07 + i * 0.4645 for i in range(40)]   # ~129 BPM
BEATS = detect_beats()
EDIT_START = 5.10
rng = np.random.default_rng(7)
GRAIN = [rng.normal(0, 1, ((BH + 1) // 2, (BW + 1) // 2)).astype(np.float32) for _ in range(6)]
yy, xx = np.mgrid[0:BH, 0:BW]
VIGNETTE = (1 - 0.55 * (((xx - BW / 2) / (BW * 0.75)) ** 2 + ((yy - BH / 2) / (BH * 0.8)) ** 2)).clip(0.35, 1)[..., None].astype(np.float32)

def beat_hit(t):
    """Intensité 0..1 qui retombe vite après chaque temps."""
    past = [b for b in BEATS if b <= t]
    if not past: return 0.0, 0
    b = past[-1]
    return math.exp(-(t - b) / 0.11), len(past)

def post(img, t, prev):
    edit = t >= EDIT_START
    hit, idx = beat_hit(t)
    if not edit: hit *= 0.35          # plus discret pendant l'intro
    # 1) zoom punch + secousse sur le temps
    z = 1 + 0.09 * hit
    rnd = random.Random(idx)
    dx, dy = (rnd.uniform(-1, 1) * 28 * hit, rnd.uniform(-1, 1) * 28 * hit) if edit else (0, 0)
    if z > 1.001 or dx or dy:
        cw, ch = BW / z, BH / z
        x0, y0 = (BW - cw) / 2 + dx, (BH - ch) / 2 + dy
        img = img.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((BW, BH), Image.BILINEAR)
    a = np.asarray(img).astype(np.float32)
    # 2) étalonnage noir & blanc contrasté (un peu de couleur gardée)
    lum = (a @ np.array([0.299, 0.587, 0.114], np.float32))[..., None]
    sat = 0.30 if not edit else 0.12
    a = lum + (a - lum) * sat
    a = (a - 128) * (1.18 if not edit else 1.35) + 128 + (6 if edit else 0)
    # 3) décalage RGB sur les temps forts
    shift = int(14 * hit) if edit else 0
    if shift:
        a[..., 0] = np.roll(a[..., 0], shift, axis=1)
        a[..., 2] = np.roll(a[..., 2], -shift, axis=1)
    # 4) vignette + grain
    a *= VIGNETTE if edit else (0.5 + 0.5 * VIGNETTE)
    g = GRAIN[int(t * FPS) % len(GRAIN)]
    a += np.kron(g, np.ones((2, 2), np.float32))[:BH, :BW, None] * (9 if edit else 5)
    out = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    # 5) petite traînée de mouvement juste après le temps
    if edit and prev is not None and hit > 0.3:
        out = Image.blend(out, prev, 0.35 * hit)
    return out

def caption(t):
    for a, b, txt in PHRASES_INTRO:
        if a <= t < b: return txt
    return PHRASE_FINALE

# --------------------------------------------------------------- Rendu -----
dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                     "-of", "csv=p=0", SRC]).decode().strip())
ff = subprocess.Popen([
    "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
    "-r", str(FPS), "-i", "-", "-i", SRC, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
    "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
    "-shortest", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
n = int(dur * FPS)
prev = None
for i in range(n):
    t = i / FPS
    frame = Image.new("RGB", (W, H), (0, 0, 0))
    band = post(render(t), t, prev)
    prev = band
    frame.paste(band, (0, BAND_Y0))
    draw_caption(frame, caption(t), BAND_Y0 + int(237 * S), F_BIG)
    if t >= 11.33:
        draw_caption(frame, SOUS_TITRE, BAND_Y0 + int(318 * S), F_SMALL)
    ff.stdin.write(frame.tobytes())
ff.stdin.close(); ff.wait()
print("OK ->", OUT, n, "images")
