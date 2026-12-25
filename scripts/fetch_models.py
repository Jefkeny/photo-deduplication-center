"""Verify packaged weights. Explicit --download only for missing files."""

import argparse
import hashlib
import urllib.request
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--download", action="store_true")
parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1] / "models")
args = parser.parse_args()
root = args.root
base = "https://raw.githubusercontent.com/opencv/opencv_contrib/4.11.0/"
files = {
    "brisque_model_live.yml": (
        base + "modules/quality/samples/brisque_model_live.yml",
        "4c44c7eec9e5139830c0bb0e4a044c9cd351ba5bbc9e3798beca3243e2782ff4",
    ),
    "brisque_range_live.yml": (
        base + "modules/quality/samples/brisque_range_live.yml",
        "a18427f4f7ad087524bd0d63389649a3899b51ca6d44a4d5f8d8171f1f914a9c",
    ),
    "mobilenetv2-12.onnx": (
        "https://huggingface.co/onnxmodelzoo/mobilenetv2-12/resolve/main/mobilenetv2-12.onnx",
        "c0c3f76d93fa3fd6580652a45618618a220fced18babf65774ed169de0432ad5",
    ),
}
for name, (url, expected) in files.items():
    p = root / name
    if not p.exists() and args.download:
        with urllib.request.urlopen(url, timeout=90) as r:
            data = r.read(30_000_001)
        if len(data) > 30_000_000 or hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError("Falscher Hash " + name)
        with p.open("xb") as f:
            f.write(data)
    if (
        not p.is_file()
        or p.is_symlink()
        or p.stat().st_size > 30_000_000
        or hashlib.sha256(p.read_bytes()).hexdigest() != expected
    ):
        raise RuntimeError("Modell fehlt oder wurde verändert: " + name)
print("3 Modell-SHA-256-Werte geprüft")
