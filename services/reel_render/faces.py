"""Face finding for the renderer: OpenCV's YuNet detector, which catches small and turned faces (a driver
behind a windshield, a face in a mirror) that the old frontal Haar cascade missed. The model file is baked
into the image by the Dockerfile; without it (a dev machine) we fall back to the Haar cascade."""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(os.environ.get("YUNET_MODEL", Path(__file__).resolve().parent / "face_detection_yunet_2023mar.onnx"))
MIN_SCORE = 0.6


def find_faces(img: np.ndarray) -> list[tuple[int, int, int, int]]:
    """(x, y, w, h) of every face in a BGR image, in that image's pixels."""
    h, w = img.shape[:2]
    if MODEL.is_file():
        det = cv2.FaceDetectorYN.create(str(MODEL), "", (w, h), MIN_SCORE)
        _, faces = det.detect(img)
        return [tuple(int(v) for v in f[:4]) for f in faces] if faces is not None else []
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    return [tuple(int(v) for v in f) for f in
            cascade.detectMultiScale(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 1.1, 6, minSize=(40, 40))]


def crop_on_faces(path: Path, aspect: float) -> bool:
    """Crop the image file in place to `aspect` (width / height), centred on its faces, so the renderer's
    cover-fit keeps the people in frame instead of always keeping the middle. A crop only (uniform scale);
    nothing is changed when the image already has that shape or has no face. True when it was cropped."""
    img = cv2.imread(str(path))
    if img is None:
        return False
    h, w = img.shape[:2]
    cw, ch = (round(h * aspect), h) if w / h > aspect else (w, round(w / aspect))
    if w - cw < 2 and h - ch < 2:
        return False
    small = 640 / max(w, h)
    faces = find_faces(cv2.resize(img, (round(w * small), round(h * small)))) if small < 1 else find_faces(img)
    if not faces:
        return False
    k = 1 / small if small < 1 else 1
    left = min(f[0] for f in faces) * k
    right = max(f[0] + f[2] for f in faces) * k
    top = min(f[1] for f in faces) * k
    bottom = max(f[1] + f[3] for f in faces) * k
    x = int(min(max((left + right) / 2 - cw / 2, 0), w - cw))
    y = int(min(max((top + bottom) / 2 - ch / 2, 0), h - ch))
    cv2.imwrite(str(path), img[y:y + ch, x:x + cw])
    return True
