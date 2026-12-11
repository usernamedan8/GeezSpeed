"""Video formats used by the "Will it work?" and "How fast?" panels."""

RESOLUTIONS = [
    ("HD 1080", 1920, 1080),
    ("2K DCI", 2048, 1080),
    ("UHD 4K", 3840, 2160),
    ("4K DCI", 4096, 2160),
    ("6K", 6144, 3456),
    ("8K UHD", 7680, 4320),
    ("12K", 12288, 6480),
]

# bytes per pixel for each codec
# Uncompressed: 10-bit 4:2:2 packs 48 pixels in 128 bytes; 12-bit 4:4:4 RGB is 36 bits/pixel.
# ProRes: Apple's target rates at 1920x1080 29.97p (220 / 500 Mb/s) scaled by pixel count.
CODECS = {
    "10-bit YUV 4:2:2": 128 / 48,
    "12-bit RGB 4:4:4": 4.5,
    "ProRes 422 HQ": 220e6 / 29.97 / 8 / (1920 * 1080),
    "ProRes 4444 XQ": 500e6 / 29.97 / 8 / (1920 * 1080),
}

FRAME_RATES = [24, 25, 30, 50, 60]


def frame_bytes(codec: str, w: int, h: int) -> float:
    return CODECS[codec] * w * h


def max_fps(mbps: float, codec: str, w: int, h: int) -> float:
    if mbps <= 0:
        return 0.0
    return mbps * 1e6 / frame_bytes(codec, w, h)
