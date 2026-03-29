import os
import threading
import tkinter as tk
from tkinter import filedialog

import customtkinter
from PIL import Image

from config import BUILD_Y, RCON_HOST, RCON_PASSWORD, RCON_PORT
from image_processor import process_image
from map_renderer import MapCanvas
from model_processor import process_obj_model
from rcon_sender import RCON_ERROR_MESSAGE, create_rcon_client, send_to_minecraft
from world_reader import render_world_map


customtkinter.set_appearance_mode("dark")
customtkinter.set_default_color_theme("blue")


class MCImageBuilderApp(customtkinter.CTk):
    def __init__(self):
        super().__init__()

        self.title("MC Image Builder")
        self.geometry("1200x750")
        self.resizable(False, False)
        self.configure(fg_color="#0b1018")

        self.world_path = None
        self.image_path = None
        self.world_loaded = False
        self.selected_x = None
        self.selected_z = None
        self.current_resolution = 64
        self.source_type = "Image"
        self.build_style = "Flat"
        self.max_height = 8
        self.obj_block_name = "minecraft:white_concrete"
        self.allowed_resolutions = [16, 32, 64, 128, 256, 512]
        self.obj_allowed_resolutions = [16, 32, 48, 64, 96, 128]
        self._resolution_adjusting = False
        self._height_adjusting = False
        self.thumbnail_ctk_image = None

        self.grid_columnconfigure(0, minsize=800, weight=0)
        self.grid_columnconfigure(1, minsize=400, weight=0)
        self.grid_rowconfigure(0, weight=1)

        self.map_canvas = MapCanvas(
            self,
            coordinate_callback=self._on_coordinate_selected,
            width=800,
            height=750,
        )
        self.map_canvas.grid(row=0, column=0, sticky="nsew", padx=(18, 10), pady=18)

        self.sidebar = customtkinter.CTkScrollableFrame(
            self,
            width=400,
            height=750,
            corner_radius=18,
            fg_color="#121926",
            scrollbar_button_color="#223047",
            scrollbar_button_hover_color="#2d3d59",
        )
        self.sidebar.grid(row=0, column=1, sticky="nsew", padx=(10, 18), pady=18)

        self.content = customtkinter.CTkFrame(self.sidebar, fg_color="transparent")
        self.content.pack(fill="both", expand=True)

        self._build_sidebar()
        self._set_connection_status("gray")
        self._update_resolution_labels()
        self._refresh_asset_ui()
        self._update_build_button_state()

    def _build_sidebar(self):
        header = customtkinter.CTkFrame(self.content, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(18, 14))

        customtkinter.CTkLabel(
            header,
            text="MC Image Builder",
            font=customtkinter.CTkFont(size=28, weight="bold"),
            text_color="#ecf3ff",
        ).pack(anchor="w")
        customtkinter.CTkLabel(
            header,
            text="Pixel art → Minecraft",
            font=customtkinter.CTkFont(size=13),
            text_color="#7d8898",
        ).pack(anchor="w", pady=(2, 0))

        self._add_separator()

        self.world_section = self._create_section("⛏ World")
        self.world_button = customtkinter.CTkButton(
            self.world_section,
            text="Load World Folder",
            height=42,
            command=self._pick_world_folder,
        )
        self.world_button.pack(fill="x")
        self.world_name_label = self._small_label(self.world_section, "No world selected")
        self.world_name_label.pack(anchor="w", fill="x", pady=(8, 0))
        self.world_rendering_label = self._small_label(
            self.world_section,
            "Rendering map...",
            color="#93c5fd",
        )
        self.world_progress_bar = customtkinter.CTkProgressBar(
            self.world_section,
            height=12,
            corner_radius=8,
            progress_color="#3b82f6",
        )
        self.world_progress_bar.set(0)
        self.world_progress_label = self._small_label(
            self.world_section,
            "Scanning chunks... 0 / 0 (0%)",
            color="#7dd3fc",
        )
        self.world_loaded_label = self._small_label(
            self.world_section,
            "✓ World loaded",
            color="#4ade80",
        )
        self.world_error_label = self._small_label(
            self.world_section,
            "",
            color="#f87171",
        )

        self._add_separator()

        self.image_section = self._create_section("Asset")
        customtkinter.CTkLabel(
            self.image_section,
            text="Source Type",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(0, 4))

        self.source_type_control = customtkinter.CTkSegmentedButton(
            self.image_section,
            values=["Image", "OBJ"],
            command=self._on_source_type_change,
        )
        self.source_type_control.pack(fill="x", pady=(0, 12))
        self.source_type_control.set(self.source_type)

        self.image_button = customtkinter.CTkButton(
            self.image_section,
            text="Pick Image",
            height=42,
            command=self._pick_asset,
        )
        self.image_button.pack(fill="x")
        self.image_name_label = self._small_label(self.image_section, "No image selected")
        self.image_name_label.pack(anchor="w", fill="x", pady=(8, 8))
        self.image_error_label = self._small_label(self.image_section, "", color="#f87171")

        self.thumbnail_label = customtkinter.CTkLabel(
            self.image_section,
            text="",
            fg_color="#0f141d",
            corner_radius=14,
            width=112,
            height=112,
        )

        self.resolution_title_label = customtkinter.CTkLabel(
            self.image_section,
            text="Resolution (blocks per side)",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=14, weight="bold"),
        )
        self.resolution_title_label.pack(anchor="w", pady=(14, 4))

        slider_row = customtkinter.CTkFrame(self.image_section, fg_color="transparent")
        slider_row.pack(fill="x")
        slider_row.grid_columnconfigure(0, weight=1)

        self.resolution_slider = customtkinter.CTkSlider(
            slider_row,
            from_=16,
            to=512,
            command=self._on_resolution_change,
        )
        self.resolution_slider.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.resolution_slider.set(self.current_resolution)

        self.resolution_value_label = customtkinter.CTkLabel(
            slider_row,
            text="64 blocks",
            width=82,
            anchor="e",
            text_color="#93c5fd",
            font=customtkinter.CTkFont(size=12, weight="bold"),
        )
        self.resolution_value_label.grid(row=0, column=1, sticky="e")

        self.total_blocks_label = self._small_label(self.image_section, "Total blocks: 4096")
        self.total_blocks_label.pack(anchor="w", pady=(4, 0))

        self.build_style_title_label = customtkinter.CTkLabel(
            self.image_section,
            text="Build Style",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=14, weight="bold"),
        )
        self.build_style_title_label.pack(anchor="w", pady=(14, 4))

        self.build_style_control = customtkinter.CTkSegmentedButton(
            self.image_section,
            values=["Flat", "3D Relief", "3D Cake"],
            command=self._on_build_style_change,
        )
        self.build_style_control.pack(fill="x")
        self.build_style_control.set(self.build_style)

        self.height_options_frame = customtkinter.CTkFrame(self.image_section, fg_color="transparent")

        customtkinter.CTkLabel(
            self.height_options_frame,
            text="3D Height",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(14, 4))

        height_row = customtkinter.CTkFrame(self.height_options_frame, fg_color="transparent")
        height_row.pack(fill="x")
        height_row.grid_columnconfigure(0, weight=1)

        self.height_slider = customtkinter.CTkSlider(
            height_row,
            from_=1,
            to=32,
            command=self._on_height_change,
        )
        self.height_slider.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.height_slider.set(self.max_height)

        self.height_value_label = customtkinter.CTkLabel(
            height_row,
            text="8 blocks",
            width=82,
            anchor="e",
            text_color="#93c5fd",
            font=customtkinter.CTkFont(size=12, weight="bold"),
        )
        self.height_value_label.grid(row=0, column=1, sticky="e")

        self.height_hint_label = self._small_label(
            self.height_options_frame,
            "Brighter pixels become taller columns.",
        )
        self.height_hint_label.pack(anchor="w", pady=(4, 0))

        self.obj_options_frame = customtkinter.CTkFrame(self.image_section, fg_color="transparent")
        customtkinter.CTkLabel(
            self.obj_options_frame,
            text="OBJ Block",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(14, 4))

        self.obj_block_entry = customtkinter.CTkEntry(self.obj_options_frame, height=40)
        self.obj_block_entry.pack(fill="x")
        self.obj_block_entry.insert(0, self.obj_block_name)

        self.obj_hint_label = self._small_label(
            self.obj_options_frame,
            "Use a full block id like minecraft:white_concrete.",
        )
        self.obj_hint_label.pack(anchor="w", pady=(4, 0))

        self._add_separator()

        self.placement_section = self._create_section("📍 Placement")
        coords_row = customtkinter.CTkFrame(self.placement_section, fg_color="transparent")
        coords_row.pack(fill="x")
        coords_row.grid_columnconfigure(0, weight=1)
        coords_row.grid_columnconfigure(1, weight=1)

        self.x_label = customtkinter.CTkLabel(
            coords_row,
            text="X: —",
            anchor="w",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=14, weight="bold"),
        )
        self.x_label.grid(row=0, column=0, sticky="w")
        self.z_label = customtkinter.CTkLabel(
            coords_row,
            text="Z: —",
            anchor="w",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=14, weight="bold"),
        )
        self.z_label.grid(row=0, column=1, sticky="w")

        customtkinter.CTkLabel(
            self.placement_section,
            text="Y (height):",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", pady=(12, 4))

        self.y_entry = customtkinter.CTkEntry(self.placement_section, height=40)
        self.y_entry.pack(fill="x")
        self.y_entry.insert(0, str(BUILD_Y))

        self.placement_hint = self._small_label(
            self.placement_section,
            "Click the map to set X and Z",
        )
        self.placement_hint.pack(anchor="w", pady=(6, 0))

        self._add_separator()

        self.connection_section = self._create_section("🔌 Connection")
        connection_row = customtkinter.CTkFrame(self.connection_section, fg_color="transparent")
        connection_row.pack(fill="x")
        connection_row.grid_columnconfigure(1, weight=1)

        self.connection_canvas = tk.Canvas(
            connection_row,
            width=10,
            height=10,
            bg="#121926",
            highlightthickness=0,
            bd=0,
        )
        self.connection_canvas.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.connection_dot = self.connection_canvas.create_oval(1, 1, 9, 9, fill="#64748b", outline="")

        customtkinter.CTkLabel(
            connection_row,
            text=f"{RCON_HOST}:{RCON_PORT}",
            text_color="#dbe7ff",
            font=customtkinter.CTkFont(size=13),
        ).grid(row=0, column=1, sticky="w")

        self.connection_button = customtkinter.CTkButton(
            self.connection_section,
            text="Test Connection",
            height=40,
            command=self._test_connection,
        )
        self.connection_button.pack(fill="x", pady=(10, 0))
        self.connection_status_label = self._small_label(self.connection_section, "")
        self.connection_status_label.pack(anchor="w", fill="x", pady=(8, 0))

        self._add_separator()

        self.build_section = customtkinter.CTkFrame(self.content, fg_color="transparent")
        self.build_section.pack(fill="x", padx=20, pady=(16, 18))

        self.build_button = customtkinter.CTkButton(
            self.build_section,
            text="  BUILD  ",
            height=50,
            font=customtkinter.CTkFont(size=18, weight="bold"),
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            state="disabled",
            command=self._start_build,
        )
        self.build_button.pack(fill="x")

        self.progress_bar = customtkinter.CTkProgressBar(
            self.build_section,
            height=14,
            corner_radius=8,
            progress_color="#3b82f6",
        )
        self.progress_bar.set(0)
        self.build_status_label = self._small_label(self.build_section, "")

    def _create_section(self, title):
        section = customtkinter.CTkFrame(self.content, fg_color="transparent")
        section.pack(fill="x", padx=20, pady=(14, 14))

        customtkinter.CTkLabel(
            section,
            text=title,
            font=customtkinter.CTkFont(size=18, weight="bold"),
            text_color="#ecf3ff",
        ).pack(anchor="w", pady=(0, 8))
        return section

    def _small_label(self, parent, text, color="#97a3b6"):
        return customtkinter.CTkLabel(
            parent,
            text=text,
            anchor="w",
            justify="left",
            wraplength=340,
            text_color=color,
            font=customtkinter.CTkFont(size=12),
        )

    def _add_separator(self):
        customtkinter.CTkFrame(
            self.content,
            height=1,
            fg_color="#223047",
            corner_radius=0,
        ).pack(fill="x", padx=20)

    def _truncate_path(self, value):
        if len(value) <= 44:
            return value
        return f"...{value[-41:]}"

    def _show_label(self, label, pady=(4, 0)):
        if not label.winfo_manager():
            label.pack(anchor="w", fill="x", pady=pady)

    def _hide_label(self, label):
        if label.winfo_manager():
            label.pack_forget()

    def _show_thumbnail(self, visible):
        if visible:
            if not self.thumbnail_label.winfo_manager():
                self.thumbnail_label.pack(anchor="w", pady=(0, 0))
        else:
            if self.thumbnail_label.winfo_manager():
                self.thumbnail_label.pack_forget()

    def _show_progress(self, visible):
        if visible:
            if not self.progress_bar.winfo_manager():
                self.progress_bar.pack(fill="x", pady=(12, 0))
            if not self.build_status_label.winfo_manager():
                self.build_status_label.pack(anchor="w", fill="x", pady=(8, 0))
        else:
            if self.progress_bar.winfo_manager():
                self.progress_bar.pack_forget()
            if self.build_status_label.winfo_manager():
                self.build_status_label.pack_forget()

    def _show_world_progress(self, visible):
        if visible:
            if not self.world_progress_bar.winfo_manager():
                self.world_progress_bar.pack(fill="x", pady=(8, 0))
            if not self.world_progress_label.winfo_manager():
                self.world_progress_label.pack(anchor="w", fill="x", pady=(6, 0))
        else:
            if self.world_progress_bar.winfo_manager():
                self.world_progress_bar.pack_forget()
            if self.world_progress_label.winfo_manager():
                self.world_progress_label.pack_forget()

    def _snap_resolution(self, value):
        allowed = self.obj_allowed_resolutions if self.source_type == "OBJ" else self.allowed_resolutions
        return min(allowed, key=lambda item: abs(item - float(value)))

    def _update_resolution_labels(self):
        self.resolution_value_label.configure(text=f"{self.current_resolution} blocks")
        footprint = self.current_resolution * self.current_resolution
        if self.source_type == "OBJ":
            self.total_blocks_label.configure(
                text=f"Voxel model up to {self.current_resolution} blocks wide"
            )
        elif self.build_style in {"3D Relief", "3D Cake"}:
            self.total_blocks_label.configure(
                text=f"Max blocks: {footprint * self.max_height}"
            )
        else:
            self.total_blocks_label.configure(
                text=f"Total blocks: {footprint}"
            )
        self.map_canvas.update_preview_size(self.current_resolution)
        self._update_height_labels()

    def _update_height_labels(self):
        self.height_value_label.configure(text=f"{self.max_height} blocks")
        if self.source_type == "Image" and self.build_style in {"3D Relief", "3D Cake"}:
            if not self.height_options_frame.winfo_manager():
                self.height_options_frame.pack(fill="x", pady=(0, 0))
        else:
            if self.height_options_frame.winfo_manager():
                self.height_options_frame.pack_forget()

        if self.build_style == "3D Cake":
            self.height_hint_label.configure(text="Builds a layered round 3D model from the image silhouette.")
        elif self.build_style == "3D Relief":
            self.height_hint_label.configure(text="Brighter pixels become taller columns.")
        else:
            self.height_hint_label.configure(text="Brighter pixels become taller columns.")

    def _refresh_asset_ui(self):
        if self.source_type == "OBJ":
            self.image_button.configure(text="Pick OBJ")
            self.resolution_title_label.configure(text="Max Size (blocks)")
            self.resolution_slider.configure(from_=min(self.obj_allowed_resolutions), to=max(self.obj_allowed_resolutions))
            self.image_name_label.configure(
                text="No OBJ selected" if not self.image_path else self._truncate_path(os.path.basename(self.image_path))
            )
            self._show_thumbnail(False)
            if self.build_style_title_label.winfo_manager():
                self.build_style_title_label.pack_forget()
            if self.build_style_control.winfo_manager():
                self.build_style_control.pack_forget()
            if not self.obj_options_frame.winfo_manager():
                self.obj_options_frame.pack(fill="x", pady=(0, 0))
        else:
            self.image_button.configure(text="Pick Image")
            self.resolution_title_label.configure(text="Resolution (blocks per side)")
            self.resolution_slider.configure(from_=min(self.allowed_resolutions), to=max(self.allowed_resolutions))
            self.image_name_label.configure(
                text="No image selected" if not self.image_path else self._truncate_path(os.path.basename(self.image_path))
            )
            if not self.build_style_title_label.winfo_manager():
                self.build_style_title_label.pack(anchor="w", pady=(14, 4))
            if not self.build_style_control.winfo_manager():
                self.build_style_control.pack(fill="x")
            if self.obj_options_frame.winfo_manager():
                self.obj_options_frame.pack_forget()

        self._update_height_labels()
        snapped = self._snap_resolution(self.current_resolution)
        if snapped != self.current_resolution:
            self.current_resolution = snapped
        self._resolution_adjusting = True
        self.resolution_slider.set(self.current_resolution)
        self._resolution_adjusting = False

    def _on_source_type_change(self, value):
        self.source_type = value
        self.image_path = None
        self.image_error_label.configure(text="")
        self._hide_label(self.image_error_label)
        self.thumbnail_ctk_image = None
        self.thumbnail_label.configure(image=None, text="")
        self._refresh_asset_ui()
        self._update_resolution_labels()
        self._update_build_button_state()

    def _build_mode_key(self):
        if self.build_style == "3D Relief":
            return "3d_relief"
        if self.build_style == "3D Cake":
            return "3d_cake"
        return "flat"

    def _update_build_button_state(self):
        ready = (
            self.world_loaded
            and self.image_path is not None
            and self.selected_x is not None
            and self.selected_z is not None
        )
        self.build_button.configure(state="normal" if ready else "disabled")

    def _set_connection_status(self, state):
        color_map = {
            "gray": "#64748b",
            "green": "#22c55e",
            "red": "#ef4444",
        }
        self.connection_canvas.itemconfigure(self.connection_dot, fill=color_map.get(state, "#64748b"))

    def _reset_selection(self):
        self.selected_x = None
        self.selected_z = None
        self.x_label.configure(text="X: —")
        self.z_label.configure(text="Z: —")
        self.map_canvas.clear()
        if not self.placement_hint.winfo_manager():
            self.placement_hint.pack(anchor="w", pady=(6, 0))
        self._update_build_button_state()

    def _on_coordinate_selected(self, world_x, world_z):
        self.selected_x = world_x
        self.selected_z = world_z
        self.x_label.configure(text=f"X: {world_x}")
        self.z_label.configure(text=f"Z: {world_z}")
        self._hide_label(self.placement_hint)
        self._update_build_button_state()

    def _pick_world_folder(self):
        selected_folder = filedialog.askdirectory(title="Select Minecraft World Folder")
        if not selected_folder:
            return

        self.world_path = selected_folder
        self.world_loaded = False
        self.world_name_label.configure(
            text=self._truncate_path(os.path.basename(selected_folder) or selected_folder)
        )
        self.world_error_label.configure(text="")
        self._hide_label(self.world_error_label)
        self._hide_label(self.world_loaded_label)
        self._reset_selection()
        self._show_label(self.world_rendering_label)
        self._show_world_progress(True)
        self.world_progress_bar.set(0)
        self.world_progress_label.configure(text="Scanning chunks... 0 / 0 (0%)")
        self._set_connection_status("gray")
        self.connection_status_label.configure(text="", text_color="#97a3b6")
        self.world_button.configure(state="disabled")
        self._update_build_button_state()

        threading.Thread(
            target=self._render_world_thread,
            args=(selected_folder,),
            daemon=True,
        ).start()

    def _render_world_thread(self, world_path):
        try:
            def progress_callback(current, total):
                self.after(0, lambda: self._update_world_progress(current, total))

            result = render_world_map(world_path, progress_callback=progress_callback)
            self.after(0, lambda: self._on_world_rendered(world_path, result))
        except Exception as exc:
            self.after(0, lambda: self._on_world_render_failed(str(exc)))

    def _update_world_progress(self, current, total):
        progress = current / total if total else 0
        self.world_progress_bar.set(progress)
        percent = int(round(progress * 100)) if total else 0
        self.world_progress_label.configure(
            text=f"Scanning chunks... {current} / {total} ({percent}%)"
        )

    def _on_world_rendered(self, world_path, result):
        image, scale_x, scale_z, origin_x, origin_z = result
        self.world_path = world_path
        self.world_loaded = True
        self.map_canvas.load_map(image, scale_x, scale_z, origin_x, origin_z)
        self._hide_label(self.world_rendering_label)
        self._show_world_progress(False)
        self._hide_label(self.world_error_label)
        self._show_label(self.world_loaded_label)
        self.world_button.configure(state="normal")
        self._set_connection_status("gray")
        self._update_build_button_state()

    def _on_world_render_failed(self, error_message):
        self.world_loaded = False
        self._hide_label(self.world_rendering_label)
        self._show_world_progress(False)
        self._hide_label(self.world_loaded_label)
        self.world_error_label.configure(text=error_message)
        self._show_label(self.world_error_label)
        self.world_button.configure(state="normal")
        self._update_build_button_state()

    def _pick_asset(self):
        if self.source_type == "OBJ":
            file_path = filedialog.askopenfilename(
                title="Select OBJ Model",
                filetypes=[
                    ("OBJ Files", "*.obj"),
                    ("All Files", "*.*"),
                ],
            )
        else:
            file_path = filedialog.askopenfilename(
                title="Select Image",
                filetypes=[
                    ("Image Files", "*.png *.jpg *.jpeg *.bmp *.webp"),
                    ("PNG", "*.png"),
                    ("JPEG", "*.jpg *.jpeg"),
                    ("Bitmap", "*.bmp"),
                    ("WebP", "*.webp"),
                ],
            )
        if not file_path:
            return

        if self.source_type == "OBJ":
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as obj_file:
                    first_bytes = obj_file.read(256)
                if not first_bytes:
                    raise RuntimeError("The OBJ file is empty.")
            except Exception as exc:
                self.image_path = None
                self.image_error_label.configure(text=f"Could not load OBJ: {exc}")
                self._show_label(self.image_error_label)
                self._show_thumbnail(False)
                self._update_build_button_state()
                return
        else:
            try:
                with Image.open(file_path) as image:
                    preview = image.convert("RGBA")
                    preview.thumbnail((100, 100), Image.LANCZOS)
                    self.thumbnail_ctk_image = customtkinter.CTkImage(
                        light_image=preview,
                        dark_image=preview,
                        size=preview.size,
                    )
            except Exception as exc:
                self.image_path = None
                self.image_error_label.configure(text=f"Could not load image: {exc}")
                self._show_label(self.image_error_label)
                self._show_thumbnail(False)
                self._update_build_button_state()
                return

        self.image_path = file_path
        self.image_name_label.configure(text=self._truncate_path(os.path.basename(file_path)))
        self.image_error_label.configure(text="")
        self._hide_label(self.image_error_label)
        if self.source_type == "Image":
            self.thumbnail_label.configure(image=self.thumbnail_ctk_image, text="")
            self._show_thumbnail(True)
        else:
            self._show_thumbnail(False)
        self._update_build_button_state()

    def _on_resolution_change(self, value):
        if self._resolution_adjusting:
            return

        snapped = self._snap_resolution(value)
        self.current_resolution = snapped

        self._resolution_adjusting = True
        self.resolution_slider.set(snapped)
        self._resolution_adjusting = False

        self._update_resolution_labels()

    def _on_build_style_change(self, value):
        self.build_style = value
        self._update_resolution_labels()

    def _on_height_change(self, value):
        if self._height_adjusting:
            return

        snapped = int(round(float(value)))
        snapped = max(1, min(32, snapped))
        self.max_height = snapped

        self._height_adjusting = True
        self.height_slider.set(snapped)
        self._height_adjusting = False

        self._update_height_labels()
        self._update_resolution_labels()

    def _test_connection(self):
        self.connection_button.configure(state="disabled")
        self.connection_status_label.configure(text="Testing connection...", text_color="#93c5fd")
        threading.Thread(target=self._test_connection_thread, daemon=True).start()

    def _test_connection_thread(self):
        rcon = None
        try:
            rcon = create_rcon_client(timeout=5)
            rcon.connect()
            self.after(0, self._on_connection_success)
        except Exception as exc:
            self.after(0, lambda: self._on_connection_failure(str(exc)))
        finally:
            if rcon is not None:
                try:
                    rcon.disconnect()
                except Exception:
                    pass

    def _on_connection_success(self):
        self.connection_button.configure(state="normal")
        self._set_connection_status("green")
        self.connection_status_label.configure(text="Connected!", text_color="#4ade80")

    def _on_connection_failure(self, error_message=None):
        self.connection_button.configure(state="normal")
        self._set_connection_status("red")
        if error_message:
            message = f"Connection failed: {error_message}"
        else:
            message = RCON_ERROR_MESSAGE
        self.connection_status_label.configure(text=message, text_color="#f87171")

    def _start_build(self):
        try:
            build_y = int(self.y_entry.get().strip())
        except ValueError:
            self._show_progress(True)
            self.progress_bar.set(0)
            self.build_status_label.configure(text="Y must be a whole number.", text_color="#f87171")
            return

        image_path = self.image_path
        source_type = self.source_type
        resolution = self.current_resolution
        build_mode = self._build_mode_key()
        max_height = self.max_height
        obj_block_name = self.obj_block_entry.get().strip() or self.obj_block_name
        if source_type == "OBJ" and ":" not in obj_block_name:
            obj_block_name = f"minecraft:{obj_block_name}"
        start_x = self.selected_x
        start_z = self.selected_z

        self.build_button.configure(state="disabled")
        self._show_progress(True)
        self.progress_bar.set(0)
        if source_type == "OBJ":
            self.build_status_label.configure(text="Processing OBJ model...", text_color="#93c5fd")
        elif build_mode == "3d_cake":
            self.build_status_label.configure(text="Processing 3D cake...", text_color="#93c5fd")
        elif build_mode == "3d_relief":
            self.build_status_label.configure(text="Processing 3D image...", text_color="#93c5fd")
        else:
            self.build_status_label.configure(text="Processing image...", text_color="#93c5fd")

        threading.Thread(
            target=self._build_thread,
            args=(
                image_path,
                source_type,
                resolution,
                build_mode,
                max_height,
                obj_block_name,
                start_x,
                start_z,
                build_y,
            ),
            daemon=True,
        ).start()

    def _build_thread(
        self,
        image_path,
        source_type,
        resolution,
        build_mode,
        max_height,
        obj_block_name,
        start_x,
        start_z,
        build_y,
    ):
        try:
            if source_type == "OBJ":
                placements = process_obj_model(
                    image_path,
                    resolution,
                    obj_block_name,
                )
            else:
                placements = process_image(
                    image_path,
                    resolution,
                    build_mode=build_mode,
                    max_height=max_height,
                )
            total_blocks = len(placements)
            if total_blocks == 0:
                if source_type == "OBJ":
                    raise RuntimeError("The OBJ model produced no blocks to build.")
                raise RuntimeError("The image contains no visible pixels to build.")

            self.after(0, lambda: self._on_build_prepared(total_blocks))

            def progress_callback(current, total):
                self.after(0, lambda: self._update_build_progress(current, total))

            placed_blocks = send_to_minecraft(
                placements,
                start_x,
                build_y,
                start_z,
                progress_callback=progress_callback,
            )
            self.after(0, lambda: self._on_build_finished(placed_blocks, total_blocks))
        except Exception as exc:
            self.after(0, lambda: self._on_build_failed(str(exc)))

    def _on_build_prepared(self, total_blocks):
        self.progress_bar.set(0)
        self.build_status_label.configure(
            text=f"Placing 0 / {total_blocks} blocks...",
            text_color="#93c5fd",
        )

    def _update_build_progress(self, current, total):
        progress = current / total if total else 1
        self.progress_bar.set(progress)
        self.build_status_label.configure(
            text=f"Placing {current} / {total} blocks...",
            text_color="#93c5fd",
        )

    def _on_build_finished(self, placed_blocks, total_blocks):
        self.progress_bar.set(1)
        if placed_blocks == total_blocks:
            self.build_status_label.configure(
                text=f"✓ Done! {placed_blocks} blocks placed.",
                text_color="#4ade80",
            )
        else:
            self.build_status_label.configure(
                text=f"Placed {placed_blocks} of {total_blocks} blocks.",
                text_color="#facc15",
            )
        self._update_build_button_state()

    def _on_build_failed(self, error_message):
        self.progress_bar.set(0)
        self.build_status_label.configure(text=error_message, text_color="#f87171")
        self._update_build_button_state()


if __name__ == "__main__":
    app = MCImageBuilderApp()
    app.mainloop()
