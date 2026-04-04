import os
import json
import threading
import tkinter as tk
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from tkinter import filedialog, messagebox

import customtkinter
from PIL import Image

from config import BUILD_Y, RCON_HOST, RCON_PASSWORD, RCON_PORT
from image_processor import process_image
from map_renderer import MapCanvas
from model_processor import process_obj_model
from rcon_sender import (
    RCON_ERROR_MESSAGE,
    clear_build_area,
    compute_bounding_box,
    create_rcon_client,
    send_to_minecraft,
)
from world_reader import CACHE_ROOT, clear_cached_maps, render_world_map


customtkinter.set_appearance_mode("dark")
customtkinter.set_default_color_theme("blue")

THEME = {
    "bg": "#111111",
    "panel": "#181818",
    "card": "#1f1f1f",
    "card_alt": "#262626",
    "input": "#4d4d4d",
    "text": "#fffaf0",
    "muted": "#bcccdc",
    "subtle": "#708090",
    "line": "#4d4d4d",
    "accent": "#ffb38a",
    "accent_hover": "#ffd7b5",
    "accent_text": "#111111",
    "accent_soft": "#fff8dc",
    "soft": "#fffff0",
    "success": "#7ad8a0",
    "error": "#ff9a9a",
    "warning": "#ffd27a",
}

APP_DATA_DIR = os.path.dirname(CACHE_ROOT)
APP_STATE_PATH = os.path.join(APP_DATA_DIR, "state.json")
WORLD_MIN_Y = -64
WORLD_MAX_Y = 319


def _load_saved_state():
    try:
        if os.path.isfile(APP_STATE_PATH):
            with open(APP_STATE_PATH, "r", encoding="utf-8") as state_file:
                data = json.load(state_file)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_saved_state(data):
    try:
        os.makedirs(APP_DATA_DIR, exist_ok=True)
        with open(APP_STATE_PATH, "w", encoding="utf-8") as state_file:
            json.dump(data, state_file, indent=2)
    except Exception:
        pass


def _prepare_build_placements(
    image_path,
    source_type,
    resolution,
    build_mode,
    max_height,
    obj_block_name,
    dither,
    stabilize_gravity,
    model_detail_mode,
):
    if source_type == "3D Model":
        return process_obj_model(
            image_path,
            resolution,
            obj_block_name,
            stabilize_blocks=stabilize_gravity,
            detail_mode=model_detail_mode,
        )

    return process_image(
        image_path,
        resolution,
        build_mode=build_mode,
        max_height=max_height,
        dither=dither,
        stabilize_blocks=stabilize_gravity,
    )


def _render_world_job(world_path, use_cache, performance_mode):
    return render_world_map(
        world_path,
        progress_callback=None,
        use_cache=use_cache,
        performance_mode=performance_mode,
    )


