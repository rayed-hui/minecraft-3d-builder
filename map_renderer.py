import tkinter as tk

import customtkinter
import numpy
from PIL import Image, ImageTk

THEME = {
    "panel": "#181818",
    "card": "#1f1f1f",
    "line": "#4d4d4d",
    "text": "#fffaf0",
    "muted": "#bcccdc",
    "subtle": "#708090",
    "accent": "#ffb38a",
    "accent_hover": "#ffd7b5",
    "soft": "#fffff0",
    "pin": "#ff8a80",
}


class MapCanvas(customtkinter.CTkFrame):
    def __init__(self, master, coordinate_callback=None, **kwargs):
        super().__init__(master, fg_color=THEME["panel"], corner_radius=20, **kwargs)
        self.coordinate_callback = coordinate_callback

        self.canvas = tk.Canvas(
            self,
            bg=THEME["card"],
            highlightthickness=0,
            bd=0,
            relief="flat",
            cursor="crosshair",
        )
        self.canvas.pack(fill="both", expand=True, padx=12, pady=12)

        self.original_image = None
        self.photo_image = None
        self.scale_x = 1.0
        self.scale_z = 1.0
        self.origin_x = 0
        self.origin_z = 0
        self.zoom = 1.0
        self.min_zoom = 0.2
        self.max_zoom = 8.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.preview_resolution = 64
        self.selected_world_x = None
        self.selected_world_z = None
        self.image_item = None
        self.pin_items = []
        self.preview_item = None
        self._pan_start = None

        # Hover coordinate tracking
        self._hover_world_x = None
        self._hover_world_z = None
        self._status_items = []

        # Build preview overlay
        self._preview_source = None
        self._preview_photo = None
        self._preview_canvas_item = None

        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-4>", self._on_mousewheel)
        self.canvas.bind("<Button-5>", self._on_mousewheel)
        self.canvas.bind("<Button-1>", self._on_left_click)
        self.canvas.bind("<ButtonPress-3>", self._start_pan)
        self.canvas.bind("<B3-Motion>", self._perform_pan)
        self.canvas.bind("<ButtonRelease-3>", self._end_pan)
        self.canvas.bind("<Motion>", self._on_mouse_motion)

        self._draw_placeholder()

    def load_map(self, pil_image, scale_x, scale_z, origin_x, origin_z, preserve_view=False):
        previous_zoom = self.zoom
        previous_pan_x = self.pan_x
        previous_pan_y = self.pan_y
        previous_selected_x = self.selected_world_x
        previous_selected_z = self.selected_world_z

        self.original_image = pil_image.copy()
        self.scale_x = scale_x
        self.scale_z = scale_z
        self.origin_x = origin_x
        self.origin_z = origin_z
        self._pan_start = None

        if preserve_view and previous_zoom:
            self.zoom = previous_zoom
            self.pan_x = previous_pan_x
            self.pan_y = previous_pan_y
            self.selected_world_x = previous_selected_x
            self.selected_world_z = previous_selected_z
        else:
            self.zoom = 1.0
            self.selected_world_x = None
            self.selected_world_z = None

        if not preserve_view:
            self.update_idletasks()
            canvas_width = max(self.canvas.winfo_width(), 1)
            canvas_height = max(self.canvas.winfo_height(), 1)
            self.pan_x = (canvas_width - pil_image.width) / 2
            self.pan_y = (canvas_height - pil_image.height) / 2
        self._redraw()

    def update_preview_size(self, resolution):
        self.preview_resolution = int(resolution)
        self._redraw_overlays()

    def set_preview_source(self, pil_image):
        """Set a source image for the build preview overlay on the map."""
        self._preview_source = pil_image
        self._redraw_overlays()

    def clear_preview_source(self):
        """Remove the build preview overlay."""
        self._preview_source = None
        self._preview_photo = None
        if self._preview_canvas_item is not None:
            self.canvas.delete(self._preview_canvas_item)
            self._preview_canvas_item = None

    def clear(self):
        self.selected_world_x = None
        self.selected_world_z = None
        self._remove_overlays()

    # ------------------------------------------------------------------
    # Placeholder
    # ------------------------------------------------------------------

    def _draw_placeholder(self):
        self.canvas.delete("all")
        width = max(self.canvas.winfo_width(), 1)
        height = max(self.canvas.winfo_height(), 1)
        self.canvas.create_text(
            width / 2,
            height / 2,
            text="Load a world to render its terrain map",
            fill=THEME["muted"],
            font=("Segoe UI", 14),
        )

    # ------------------------------------------------------------------
    # Input handlers
    # ------------------------------------------------------------------

    def _on_resize(self, _event):
        if self.original_image is None:
            self._draw_placeholder()
        else:
            self._redraw()

    def _on_mousewheel(self, event):
        if self.original_image is None:
            return

        if hasattr(event, "delta") and event.delta:
            zoom_in = event.delta > 0
        else:
            zoom_in = getattr(event, "num", None) == 4

        factor = 1.1 if zoom_in else 0.9
        new_zoom = max(self.min_zoom, min(self.max_zoom, self.zoom * factor))
        if abs(new_zoom - self.zoom) < 1e-6:
            return

        image_x = (event.x - self.pan_x) / self.zoom
        image_y = (event.y - self.pan_y) / self.zoom
        self.zoom = new_zoom
        self.pan_x = event.x - image_x * self.zoom
        self.pan_y = event.y - image_y * self.zoom
        self._redraw()

    def _start_pan(self, event):
        self._pan_start = (event.x, event.y)

    def _perform_pan(self, event):
        if self.original_image is None or self._pan_start is None:
            return

        last_x, last_y = self._pan_start
        self.pan_x += event.x - last_x
        self.pan_y += event.y - last_y
        self._pan_start = (event.x, event.y)
        self._redraw()

    def _end_pan(self, _event):
        self._pan_start = None

    def _on_left_click(self, event):
        if self.original_image is None:
            return

        image_x = (event.x - self.pan_x) / self.zoom
        image_y = (event.y - self.pan_y) / self.zoom
        if not (0 <= image_x < self.original_image.width and 0 <= image_y < self.original_image.height):
            return

        if self.scale_x <= 0 or self.scale_z <= 0:
            return

        self.selected_world_x = self.origin_x + int(image_x / self.scale_x)
        self.selected_world_z = self.origin_z + int(image_y / self.scale_z)
        self._redraw_overlays()

        if self.coordinate_callback:
            self.coordinate_callback(self.selected_world_x, self.selected_world_z)

    def _on_mouse_motion(self, event):
        if self.original_image is None:
            self._hover_world_x = None
            self._hover_world_z = None
            self._draw_status_bar()
            return

        image_x = (event.x - self.pan_x) / self.zoom
        image_y = (event.y - self.pan_y) / self.zoom

        if (0 <= image_x < self.original_image.width
                and 0 <= image_y < self.original_image.height
                and self.scale_x > 0 and self.scale_z > 0):
            self._hover_world_x = self.origin_x + int(image_x / self.scale_x)
            self._hover_world_z = self.origin_z + int(image_y / self.scale_z)
        else:
            self._hover_world_x = None
            self._hover_world_z = None

        self._draw_status_bar()

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def _redraw(self):
        self.canvas.delete("all")
        if self.original_image is None:
            self._draw_placeholder()
            return

        display_width = max(1, int(round(self.original_image.width * self.zoom)))
        display_height = max(1, int(round(self.original_image.height * self.zoom)))
        resample = Image.BILINEAR if self.zoom < 1.0 else Image.NEAREST
        display_image = self.original_image.resize((display_width, display_height), resample)
        self.photo_image = ImageTk.PhotoImage(display_image)
        self.image_item = self.canvas.create_image(
            self.pan_x,
            self.pan_y,
            anchor="nw",
            image=self.photo_image,
        )
        self._redraw_overlays()
        self._draw_status_bar()

    def _remove_overlays(self):
        for item in self.pin_items:
            self.canvas.delete(item)
        self.pin_items = []

        if self.preview_item is not None:
            self.canvas.delete(self.preview_item)
            self.preview_item = None

        if self._preview_canvas_item is not None:
            self.canvas.delete(self._preview_canvas_item)
            self._preview_canvas_item = None

    def _redraw_overlays(self):
        self._remove_overlays()
        if self.original_image is None:
            return
        if self.selected_world_x is None or self.selected_world_z is None:
            return

        center_x = self.pan_x + (self.selected_world_x - self.origin_x) * self.scale_x * self.zoom
        center_y = self.pan_y + (self.selected_world_z - self.origin_z) * self.scale_z * self.zoom

        preview_width = max(1.0, self.preview_resolution * self.scale_x * self.zoom)
        preview_height = max(1.0, self.preview_resolution * self.scale_z * self.zoom)

        # Build preview image overlay
        if self._preview_source is not None:
            pw = max(1, int(preview_width))
            ph = max(1, int(preview_height))
            if pw >= 4 and ph >= 4:
                try:
                    resized = self._preview_source.convert("RGBA").resize(
                        (pw, ph), Image.NEAREST
                    )
                    arr = numpy.array(resized)
                    arr[:, :, 3] = numpy.minimum(arr[:, :, 3], 150)
                    blended = Image.fromarray(arr, "RGBA")
                    self._preview_photo = ImageTk.PhotoImage(blended)
                    self._preview_canvas_item = self.canvas.create_image(
                        center_x, center_y,
                        anchor="nw",
                        image=self._preview_photo,
                    )
                except Exception:
                    pass

        # Selection rectangle
            self.preview_item = self.canvas.create_rectangle(
            center_x,
            center_y,
            center_x + preview_width,
            center_y + preview_height,
            fill="" if self._preview_source else THEME["accent"],
            stipple="" if self._preview_source else "gray25",
            outline=THEME["accent_hover"],
            width=2,
        )

        # Pin / crosshair
        self.pin_items = [
            self.canvas.create_line(
                center_x - 10, center_y,
                center_x + 10, center_y,
                fill=THEME["pin"], width=2,
            ),
            self.canvas.create_line(
                center_x, center_y - 10,
                center_x, center_y + 10,
                fill=THEME["pin"], width=2,
            ),
            self.canvas.create_oval(
                center_x - 6, center_y - 6,
                center_x + 6, center_y + 6,
                fill=THEME["pin"], outline=THEME["soft"], width=2,
            ),
        ]

    # ------------------------------------------------------------------
    # Status bar (hover coordinates + zoom level)
    # ------------------------------------------------------------------

    def _draw_status_bar(self):
        for item in self._status_items:
            self.canvas.delete(item)
        self._status_items = []

        if self.original_image is None:
            return

        canvas_width = max(self.canvas.winfo_width(), 1)
        canvas_height = max(self.canvas.winfo_height(), 1)

        bar_height = 26
        bar_y = canvas_height - bar_height

        bg = self.canvas.create_rectangle(
            0, bar_y, canvas_width, canvas_height,
            fill=THEME["line"], outline="",
        )
        self._status_items.append(bg)

        if self._hover_world_x is not None:
            coord_text = f"X: {self._hover_world_x}   Z: {self._hover_world_z}"
        else:
            coord_text = "Move cursor over map"

        zoom_text = f"\u00d7{self.zoom:.1f}"
        full_text = f"  {coord_text}   \u2502   Zoom: {zoom_text}"

        txt = self.canvas.create_text(
            8, bar_y + bar_height // 2,
            text=full_text, fill=THEME["muted"], anchor="w",
            font=("Segoe UI", 9),
        )
        self._status_items.append(txt)
