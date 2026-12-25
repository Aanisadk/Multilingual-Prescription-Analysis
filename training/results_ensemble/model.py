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

import torch
from torch import nn
from torch.nn import functional as F


def make_model(classes):
    def conv(a, b):
        return nn.Sequential(
            nn.Conv2d(a, b, 3, padding=1, bias=False), nn.BatchNorm2d(b), nn.ReLU(inplace=True)
        )

    # Keep the left-to-right layout of the letters in the final feature map.
    return nn.Sequential(
        nn.Upsample(size=(32, 112), mode="bilinear", align_corners=False),
        conv(1, 24),
        nn.MaxPool2d(2),
        conv(24, 48),
        conv(48, 48),
        nn.MaxPool2d(2),
        conv(48, 96),
        conv(96, 96),
        nn.MaxPool2d(2),
        conv(96, 160),
        conv(160, 160),
        nn.MaxPool2d(2),
        nn.Flatten(),
        nn.Linear(160 * 2 * 7, 256, bias=False),
        nn.BatchNorm1d(256),
        nn.ReLU(inplace=True),
        nn.Dropout(0.25),
        nn.Linear(256, classes),
    )


def augment(x):
    # Mild slant, size, translation, ink thickness and noise. No flipped words.
    b = len(x)
    r = torch.randn(b, 6, device=x.device).clamp(-2, 2)
    a = x.new_zeros(b, 2, 3)
    a[:, 0, 0] = 1 + 0.09 * r[:, 0]
    a[:, 1, 1] = 1 + 0.09 * r[:, 1]
    a[:, 0, 1] = 0.062 * r[:, 2]
    a[:, 1, 0] = 0.105 * r[:, 3]
    a[:, 0, 2] = 0.049 * r[:, 4]
    a[:, 1, 2] = 0.074 * r[:, 5]
    grid = F.affine_grid(a, x.shape, align_corners=False)
    x = F.grid_sample(x, grid, align_corners=False)
    ink = torch.rand(b, 1, 1, 1, device=x.device) * 0.38
    return (x + ink * (F.max_pool2d(x, 3, 1, 1) - x) + 0.018 * torch.randn_like(x)).clamp(0, 1)


@torch.no_grad()
def predict(model, x):
    model.eval()
    return torch.cat([model(batch) for batch in x.split(128)])

class ResidualBlock(nn.Module):
    def __init__(self, n):
        super().__init__()
        self.path = nn.Sequential(
            nn.Conv2d(n, n, 3, padding=1, bias=False),
            nn.BatchNorm2d(n),
            nn.ReLU(),
            nn.Conv2d(n, n, 3, padding=1, bias=False),
            nn.BatchNorm2d(n),
        )

    def forward(self, x):
        return F.relu(x + self.path(x))


def make_residual(classes):
    def block(a, b):
        return nn.Sequential(
            nn.Conv2d(a, b, 3, padding=1, bias=False),
            nn.BatchNorm2d(b),
            nn.ReLU(),
            nn.MaxPool2d(2),
            ResidualBlock(b),
        )

    return nn.Sequential(
        block(1, 32),
        block(32, 64),
        block(64, 128),
        block(128, 192),
        nn.AvgPool2d((3, 1)),
        nn.Flatten(),
        nn.Linear(192 * 10, 256, bias=False),
        nn.BatchNorm1d(256),
        nn.ReLU(),
        nn.Dropout(0.3),
        nn.Linear(256, classes),
    )

class WordReader(nn.Module):
    def __init__(self, models, multi_view):
        super().__init__()
        self.models = nn.ModuleList(models)
        self.multi_view = multi_view

    def forward(self, x):
        # The same fixed three views can also run on a Windows CPU.
        views = [x]
        if self.multi_view:
            small = F.interpolate(x, size=(44, 148), mode="bilinear", align_corners=False)
            views.append(F.pad(small, (6, 6, 2, 2)))
            large = F.interpolate(x, size=(52, 172), mode="bilinear", align_corners=False)
            views.append(large[:, :, 2:50, 6:166])
        scores = [model(v).softmax(1) for v in views for model in self.models]
        return torch.stack(scores).mean(0)


