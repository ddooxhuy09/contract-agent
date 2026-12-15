"""Conservative limits for local OCR chat attachments (no vision model required)."""

MAX_IMAGES = 4
MAX_IMAGE_BYTES = 2 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000
IMAGE_TYPES = {"image/png": ".png", "image/jpeg": ".jpg"}


def image_limits():
    return dict(max_count=MAX_IMAGES, max_bytes=MAX_IMAGE_BYTES,
                mime_types=list(IMAGE_TYPES), mode="local_ocr")
