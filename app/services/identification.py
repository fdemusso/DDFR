import logging

from config import api_settings
from services.container import get_engine
from utils import img

logger = logging.getLogger(__name__)


def identify_bytes(data: bytes) -> dict | None:
    """Detect and identify every face in an encoded image.

    Args:
        data (bytes): Encoded image (JPEG, PNG, HEIC...).

    Returns:
        dict | None: ``{"status": "ok", "faces": [...]}`` where each face has the
            bounding box (``top/right/bottom/left`` in pixels), ``score`` and, when
            recognised, the person's ``person_id``, ``name``, ``surname``, ``age``,
            ``relationship`` and ``role``; unknown faces get ``name="Unknown"``.
            None if the bytes are not a decodable image.

    """
    frame = img.decode_image(data)
    if frame is None:
        return None

    engine = get_engine()
    faces = engine.analyze_frame(frame)
    if not faces:
        return {"status": "ok", "faces": []}

    matches = engine.identify([f.embedding for f in faces], threshold=api_settings.tollerance)
    height, width = frame.shape[:2]

    result = []
    for (person, score), face in zip(matches, faces):
        x1, y1, x2, y2 = (int(v) for v in face.bbox)
        left = max(0, min(x1, width - 1))
        top = max(0, min(y1, height - 1))
        right = max(left + 1, min(x2, width))
        bottom = max(top + 1, min(y2, height))

        entry = {
            "id": f"{top}_{left}",
            "top": top,
            "right": right,
            "bottom": bottom,
            "left": left,
            "score": round(score, 4),
        }
        if person is not None:
            entry.update(
                person_id=str(person.id),
                name=person.name,
                surname=person.surname,
                age=person.age,
                relationship=person.relationship.value,
                role=person.role.value,
            )
        else:
            entry.update(
                person_id=None, name="Unknown", surname=None, age=0, relationship=None, role=None
            )
        result.append(entry)

    return {"status": "ok", "faces": result}
