"""
fotoaPDF — Lightweight desktop document scanner
Converts photos of document sheets to PDF or SVG (vectorized).
"""
import sys
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
import customtkinter as ctk
import numpy as np

from processor import four_point_transform, order_points, enhance_image
from pdf_maker import images_to_pdf
from vectorizer import image_to_svg, svg_settings_presets

# ── App theme ──────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

ACCENT        = "#2D7DD2"
HANDLE_RADIUS = 9          # px radius of corner handles on canvas
HANDLE_COLOR  = "#FFD600"  # yellow handles
LINE_COLOR    = "#FFD600"
HANDLE_HOVER  = "#FF6B35"  # orange when hovered
SNAP_DIST     = 20         # px — max distance to "grab" a handle
THUMB_SIZE    = (120, 160)
SUPPORTED_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp")


# ── Helpers ────────────────────────────────────────────────────────────────────

def pil_to_ctk(pil_img, size):
    pil_img = pil_img.copy()
    pil_img.thumbnail(size, Image.LANCZOS)
    return ImageTk.PhotoImage(pil_img)


def run_in_thread(fn, *args, **kwargs):
    t = threading.Thread(target=fn, args=args, kwargs=kwargs, daemon=True)
    t.start()
    return t


# ── Main application ───────────────────────────────────────────────────────────

