"""
PDF creation from a list of PIL images.
"""
import io
import img2pdf
from PIL import Image


def images_to_pdf(pil_images, output_path, dpi=150):
    """
    Convert a list of PIL Images to a single PDF file.
    dpi: resolution hint for page sizing (img2pdf respects embedded DPI).
    """
    jpeg_bytes_list = []

    for img in pil_images:
        # Convert to RGB (PDF doesn't support RGBA or palette modes directly)
        if img.mode != "RGB":
            img = img.convert("RGB")

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92, dpi=(dpi, dpi))
        jpeg_bytes_list.append(buf.getvalue())

    with open(output_path, "wb") as f:
        f.write(img2pdf.convert(jpeg_bytes_list))


def image_to_pdf(pil_image, output_path, dpi=150):
    """Convenience wrapper for a single image."""
    images_to_pdf([pil_image], output_path, dpi=dpi)
