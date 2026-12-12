from io import BytesIO

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000


def normalize_photo(upload: UploadFile) -> bytes:
    if upload.size is not None and upload.size > MAX_BYTES:
        raise HTTPException(413, "Photo must be 5 MB or smaller")
    raw = upload.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Photo must be 5 MB or smaller")
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
            if source.width * source.height > MAX_PIXELS:
                raise HTTPException(413, "Photo dimensions are too large")
            if getattr(source, "is_animated", False):
                raise HTTPException(415, "Upload a still JPEG, PNG, or WebP photo")
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((1600, 1600))
            image.info.clear()
            output = BytesIO()
            image.save(output, format="JPEG", quality=85)
            return output.getvalue()
    except Image.DecompressionBombError:
        raise HTTPException(413, "Photo dimensions are too large") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise HTTPException(415, "Upload a valid JPEG, PNG, or WebP photo") from None
