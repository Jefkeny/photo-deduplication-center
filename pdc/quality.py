"""CPU-only visual fingerprints, BRISQUE and optional MobileNetV2 logits.
Semantic similarity is only a candidate signal, never proof of a duplicate.
"""

import math
import os
import warnings
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from . import core as C

register_heif_opener()
cv2.setNumThreads(C.integer("CV_THREADS", 1, 1, 4))
Image.MAX_IMAGE_PIXELS = 80000000  # fixed outer guard, lower per-request limit below
FORMATS = ("JPEG", "PNG", "WEBP", "HEIF", "AVIF", "TIFF", "BMP", "GIF")


DECODE_ERRORS = (
    OSError,
    ValueError,
    TypeError,
    SyntaxError,
    KeyError,
    IndexError,
    OverflowError,
    EOFError,
    cv2.error,
    Image.DecompressionBombError,
    Image.DecompressionBombWarning,
)


class ModelError(RuntimeError):
    pass


def validate_single(im):
    if (
        im.width * im.height > C.integer("MAX_IMAGE_PIXELS", 40000000, 10000, 80000000)
        or max(im.size) > 65535
    ):
        raise ValueError("Bild zu groß")
    if im.format in ("GIF", "TIFF", "PNG", "WEBP", "HEIF", "AVIF") and getattr(
        im, "is_animated", False
    ):
        raise ValueError("Mehrbilddatei: nur SHA-256")


def check_size(stream):
    if hasattr(stream, "fileno"):
        try:
            size = os.fstat(stream.fileno()).st_size
        except (OSError, ValueError):
            return
    elif isinstance(stream, (str, Path)):
        size = Path(stream).stat().st_size
    else:
        return
    if not 0 < size <= C.integer("MAX_DECODE_MB", 128, 1, 512) * 1024**2:
        raise ValueError("Dateigröße außerhalb des Dekodierlimits")


def validate_staging(stream, suffix):
    # Even exact mode does not admit empty, mismatched or truncated images.
    fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}[suffix.lower()]
    check_size(stream)
    stream.seek(0)
    with Image.open(stream, formats=(fmt,)) as im:
        validate_single(im)
        im.verify()
    stream.seek(0)
    with Image.open(stream, formats=(fmt,)) as im:
        im.draft("RGB", (768, 768))
        im.load()
    stream.seek(0)


warnings.simplefilter("error", Image.DecompressionBombWarning)
MODEL_DIR = Path(os.getenv("MODEL_DIR", "/models"))
VERSION = "v2-phash64-color-grid-mobilenet-logits-v1"
PROJECTION = np.random.default_rng(2026).choice(np.array([-1, 1], np.float32), size=(64, 1000))


