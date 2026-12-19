import hashlib
import logging
from io import BytesIO

import numpy as np
import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError

pillow_heif.register_heif_opener()

logger = logging.getLogger(__name__)


def decode_image(data: bytes) -> np.ndarray | None:
    """Decode image bytes (JPEG, PNG, BMP, TIFF, GIF, HEIC...) into a BGR array.

    Applies the EXIF orientation so phone photos are not rotated. Nothing is
    written to disk.

    Args:
        data (bytes): Raw encoded image.

    Returns:
        np.ndarray | None: HxWx3 uint8 array in BGR order, or None if the bytes
            are not a decodable image.

    """
    try:
        with Image.open(BytesIO(data)) as pic:
            pic = ImageOps.exif_transpose(pic).convert("RGB")
            return np.ascontiguousarray(np.asarray(pic)[:, :, ::-1])
    except (UnidentifiedImageError, OSError, ValueError) as e:
        logger.warning(f"Immagine non decodificabile: {e}")
        return None


def hash_frame(frame: np.ndarray) -> str:
    """Return the MD5 hex digest of the decoded pixels (used as embedding key)."""
    return hashlib.md5(frame.tobytes()).hexdigest()
