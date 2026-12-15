"""Decode and OCR every attachment locally, never send raw personal images to an LLM."""

import base64
import binascii
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from app.document.parser import parse_image
from app.domain.chat_images import IMAGE_TYPES, MAX_IMAGE_BYTES, MAX_IMAGE_PIXELS, MAX_IMAGES
from app.domain.errors import ValidationError


class LocalChatImages:
    def read(self, images):
        if len(images) > MAX_IMAGES:
            raise ValidationError(f"Chỉ được gửi tối đa {MAX_IMAGES} ảnh mỗi tin nhắn.")
        result = []
        for image in images:
            name = str(image.get("name") or "Ảnh")[:200]
            url = image.get("data_url", "")
            header, _, payload = url.partition(",")
            mime = header.removeprefix("data:").removesuffix(";base64")
            if mime not in IMAGE_TYPES or header != f"data:{mime};base64":
                raise ValidationError("Chỉ nhận ảnh PNG hoặc JPEG.")
            if len(payload) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
                raise ValidationError("Mỗi ảnh tối đa 2 MB.")
            try:
                raw = base64.b64decode(payload, validate=True)
                if not raw or len(raw) > MAX_IMAGE_BYTES:
                    raise ValueError("size")
                with Image.open(BytesIO(raw)) as decoded:
                    if decoded.format != {"image/png": "PNG", "image/jpeg": "JPEG"}[mime]:
                        raise ValueError("format")
                    if decoded.width * decoded.height > MAX_IMAGE_PIXELS:
                        raise ValueError("pixels")
                    decoded.verify()
            except (ValueError, OSError, binascii.Error, Image.DecompressionBombError) as exc:
                raise ValidationError("Ảnh không hợp lệ, quá 2 MB hoặc quá 12 triệu điểm ảnh.") from exc
            try:
                with TemporaryDirectory(prefix="contractlens-chat-") as folder:
                    path = Path(folder) / ("image" + IMAGE_TYPES[mime])
                    path.write_bytes(raw)
                    text = parse_image(str(path))
            except Exception as exc:
                raise ValidationError(f"Không đọc được chữ trong ảnh “{name}”. Hãy dùng ảnh rõ hơn; máy chủ cần Tesseract tiếng Việt.") from exc
            result.append(dict(name=name, data_url=url, text=text))
        return result
