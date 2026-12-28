"""Grows the violet thumbprint. It belongs to nobody: ridges come from random noise that is filtered,
again and again, along the flow lines of a made-up loop (the zero-pole model of fingerprint direction)."""
import sys

import cv2
import numpy as np
from PIL import Image

W, H = 480, 620
r = np.random.default_rng(12)
y, x = np.mgrid[0:H, 0:W].astype(float)


def angle(px, py):
    return np.arctan2(y - py, x - px)


# two cores close together and two deltas low down: a whorl that leans
theta = .5 * (angle(228, 246) + angle(250, 330) - angle(60, 560) - angle(430, 540))
N = 24
which = np.round((theta % np.pi) / (np.pi / N)).astype(int) % N


def grow(wave):
    size = int(wave * 2.1) | 1
    bank = [cv2.getGaborKernel((size, size), wave * .36, k * np.pi / N + np.pi / 2, wave, 1.0, 0, cv2.CV_32F) for k in range(N)]
    bank = [(k - k.mean()) / np.abs(k - k.mean()).sum() for k in bank]
    f = r.normal(0, .4, (H, W)).astype(np.float32)
    for _ in range(26):
        out = np.zeros_like(f)
        for k in range(N):
            out[which == k] = cv2.filter2D(f, -1, bank[k], borderType=cv2.BORDER_REFLECT)[which == k]
        f = np.tanh(out * 5)
    return f


def noise(s):
    g = cv2.GaussianBlur(r.normal(0, 1, (H, W)), (0, 0), s)
    return g / np.abs(g).max()


big = lambda a: cv2.resize(a.astype(np.float32), (W * 2, H * 2), interpolation=cv2.INTER_CUBIC)
u, v = (x - W / 2) / (W / 2 * .95), (y - H * .5) / (H / 2 * .96)
rim = np.sqrt(u ** 2 + (v * np.where(v < 0, 1, .97)) ** 2) + .05 * noise(40)
edge = 1 - np.clip((rim - .86) / .12, 0, 1)


def ink(f, weight):
    k = 1 / (1 + np.exp(-(big(f) + weight + .25 * big(noise(3))) * 7)) * big(edge) * np.clip(.90 + .30 * big(noise(30)), .5, 1)
    a = np.zeros((H * 2, W * 2, 4), np.uint8)
    a[..., :3] = (84, 45, 146)
    a[..., 3] = (np.clip(k, 0, 1) * 242).astype(np.uint8)
    return Image.fromarray(a)


fine = ink(grow(15.5), .22)
fine.resize((240, 310), Image.LANCZOS).save("web/print.png")
ink(grow(44), .12).resize((120, 155), Image.LANCZOS).save("web/stamp.png")      # fewer ridges, for small sizes
if len(sys.argv) > 1:                   # a large copy for print or film
    fine.save(sys.argv[1])
