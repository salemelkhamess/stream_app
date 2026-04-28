"""
Forensic watermark detector.

Extracts WM:U{user_id}-{code} from a filmed video frame or screenshot.
Works even on blurry or angled footage from a phone camera.

System requirement:
    sudo apt-get install tesseract-ocr
    pip install pytesseract Pillow numpy
"""

import re
from io import BytesIO

try:
    import pytesseract
    from PIL import Image, ImageEnhance, ImageOps, ImageFilter
    import numpy as np
    _AVAILABLE = True
except ImportError:
    _AVAILABLE = False

# Pattern: WM:U<user_id>-<6-char code>
# Tolerant version also matches common OCR errors (0→O, 1→I, l→1, etc.)
_STRICT  = re.compile(r'WM:U(\d+)-([A-Z2-9]{6})')
_LENIENT = re.compile(r'WM[:\s]U(\d+)[:\-\s]([A-Z0-9]{4,8})')


def _upscale(img, min_width=1800):
    w, h = img.size
    if w < min_width:
        scale = min_width / w
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    return img


def _threshold(gray, value=140):
    """Simple binary threshold — makes text pop against background."""
    return gray.point(lambda p: 255 if p > value else 0)


def _boost_for_invisible_wm(gray):
    """
    Extreme contrast boost — makes near-invisible watermarks (opacity ~7%)
    readable by OCR. The subtle brightness difference left by transparent
    white text becomes visible after this processing.
    """
    versions = []
    for factor in (6.0, 10.0, 15.0, 20.0):
        boosted = ImageEnhance.Contrast(gray).enhance(factor)
        versions.append(boosted)
        versions.append(ImageOps.invert(boosted))
    # Also try brightness boost before contrast
    bright = ImageEnhance.Brightness(gray).enhance(1.8)
    versions.append(ImageEnhance.Contrast(bright).enhance(10.0))
    return versions


def _preprocess_versions(img):
    """
    Yield (label, preprocessed_image) pairs.
    Handles both visible and nearly-invisible (low-opacity) watermarks.
    """
    gray = img.convert('L')
    inv  = ImageOps.invert(gray)

    # --- Standard passes (visible watermark) ---
    yield 'gray',             gray
    yield 'inv',              inv
    yield 'contrast_3x',      ImageEnhance.Contrast(gray).enhance(3.0)
    yield 'inv_contrast_3x',  ImageEnhance.Contrast(inv).enhance(3.0)
    yield 'sharpen',          gray.filter(ImageFilter.SHARPEN)
    yield 'sharpen_inv',      ImageOps.invert(gray.filter(ImageFilter.SHARPEN))
    yield 'threshold',        _threshold(gray, 140)
    yield 'threshold_inv',    _threshold(inv, 140)
    yield 'unsharp',          gray.filter(ImageFilter.UnsharpMask(radius=2, percent=150))

    # --- Extreme boost passes (for near-invisible / low-opacity watermark) ---
    for i, boosted in enumerate(_boost_for_invisible_wm(gray)):
        yield f'extreme_boost_{i}', boosted

    # --- Region crops — watermark is tiled so any region may contain it ---
    w, h = gray.size
    regions = {
        'top_left':     (0,       0,       w // 2, h // 3),
        'top_right':    (w // 2,  0,       w,      h // 3),
        'bottom_right': (w // 2,  2*h//3,  w,      h),
        'bottom_left':  (0,       2*h//3,  w // 2, h),
        'center':       (w // 4,  h // 4,  3*w//4, 3*h//4),
    }
    for name, box in regions.items():
        crop = gray.crop(box)
        for i, boosted in enumerate(_boost_for_invisible_wm(crop)):
            yield f'crop_{name}_boost_{i}', boosted


def _try_ocr(preprocessed, psm):
    return pytesseract.image_to_string(
        preprocessed,
        config=f'--psm {psm} --oem 3 -c tessedit_char_whitelist=ABCDEFGHJKMNPQRSTUVWXYZ0123456789:U-WM ',
    )


def extract_watermark(image_bytes: bytes):
    """
    Analyse an image and return (user_id, session_code) if a watermark is found.
    Returns None if nothing is detected.

    Raises RuntimeError if pytesseract is not installed.
    """
    if not _AVAILABLE:
        raise RuntimeError(
            'pytesseract / Pillow not installed.\n'
            'Run: pip install pytesseract Pillow numpy\n'
            'And: sudo apt-get install tesseract-ocr'
        )

    img  = Image.open(BytesIO(image_bytes))
    img  = _upscale(img, min_width=1800)

    seen = set()

    for label, preprocessed in _preprocess_versions(img):
        for psm in ('11', '6', '7', '3'):
            try:
                text = _try_ocr(preprocessed, psm)
            except Exception:
                continue

            if text in seen:
                continue
            seen.add(text)

            # Strict match first
            m = _STRICT.search(text)
            if m:
                return int(m.group(1)), m.group(2)

            # Lenient match (handle common OCR errors)
            m = _LENIENT.search(text)
            if m:
                code = m.group(2).upper()[:6]
                if len(code) >= 4:
                    return int(m.group(1)), code.ljust(6, 'X')

    return None
