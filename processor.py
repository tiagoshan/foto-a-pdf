"""
Document image processor: auto-crop, enhance, and prepare for PDF/SVG export.
"""
import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter
import io


def order_points(pts):
    """Order 4 points: top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def four_point_transform(image, pts):
    """Apply perspective transform to get a top-down view of the document."""
    rect = order_points(pts)
    (tl, tr, br, bl) = rect

    width_a = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
    width_b = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
    max_width = max(int(width_a), int(width_b))

    height_a = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
    height_b = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
    max_height = max(int(height_a), int(height_b))

    dst = np.array([
        [0, 0],
        [max_width - 1, 0],
        [max_width - 1, max_height - 1],
        [0, max_height - 1]
    ], dtype="float32")

    M = cv2.getPerspectiveTransform(rect, dst)
    warped = cv2.warpPerspective(image, M, (max_width, max_height))
    return warped


def detect_document_corners(image_np):
    """
    Detect the 4 corners of a document in the image.
    Returns the corner points or None if not found.
    """
    orig = image_np.copy()
    # Downscale for faster processing
    ratio = image_np.shape[0] / 500.0
    small = cv2.resize(image_np, (int(image_np.shape[1] / ratio), 500))

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(gray, 75, 200)

    # Dilate edges to close gaps
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    edged = cv2.dilate(edged, kernel, iterations=1)

    contours, _ = cv2.findContours(edged.copy(), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:10]

    screen_cnt = None
    for c in contours:
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.02 * peri, True)
        if len(approx) == 4:
            screen_cnt = approx
            break

    if screen_cnt is None:
        return None

    # Scale corners back to original size
    return screen_cnt.reshape(4, 2) * ratio


def auto_crop(pil_image):
    """
    Auto-detect document edges and apply perspective correction.
    Returns (cropped_pil_image, corners_found: bool)
    """
    image_np = np.array(pil_image.convert("RGB"))
    image_cv = cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)

    corners = detect_document_corners(image_cv)

    if corners is not None:
        warped = four_point_transform(image_cv, corners)
        result_rgb = cv2.cvtColor(warped, cv2.COLOR_BGR2RGB)
        return Image.fromarray(result_rgb), True
    else:
        # Fallback: simple border crop (remove 2% from each side)
        w, h = pil_image.size
        margin_x = int(w * 0.02)
        margin_y = int(h * 0.02)
        cropped = pil_image.crop((margin_x, margin_y, w - margin_x, h - margin_y))
        return cropped, False


def enhance_image(pil_image, brightness=1.0, contrast=1.2, sharpen=True, mode="color"):
    """
    Enhance image for better document readability.
    mode: 'color' | 'grayscale' | 'bw' (black & white threshold)
    """
    img = pil_image.copy()

    if mode == "grayscale":
        img = img.convert("L").convert("RGB")
    elif mode == "bw":
        img = img.convert("L")
        img = img.point(lambda x: 0 if x < 128 else 255, "1").convert("RGB")

    if brightness != 1.0:
        img = ImageEnhance.Brightness(img).enhance(brightness)
    if contrast != 1.0:
        img = ImageEnhance.Contrast(img).enhance(contrast)
    if sharpen:
        img = img.filter(ImageFilter.SHARPEN)

    return img


def get_preview_corners(pil_image, preview_size=(400, 400)):
    """
    Return the detected corner points scaled to a preview size,
    for drawing the crop overlay on screen.
    Returns (scaled_corners, scale_x, scale_y) or (None, sx, sy).
    """
    image_np = np.array(pil_image.convert("RGB"))
    image_cv = cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)
    corners = detect_document_corners(image_cv)

    orig_w, orig_h = pil_image.size
    sx = preview_size[0] / orig_w
    sy = preview_size[1] / orig_h

    if corners is not None:
        scaled = corners.copy()
        scaled[:, 0] *= sx
        scaled[:, 1] *= sy
        return scaled, sx, sy

    return None, sx, sy