class Models:
    def __init__(self):
        create = (
            getattr(cv2.quality, "QualityBRISQUE_create", None) or cv2.quality.QualityBRISQUE.create
        )
        self.quality = create(
            str(MODEL_DIR / "brisque_model_live.yml"), str(MODEL_DIR / "brisque_range_live.yml")
        )
        self.net = cv2.dnn.readNetFromONNX(str(MODEL_DIR / "mobilenetv2-12.onnx"))
        self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

    def compute(self, grey):
        return self.quality.compute(grey)

    def embed(self, rgb):
        x = cv2.resize(rgb, (224, 224), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array(
            [0.229, 0.224, 0.225], np.float32
        )
        self.net.setInput(np.ascontiguousarray(x.transpose(2, 0, 1)[None]))
        v = self.net.forward().astype(np.float32).reshape(-1)
        if v.size != 1000 or not np.isfinite(v).all():
            raise ValueError("Ungültiger MobileNet-Ausgang")
        v -= v.mean()
        norm = np.linalg.norm(v)
        if norm < 1e-8:
            raise ValueError("Leerer ML-Vektor")
        return (v / norm).astype("<f2").tobytes()


def model():
    return Models()


def decode(path, limit=768):
    check_size(path)
    with Image.open(path, formats=FORMATS) as im:
        validate_single(im)
        w, h = im.size
        exif = im.getexif()
        has_exif = int(bool(exif))
        if exif.get(274) in (5, 6, 7, 8):
            w, h = h, w
        im.draft("RGB", (limit, limit))
        im = ImageOps.exif_transpose(im)
        im.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        # Composite transparency consistently; do not treat invisible RGB as content.
        if "A" in im.getbands() or "transparency" in im.info:
            rgba = im.convert("RGBA")
            base = Image.new("RGBA", rgba.size, "white")
            base.alpha_composite(rgba)
            im = base.convert("RGB")
        return np.asarray(im.convert("RGB")), w, h, has_exif


def features(path, scorer):
    rgb, w, h, has_exif = decode(path)
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if min(grey.shape) < 16:
        raise ValueError("Bild zu klein")
    dct = cv2.dct(cv2.resize(grey, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32))[
        :8, :8
    ].flatten()
    bits = dct > np.median(dct[1:])
    bits[0] = False
    phash = f"{int.from_bytes(np.packbits(bits).tobytes(), 'big'):016x}"
    # Normalize sharpness scale for different resolutions.
    scale = min(1, 512 / max(grey.shape))
    g = cv2.resize(
        grey,
        (max(1, round(grey.shape[1] * scale)), max(1, round(grey.shape[0] * scale))),
        interpolation=cv2.INTER_AREA,
    )
    sharp = float(cv2.Laplacian(g, cv2.CV_64F).var())
    score = None
    if scorer is not None and min(g.shape) >= 32 and float(g.std()) > 0:
        try:
            value = float(scorer.compute(g)[0])
        except Exception as exc:
            raise ModelError("BRISQUE ausgefallen") from exc
        if not math.isfinite(value):
            raise ModelError("Ungültiger BRISQUE-Wert")
        score = round(max(0, min(100, value)), 2)
    color = cv2.resize(rgb, (8, 8), interpolation=cv2.INTER_AREA).tobytes()
    try:
        embedding = scorer.embed(rgb) if scorer is not None and hasattr(scorer, "embed") else None
    except Exception as exc:
        raise ModelError("MobileNet ausgefallen") from exc
    return (phash, w, h, round(sharp, 2), score, has_exif), color, embedding


def analyse(path, scorer):
    return features(path, scorer)[0]


def cosine(a, b):
    if a is None or b is None:
        return None
    x = np.frombuffer(a, dtype="<f2").astype(np.float32)
    y = np.frombuffer(b, dtype="<f2").astype(np.float32)
    if x.size != 1000 or y.size != 1000 or not np.isfinite(x).all() or not np.isfinite(y).all():
        return None
    return float(np.dot(x, y) / max(1e-8, np.linalg.norm(x) * np.linalg.norm(y)))


def color_distance(a, b):
    if a is None or b is None:
        return None
    x = np.frombuffer(a, dtype=np.uint8).astype(np.float32)
    y = np.frombuffer(b, dtype=np.uint8).astype(np.float32)
    if x.size != 192 or y.size != 192:
        return None
    return float(np.abs(x - y).mean())


def bands(phash, embedding):
    if phash:
        h = int(phash, 16)
        for k in range(4):
            yield k, (h >> (16 * k)) & 65535
    if embedding:
        v = np.frombuffer(embedding, dtype="<f2").astype(np.float32)
        # Deterministic random hyperplane LSH; candidate retrieval only, not exhaustive.
        signs = (PROJECTION @ v) > 0
        n = int.from_bytes(np.packbits(signs).tobytes(), "big")
        for k in range(4):
            yield 4 + k, (n >> (16 * k)) & 65535


def compare(a, b, radius=6):
    if not a["phash"] or not b["phash"]:
        return None
    d = (int(a["phash"], 16) ^ int(b["phash"], 16)).bit_count()
    color = color_distance(a["color"], b["color"])
    ml = cosine(a["embedding"], b["embedding"])
    if color is None or not a["width"] or not b["width"] or not a["height"] or not b["height"]:
        return None
    aspect = abs(math.log((a["width"] / a["height"]) / (b["width"] / b["height"])))
    if d <= radius and color <= 22 and aspect <= 0.18 and (ml is None or ml >= 0.70):
        return ("similar", d, color, ml)
    # Crop / edit candidates are explicitly not duplicate decisions; conservative heuristic.
    if ml is not None and ml >= 0.94:
        return ("review", d, color, ml)
    return None


def geometry_match(path_a, path_b):
    """Geometric evidence for crop/edit candidates. Not a proof of identity."""
    return match_geometry(orb_features(path_a), orb_features(path_b))


def orb_features(path):
    rgb, _, _, _ = decode(path, 768)
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    k, d = cv2.ORB_create(nfeatures=800).detectAndCompute(g, None)
    points = np.array([p.pt for p in k], dtype=np.float32)
    return points, d, g.shape


def match_geometry(left, right):
    a, da, shape_a = left
    b, db, shape_b = right
    if da is None or db is None or min(len(da), len(db)) < 16:
        return False
    matches = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2)
    good = [m[0] for m in matches if len(m) == 2 and m[0].distance < 0.72 * m[1].distance]
    if len(good) < 16:
        return False
    pa = np.float32([a[m.queryIdx] for m in good])
    pb = np.float32([b[m.trainIdx] for m in good])
    h, mask = cv2.findHomography(pa, pb, cv2.RANSAC, 4.0)
    if h is None or mask is None or not np.isfinite(h).all():
        return False
    valid = mask.ravel().astype(bool)
    if valid.sum() < 14 or valid.mean() < 0.65:
        return False

    # Require spatial spread in both images to reject a small common logo.
    def coverage(points, shape):
        return cv2.contourArea(cv2.convexHull(points[valid])) / (shape[0] * shape[1])

    return min(coverage(pa, shape_a), coverage(pb, shape_b)) >= 0.05
