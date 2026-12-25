from PIL import Image, ImageOps
import numpy as np

HEIGHT, WIDTH = 48, 160


def preprocess_image(im):
    """Convert a manually cropped single word into [1,48,160] float32 ink."""
    g = np.asarray(ImageOps.exif_transpose(im).convert("L"), dtype=np.float32)
    if min(g.shape) < 2:
        raise ValueError("The selected crop is too small.")
    edge = np.r_[g[0], g[-1], g[:, 0], g[:, -1]]
    bg = float(np.median(edge))
    if bg < 125:
        g, bg = 255 - g, 255 - bg
    ink = np.maximum(bg - g, 0)
    hi = max(45.0, float(np.quantile(ink, np.float32(0.985))))
    ink = np.uint8(np.clip((ink - 8.0) / hi, 0, 1) * 255)
    ys, xs = np.where(ink > 45)
    if len(ys) >= 8:
        ya, yb = max(0, ys.min() - 1), min(g.shape[0], ys.max() + 2)
        xa, xb = max(0, xs.min() - 1), min(g.shape[1], xs.max() + 2)
        ink = ink[ya:yb, xa:xb]
    h, w = ink.shape
    # Limit stretch for unusually tall crops; keep the horizontal writing geometry.
    scale = min((WIDTH - 10) / w, (HEIGHT - 8) / h)
    rw, rh = max(1, round(w * scale)), max(1, round(h * scale))
    scaled = Image.fromarray(ink).resize((rw, rh), Image.Resampling.BILINEAR)
    canvas = Image.new("L", (WIDTH, HEIGHT))
    canvas.paste(scaled, ((WIDTH - rw) // 2, (HEIGHT - rh) // 2))
    return (np.asarray(canvas, dtype=np.float32) / 255.0)[None, :, :]


def crop_has_ink(x):
    return bool(np.count_nonzero(x > 0.3) > 20)
