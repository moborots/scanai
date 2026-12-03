"""Safe image preprocessing primitives used before OCR/layout analysis."""
from __future__ import annotations

import cv2
import numpy as np


def preprocess_image(data: bytes) -> tuple[bytes, dict[str, int]]:
    if not data:
        raise ValueError("Empty image")
    source = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(source, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Unsupported or invalid image")
    height, width = image.shape[:2]
    if width * height > 40_000_000:
        raise ValueError("Image is too large (maximum 40 megapixels)")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    denoised = cv2.bilateralFilter(gray, 7, 45, 45)
    # Adaptive threshold improves contrast on many scanned forms; preserve grayscale too.
    result = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 31, 11
    )
    ok, encoded = cv2.imencode(".png", result)
    if not ok:
        raise RuntimeError("Could not encode processed image")
    return encoded.tobytes(), {"width": width, "height": height}
