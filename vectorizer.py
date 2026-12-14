"""
Image vectorization: convert raster images to SVG using vtracer.
"""
import vtracer
import io
import tempfile
import os
from PIL import Image


def image_to_svg(pil_image, output_path,
                 colormode="color",      # 'color' | 'binary'
                 hierarchical="stacked", # 'stacked' | 'cutout'
                 mode="spline",          # 'spline' | 'polygon' | 'none'
                 filter_speckle=4,
                 color_precision=6,
                 layer_difference=16,
                 corner_threshold=60,
                 length_threshold=4.0,
                 max_iterations=10,
                 splice_threshold=45,
                 path_precision=3):
    """
    Convert a PIL Image to an SVG file using vtracer.
    """
    # vtracer works with file paths, so use a temp PNG
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        img = pil_image.copy()
        if img.mode != "RGB":
            img = img.convert("RGB")
        img.save(tmp_path, format="PNG")

        vtracer.convert_image_to_svg_py(
            tmp_path,
            output_path,
            colormode=colormode,
            hierarchical=hierarchical,
            mode=mode,
            filter_speckle=filter_speckle,
            color_precision=color_precision,
            layer_difference=layer_difference,
            corner_threshold=corner_threshold,
            length_threshold=length_threshold,
            max_iterations=max_iterations,
            splice_threshold=splice_threshold,
            path_precision=path_precision,
        )
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


def svg_settings_presets():
    """Return named presets for common vectorization use cases."""
    return {
        "Documento (B&N)": dict(colormode="binary", filter_speckle=8, mode="spline"),
        "Foto a color": dict(colormode="color", color_precision=8, layer_difference=12),
        "Dibujo / boceto": dict(colormode="binary", filter_speckle=3, mode="spline", corner_threshold=40),
        "Logo / ilustración": dict(colormode="color", color_precision=10, layer_difference=8),
    }