class FotoaPDF(ctk.CTk):

    def __init__(self):
        super().__init__()
        self.title("fotoaPDF")
        self.geometry("1160x740")
        self.minsize(960, 620)

        # ── per-image state ──────────────────────────────────────────────────
        # original PIL images (never modified)
        self.original_images: list[Image.Image] = []
        # processed PIL images (enhance applied, crop applied → exported)
        self.processed_images: list[Image.Image] = []
        self.file_paths: list[str] = []
        self.selected_index: int = -1

        # corners[i] = np.array([[x0,y0],[x1,y1],[x2,y2],[x3,y3]], float32)
        # in ORIGINAL image pixel coordinates (TL, TR, BR, BL order)
        # None means "use full image corners"
        self.corners: list = []

        # crop_applied[i] = True means perspective transform has been applied
        self.crop_applied: list[bool] = []

        # ── canvas drag state ────────────────────────────────────────────────
        self._drag_handle: int = -1       # index 0-3 of handle being dragged
        self._display: tuple = None       # (off_x, off_y, disp_w, disp_h)
        self._preview_photo = None        # keep ImageTk reference alive
        self._thumb_refs = []

        self._build_ui()
        self._bind_drop()

    # ── UI construction ────────────────────────────────────────────────────────

    def _build_ui(self):
        self.columnconfigure(0, weight=0)   # sidebar
        self.columnconfigure(1, weight=1)   # canvas
        self.columnconfigure(2, weight=0)   # controls
        self.rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_canvas_area()
        self._build_controls()
        self._build_statusbar()

    # ── Sidebar ────────────────────────────────────────────────────────────────

    def _build_sidebar(self):
        frame = ctk.CTkFrame(self, width=160, corner_radius=0)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_propagate(False)

        ctk.CTkLabel(frame, text="Páginas",
                     font=ctk.CTkFont(size=13, weight="bold")).pack(pady=(12, 6))

        self.thumb_scroll = ctk.CTkScrollableFrame(frame, width=148, label_text="")
        self.thumb_scroll.pack(fill="both", expand=True, padx=4)

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.pack(fill="x", padx=6, pady=8)

        ctk.CTkButton(btn_frame, text="+ Agregar",
                      command=self._add_images, height=32).pack(fill="x", pady=2)
        ctk.CTkButton(btn_frame, text="Eliminar",
                      command=self._remove_selected,
                      fg_color="#C0392B", hover_color="#96281B", height=28).pack(fill="x", pady=2)
        ctk.CTkButton(btn_frame, text="Limpiar todo",
                      command=self._clear_all,
                      fg_color="transparent", border_width=1, height=28,
                      text_color=("gray60", "gray40")).pack(fill="x", pady=2)

    # ── Canvas area ────────────────────────────────────────────────────────────

    def _build_canvas_area(self):
        outer = ctk.CTkFrame(self, corner_radius=8)
        outer.grid(row=0, column=1, sticky="nsew", padx=8, pady=8)
        outer.rowconfigure(1, weight=1)
        outer.columnconfigure(0, weight=1)

        # Toolbar above canvas
        toolbar = ctk.CTkFrame(outer, fg_color="transparent", height=40)
        toolbar.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 0))

        self.crop_status_label = ctk.CTkLabel(
            toolbar, text="Arrastra las esquinas para definir el recorte",
            font=ctk.CTkFont(size=12), text_color=("gray50", "gray50"))
        self.crop_status_label.pack(side="left", padx=8)

        ctk.CTkButton(toolbar, text="Aplicar recorte", width=130, height=30,
                      fg_color=ACCENT, command=self._apply_crop).pack(side="right", padx=4)
        ctk.CTkButton(toolbar, text="Restablecer esquinas", width=150, height=30,
                      fg_color="transparent", border_width=1, command=self._reset_corners).pack(side="right", padx=4)

        # Canvas
        self.canvas = tk.Canvas(outer, bg="#1a1a2e", highlightthickness=0, cursor="crosshair")
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.canvas.bind("<Configure>",       self._on_canvas_resize)
        self.canvas.bind("<ButtonPress-1>",   self._on_mouse_down)
        self.canvas.bind("<B1-Motion>",       self._on_mouse_move)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<Motion>",          self._on_mouse_hover)

        # Hint label (shown when no image loaded)
        self.drop_label = ctk.CTkLabel(
            outer,
            text="Arrastra imágenes aquí\no usa  + Agregar",
            font=ctk.CTkFont(size=16),
            text_color=("gray50", "gray40"))
        self.drop_label.place(relx=0.5, rely=0.5, anchor="center")

    # ── Controls panel ─────────────────────────────────────────────────────────

    def _build_controls(self):
        frame = ctk.CTkFrame(self, width=240, corner_radius=0)
        frame.grid(row=0, column=2, sticky="nsew")
        frame.grid_propagate(False)

        # Make it scrollable so nothing is hidden on small screens
        scroll = ctk.CTkScrollableFrame(frame, width=228, label_text="Ajustes",
                                        label_font=ctk.CTkFont(size=13, weight="bold"))
        scroll.pack(fill="both", expand=True)

        # ── Enhance ──
        enh_frame = ctk.CTkFrame(scroll)
        enh_frame.pack(fill="x", padx=6, pady=4)
        ctk.CTkLabel(enh_frame, text="Mejoras de imagen",
                     font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=8, pady=(8, 2))

        ctk.CTkLabel(enh_frame, text="Brillo").pack(anchor="w", padx=8)
        self.brightness_slider = ctk.CTkSlider(enh_frame, from_=0.5, to=2.0, number_of_steps=30,
                                               command=lambda _: self._reprocess_current())
        self.brightness_slider.set(1.0)
        self.brightness_slider.pack(fill="x", padx=8, pady=2)

        ctk.CTkLabel(enh_frame, text="Contraste").pack(anchor="w", padx=8)
        self.contrast_slider = ctk.CTkSlider(enh_frame, from_=0.5, to=2.5, number_of_steps=40,
                                             command=lambda _: self._reprocess_current())
        self.contrast_slider.set(1.2)
        self.contrast_slider.pack(fill="x", padx=8, pady=2)

        self.sharpen_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(enh_frame, text="Nitidez",
                        variable=self.sharpen_var,
                        command=self._reprocess_current).pack(anchor="w", padx=8, pady=4)

        ctk.CTkLabel(enh_frame, text="Modo de color").pack(anchor="w", padx=8)
        self.color_mode = ctk.CTkOptionMenu(
            enh_frame,
            values=["Color", "Escala de grises", "Blanco y negro"],
            command=lambda _: self._reprocess_current())
        self.color_mode.set("Color")
        self.color_mode.pack(fill="x", padx=8, pady=(2, 8))

        ctk.CTkButton(scroll, text="Aplicar mejoras a todas",
                      command=self._apply_enhance_all, height=30).pack(fill="x", padx=6, pady=4)

        # ── Export PDF ──
        pdf_frame = ctk.CTkFrame(scroll)
        pdf_frame.pack(fill="x", padx=6, pady=4)
        ctk.CTkLabel(pdf_frame, text="Exportar PDF",
                     font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=8, pady=(8, 2))

        ctk.CTkLabel(pdf_frame, text="DPI").pack(anchor="w", padx=8)
        self.dpi_var = ctk.CTkOptionMenu(pdf_frame, values=["72", "96", "150", "200", "300"])
        self.dpi_var.set("150")
        self.dpi_var.pack(fill="x", padx=8, pady=2)

        ctk.CTkButton(pdf_frame, text="Guardar PDF",
                      command=self._export_pdf, height=36,
                      fg_color=ACCENT).pack(fill="x", padx=8, pady=8)

        # ── Vectorize ──
        vec_frame = ctk.CTkFrame(scroll)
        vec_frame.pack(fill="x", padx=6, pady=4)
        ctk.CTkLabel(vec_frame, text="Vectorizar (SVG)",
                     font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=8, pady=(8, 2))

        presets = list(svg_settings_presets().keys())
        self.vec_preset = ctk.CTkOptionMenu(vec_frame, values=presets)
        self.vec_preset.set(presets[0])
        self.vec_preset.pack(fill="x", padx=8, pady=2)

        self.vec_scope = ctk.CTkOptionMenu(vec_frame, values=["Página actual", "Todas las páginas"])
        self.vec_scope.set("Página actual")
        self.vec_scope.pack(fill="x", padx=8, pady=2)

        ctk.CTkButton(vec_frame, text="Exportar SVG",
                      command=self._export_svg, height=36,
                      fg_color="#27AE60", hover_color="#1E8449").pack(fill="x", padx=8, pady=8)

    # ── Statusbar ──────────────────────────────────────────────────────────────

    def _build_statusbar(self):
        self.status_var = tk.StringVar(value="Listo. Agrega imágenes para comenzar.")
        bar = ctk.CTkLabel(self, textvariable=self.status_var,
                           anchor="w", font=ctk.CTkFont(size=11),
                           fg_color=("gray85", "gray20"), corner_radius=0, height=24)
        bar.grid(row=1, column=0, columnspan=3, sticky="ew")

    # ── Drag-and-drop (optional) ───────────────────────────────────────────────

    def _bind_drop(self):
        try:
            from tkinterdnd2 import DND_FILES
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            pass

    def _on_drop(self, event):
        paths = self.tk.splitlist(event.data)
        self._load_files([p for p in paths if p.lower().endswith(SUPPORTED_EXTS)])

    # ── Image loading ──────────────────────────────────────────────────────────

    def _add_images(self):
        paths = filedialog.askopenfilenames(
            title="Selecciona imágenes",
            filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.bmp *.tiff *.tif *.webp"),
                       ("Todos los archivos", "*.*")])
        if paths:
            self._load_files(list(paths))

    def _load_files(self, paths):
        self._set_status("Cargando imágenes…")
        run_in_thread(self._load_files_thread, paths)

    def _load_files_thread(self, paths):
        for path in paths:
            try:
                img = Image.open(path).convert("RGB")
                img.load()
                self.original_images.append(img)
                self.file_paths.append(path)
                self.corners.append(None)          # default corners
                self.crop_applied.append(False)
                processed = self._apply_enhance(img)
                self.processed_images.append(processed)
                self.after(0, self._refresh_thumbs)
            except Exception as e:
                self.after(0, lambda e=e: self._set_status(f"Error: {e}"))

        if self.original_images:
            idx = len(self.original_images) - 1
            self.after(0, lambda: self._select(idx))
        self.after(0, lambda: self._set_status(
            f"{len(self.original_images)} página(s) cargada(s). Ajusta las esquinas y aplica el recorte."))

    # ── Enhance (no crop) ──────────────────────────────────────────────────────

    def _apply_enhance(self, img: Image.Image) -> Image.Image:
        """Apply only brightness/contrast/sharpen/mode — no crop."""
        mode_map = {"Color": "color", "Escala de grises": "grayscale", "Blanco y negro": "bw"}
        return enhance_image(
            img,
            brightness=self.brightness_slider.get(),
            contrast=self.contrast_slider.get(),
            sharpen=self.sharpen_var.get(),
            mode=mode_map.get(self.color_mode.get(), "color"),
        )

    def _reprocess_current(self):
        idx = self.selected_index
        if idx < 0:
            return
        # Re-enhance from whatever is the current "base" for this image.
        # If crop has been applied, re-enhance the cropped version stored in processed_images.
        # We keep original_images untouched; re-apply crop then enhance.
        run_in_thread(self._reprocess_thread, idx)

    def _reprocess_thread(self, idx):
        self._set_status("Procesando…")
        base = self._get_cropped_base(idx)
        self.processed_images[idx] = self._apply_enhance(base)
        self.after(0, lambda: self._refresh_canvas())
        self.after(0, lambda: self._refresh_thumbs())
        self.after(0, lambda: self._set_status("Listo."))

    def _get_cropped_base(self, idx) -> Image.Image:
        """Return the perspective-corrected image (or original if not yet cropped)."""
        orig = self.original_images[idx]
        pts = self.corners[idx]
        if pts is None:
            return orig
        warped_np = four_point_transform(
            __import__('cv2').cvtColor(__import__('numpy').array(orig), __import__('cv2').COLOR_RGB2BGR),
            pts)
        import cv2
        return Image.fromarray(cv2.cvtColor(warped_np, cv2.COLOR_BGR2RGB))

    def _apply_enhance_all(self):
        if not self.original_images:
            return
        self._set_status("Aplicando mejoras a todas las páginas…")
        run_in_thread(self._apply_enhance_all_thread)

    def _apply_enhance_all_thread(self):
        for i in range(len(self.original_images)):
            base = self._get_cropped_base(i)
            self.processed_images[i] = self._apply_enhance(base)
            self.after(0, self._refresh_thumbs)
        if self.selected_index >= 0:
            self.after(0, self._refresh_canvas)
        self.after(0, lambda: self._set_status("Mejoras aplicadas a todas las páginas."))

    # ── Manual crop logic ──────────────────────────────────────────────────────

    def _default_corners(self, idx) -> np.ndarray:
        """Full-image corners with a small inset so handles are visible."""
        w, h = self.original_images[idx].size
        pad = 0
        return np.array([
            [pad,     pad],
            [w - pad, pad],
            [w - pad, h - pad],
            [pad,     h - pad],
        ], dtype="float32")

    def _get_corners(self, idx) -> np.ndarray:
        if self.corners[idx] is None:
            return self._default_corners(idx)
        return self.corners[idx]

    def _reset_corners(self):
        idx = self.selected_index
        if idx < 0:
            return
        self.corners[idx] = None
        self.crop_applied[idx] = False
        # Restore processed_images to un-cropped enhanced version
        self.processed_images[idx] = self._apply_enhance(self.original_images[idx])
        self._refresh_canvas()
        self._refresh_thumbs()
        self._set_status("Esquinas restablecidas.")

    def _apply_crop(self):
        idx = self.selected_index
        if idx < 0:
            return
        self._set_status("Aplicando recorte…")
        run_in_thread(self._apply_crop_thread, idx)

    def _apply_crop_thread(self, idx):
        import cv2
        orig = self.original_images[idx]
        pts = self._get_corners(idx)
        image_cv = cv2.cvtColor(np.array(orig), cv2.COLOR_RGB2BGR)
        warped = four_point_transform(image_cv, pts)
        warped_pil = Image.fromarray(cv2.cvtColor(warped, cv2.COLOR_BGR2RGB))

        # Store the crop so corners stay meaningful, but mark as applied
        self.corners[idx] = pts
        self.crop_applied[idx] = True
        self.processed_images[idx] = self._apply_enhance(warped_pil)

        self.after(0, self._refresh_canvas)
        self.after(0, self._refresh_thumbs)
        self.after(0, lambda: self._set_status(
            "Recorte aplicado. El resultado aparece en la miniatura."))

    # ── Canvas coordinate helpers ──────────────────────────────────────────────

    def _compute_display(self, orig_w, orig_h) -> tuple:
        """Compute (off_x, off_y, disp_w, disp_h) to fit image centered in canvas."""
        cw = max(self.canvas.winfo_width(), 1)
        ch = max(self.canvas.winfo_height(), 1)
        scale = min((cw - 20) / orig_w, (ch - 20) / orig_h)
        disp_w = int(orig_w * scale)
        disp_h = int(orig_h * scale)
        off_x = (cw - disp_w) // 2
        off_y = (ch - disp_h) // 2
        return off_x, off_y, disp_w, disp_h

    def _orig_to_canvas(self, pt, display) -> tuple:
        off_x, off_y, disp_w, disp_h = display
        idx = self.selected_index
        orig_w, orig_h = self.original_images[idx].size
        cx = off_x + pt[0] * disp_w / orig_w
        cy = off_y + pt[1] * disp_h / orig_h
        return cx, cy

    def _canvas_to_orig(self, cx, cy, display) -> tuple:
        off_x, off_y, disp_w, disp_h = display
        idx = self.selected_index
        orig_w, orig_h = self.original_images[idx].size
        x = (cx - off_x) * orig_w / disp_w
        y = (cy - off_y) * orig_h / disp_h
        x = max(0, min(orig_w, x))
        y = max(0, min(orig_h, y))
        return x, y

    # ── Canvas drawing ─────────────────────────────────────────────────────────

    def _refresh_canvas(self):
        idx = self.selected_index
        if idx < 0:
            return
        self._draw_image_and_overlay(idx)

    def _draw_image_and_overlay(self, idx):
        self.canvas.delete("all")

        orig = self.original_images[idx]
        orig_w, orig_h = orig.size
        display = self._compute_display(orig_w, orig_h)
        self._display = display
        off_x, off_y, disp_w, disp_h = display

        # Draw image
        preview = orig.copy()
        preview = preview.resize((disp_w, disp_h), Image.LANCZOS)
        photo = ImageTk.PhotoImage(preview)
        self._preview_photo = photo
        self.canvas.create_image(off_x, off_y, anchor="nw", image=photo)

        # Darkened overlay outside crop area
        pts_orig = self._get_corners(idx)
        pts_canvas = [self._orig_to_canvas(p, display) for p in pts_orig]

        # Draw the 4-sided crop region as a dashed yellow polygon
        flat = [coord for pt in pts_canvas for coord in pt]
        self.canvas.create_polygon(flat, outline=LINE_COLOR, fill="", width=2,
                                   dash=(6, 3), tags="cropline")

        # Draw handles
        labels = ["TL", "TR", "BR", "BL"]
        for i, (cx, cy) in enumerate(pts_canvas):
            r = HANDLE_RADIUS
            self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                    fill=HANDLE_COLOR, outline="#000", width=1,
                                    tags=f"handle_{i}")
            self.canvas.create_text(cx, cy - r - 8, text=labels[i],
                                    fill=HANDLE_COLOR,
                                    font=("Helvetica", 8, "bold"),
                                    tags=f"label_{i}")

        # Update crop status label
        if self.crop_applied[idx]:
            self.crop_status_label.configure(
                text="Recorte aplicado  ✓  — puedes ajustar y volver a aplicar",
                text_color="#27AE60")
        else:
            self.crop_status_label.configure(
                text="Arrastra las esquinas para definir el recorte",
                text_color=("gray50", "gray50"))

    # ── Canvas mouse events ────────────────────────────────────────────────────

    def _nearest_handle(self, cx, cy) -> int:
        """Return index of nearest handle within SNAP_DIST, or -1."""
        if self.selected_index < 0 or self._display is None:
            return -1
        pts = self._get_corners(self.selected_index)
        best_i, best_d = -1, SNAP_DIST ** 2
        for i, pt in enumerate(pts):
            hx, hy = self._orig_to_canvas(pt, self._display)
            d = (cx - hx) ** 2 + (cy - hy) ** 2
            if d < best_d:
                best_d = d
                best_i = i
        return best_i

    def _on_mouse_down(self, event):
        self._drag_handle = self._nearest_handle(event.x, event.y)
        if self._drag_handle >= 0:
            self.canvas.configure(cursor="fleur")

    def _on_mouse_move(self, event):
        if self._drag_handle < 0 or self.selected_index < 0:
            return
        idx = self.selected_index
        pts = self._get_corners(idx).copy()
        new_orig = self._canvas_to_orig(event.x, event.y, self._display)
        pts[self._drag_handle] = new_orig

        # Persist updated corners
        self.corners[idx] = pts
        self.crop_applied[idx] = False   # needs re-apply

        # Redraw overlay efficiently (just move the items, no full redraw)
        self._update_overlay_fast(pts)

    def _on_mouse_up(self, event):
        self._drag_handle = -1
        self.canvas.configure(cursor="crosshair")

    def _on_mouse_hover(self, event):
        if self._drag_handle >= 0:
            return
        h = self._nearest_handle(event.x, event.y)
        if h >= 0:
            self.canvas.configure(cursor="fleur")
            # Highlight the nearby handle
            for i in range(4):
                color = HANDLE_HOVER if i == h else HANDLE_COLOR
                self.canvas.itemconfigure(f"handle_{i}", fill=color)
        else:
            self.canvas.configure(cursor="crosshair")
            for i in range(4):
                self.canvas.itemconfigure(f"handle_{i}", fill=HANDLE_COLOR)

    def _update_overlay_fast(self, pts_orig):
        """Move existing canvas items instead of full redraw (smooth dragging)."""
        display = self._display
        pts_canvas = [self._orig_to_canvas(p, display) for p in pts_orig]
        flat = [coord for pt in pts_canvas for coord in pt]
        self.canvas.coords("cropline", flat)

        labels_offset = ("TL", "TR", "BR", "BL")
        for i, (cx, cy) in enumerate(pts_canvas):
            r = HANDLE_RADIUS
            self.canvas.coords(f"handle_{i}", cx - r, cy - r, cx + r, cy + r)
            self.canvas.coords(f"label_{i}", cx, cy - r - 8)

    # ── Selection & thumbnails ─────────────────────────────────────────────────

    def _select(self, idx):
        self.selected_index = idx
        if 0 <= idx < len(self.original_images):
            self.drop_label.place_forget()
            self.after(10, lambda: self._refresh_canvas())
        else:
            self._clear_canvas()

    def _clear_canvas(self):
        self.canvas.delete("all")
        self._preview_photo = None
        self._display = None
        if not self.original_images:
            self.drop_label.place(relx=0.5, rely=0.5, anchor="center")

    def _on_canvas_resize(self, event):
        if self.selected_index >= 0:
            self._refresh_canvas()

    def _refresh_thumbs(self):
        for w in self.thumb_scroll.winfo_children():
            w.destroy()
        self._thumb_refs.clear()
        for i, img in enumerate(self.processed_images):
            self._add_thumb(i, img)

    def _add_thumb(self, idx, img):
        photo = pil_to_ctk(img, THUMB_SIZE)
        self._thumb_refs.append(photo)
        indicator = " ✓" if (idx < len(self.crop_applied) and self.crop_applied[idx]) else ""
        btn = tk.Button(
            self.thumb_scroll,
            image=photo,
            text=f"  {idx + 1}{indicator}",
            compound="top",
            bg="#2b2b2b", fg="white",
            activebackground=ACCENT,
            bd=0, relief="flat", cursor="hand2",
            command=lambda i=idx: self._select(i))
        btn.pack(pady=3, padx=4)

    def _remove_selected(self):
        idx = self.selected_index
        if idx < 0:
            return
        for lst in (self.original_images, self.processed_images,
                    self.file_paths, self.corners, self.crop_applied):
            lst.pop(idx)
        new_idx = min(idx, len(self.original_images) - 1)
        self._refresh_thumbs()
        self._select(new_idx)

    def _clear_all(self):
        if not self.original_images:
            return
        if messagebox.askyesno("Confirmar", "¿Eliminar todas las páginas?"):
            for lst in (self.original_images, self.processed_images,
                        self.file_paths, self.corners, self.crop_applied):
                lst.clear()
            self.selected_index = -1
            self._refresh_thumbs()
            self._clear_canvas()

    # ── Export ─────────────────────────────────────────────────────────────────

    def _export_pdf(self):
        if not self.processed_images:
            messagebox.showwarning("Sin imágenes", "Agrega al menos una imagen antes de exportar.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")],
            title="Guardar PDF")
        if not path:
            return
        self._set_status("Generando PDF…")
        run_in_thread(self._export_pdf_thread, path, int(self.dpi_var.get()))

    def _export_pdf_thread(self, path, dpi):
        try:
            images_to_pdf(self.processed_images, path, dpi=dpi)
            self.after(0, lambda: self._set_status(f"PDF guardado: {os.path.basename(path)}"))
            self.after(0, lambda: messagebox.showinfo("Exportado", f"PDF guardado en:\n{path}"))
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Error", str(e)))

    def _export_svg(self):
        if not self.processed_images:
            messagebox.showwarning("Sin imágenes", "Agrega al menos una imagen antes de vectorizar.")
            return
        scope = self.vec_scope.get()
        preset = svg_settings_presets()[self.vec_preset.get()]

        if scope == "Página actual":
            if self.selected_index < 0:
                messagebox.showwarning("Sin selección", "Selecciona una página primero.")
                return
            path = filedialog.asksaveasfilename(
                defaultextension=".svg", filetypes=[("SVG", "*.svg")], title="Guardar SVG")
            if path:
                self._set_status("Vectorizando…")
                run_in_thread(self._export_svg_single_thread, self.selected_index, path, preset)
        else:
            folder = filedialog.askdirectory(title="Carpeta destino para SVG")
            if folder:
                self._set_status("Vectorizando todas las páginas…")
                run_in_thread(self._export_svg_all_thread, folder, preset)

    def _export_svg_single_thread(self, idx, path, preset):
        try:
            image_to_svg(self.processed_images[idx], path, **preset)
            self.after(0, lambda: self._set_status(f"SVG guardado: {os.path.basename(path)}"))
            self.after(0, lambda: messagebox.showinfo("Exportado", f"SVG guardado en:\n{path}"))
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Error", str(e)))

    def _export_svg_all_thread(self, folder, preset):
        try:
            for i, img in enumerate(self.processed_images):
                image_to_svg(img, os.path.join(folder, f"pagina_{i+1:03d}.svg"), **preset)
                self.after(0, lambda i=i: self._set_status(
                    f"Vectorizando {i+1}/{len(self.processed_images)}…"))
            self.after(0, lambda: messagebox.showinfo(
                "Exportado", f"{len(self.processed_images)} SVG(s) guardados en:\n{folder}"))
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Error", str(e)))

    # ── Status ─────────────────────────────────────────────────────────────────

    def _set_status(self, msg: str):
        self.status_var.set(msg)


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = FotoaPDF()
    app.mainloop()
