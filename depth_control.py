"""Local relative-depth inference for Warp control layers."""

from base64 import b64decode, b64encode
from io import BytesIO
from pathlib import Path
import sys
from threading import Lock

import numpy as np
from PIL import Image

RUNTIME = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent / ".build" / "depth-runtime"))
if not getattr(sys, "frozen", False):
    sys.path.append(str(RUNTIME))

_lock = Lock()
_session = None


def estimate_depth(encoded):
    global _session
    with Image.open(BytesIO(b64decode(encoded, validate=True)), formats=["PNG"]) as image:
        if max(image.size) > 800:
            raise ValueError("Depth input is too large.")
        scale = min(518 / min(image.size), 770 / max(image.size))
        size = tuple(max(56, round(side * scale / 14) * 14) for side in image.size)
        rgb = image.convert("RGB").resize(size, Image.Resampling.BICUBIC)
    pixels = np.asarray(rgb, dtype=np.float32) / 255
    pixels -= (0.485, 0.456, 0.406)
    pixels /= (0.229, 0.224, 0.225)
    with _lock:
        if _session is None:
            import onnxruntime as ort
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")
            _session = ort.InferenceSession(str(RUNTIME / "depth.onnx"), options, providers=["CPUExecutionProvider"])
        depth = _session.run(None, {_session.get_inputs()[0].name: pixels.transpose(2, 0, 1)[None]})[0][0]
    low, high = np.percentile(depth, (1, 99))
    if not np.isfinite([low, high]).all():
        raise ValueError("Depth estimation returned invalid values.")
    gray = np.clip((depth - low) * (255 / max(high - low, 1e-6)), 0, 255)
    output = BytesIO()
    Image.fromarray(gray.astype(np.uint8)).save(output, "PNG")
    return b64encode(output.getvalue()).decode("ascii")
