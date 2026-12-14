"""OpenCV AI Face Detection, Recognition (LBPH), and Attention Analysis."""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from backend.database import DATA_DIR, list_students

DATASET_DIR = DATA_DIR / "dataset"
MODEL_PATH = DATA_DIR / "trainer.yml"
FACE_SIZE = (200, 200)
LBPH_DISTANCE_THRESHOLD = 75.0  # Lower LBPH distance = closer match


def _load_cascade(filename: str) -> cv2.CascadeClassifier:
    path = Path(cv2.data.haarcascades) / filename
    cascade = cv2.CascadeClassifier(str(path))
    if cascade.empty():
        raise RuntimeError(f"Failed to load Haar cascade: {path}")
    return cascade


FACE_CASCADE = _load_cascade("haarcascade_frontalface_default.xml")
try:
    EYE_CASCADE = _load_cascade("haarcascade_eye_tree_eyeglasses.xml")
except RuntimeError:
    EYE_CASCADE = _load_cascade("haarcascade_eye.xml")


def decode_base64_image(data_url: str) -> np.ndarray:
    """Decode a base64 data URL (or raw base64) into an OpenCV BGR image."""
    if "," in data_url:
        _, encoded = data_url.split(",", 1)
    else:
        encoded = data_url

    img_bytes = base64.b64decode(encoded)
    pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    rgb = np.array(pil_img)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _preprocess_face(gray: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    x, y, w, h = box
    roi = gray[y : y + h, x : x + w]
    resized = cv2.resize(roi, FACE_SIZE)
    return cv2.equalizeHist(resized)


def _detect_largest_face(gray: np.ndarray) -> tuple[int, int, int, int] | None:
    faces = FACE_CASCADE.detectMultiScale(
        gray, scaleFactor=1.15, minNeighbors=5, minSize=(70, 70)
    )
    if len(faces) == 0:
        return None
    largest = max(faces, key=lambda f: int(f[2]) * int(f[3]))
    return int(largest[0]), int(largest[1]), int(largest[2]), int(largest[3])


def save_face_samples(student_id: int, images_b64: list[str]) -> tuple[int, int]:
    """Extract and save preprocessed face samples for a student.

    Returns (saved_in_this_batch, total_samples_for_student).
    """
    student_dir = DATASET_DIR / str(student_id)
    student_dir.mkdir(parents=True, exist_ok=True)

    existing_files = sorted(student_dir.glob("sample_*.jpg"))
    next_index = len(existing_files) + 1
    saved = 0

    for img_b64 in images_b64:
        try:
            bgr = decode_base64_image(img_b64)
        except Exception:
            continue

        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        box = _detect_largest_face(gray)
        if box is None:
            continue

        face_img = _preprocess_face(gray, box)
        out_path = student_dir / f"sample_{next_index:03d}.jpg"
        cv2.imwrite(str(out_path), face_img)
        next_index += 1
        saved += 1

    total = len(list(student_dir.glob("sample_*.jpg")))
    return saved, total


def delete_student_samples(student_id: int) -> None:
    """Remove all stored face samples for a student."""
    student_dir = DATASET_DIR / str(student_id)
    if student_dir.exists():
        for file in student_dir.glob("*"):
            file.unlink(missing_ok=True)
        student_dir.rmdir()


def train_model() -> dict[str, Any]:
    """Train the LBPH face recognizer on all stored student datasets."""
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    faces: list[np.ndarray] = []
    labels: list[int] = []
    trained_students: set[int] = set()

    for student_dir in sorted(DATASET_DIR.iterdir()):
        if not student_dir.is_dir():
            continue
        try:
            label = int(student_dir.name)
        except ValueError:
            continue

        for img_path in sorted(student_dir.glob("*.jpg")):
            img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            if img.shape != FACE_SIZE:
                img = cv2.resize(img, FACE_SIZE)
            faces.append(img)
            labels.append(label)
            trained_students.add(label)

    if not faces:
        if MODEL_PATH.exists():
            MODEL_PATH.unlink()
        return {
            "trained": False,
            "students_count": 0,
            "samples_count": 0,
            "message": "No face samples found. Enroll at least one student first.",
        }

    recognizer = cv2.face.LBPHFaceRecognizer_create(
        radius=1, neighbors=8, grid_x=8, grid_y=8
    )
    recognizer.train(faces, np.array(labels, dtype=np.int32))
    recognizer.write(str(MODEL_PATH))

    return {
        "trained": True,
        "students_count": len(trained_students),
        "samples_count": len(faces),
        "message": f"Model trained on {len(faces)} samples across {len(trained_students)} student(s).",
    }


def _load_recognizer() -> Any | None:
    if not MODEL_PATH.exists():
        return None
    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(str(MODEL_PATH))
    return recognizer


def _distance_to_confidence(distance: float) -> float:
    score = (1.0 - (distance / 120.0)) * 100.0
    return round(max(0.0, min(100.0, score)), 1)


def _check_attention(gray: np.ndarray, box: tuple[int, int, int, int]) -> bool:
    """Estimate attention/liveness by checking for open eyes in upper face ROI."""
    x, y, w, h = box
    upper_face = gray[y : y + int(h * 0.6), x : x + w]
    eyes = EYE_CASCADE.detectMultiScale(
        upper_face, scaleFactor=1.1, minNeighbors=4, minSize=(18, 18)
    )
    return len(eyes) >= 1


def analyze_frame(image_b64: str) -> dict[str, Any]:
    """Detect faces, recognize enrolled students, and check eye attention."""
    bgr = decode_base64_image(image_b64)
    img_h, img_w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    faces = FACE_CASCADE.detectMultiScale(
        gray, scaleFactor=1.15, minNeighbors=5, minSize=(70, 70)
    )

    recognizer = _load_recognizer()
    students_map = {s["id"]: s for s in list_students()}
    detections: list[dict[str, Any]] = []

    for (x, y, w, h) in faces:
        box = (int(x), int(y), int(w), int(h))
        attentive = _check_attention(gray, box)

        recognized = False
        student_id: int | None = None
        name = "Unknown"
        roll_no = "-"
        confidence = 0.0
        distance = 999.0

        if recognizer is not None:
            face_roi = _preprocess_face(gray, box)
            pred_label, pred_dist = recognizer.predict(face_roi)
            distance = round(float(pred_dist), 2)
            confidence = _distance_to_confidence(distance)

            if distance <= LBPH_DISTANCE_THRESHOLD and pred_label in students_map:
                recognized = True
                student_id = int(pred_label)
                name = students_map[student_id]["name"]
                roll_no = students_map[student_id]["roll_no"]

        detections.append(
            {
                "box": {"x": box[0], "y": box[1], "w": box[2], "h": box[3]},
                "recognized": recognized,
                "student_id": student_id,
                "name": name,
                "roll_no": roll_no,
                "attentive": attentive,
                "confidence": confidence,
                "distance": distance,
            }
        )

    return {
        "frame_width": img_w,
        "frame_height": img_h,
        "model_ready": recognizer is not None,
        "detections": detections,
    }
