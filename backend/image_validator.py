"""Validasi sederhana untuk menyaring gambar yang jelas bukan foto daun jagung."""

import numpy as np

IMG_SIZE = 224
MIN_LEAF_RATIO = 0.12

# Batas untuk mendeteksi gambar grafis (logo, ikon, poster, screenshot).
# Foto asli punya noise sensor sehingga hampir tidak punya area yang benar-benar datar
# dan warnanya tersebar. Gambar grafis kebalikannya.
MAX_FLAT_RATIO = 0.30
MAX_TOP5_COLOR_RATIO = 0.50


def _is_graphic_image(arr, gray):
    """Deteksi gambar buatan (logo/ikon/poster) dari area datar dan warna dominan."""
    # Persentase piksel yang tetangganya hampir identik
    dx = np.abs(np.diff(gray, axis=1))[:-1, :]
    dy = np.abs(np.diff(gray, axis=0))[:, :-1]
    flat_ratio = ((dx <= 2) & (dy <= 2)).mean()

    # Cakupan 5 warna terbanyak setelah dikuantisasi (8 level per kanal)
    q = (arr // 32).astype(np.int32)
    idx = q[:, :, 0] * 64 + q[:, :, 1] * 8 + q[:, :, 2]
    counts = np.bincount(idx.ravel(), minlength=512)
    top5_ratio = np.sort(counts)[::-1][:5].sum() / idx.size

    return bool(flat_ratio > MAX_FLAT_RATIO and top5_ratio > MAX_TOP5_COLOR_RATIO)


def is_likely_leaf_image(pil_img, min_leaf_ratio=MIN_LEAF_RATIO):
    """
    Cek apakah gambar kemungkinan foto daun (hijau atau cokelat penyakit).

    Tujuannya agar screenshot, logo, wajah, tangan, atau objek lain tidak
    langsung masuk ke model klasifikasi penyakit.
    """
    img = pil_img.resize((IMG_SIZE, IMG_SIZE)).convert("RGB")
    arr = np.array(img).astype(np.float32)

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    max_c = np.maximum.reduce([r, g, b])
    min_c = np.minimum.reduce([r, g, b])
    saturation = max_c - min_c
    gray = 0.299 * r + 0.587 * g + 0.114 * b

    # Gambar grafis langsung ditolak
    if _is_graphic_image(arr, gray):
        return False

    # Buang area putih/abu-abu seperti layar, dinding, kertas, UI screenshot
    not_white_gray = ~(
        (np.abs(r - g) < 18)
        & (np.abs(g - b) < 18)
        & (max_c > 120)
    )

    # Buang area gelap pekat
    not_dark = max_c > 45

    # Hijau daun
    green_leaf = (
        (g > r + 12)
        & (g > b + 12)
        & (g > 55)
        & (saturation > 20)
        & not_white_gray
        & not_dark
    )

    # Cokelat/kuning daun sakit, dibuat ketat agar warna kulit atau oranye UI
    # tidak mudah lolos
    brown_diseased_leaf = (
        (r > 70)
        & (g > 45)
        & (b < 135)
        & (r >= g * 0.85)
        & (g >= b * 1.05)
        & ((r - b) > 35)
        & (saturation > 30)
        & not_white_gray
        & not_dark
    )

    # Kuning murni yang sangat jenuh (warna logo/cat) bukan warna jaringan daun
    pure_yellow = brown_diseased_leaf & (saturation > 190) & (g > r * 0.75)
    brown_diseased_leaf = brown_diseased_leaf & ~pure_yellow

    leaf_ratio = (green_leaf | brown_diseased_leaf).mean()

    return bool(leaf_ratio >= min_leaf_ratio)