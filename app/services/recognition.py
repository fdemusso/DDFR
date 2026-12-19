import logging
import threading
from typing import NamedTuple, Optional

import numpy as np
import onnxruntime as ort
from insightface.app import FaceAnalysis

import utils.img as img
from models.person import Person

MODEL = "buffalo_l"
DETECTION_SIZE = 640

logger = logging.getLogger(__name__)

try:
    import faiss
except ImportError:  # numpy fallback in identify()
    faiss = None


class _Index(NamedTuple):
    """Immutable snapshot of the searchable gallery (swapped atomically on reload)."""

    matrix: Optional[np.ndarray]
    people: list
    faiss_index: object


class FaceEngine:
    """Face detection, embedding extraction and identification.

    Wraps InsightFace (``buffalo_l``) and an in-memory FAISS inner-product index
    over L2-normalised embeddings, i.e. cosine similarity. The gallery can be
    rebuilt at any time with :meth:`reload` without reloading the model.

    Attributes:
        app (FaceAnalysis): InsightFace model.
        using_cuda (bool): True when the CUDA execution provider is active.

    """

    def __init__(self, people: list[Person]):
        """Load the model and build the initial gallery from ``people``."""
        self._lock = threading.Lock()
        self._state = _Index(None, [], None)
        self.using_cuda = False
        self.app = self._load_model()
        self.reload(people)

    @property
    def feature_matrix(self) -> Optional[np.ndarray]:
        """Normalised embedding matrix of the current gallery (None if empty)."""
        return self._state.matrix

    @property
    def embeddings_count(self) -> int:
        """Number of embeddings in the current gallery."""
        return 0 if self._state.matrix is None else int(self._state.matrix.shape[0])

    def _load_model(self) -> FaceAnalysis:
        """Load InsightFace with the best available ONNX execution provider.

        Raises:
            RuntimeError: If the model cannot be loaded.

        """
        available = ort.get_available_providers()
        providers = []
        for name in ("CUDAExecutionProvider", "CoreMLExecutionProvider", "DmlExecutionProvider"):
            if name in available:
                providers.append(name)
                self.using_cuda = name == "CUDAExecutionProvider"
                break
        providers.append("CPUExecutionProvider")

        try:
            model = FaceAnalysis(name=MODEL, providers=providers)
            model.prepare(ctx_id=0, det_size=(DETECTION_SIZE, DETECTION_SIZE))
        except Exception as e:
            raise RuntimeError(f"Impossibile avviare il modello {MODEL}: {e}") from e
        logger.info(f"Modello {MODEL} caricato con providers {providers}")
        return model

    def _build_faiss(self, matrix: np.ndarray):
        """Create a FAISS inner-product index (GPU when possible, else CPU)."""
        if faiss is None:
            return None
        index = faiss.IndexFlatIP(matrix.shape[1])
        index.add(matrix.astype(np.float32))
        if self.using_cuda and hasattr(faiss, "StandardGpuResources"):
            try:
                self._gpu_resources = faiss.StandardGpuResources()
                return faiss.index_cpu_to_gpu(self._gpu_resources, 0, index)
            except Exception as e:
                logger.warning(f"FAISS GPU non disponibile, uso CPU: {e}")
        return index

    def reload(self, people: list[Person]) -> None:
        """Rebuild the gallery from ``people`` and swap it in atomically.

        Embeddings with the wrong dimension or NaN/Inf values are skipped.

        """
        vectors, owners = [], []
        dim = None
        for person in people:
            for key, vector in (person.encoding or {}).items():
                try:
                    vec = np.asarray(vector, dtype=np.float32).flatten()
                except (TypeError, ValueError):
                    logger.error(f"Embedding illeggibile per {person.id} ({key})")
                    continue
                if vec.size == 0 or not np.all(np.isfinite(vec)):
                    logger.error(f"Embedding non valido per {person.id} ({key})")
                    continue
                if dim is None:
                    dim = vec.size
                elif vec.size != dim:
                    logger.error(f"Embedding con dimensione errata per {person.id} ({key})")
                    continue
                vectors.append(vec)
                owners.append(person)

        if not vectors:
            self._state = _Index(None, [], None)
            logger.warning("Galleria vuota: nessun embedding nel database.")
            return

        matrix = np.vstack(vectors)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        matrix = matrix / norms
        self._state = _Index(matrix, owners, self._build_faiss(matrix))
        logger.info(f"Galleria caricata: {len(owners)} embeddings")

    def analyze_frame(self, frame_bgr: np.ndarray | None) -> list:
        """Detect faces in a BGR frame and compute their embeddings.

        Returns:
            list: InsightFace ``Face`` objects (empty if frame is None or no face).

        """
        if frame_bgr is None:
            return []
        with self._lock:
            return self.app.get(frame_bgr)

    def analyze_bytes(self, data: bytes) -> dict | None:
        """Extract the embedding of the largest face in an encoded image.

        Args:
            data (bytes): Encoded image (JPEG, PNG, HEIC...).

        Returns:
            dict | None: ``{pixel_hash: embedding_list}`` or None when the image
                is invalid or contains no face.

        """
        frame = img.decode_image(data)
        if frame is None:
            return None
        faces = self.analyze_frame(frame)
        if not faces:
            return None
        main = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        return {img.hash_frame(frame): main.embedding.tolist()}

    def identify(
        self, embeddings: np.ndarray | list[np.ndarray], threshold: float
    ) -> list[tuple[Optional[Person], float]]:
        """Match embeddings against the gallery by cosine similarity.

        Args:
            embeddings: One embedding or a list/matrix of embeddings.
            threshold (float): Minimum cosine similarity (0-1) to accept a match.

        Returns:
            list[tuple[Optional[Person], float]]: ``(person, score)`` per input;
                ``person`` is None when the best score is not above ``threshold``.

        """
        query = np.atleast_2d(np.asarray(embeddings, dtype=np.float32))
        state = self._state  # snapshot: a concurrent reload() cannot desync it
        if state.matrix is None:
            return [(None, 0.0)] * len(query)

        norms = np.linalg.norm(query, axis=1, keepdims=True)
        norms[norms == 0] = 1e-10
        query = query / norms

        if state.faiss_index is not None:
            scores, indices = state.faiss_index.search(query, 1)
            best_scores, best_idx = scores.flatten(), indices.flatten()
        else:
            sims = query @ state.matrix.T
            best_idx, best_scores = sims.argmax(axis=1), sims.max(axis=1)

        results = []
        for idx, score in zip(best_idx, best_scores):
            idx, score = int(idx), float(score)
            if score > threshold and 0 <= idx < len(state.people):
                results.append((state.people[idx], score))
            else:
                results.append((None, score))
        return results