class MCImageBuilderApp(customtkinter.CTk):
    def __init__(self):
        super().__init__()

        self.title("MC Image Builder")
        self.geometry("1200x750")
        self.minsize(1200, 750)
        self.resizable(True, True)
        self.configure(fg_color=THEME["bg"])

        self.world_path = None
        self.image_path = None
        self.world_loaded = False
        self.selected_x = None
        self.selected_z = None
        self.app_state = _load_saved_state()
        self.recent_worlds = [path for path in self.app_state.get("recent_worlds", []) if isinstance(path, str)]
        self.recent_assets = [path for path in self.app_state.get("recent_assets", []) if isinstance(path, str)]
        self.current_resolution = 64
        self.source_type = "Image"
        self.build_style = "Flat"
        self.max_height = 8
        self.obj_block_name = "minecraft:white_concrete"
        self.allowed_resolutions = [16, 32, 64, 128, 256, 512]
        self.obj_allowed_resolutions = [16, 32, 48, 64, 96, 128, 192, 256, 384, 512, 768, 1024, 1536, 2048, 3072, 4096, 5000]
        self._resolution_adjusting = False
        self._height_adjusting = False
        self.thumbnail_ctk_image = None
        self.build_rotation = self.app_state.get("build_rotation", "N")
        self.build_mirror = bool(self.app_state.get("build_mirror", False))
        self.last_build_bbox = None
        self.use_dithering = bool(self.app_state.get("use_dithering", True))
        self.performance_mode = self.app_state.get("performance_mode", "Balanced")
        if self.performance_mode not in {"Eco", "Balanced", "Peak"}:
            self.performance_mode = "Balanced"
        self.use_map_cache = bool(self.app_state.get("use_map_cache", True))
        self.stabilize_gravity = bool(self.app_state.get("stabilize_gravity", True))
        self.model_detail_mode = self.app_state.get("model_detail_mode", "Auto")
        if self.model_detail_mode not in {"Auto", "Fast", "Detailed"}:
            self.model_detail_mode = "Auto"
        self._closing = False
        self._last_world_render = None
        self._last_world_render_mode = None
        self._last_world_render_path = None

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.grid_columnconfigure(0, minsize=760, weight=1)
        self.grid_columnconfigure(1, minsize=420, weight=0)
        self.grid_rowconfigure(0, weight=1)

        self.map_canvas = MapCanvas(
            self,
            coordinate_callback=self._on_coordinate_selected,
            width=800,
            height=750,
        )
        self.map_canvas.grid(row=0, column=0, sticky="nsew", padx=(18, 10), pady=18)

        self.sidebar = customtkinter.CTkFrame(
            self,
            width=420,
            corner_radius=20,
            fg_color=THEME["panel"],
        )
        self.sidebar.grid(row=0, column=1, sticky="nsew", padx=(10, 18), pady=18)
        self.sidebar.grid_rowconfigure(0, weight=1)
        self.sidebar.grid_columnconfigure(0, weight=1)

        self.tabview = customtkinter.CTkTabview(
            self.sidebar,
            fg_color=THEME["panel"],
            segmented_button_selected_color=THEME["accent"],
            segmented_button_selected_hover_color=THEME["accent_hover"],
            segmented_button_unselected_color=THEME["card"],
            segmented_button_unselected_hover_color=THEME["card_alt"],
            text_color=THEME["text"],
        )
        self.tabview.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.tabview.add("Build")
        self.tabview.add("Settings")
        self.tabview.add("Materials")

        for tab_name in ("Build", "Settings", "Materials"):
            try:
                self.tabview.tab(tab_name).configure(fg_color=THEME["panel"])
            except Exception:
                pass

        self.content = customtkinter.CTkScrollableFrame(
            self.tabview.tab("Build"),
            border_width=0,
            fg_color=THEME["panel"],
            scrollbar_fg_color=THEME["panel"],
            scrollbar_button_color=THEME["subtle"],
            scrollbar_button_hover_color=THEME["muted"],
        )
        self.content.pack(fill="both", expand=True)
        self.settings_content = customtkinter.CTkScrollableFrame(
            self.tabview.tab("Settings"),
            border_width=0,
            fg_color=THEME["panel"],
            scrollbar_fg_color=THEME["panel"],
            scrollbar_button_color=THEME["subtle"],
            scrollbar_button_hover_color=THEME["muted"],
        )
        self.settings_content.pack(fill="both", expand=True)
        self.materials_content = customtkinter.CTkScrollableFrame(
            self.tabview.tab("Materials"),
            border_width=0,
            fg_color=THEME["panel"],
            scrollbar_fg_color=THEME["panel"],
            scrollbar_button_color=THEME["subtle"],
            scrollbar_button_hover_color=THEME["muted"],
        )
        self.materials_content.pack(fill="both", expand=True)

        for scrollable in (self.content, self.settings_content, self.materials_content):
            self._tune_scrollable_surface(scrollable)

        self._build_sidebar()
        self._set_connection_status("gray")
        self._update_resolution_labels()
        self._refresh_asset_ui()
        self._refresh_recent_lists()
        self._update_build_button_state()

    def _safe_after(self, callback):
        if self._closing:
            return
        try:
            self.after(0, callback)
        except Exception:
            pass

    def _on_close(self):
        self._closing = True
        try:
            self.destroy()
        except Exception:
            pass

    def _tune_scrollable_surface(self, scrollable):
        """Use solid surfaces on Windows to avoid scroll ghosting in CTk canvases."""
        try:
            scrollable.configure(
                fg_color=THEME["panel"],
                border_width=0,
                scrollbar_fg_color=THEME["panel"],
                scrollbar_button_color=THEME["subtle"],
                scrollbar_button_hover_color=THEME["muted"],
            )
        except Exception:
            pass
        parent_frame = getattr(scrollable, "_parent_frame", None)
        if parent_frame is not None:
            try:
                parent_frame.configure(
                    fg_color=THEME["panel"],
                    bg_color=THEME["panel"],
                    border_width=0,
                    border_color=THEME["panel"],
                )
            except Exception:
                pass
        canvas = getattr(scrollable, "_parent_canvas", None)
        if canvas is not None:
            try:
                canvas.configure(bg=THEME["panel"], highlightthickness=0, bd=0)
            except Exception:
                pass
        scrollbar = getattr(scrollable, "_scrollbar", None)
        if scrollbar is not None:
            try:
                scrollbar.configure(
                    fg_color=THEME["panel"],
                    button_color=THEME["subtle"],
                    button_hover_color=THEME["muted"],
                )
            except Exception:
                pass

    def _build_sidebar(self):
        header = customtkinter.CTkFrame(
            self.content,
            fg_color=THEME["panel"],
            corner_radius=0,
        )
        header.pack(fill="x", padx=20, pady=(18, 14))

        customtkinter.CTkLabel(
            header,
            text="MC Image Builder",
            font=customtkinter.CTkFont(size=26, weight="bold"),
            text_color=THEME["text"],
        ).pack(anchor="w")
        customtkinter.CTkLabel(
            header,
            text="Pixel art -> Minecraft",
            font=customtkinter.CTkFont(size=12),
            text_color=THEME["muted"],
        ).pack(anchor="w", pady=(2, 0))

        self._add_separator()

        self.world_section = self._create_section("World")
        self.world_button = customtkinter.CTkButton(
            self.world_section,
            text="Load World Folder",
            height=42,
            fg_color=THEME["accent"], hover_color=THEME["accent_hover"], text_color=THEME["accent_text"],
            command=self._pick_world_folder,
        )
        self.world_button.pack(fill="x")
        self.world_name_label = self._small_label(self.world_section, "No world selected")
        self.world_name_label.pack(anchor="w", fill="x", pady=(8, 0))

        world_tools = customtkinter.CTkFrame(self.world_section, fg_color="transparent")
        world_tools.pack(fill="x", pady=(10, 0))
        world_tools.grid_columnconfigure(0, weight=1)
        world_tools.grid_columnconfigure(1, weight=1)

        self.open_world_folder_button = customtkinter.CTkButton(
            world_tools,
            text="Open World Folder",
            height=34,
            fg_color=THEME["card_alt"],
            hover_color=THEME["input"],
            text_color=THEME["text"],
            command=self._open_current_world_folder,
        )
        self.open_world_folder_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.reload_world_button = customtkinter.CTkButton(
            world_tools,
            text="Reload Last World",
            height=34,
            fg_color=THEME["card_alt"],
            hover_color=THEME["input"],
            text_color=THEME["text"],
            command=self._reload_last_world,
        )
        self.reload_world_button.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.recent_worlds_title = self._small_label(self.world_section, "Recent worlds", color=THEME["subtle"])
        self.recent_worlds_title.pack(anchor="w", pady=(10, 0))
        self.recent_worlds_frame = customtkinter.CTkFrame(self.world_section, fg_color="transparent")
        self.recent_worlds_frame.pack(fill="x", pady=(6, 0))

        self.world_rendering_label = self._small_label(
            self.world_section,
            "Rendering map...",
            color=THEME["accent"],
        )
        self.world_progress_bar = customtkinter.CTkProgressBar(
            self.world_section,
            height=12,
            corner_radius=8,
            progress_color=THEME["accent"], fg_color=THEME["card_alt"],
        )
        self.world_progress_bar.set(0)
        self.world_progress_label = self._small_label(
            self.world_section,
            "Scanning chunks... 0 / 0 (0%)",
            color=THEME["accent"],
        )
        self.world_loaded_label = self._small_label(
            self.world_section,
            "Loaded world",
            color=THEME["success"],
        )
        self.world_error_label = self._small_label(
            self.world_section,
            "",
            color=THEME["error"],
        )

        self._add_separator()

        self.image_section = self._create_section("Asset")
        customtkinter.CTkLabel(
            self.image_section,
            text="Source Type",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(0, 4))

        self.source_type_control = customtkinter.CTkSegmentedButton(
            self.image_section,
            values=["Image", "3D Model"],
            selected_color=THEME["accent"], unselected_color=THEME["card"], selected_hover_color=THEME["accent_hover"], command=self._on_source_type_change,
        )
        self.source_type_control.pack(fill="x", pady=(0, 12))
        self.source_type_control.set(self.source_type)

        self.image_button = customtkinter.CTkButton(
            self.image_section,
            text="Pick Image",
            height=42,
            fg_color=THEME["accent"], hover_color=THEME["accent_hover"], text_color=THEME["accent_text"],
            command=self._pick_asset,
        )
        self.image_button.pack(fill="x")
        self.image_name_label = self._small_label(self.image_section, "No image selected")
        self.image_name_label.pack(anchor="w", fill="x", pady=(8, 8))
        self.image_error_label = self._small_label(self.image_section, "", color=THEME["error"])

        asset_tools = customtkinter.CTkFrame(self.image_section, fg_color="transparent")
        asset_tools.pack(fill="x", pady=(0, 0))
        asset_tools.grid_columnconfigure(0, weight=1)
        asset_tools.grid_columnconfigure(1, weight=1)

        self.open_asset_folder_button = customtkinter.CTkButton(
            asset_tools,
            text="Open Asset Folder",
            height=34,
            fg_color=THEME["card_alt"],
            hover_color=THEME["input"],
            text_color=THEME["text"],
            command=self._open_current_asset_folder,
        )
        self.open_asset_folder_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.reload_asset_button = customtkinter.CTkButton(
            asset_tools,
            text="Reload Last Asset",
            height=34,
            fg_color=THEME["card_alt"],
            hover_color=THEME["input"],
            text_color=THEME["text"],
            command=self._reload_last_asset,
        )
        self.reload_asset_button.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.recent_assets_title = self._small_label(self.image_section, "Recent assets", color=THEME["subtle"])
        self.recent_assets_title.pack(anchor="w", pady=(10, 0))
        self.recent_assets_frame = customtkinter.CTkFrame(self.image_section, fg_color="transparent")
        self.recent_assets_frame.pack(fill="x", pady=(6, 0))

        self.thumbnail_label = customtkinter.CTkLabel(
            self.image_section,
            text="",
            fg_color=THEME["card_alt"],
            corner_radius=14,
            width=112,
            height=112,
        )

        self.resolution_title_label = customtkinter.CTkLabel(
            self.image_section,
            text="Resolution (blocks per side)",
            text_color=THEME["text"],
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
            button_color=THEME["accent"], button_hover_color=THEME["accent_hover"], progress_color=THEME["accent"], command=self._on_resolution_change,
        )
        self.resolution_slider.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.resolution_slider.set(self.current_resolution)

        self.resolution_value_label = customtkinter.CTkLabel(
            slider_row,
            text="64 blocks",
            width=82,
            anchor="e",
            text_color=THEME["accent"],
            font=customtkinter.CTkFont(size=12, weight="bold"),
        )
        self.resolution_value_label.grid(row=0, column=1, sticky="e")

        self.total_blocks_label = self._small_label(self.image_section, "Total blocks: 4096")
        self.total_blocks_label.pack(anchor="w", pady=(4, 0))

        self.build_style_title_label = customtkinter.CTkLabel(
            self.image_section,
            text="Build Style",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        )
        self.build_style_title_label.pack(anchor="w", pady=(14, 4))

        self.build_style_control = customtkinter.CTkSegmentedButton(
            self.image_section,
            values=["Flat", "3D Relief", "3D Cake"],
            selected_color=THEME["accent"], unselected_color=THEME["card"], selected_hover_color=THEME["accent_hover"], command=self._on_build_style_change,
        )
        self.build_style_control.pack(fill="x")
        self.build_style_control.set(self.build_style)

        self.flat_options_frame = customtkinter.CTkFrame(self.image_section, fg_color="transparent")
        self.dither_var = customtkinter.BooleanVar(value=self.use_dithering)
        self.dither_check = customtkinter.CTkCheckBox(
            self.flat_options_frame,
            text="Floyd-Steinberg Dithering",
            variable=self.dither_var,
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=13),
            fg_color=THEME["accent"], hover_color=THEME["accent_hover"],
            command=self._on_dither_toggle
        )
        self.dither_check.pack(anchor="w", pady=(14, 4))
        self.dither_hint_label = self._small_label(
            self.flat_options_frame,
            "Improves color gradients by blending pixels.",
        )
        self.dither_hint_label.pack(anchor="w", pady=(0, 0))

        self.height_options_frame = customtkinter.CTkFrame(self.image_section, fg_color="transparent")

        customtkinter.CTkLabel(
            self.height_options_frame,
            text="3D Height",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(14, 4))

        height_row = customtkinter.CTkFrame(self.height_options_frame, fg_color="transparent")
        height_row.pack(fill="x")
        height_row.grid_columnconfigure(0, weight=1)

        self.height_slider = customtkinter.CTkSlider(
            height_row,
            from_=1,
            to=32,
            button_color=THEME["accent"], button_hover_color=THEME["accent_hover"], progress_color=THEME["accent"], command=self._on_height_change,
        )
        self.height_slider.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.height_slider.set(self.max_height)

        self.height_value_label = customtkinter.CTkLabel(
            height_row,
            text="8 blocks",
            width=82,
            anchor="e",
            text_color=THEME["accent"],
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
            text="3D Model Block",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(14, 4))

        self.obj_block_entry = customtkinter.CTkEntry(self.obj_options_frame, height=40, fg_color=THEME["input"], border_color=THEME["line"], text_color=THEME["text"])
        self.obj_block_entry.pack(fill="x")
        self.obj_block_entry.insert(0, self.obj_block_name)

        self.obj_hint_label = self._small_label(
            self.obj_options_frame,
            "Used when OBJ/STL/BLEND/FBX has no texture. Textured OBJ and GLTF files auto-map colors. Very large models may auto-cap size in Fast/Auto mode.",
        )
        self.obj_hint_label.pack(anchor="w", pady=(4, 0))

        self._add_separator()

        self.placement_section = self._create_section("Placement")
        coords_row = customtkinter.CTkFrame(self.placement_section, fg_color="transparent")
        coords_row.pack(fill="x")
        coords_row.grid_columnconfigure(0, weight=1)
        coords_row.grid_columnconfigure(1, weight=1)

        self.x_label = customtkinter.CTkLabel(
            coords_row,
            text="X: --",
            anchor="w",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        )
        self.x_label.grid(row=0, column=0, sticky="w")
        self.z_label = customtkinter.CTkLabel(
            coords_row,
            text="Z: --",
            anchor="w",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        )
        self.z_label.grid(row=0, column=1, sticky="w")

        customtkinter.CTkLabel(
            self.placement_section,
            text="Y (height):",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", pady=(12, 4))

        self.y_entry = customtkinter.CTkEntry(self.placement_section, height=40, fg_color=THEME["input"], border_color=THEME["line"], text_color=THEME["text"])
        self.y_entry.pack(fill="x")
        self.y_entry.insert(0, str(BUILD_Y))

        self.placement_hint = self._small_label(
            self.placement_section,
            "Click the map to set X and Z",
        )
        self.placement_hint.pack(anchor="w", pady=(6, 0))

        customtkinter.CTkLabel(
            self.placement_section,
            text="Orientation",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(14, 4))

        self.rotation_control = customtkinter.CTkSegmentedButton(
            self.placement_section,
            values=["N", "E", "S", "W"],
            selected_color=THEME["accent"],
            unselected_color=THEME["card"],
            selected_hover_color=THEME["accent_hover"],
            command=self._on_rotation_change,
        )
        self.rotation_control.pack(fill="x")
        self.rotation_control.set(self.build_rotation)

        self.mirror_var = customtkinter.StringVar(value="on" if self.build_mirror else "off")
        self.mirror_check = customtkinter.CTkCheckBox(
            self.placement_section,
            text="Mirror (flip horizontal)",
            variable=self.mirror_var,
            onvalue="on",
            offvalue="off",
            text_color=THEME["text"],
            fg_color=THEME["accent"],
            hover_color=THEME["accent_hover"],
            command=self._on_mirror_toggle,
        )
        self.mirror_check.pack(anchor="w", pady=(8, 0))

        self._add_separator()

        self.connection_section = self._create_section("Connection")
        connection_row = customtkinter.CTkFrame(self.connection_section, fg_color="transparent")
        connection_row.pack(fill="x")
        connection_row.grid_columnconfigure(1, weight=1)

        self.connection_canvas = tk.Canvas(
            connection_row,
            width=10,
            height=10,
            bg=THEME["panel"],
            highlightthickness=0,
            bd=0,
        )
        self.connection_canvas.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.connection_dot = self.connection_canvas.create_oval(1, 1, 9, 9, fill=THEME["subtle"], outline="")

        customtkinter.CTkLabel(
            connection_row,
            text=f"{RCON_HOST}:{RCON_PORT}",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=12),
        ).grid(row=0, column=1, sticky="w")

        self.connection_button = customtkinter.CTkButton(
            self.connection_section,
            text="Test Connection",
            height=40,
            fg_color=THEME["accent"], hover_color=THEME["accent_hover"], text_color=THEME["accent_text"],
            command=self._test_connection,
        )
        self.connection_button.pack(fill="x", pady=(10, 0))
        self.connection_status_label = self._small_label(self.connection_section, "")
        self.connection_status_label.pack(anchor="w", fill="x", pady=(8, 0))

        self.settings_section = customtkinter.CTkFrame(
            self.settings_content,
            fg_color=THEME["card"],
            corner_radius=18,
            border_width=0,
            border_color=THEME["card"],
        )
        self.settings_section.pack(fill="x", padx=20, pady=(20, 20))

        customtkinter.CTkLabel(
            self.settings_section,
            text="Settings",
            font=customtkinter.CTkFont(size=18, weight="bold"),
            text_color=THEME["text"],
        ).pack(anchor="w", pady=(0, 8))

        customtkinter.CTkLabel(
            self.settings_section,
            text="Performance",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(0, 4))

        self.performance_control = customtkinter.CTkSegmentedButton(
            self.settings_section,
            values=["Eco", "Balanced", "Peak"],
            selected_color=THEME["accent"],
            unselected_color=THEME["card"],
            selected_hover_color=THEME["accent_hover"],
            command=self._on_performance_change,
        )
        self.performance_control.pack(fill="x")
        self.performance_control.set(self.performance_mode)

        self.performance_hint = self._small_label(
            self.settings_section,
            "Eco is lighter on low-end PCs. Peak renders a denser terrain map on stronger hardware.",
        )
        self.performance_hint.pack(anchor="w", pady=(6, 0))

        customtkinter.CTkLabel(
            self.settings_section,
            text="Quick Presets",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(16, 4))

        self.quick_preset_control = customtkinter.CTkSegmentedButton(
            self.settings_section,
            values=["Everyday", "Huge 3D", "Quality"],
            selected_color=THEME["accent"],
            unselected_color=THEME["card"],
            selected_hover_color=THEME["accent_hover"],
            command=self._apply_quick_preset,
        )
        self.quick_preset_control.pack(fill="x")
        self.quick_preset_control.set("Everyday")

        self.quick_preset_hint = self._small_label(
            self.settings_section,
            "Everyday keeps the app balanced, Huge 3D favors speed on large models, and Quality pushes visuals harder.",
        )
        self.quick_preset_hint.pack(anchor="w", pady=(6, 0))

        self.cache_var = customtkinter.StringVar(value="on" if self.use_map_cache else "off")
        self.cache_check = customtkinter.CTkCheckBox(
            self.settings_section,
            text="Use cached terrain maps",
            variable=self.cache_var,
            onvalue="on",
            offvalue="off",
            text_color=THEME["text"],
            fg_color=THEME["accent"],
            hover_color=THEME["accent_hover"],
            command=self._on_cache_toggle,
        )
        self.cache_check.pack(anchor="w", pady=(12, 0))

        self.cache_hint = self._small_label(
            self.settings_section,
            "Stored in AppData so worlds you already opened can load much faster next time.",
        )
        self.cache_hint.pack(anchor="w", pady=(6, 0))

        cache_actions = customtkinter.CTkFrame(self.settings_section, fg_color="transparent")
        cache_actions.pack(fill="x", pady=(10, 0))
        cache_actions.grid_columnconfigure(0, weight=1)
        cache_actions.grid_columnconfigure(1, weight=1)

        self.clear_world_cache_button = customtkinter.CTkButton(
            cache_actions,
            text="Clear This World Cache",
            height=36,
            fg_color=THEME["card_alt"],
            hover_color=THEME["input"],
            text_color=THEME["text"],
            command=self._clear_current_world_cache,
        )
        self.clear_world_cache_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.clear_all_cache_button = customtkinter.CTkButton(
            cache_actions,
            text="Clear All Cache",
            height=36,
            fg_color=THEME["card_alt"],
            hover_color=THEME["input"],
            text_color=THEME["text"],
            command=self._clear_all_world_cache,
        )
        self.clear_all_cache_button.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.cache_location_label = self._small_label(
            self.settings_section,
            f"Cache folder: {CACHE_ROOT}",
            color=THEME["subtle"],
        )
        self.cache_location_label.pack(anchor="w", pady=(6, 0))

        self.open_cache_folder_button = customtkinter.CTkButton(
            self.settings_section,
            text="Open Cache Folder",
            height=36,
            fg_color=THEME["card_alt"],
            hover_color=THEME["input"],
            text_color=THEME["text"],
            command=self._open_cache_folder,
        )
        self.open_cache_folder_button.pack(fill="x", pady=(10, 0))

        self.cache_status_label = self._small_label(
            self.settings_section,
            "",
            color=THEME["muted"],
        )

        self.gravity_var = customtkinter.StringVar(value="on" if self.stabilize_gravity else "off")
        self.gravity_check = customtkinter.CTkCheckBox(
            self.settings_section,
            text="Stabilize falling blocks",
            variable=self.gravity_var,
            onvalue="on",
            offvalue="off",
            text_color=THEME["text"],
            fg_color=THEME["accent"],
            hover_color=THEME["accent_hover"],
            command=self._on_gravity_toggle,
        )
        self.gravity_check.pack(anchor="w", pady=(8, 0))

        self.gravity_hint = self._small_label(
            self.settings_section,
            "Gravel, sand, and concrete powder are swapped to stable look-alikes while building.",
        )
        self.gravity_hint.pack(anchor="w", pady=(6, 0))

        customtkinter.CTkLabel(
            self.settings_section,
            text="3D Model Detail",
            text_color=THEME["text"],
            font=customtkinter.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", pady=(16, 4))

        self.model_detail_control = customtkinter.CTkSegmentedButton(
            self.settings_section,
            values=["Auto", "Fast", "Detailed"],
            selected_color=THEME["accent"],
            unselected_color=THEME["card"],
            selected_hover_color=THEME["accent_hover"],
            command=self._on_model_detail_change,
        )
        self.model_detail_control.pack(fill="x")
        self.model_detail_control.set(self.model_detail_mode)

        self.model_detail_hint = self._small_label(
            self.settings_section,
            "Fast keeps huge GLB files practical. Detailed keeps more tiny geometry but can take much longer.",
        )
        self.model_detail_hint.pack(anchor="w", pady=(6, 0))

        self.build_section = customtkinter.CTkFrame(self.content, fg_color="transparent")
        self.build_section.pack(fill="x", padx=20, pady=(16, 18))

        self.build_button = customtkinter.CTkButton(
            self.build_section,
            text="  BUILD  ",
            height=50,
            font=customtkinter.CTkFont(size=18, weight="bold"),
            fg_color=THEME["accent"],
            hover_color=THEME["accent_hover"],
            text_color=THEME["accent_text"],
            state="disabled",
            command=self._start_build,
        )
        self.build_button.pack(fill="x")

        self.progress_bar = customtkinter.CTkProgressBar(
            self.build_section,
            height=14,
            corner_radius=8,
            progress_color=THEME["accent"], fg_color=THEME["card_alt"],
        )
        self.progress_bar.set(0)
        self.build_status_label = self._small_label(self.build_section, "")

        self.undo_button = customtkinter.CTkButton(
            self.build_section,
            text="Undo Last Build",
            height=40,
            fg_color=THEME["card_alt"],
            hover_color=THEME["card_alt"],
            text_color=THEME["accent"],
            state="disabled",
            command=self._start_undo,
        )

        self.materials_section = customtkinter.CTkFrame(
            self.materials_content,
            fg_color=THEME["card"],
            corner_radius=18,
            border_width=0,
            border_color=THEME["card"],
        )
        self.materials_section.pack(fill="x", padx=20, pady=(20, 20))

        customtkinter.CTkLabel(
            self.materials_section,
            text="Materials",
            font=customtkinter.CTkFont(size=18, weight="bold"),
            text_color=THEME["text"],
        ).pack(anchor="w", pady=(0, 8))

        self.materials_text = customtkinter.CTkTextbox(
            self.materials_section,
            height=180,
            fg_color=THEME["input"],
            text_color=THEME["text"],
            font=customtkinter.CTkFont(family="Consolas", size=11),
            corner_radius=12,
            border_width=1,
            border_color=THEME["line"],
        )
        self.materials_text.pack(fill="x")
        self.materials_text.configure(state="disabled")

    def _create_section(self, title):
        section = customtkinter.CTkFrame(
            self.content,
            fg_color=THEME["card"],
            corner_radius=18,
            border_width=0,
            border_color=THEME["card"],
        )
        section.pack(fill="x", padx=20, pady=(14, 14))

        customtkinter.CTkLabel(
            section,
            text=title,
            font=customtkinter.CTkFont(size=18, weight="bold"),
            text_color=THEME["text"],
        ).pack(anchor="w", pady=(0, 8))
        return section

    def _small_label(self, parent, text, color=THEME["muted"]):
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
            fg_color=THEME["card_alt"],
            corner_radius=0,
        ).pack(fill="x", padx=28, pady=(2, 2))

    def _truncate_path(self, value):
        if len(value) <= 44:
            return value
        return f"...{value[-41:]}"

    def _save_app_state(self):
        _save_saved_state(
            {
                "recent_worlds": self.recent_worlds[:6],
                "recent_assets": self.recent_assets[:6],
                "performance_mode": self.performance_mode,
                "use_map_cache": self.use_map_cache,
                "stabilize_gravity": self.stabilize_gravity,
                "model_detail_mode": self.model_detail_mode,
                "use_dithering": self.use_dithering,
                "build_rotation": self.build_rotation,
                "build_mirror": self.build_mirror,
            }
        )

    def _remember_recent(self, kind, path):
        normalized = os.path.abspath(path)
        target = self.recent_worlds if kind == "world" else self.recent_assets
        if normalized in target:
            target.remove(normalized)
        target.insert(0, normalized)
        del target[6:]
        self._refresh_recent_lists()
        self._save_app_state()

    def _refresh_recent_lists(self):
        self._refresh_recent_buttons(
            self.recent_worlds_frame,
            self.recent_worlds,
            self._open_recent_world,
            "No recent worlds yet.",
        )
        self._refresh_recent_buttons(
            self.recent_assets_frame,
            self.recent_assets,
            self._open_recent_asset,
            "No recent assets yet.",
        )

    def _refresh_recent_buttons(self, frame, items, callback, empty_text):
        for child in frame.winfo_children():
            child.destroy()

        available_items = [path for path in items if os.path.exists(path)]
        if not available_items:
            self._small_label(frame, empty_text, color=THEME["muted"]).pack(anchor="w")
            return

        for path in available_items[:4]:
            button = customtkinter.CTkButton(
                frame,
                text=self._truncate_path(os.path.basename(path) or path),
                height=30,
                anchor="w",
                fg_color=THEME["card_alt"],
                hover_color=THEME["input"],
                text_color=THEME["text"],
                command=lambda p=path: callback(p),
            )
            button.pack(fill="x", pady=(0, 6))

    def _open_path_in_explorer(self, path):
        target = path
        if not target:
            return
        if not os.path.isdir(target):
            target = os.path.dirname(target)
        if not target or not os.path.exists(target):
            return
        try:
            os.startfile(target)
        except Exception as exc:
            messagebox.showerror("Open Folder", f"Could not open the folder.\n\n{exc}")

    def _open_current_world_folder(self):
        if self.world_path:
            self._open_path_in_explorer(self.world_path)

    def _open_current_asset_folder(self):
        if self.image_path:
            self._open_path_in_explorer(self.image_path)

    def _open_cache_folder(self):
        self._open_path_in_explorer(CACHE_ROOT)

    def _reload_last_world(self):
        if self.recent_worlds:
            self._open_recent_world(self.recent_worlds[0])

    def _reload_last_asset(self):
        if self.recent_assets:
            self._open_recent_asset(self.recent_assets[0])

    def _open_recent_world(self, path):
        if not os.path.isdir(path):
            self.cache_status_label.configure(
                text="That world path no longer exists.",
                text_color=THEME["warning"],
            )
            self._show_label(self.cache_status_label, pady=(8, 0))
            return
        self._pick_world_folder_execute(path)

    def _asset_source_type_for_path(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        if ext in {".obj", ".glb", ".gltf", ".stl", ".blend", ".fbx"}:
            return "3D Model"
        return "Image"

    def _open_recent_asset(self, path):
        if not os.path.isfile(path):
            self.image_error_label.configure(text="That asset path no longer exists.")
            self._show_label(self.image_error_label)
            return
        desired_type = self._asset_source_type_for_path(path)
        if desired_type != self.source_type:
            self.source_type_control.set(desired_type)
            self._on_source_type_change(desired_type)
        self._load_asset_path(path)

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
        allowed = self.obj_allowed_resolutions if self.source_type == "3D Model" else self.allowed_resolutions
        return min(allowed, key=lambda item: abs(item - float(value)))

    def _update_resolution_labels(self):
        self.resolution_value_label.configure(text=f"{self.current_resolution} blocks")
        footprint = self.current_resolution * self.current_resolution
        if self.source_type == "3D Model":
            self.total_blocks_label.configure(
                text=f"Voxel model up to {self.current_resolution} blocks on its longest side"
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
        if self.source_type == "Image" and self.build_style == "Flat":
            if not self.flat_options_frame.winfo_manager():
                self.flat_options_frame.pack(fill="x", pady=(0, 0))
        else:
            if self.flat_options_frame.winfo_manager():
                self.flat_options_frame.pack_forget()

        if self.source_type == "Image" and self.build_style in {"3D Relief", "3D Cake"}:
            if not self.height_options_frame.winfo_manager():
                self.height_options_frame.pack(fill="x", pady=(0, 0))
        else:
            if self.height_options_frame.winfo_manager():
                self.height_options_frame.pack_forget()

        if self.source_type == "3D Model":
            if self.height_options_frame.winfo_manager():
                self.height_options_frame.pack_forget()

        if self.build_style == "3D Cake":
            self.height_hint_label.configure(text="Builds a layered round 3D model from the image silhouette.")
        elif self.build_style == "3D Relief":
            self.height_hint_label.configure(text="Brighter pixels become taller columns.")
        else:
            self.height_hint_label.configure(text="Brighter pixels become taller columns.")

    def _refresh_asset_ui(self):
        if self.source_type == "3D Model":
            self.image_button.configure(text="Pick 3D Model")
            self.resolution_title_label.configure(text="Max Size (blocks)")
            self.resolution_slider.configure(from_=min(self.obj_allowed_resolutions), to=max(self.obj_allowed_resolutions))
            self.image_name_label.configure(
                text="No model selected" if not self.image_path else self._truncate_path(os.path.basename(self.image_path))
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
        self._update_preview()

    def _on_source_type_change(self, value):
        self.source_type = value
        self.image_path = None
        self.image_error_label.configure(text="")
        self._hide_label(self.image_error_label)
        self.thumbnail_ctk_image = None
        self.thumbnail_label.configure(image=None, text="")
        self.map_canvas.clear_preview_source()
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
            "gray": THEME["subtle"],
            "green": THEME["success"],
            "red": THEME["error"],
        }
        self.connection_canvas.itemconfigure(self.connection_dot, fill=color_map.get(state, "#64748b"))

    def _reset_selection(self):
        self.selected_x = None
        self.selected_z = None
        self.x_label.configure(text="X: --")
        self.z_label.configure(text="Z: --")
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
        self._update_preview()

    def _pick_world_folder(self):
        selected_folder = filedialog.askdirectory(title="Select Minecraft World Folder")
        if not selected_folder:
            return
        self._pick_world_folder_execute(selected_folder)

    def _pick_world_folder_execute(self, selected_folder):
        same_world = (
            self.use_map_cache
            and self.world_loaded
            and self._last_world_render is not None
            and self._last_world_render_mode == self.performance_mode
            and self._last_world_render_path == os.path.abspath(selected_folder)
        )
        if same_world:
            self.world_path = selected_folder
            self.world_name_label.configure(
                text=self._truncate_path(os.path.basename(selected_folder) or selected_folder)
            )
            self._on_world_rendered(selected_folder, self._clone_world_render(self._last_world_render))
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
        self.connection_status_label.configure(text="", text_color=THEME["muted"])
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
                self._safe_after(lambda: self._update_world_progress(current, total))

            def partial_callback(result, current, total, is_final):
                self._safe_after(
                    lambda r=result, c=current, t=total, done=is_final: self._on_world_partially_ready(r, c, t, done)
                )

            result = render_world_map(
                world_path,
                progress_callback=progress_callback,
                use_cache=self.use_map_cache,
                performance_mode=self.performance_mode,
                partial_callback=partial_callback,
                interactive_chunk_target=12000,
            )
            self._safe_after(lambda: self._on_world_rendered(world_path, result))
        except Exception as exc:
            self._safe_after(lambda e=str(exc): self._on_world_render_failed(e))

    def _update_world_progress(self, current, total):
        progress = current / total if total else 0
        self.world_progress_bar.set(progress)
        percent = int(round(progress * 100)) if total else 0
        self.world_progress_label.configure(
            text=f"Scanning chunks... {current} / {total} ({percent}%)"
        )

    def _on_world_partially_ready(self, result, current, total, is_final):
        image, scale_x, scale_z, origin_x, origin_z = result
        preserve_view = self.world_loaded
        self.map_canvas.load_map(
            image,
            scale_x,
            scale_z,
            origin_x,
            origin_z,
            preserve_view=preserve_view,
        )
        if not self.world_loaded:
            self.world_loaded = True
            self._hide_label(self.world_error_label)
            self._show_label(self.world_loaded_label)
            self.world_loaded_label.configure(
                text="Partial map ready - remaining chunks loading in background",
                text_color=THEME["warning"],
            )
            self._update_build_button_state()
        if not is_final:
            percent = int(round((current / total) * 100)) if total else 0
            self.world_rendering_label.configure(
                text=f"Map is usable now. Loading the rest in background... {percent}%"
            )

    def _on_world_rendered(self, world_path, result):
        image, scale_x, scale_z, origin_x, origin_z = result
        preserve_view = self.world_loaded
        self.world_path = world_path
        self.world_loaded = True
        self._last_world_render = self._clone_world_render(result)
        self._last_world_render_mode = self.performance_mode
        self._last_world_render_path = os.path.abspath(world_path)
        self.map_canvas.load_map(
            image,
            scale_x,
            scale_z,
            origin_x,
            origin_z,
            preserve_view=preserve_view,
        )
        self._hide_label(self.world_rendering_label)
        self._show_world_progress(False)
        self._hide_label(self.world_error_label)
        self._show_label(self.world_loaded_label)
        self.world_loaded_label.configure(text="Loaded world", text_color=THEME["success"])
        self.world_button.configure(state="normal")
        self._set_connection_status("gray")
        self._update_build_button_state()
        self._remember_recent("world", world_path)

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
        if self.source_type == "3D Model":
            file_path = filedialog.askopenfilename(
                title="Select 3D Model",
                filetypes=[
                    ("3D Models", "*.obj *.glb *.gltf *.stl *.blend *.fbx"),
                    ("OBJ Files", "*.obj"),
                    ("GLTF Files", "*.glb *.gltf"),
                    ("STL Files", "*.stl"),
                    ("Blender Files", "*.blend"),
                    ("FBX Files", "*.fbx"),
                    ("All Files", "*.*"),
                ],
            )
        else:
            file_path = filedialog.askopenfilename(
                title="Select Image",
                filetypes=[
                    ("Image Files", "*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff *.tga *.ico"),
                    ("PNG", "*.png"),
                    ("JPEG", "*.jpg *.jpeg"),
                    ("Bitmap", "*.bmp"),
                    ("WebP", "*.webp"),
                    ("GIF", "*.gif"),
                    ("TIFF", "*.tif *.tiff"),
                    ("Targa", "*.tga"),
                    ("Icon", "*.ico"),
                ],
            )
        if not file_path:
            return

        self._load_asset_path(file_path)

    def _load_asset_path(self, file_path):
        if not file_path:
            return

        if self.source_type == "3D Model":
            try:
                if file_path.lower().endswith((".glb", ".gltf", ".stl", ".fbx")):
                    with open(file_path, "rb") as f:
                        header = f.read(12)
                    if not header:
                        raise RuntimeError("The file is empty.")
                elif file_path.lower().endswith(".blend"):
                    if not os.path.getsize(file_path):
                        raise RuntimeError("The BLEND file is empty.")
                else:
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as obj_file:
                        first_bytes = obj_file.read(256)
                    if not first_bytes:
                        raise RuntimeError("The model file is empty.")
            except Exception as exc:
                self.image_path = None
                self.image_error_label.configure(text=f"Could not load model: {exc}")
                self._show_label(self.image_error_label)
                self._show_thumbnail(False)
                self.map_canvas.clear_preview_source()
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
                self.map_canvas.clear_preview_source()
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
        self._update_preview()
        self._remember_recent("asset", file_path)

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
        self.connection_status_label.configure(text="Testing connection...", text_color=THEME["accent"])
        threading.Thread(target=self._test_connection_thread, daemon=True).start()

    def _test_connection_thread(self):
        rcon = None
        try:
            rcon = create_rcon_client(timeout=5)
            rcon.connect()
            self._safe_after(self._on_connection_success)
        except Exception as exc:
            self._safe_after(lambda: self._on_connection_failure(str(exc)))
        finally:
            if rcon is not None:
                try:
                    rcon.disconnect()
                except Exception:
                    pass

    def _on_connection_success(self):
        self.connection_button.configure(state="normal")
        self._set_connection_status("green")
        self.connection_status_label.configure(text="Connected!", text_color=THEME["success"])

    def _on_connection_failure(self, error_message=None):
        self.connection_button.configure(state="normal")
        self._set_connection_status("red")
        if error_message:
            message = f"Connection failed: {error_message}"
        else:
            message = RCON_ERROR_MESSAGE
        self.connection_status_label.configure(text=message, text_color=THEME["error"])

    def _start_build(self):
        try:
            build_y = int(self.y_entry.get().strip())
        except ValueError:
            self._show_progress(True)
            self.progress_bar.set(0)
            self.build_status_label.configure(text="Y must be a whole number.", text_color=THEME["error"])
            return

        image_path = self.image_path
        source_type = self.source_type
        resolution = self.current_resolution
        build_mode = self._build_mode_key()
        max_height = self.max_height
        rotation = self.build_rotation
        mirror = self.build_mirror
        dither = self.dither_var.get()
        stabilize_gravity = self.stabilize_gravity
        model_detail_mode = self.model_detail_mode
        obj_block_name = self.obj_block_entry.get().strip() or self.obj_block_name
        if source_type == "3D Model" and ":" not in obj_block_name:
            obj_block_name = f"minecraft:{obj_block_name}"
        start_x = self.selected_x
        start_z = self.selected_z

        self.build_button.configure(state="disabled")
        self._show_progress(True)
        self.progress_bar.set(0)
        self._hide_undo_button()
        if source_type == "3D Model":
            self.build_status_label.configure(text="Processing 3D model... 0%", text_color=THEME["accent"])
        elif build_mode == "3d_cake":
            self.build_status_label.configure(text="Processing 3D cake...", text_color=THEME["accent"])
        elif build_mode == "3d_relief":
            self.build_status_label.configure(text="Processing 3D image...", text_color=THEME["accent"])
        else:
            self.build_status_label.configure(text="Processing image...", text_color=THEME["accent"])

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
                rotation,
                mirror,
                dither,
                stabilize_gravity,
                model_detail_mode,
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
        rotation,
        mirror,
        dither,
        stabilize_gravity,
        model_detail_mode,
    ):
        try:
            if source_type == "3D Model":
                def model_progress(progress, message):
                    self._safe_after(
                        lambda p=progress, m=message: self._update_processing_progress(p, m)
                    )

                placements = process_obj_model(
                    image_path,
                    resolution,
                    obj_block_name,
                    stabilize_blocks=stabilize_gravity,
                    detail_mode=model_detail_mode,
                    progress_callback=model_progress,
                )
            else:
                with ProcessPoolExecutor(max_workers=1) as executor:
                    placements = executor.submit(
                        _prepare_build_placements,
                        image_path,
                        source_type,
                        resolution,
                        build_mode,
                        max_height,
                        obj_block_name,
                        dither=dither,
                        stabilize_gravity=stabilize_gravity,
                        model_detail_mode=model_detail_mode,
                    ).result()

            placements = self._apply_transform(placements, rotation, mirror)

            total_blocks = len(placements)
            if total_blocks == 0:
                if source_type == "3D Model":
                    raise RuntimeError("The 3D model produced no blocks to build.")
                raise RuntimeError("The image contains no visible pixels to build.")

            adjusted_build_y, y_adjusted = self._fit_build_y_to_world(placements, build_y)
            if y_adjusted:
                self._safe_after(
                    lambda original=build_y, adjusted=adjusted_build_y: self._on_build_y_auto_adjusted(original, adjusted)
                )

            bbox = compute_bounding_box(placements, start_x, adjusted_build_y, start_z)
            self._safe_after(lambda: self._on_build_prepared(total_blocks))

            def progress_callback(current, total):
                self._safe_after(lambda: self._update_build_progress(current, total))

            placed_blocks = send_to_minecraft(
                placements,
                start_x,
                adjusted_build_y,
                start_z,
                progress_callback=progress_callback,
            )
            self._safe_after(lambda: self._on_build_finished(placed_blocks, total_blocks, placements, bbox))
        except Exception as exc:
            self._safe_after(lambda e=str(exc): self._on_build_failed(e))

    def _on_build_prepared(self, total_blocks):
        self.progress_bar.set(0)
        self.build_status_label.configure(
            text=f"Placing 0 / {total_blocks} blocks...",
            text_color=THEME["accent"],
        )

    def _on_build_y_auto_adjusted(self, original_y, adjusted_y):
        try:
            self.y_entry.delete(0, "end")
            self.y_entry.insert(0, str(adjusted_y))
        except Exception:
            pass
        self.build_status_label.configure(
            text=f"Adjusted Y from {original_y} to {adjusted_y} so the full model fits in world height.",
            text_color=THEME["warning"],
        )

    def _update_processing_progress(self, progress, message):
        progress = max(0.0, min(1.0, float(progress)))
        percent = int(round(progress * 100))
        self.progress_bar.set(progress)
        self.build_status_label.configure(
            text=f"{message} {percent}%",
            text_color=THEME["accent"],
        )

    def _update_build_progress(self, current, total):
        progress = current / total if total else 1
        self.progress_bar.set(progress)
        percent = int(round(progress * 100)) if total else 100
        self.build_status_label.configure(
            text=f"Placing {current} / {total} blocks... ({percent}%)",
            text_color=THEME["accent"],
        )

    def _on_build_finished(self, placed_blocks, total_blocks, placements=None, bbox=None):
        self.progress_bar.set(1)
        if placed_blocks == total_blocks:
            self.build_status_label.configure(
                text=f"Done! {placed_blocks} blocks placed.",
                text_color=THEME["success"],
            )
        else:
            self.build_status_label.configure(
                text=f"Placed {placed_blocks} of {total_blocks} blocks.",
                text_color=THEME["warning"],
            )
        self._update_build_button_state()

        # Enable undo
        if bbox:
            self.last_build_bbox = bbox
            self._show_undo_button()

        # Show materials list
        if placements:
            self._populate_materials(placements)

    def _on_build_failed(self, error_message):
        self.progress_bar.set(0)
        self.build_status_label.configure(text=error_message, text_color=THEME["error"])
        self._update_build_button_state()

    # ------------------------------------------------------------------
    # Rotation, Mirror, Dither
    # ------------------------------------------------------------------

    def _on_rotation_change(self, value):
        self.build_rotation = value
        self._save_app_state()

    def _on_mirror_toggle(self):
        self.build_mirror = self.mirror_var.get() == "on"
        self._save_app_state()

    def _on_dither_toggle(self):
        self.use_dithering = self.dither_var.get()
        self._save_app_state()

    def _on_performance_change(self, value):
        self.performance_mode = value
        self._save_app_state()

    def _on_cache_toggle(self):
        self.use_map_cache = self.cache_var.get() == "on"
        self._save_app_state()

    def _clear_current_world_cache(self):
        if not self.world_path:
            self.cache_status_label.configure(
                text="Load a world first so I know which cache to clear.",
                text_color=THEME["warning"],
            )
            self._show_label(self.cache_status_label, pady=(8, 0))
            return
        removed = clear_cached_maps(self.world_path)
        self._last_world_render = None
        self._last_world_render_mode = None
        self._last_world_render_path = None
        self.cache_status_label.configure(
            text=f"Cleared {removed} cached file(s) for this world.",
            text_color=THEME["success"] if removed else THEME["muted"],
        )
        self._show_label(self.cache_status_label, pady=(8, 0))

    def _clear_all_world_cache(self):
        removed = clear_cached_maps()
        self._last_world_render = None
        self._last_world_render_mode = None
        self._last_world_render_path = None
        self.cache_status_label.configure(
            text=f"Cleared {removed} cached file(s) from the terrain cache.",
            text_color=THEME["success"] if removed else THEME["muted"],
        )
        self._show_label(self.cache_status_label, pady=(8, 0))

    def _on_gravity_toggle(self):
        self.stabilize_gravity = self.gravity_var.get() == "on"
        self._save_app_state()

    def _on_model_detail_change(self, value):
        self.model_detail_mode = value
        self._save_app_state()

    def _apply_quick_preset(self, value):
        if value == "Huge 3D":
            self.performance_mode = "Eco"
            self.use_map_cache = True
            self.stabilize_gravity = True
            self.model_detail_mode = "Fast"
            if self.source_type == "3D Model" and self.current_resolution > 384:
                self.current_resolution = 384
        elif value == "Quality":
            self.performance_mode = "Peak"
            self.use_map_cache = True
            self.stabilize_gravity = True
            self.model_detail_mode = "Detailed"
            self.use_dithering = True
        else:
            self.performance_mode = "Balanced"
            self.use_map_cache = True
            self.stabilize_gravity = True
            self.model_detail_mode = "Auto"

        self.performance_control.set(self.performance_mode)
        self.cache_var.set("on" if self.use_map_cache else "off")
        self.gravity_var.set("on" if self.stabilize_gravity else "off")
        self.model_detail_control.set(self.model_detail_mode)
        self.dither_var.set(bool(self.use_dithering))
        self._update_resolution_labels()
        self._save_app_state()

    @staticmethod
    def _clone_world_render(result):
        image, scale_x, scale_z, origin_x, origin_z = result
        return (image.copy(), scale_x, scale_z, origin_x, origin_z)

    @staticmethod
    def _fit_build_y_to_world(placements, build_y):
        min_offset = min(p[1] for p in placements)
        max_offset = max(p[1] for p in placements)
        build_min = build_y + min_offset
        build_max = build_y + max_offset
        world_span = WORLD_MAX_Y - WORLD_MIN_Y + 1
        model_span = max_offset - min_offset + 1

        if model_span > world_span:
            raise RuntimeError(
                f"The model is {model_span} blocks tall, which is taller than the Minecraft build height limit."
            )

        adjusted_y = build_y
        if build_max > WORLD_MAX_Y:
            adjusted_y -= build_max - WORLD_MAX_Y
        if adjusted_y + min_offset < WORLD_MIN_Y:
            adjusted_y += WORLD_MIN_Y - (adjusted_y + min_offset)

        was_adjusted = adjusted_y != build_y
        return adjusted_y, was_adjusted

    @staticmethod
    def _apply_transform(placements, rotation, mirror):
        if rotation == "N" and not mirror:
            return placements

        transformed = []
        for x, y, z, block in placements:
            if rotation == "E":
                x, z = z, -x
            elif rotation == "S":
                x, z = -x, -z
            elif rotation == "W":
                x, z = -z, x
            transformed.append((x, y, z, block))

        if transformed:
            min_x = min(p[0] for p in transformed)
            min_z = min(p[2] for p in transformed)
            transformed = [(x - min_x, y, z - min_z, b) for x, y, z, b in transformed]

        if mirror and transformed:
            max_x = max(p[0] for p in transformed)
            transformed = [(max_x - x, y, z, b) for x, y, z, b in transformed]

        return transformed

    # ------------------------------------------------------------------
    # Build preview overlay
    # ------------------------------------------------------------------

    def _update_preview(self):
        if self.image_path and self.source_type == "Image":
            try:
                with Image.open(self.image_path) as img:
                    preview = img.convert("RGBA")
                    res = min(self.current_resolution, 64)
                    preview = preview.resize((res, res), Image.LANCZOS)
                    self.map_canvas.set_preview_source(preview)
            except Exception:
                self.map_canvas.clear_preview_source()
        else:
            self.map_canvas.clear_preview_source()

    # ------------------------------------------------------------------
    # Materials list
    # ------------------------------------------------------------------

    def _populate_materials(self, placements):
        counts = Counter(block for _, _, _, block in placements)
        lines = []
        for block_name, count in counts.most_common():
            short = block_name.replace("minecraft:", "")
            lines.append(f"  {short:<30s} x{count}")
        lines.append(f"{'':>2}{'--- Total':<30s} x{len(placements)}")
        text = "\n".join(lines)

        self.materials_text.configure(state="normal")
        self.materials_text.delete("1.0", "end")
        self.materials_text.insert("1.0", text)
        self.materials_text.configure(state="disabled")

    # ------------------------------------------------------------------
    # Undo last build
    # ------------------------------------------------------------------

    def _show_undo_button(self):
        self.undo_button.configure(state="normal")
        if not self.undo_button.winfo_manager():
            self.undo_button.pack(fill="x", pady=(10, 0))

    def _hide_undo_button(self):
        self.undo_button.configure(state="disabled")
        if self.undo_button.winfo_manager():
            self.undo_button.pack_forget()

    def _start_undo(self):
        if not self.last_build_bbox:
            return
        if not messagebox.askyesno("Undo Build", "Remove the last build? This fills the area with air."):
            return

        bbox = self.last_build_bbox
        self.undo_button.configure(state="disabled")
        self._show_progress(True)
        self.progress_bar.set(0)
        self.build_status_label.configure(text="Undoing build...", text_color=THEME["accent"])

        threading.Thread(target=self._undo_thread, args=(bbox,), daemon=True).start()

    def _undo_thread(self, bbox):
        try:
            def progress_cb(current, total):
                self._safe_after(lambda: self._update_build_progress(current, total))
            clear_build_area(bbox, progress_callback=progress_cb)
            self._safe_after(self._on_undo_finished)
        except Exception as exc:
            self._safe_after(lambda e=str(exc): self._on_undo_failed(e))

    def _on_undo_finished(self):
        self.progress_bar.set(1)
        self.build_status_label.configure(text="Build removed.", text_color=THEME["success"])
        self.last_build_bbox = None
        self._hide_undo_button()
        self._update_build_button_state()

    def _on_undo_failed(self, error_message):
        self.progress_bar.set(0)
        self.build_status_label.configure(text=error_message, text_color=THEME["error"])
        self.undo_button.configure(state="normal")
        self._update_build_button_state()


if __name__ == "__main__":
    import signal

    app = MCImageBuilderApp()

    def _handle_interrupt(_signum=None, _frame=None):
        try:
            app._on_close()
        except Exception:
            pass
        os._exit(0)

    try:
        signal.signal(signal.SIGINT, _handle_interrupt)
    except Exception:
        pass

    try:
        app.mainloop()
    except KeyboardInterrupt:
        _handle_interrupt()




