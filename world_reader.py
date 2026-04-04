import os
import re
import math
import json
import gc
import hashlib
import shutil
import tempfile
from collections import OrderedDict
import amulet
import numpy
from PIL import Image, ImageEnhance, ImageFilter

REGION_PATTERN = re.compile(r"^r\.(-?\d+)\.(-?\d+)\.mca$")


def _cache_root():
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return os.path.join(local_appdata, "MCImageBuilder", "cache")
    return os.path.join(tempfile.gettempdir(), "mc_image_builder_cache")


CACHE_ROOT = _cache_root()
MAP_CACHE_VERSION = 6
OUTPUT_SIZE_BY_MODE = {
    "Eco": 512,
    "Balanced": 720,
    "Peak": 960,
}
SESSION_MAP_CACHE_LIMIT = 3
_SESSION_MAP_CACHE = OrderedDict()

KIND_DEFAULT = 0
KIND_WATER = 1
KIND_SAND = 2
KIND_GRASS = 3
KIND_STONE = 4
KIND_SNOW = 5
KIND_WOOD = 6
KIND_DIRT = 7
KIND_NETHER = 8

def _terrain_entries(entries):
    return {f"minecraft:{name}": rgb for name, rgb in entries.items()}

TERRAIN_COLOR_MAP = {}
TERRAIN_COLOR_MAP.update(
    _terrain_entries(
        {
            "white_wool": (234, 236, 237),
            "orange_wool": (241, 118, 20),
            "magenta_wool": (189, 68, 179),
            "light_blue_wool": (58, 175, 217),
            "yellow_wool": (248, 198, 39),
            "lime_wool": (112, 185, 25),
            "pink_wool": (237, 141, 172),
            "gray_wool": (62, 68, 71),
            "light_gray_wool": (142, 142, 134),
            "cyan_wool": (21, 137, 145),
            "purple_wool": (121, 42, 172),
            "blue_wool": (53, 57, 157),
            "brown_wool": (114, 71, 40),
            "green_wool": (84, 109, 27),
            "red_wool": (161, 39, 34),
            "black_wool": (20, 21, 25),

            "white_concrete": (207, 213, 214),
            "orange_concrete": (224, 97, 0),
            "magenta_concrete": (169, 48, 159),
            "light_blue_concrete": (36, 137, 199),
            "yellow_concrete": (241, 175, 21),
            "lime_concrete": (94, 168, 24),
            "pink_concrete": (214, 101, 143),
            "gray_concrete": (54, 57, 61),
            "light_gray_concrete": (125, 125, 115),
            "cyan_concrete": (21, 119, 136),
            "purple_concrete": (100, 31, 156),
            "blue_concrete": (44, 46, 143),
            "brown_concrete": (96, 59, 31),
            "green_concrete": (73, 91, 36),
            "red_concrete": (142, 32, 32),
            "black_concrete": (8, 10, 15),

            "white_terracotta": (209, 178, 161),
            "orange_terracotta": (161, 83, 37),
            "magenta_terracotta": (149, 88, 108),
            "light_blue_terracotta": (113, 108, 137),
            "yellow_terracotta": (186, 133, 35),
            "lime_terracotta": (103, 117, 53),
            "pink_terracotta": (160, 77, 78),
            "gray_terracotta": (57, 42, 35),
            "light_gray_terracotta": (135, 107, 98),
            "cyan_terracotta": (86, 91, 91),
            "purple_terracotta": (118, 70, 86),
            "blue_terracotta": (74, 59, 91),
            "brown_terracotta": (77, 51, 35),
            "green_terracotta": (76, 83, 42),
            "red_terracotta": (143, 61, 47),
            "black_terracotta": (37, 23, 16),
            "terracotta": (152, 94, 67),

            "white_glazed_terracotta": (235, 230, 211),
            "light_gray_glazed_terracotta": (154, 163, 178),
            "gray_glazed_terracotta": (83, 89, 93),
            "black_glazed_terracotta": (30, 27, 33),
            "brown_glazed_terracotta": (111, 71, 57),
            "red_glazed_terracotta": (180, 52, 43),
            "orange_glazed_terracotta": (218, 118, 54),
            "yellow_glazed_terracotta": (237, 199, 61),
            "lime_glazed_terracotta": (162, 197, 65),
            "green_glazed_terracotta": (73, 91, 36),
            "cyan_glazed_terracotta": (52, 118, 125),
            "light_blue_glazed_terracotta": (93, 166, 198),
            "blue_glazed_terracotta": (45, 50, 143),
            "purple_glazed_terracotta": (104, 49, 152),
            "magenta_glazed_terracotta": (207, 105, 165),
            "pink_glazed_terracotta": (244, 140, 168),

            "white_concrete_powder": (225, 227, 227),
            "light_gray_concrete_powder": (154, 154, 148),
            "gray_concrete_powder": (76, 81, 84),
            "black_concrete_powder": (25, 27, 32),
            "brown_concrete_powder": (125, 84, 53),
            "red_concrete_powder": (168, 54, 50),
            "orange_concrete_powder": (227, 131, 31),
            "yellow_concrete_powder": (232, 199, 54),
            "lime_concrete_powder": (125, 189, 41),
            "green_concrete_powder": (97, 119, 44),
            "cyan_concrete_powder": (36, 147, 157),
            "light_blue_concrete_powder": (74, 180, 213),
            "blue_concrete_powder": (70, 73, 166),
            "purple_concrete_powder": (131, 55, 177),
            "magenta_concrete_powder": (192, 83, 184),
            "pink_concrete_powder": (228, 153, 171),

            "oak_planks": (162, 130, 79),
            "spruce_planks": (114, 84, 48),
            "birch_planks": (195, 179, 123),
            "jungle_planks": (154, 110, 77),
            "acacia_planks": (168, 90, 50),
            "dark_oak_planks": (66, 43, 20),
            "mangrove_planks": (118, 54, 49),
            "cherry_planks": (228, 181, 179),
            "bamboo_planks": (193, 169, 87),
            "warped_planks": (43, 114, 101),
            "crimson_planks": (101, 48, 70),
            "stripped_oak_log": (143, 119, 72),
            "stripped_spruce_log": (104, 76, 40),
            "stripped_birch_log": (195, 176, 118),
            "stripped_jungle_log": (152, 106, 70),
            "stripped_acacia_log": (163, 88, 42),
            "stripped_dark_oak_log": (73, 56, 36),
            "stripped_mangrove_log": (112, 49, 44),
            "stripped_cherry_log": (225, 170, 167),
            "oak_log": (90, 68, 42),

            "stone": (125, 125, 125),
            "cobblestone": (118, 118, 118),
            "andesite": (92, 92, 92),
            "diorite": (154, 154, 154),
            "granite": (112, 79, 68),
            "tuff": (103, 103, 107),
            "deepslate": (73, 73, 74),
            "cobbled_deepslate": (55, 55, 61),
            "smooth_basalt": (84, 86, 90),
            "blackstone": (42, 35, 40),
            "calcite": (218, 210, 200),
            "dripstone_block": (235, 232, 225),
            "mud_bricks": (94, 98, 91),
            "quartz_block": (222, 222, 225),
            "bone_block": (197, 192, 185),
            "sandstone": (216, 203, 156),
            "red_sandstone": (169, 88, 33),
            "gravel": (137, 126, 126),
            "sand": (219, 211, 160),
            "red_sand": (190, 102, 31),
            "dirt": (134, 96, 67),
            "coarse_dirt": (119, 85, 59),
            "rooted_dirt": (140, 101, 75),
            "mud": (60, 57, 58),
            "clay": (160, 166, 179),
            "grass_block": (106, 127, 53),
            "moss_block": (94, 105, 55),
            "podzol": (89, 75, 43),
            "mycelium": (107, 98, 105),

            "coal_block": (20, 21, 25),
            "iron_block": (220, 220, 220),
            "gold_block": (249, 236, 78),
            "diamond_block": (96, 219, 213),
            "emerald_block": (66, 174, 150),
            "lapis_block": (41, 81, 153),
            "redstone_block": (166, 28, 22),
            "copper_block": (192, 107, 79),
            "exposed_copper": (164, 119, 83),
            "weathered_copper": (100, 160, 119),
            "oxidized_copper": (80, 187, 150),
            "obsidian": (20, 18, 29),
            "crying_obsidian": (48, 30, 48),

            "amethyst_block": (134, 97, 191),
            "prismarine": (98, 152, 149),
            "prismarine_bricks": (74, 114, 101),
            "dark_prismarine": (52, 92, 92),
            "end_stone": (221, 224, 165),
            "purpur_block": (112, 108, 138),

            "glass": (175, 212, 219),
            "snow_block": (249, 255, 254),
            "snow": (249, 255, 254),
            "ice": (138, 196, 255),
            "packed_ice": (141, 180, 250),
            "blue_ice": (116, 167, 253),

            "netherrack": (111, 54, 52),
            "nether_bricks": (45, 21, 26),
            "red_nether_bricks": (32, 14, 18),
            "soul_sand": (84, 64, 51),
            "soul_soil": (75, 57, 46),
            "crimson_nylium": (128, 26, 26),
            "warped_nylium": (42, 110, 106),
            "magma_block": (142, 58, 20),
            "glowstone": (142, 118, 70),
            "sea_lantern": (173, 221, 224),
            "ancient_debris": (32, 23, 22),

            "mushroom_stem": (180, 160, 131),
            "red_mushroom_block": (202, 39, 36),
            "brown_mushroom_block": (208, 164, 115),
            "hay_block": (191, 172, 142),
            "dried_kelp_block": (24, 18, 16),
            "target": (181, 141, 123),
            "sponge": (254, 216, 63),
            "wet_sponge": (202, 193, 73),
            "melon": (181, 175, 144),
            "pumpkin": (226, 119, 21),
            
            "water": (64, 128, 220),
            "oak_leaves": (72, 104, 28),
            "spruce_leaves": (58, 84, 38),
            "birch_leaves": (116, 152, 70),
            "jungle_leaves": (60, 108, 14),
        }
    )
)

def load_texture_atlas(minecraft_path):
    atlas = {}
    if not minecraft_path:
        return atlas

    base_dir = os.path.join(minecraft_path, "assets", "minecraft", "textures", "block")
    if not os.path.isdir(base_dir):
        return atlas

    for key in TERRAIN_COLOR_MAP:
        name = key.replace("minecraft:", "")
        possible_names = [f"{name}.png", f"{name}_top.png", f"{name}_front.png", f"{name}_still.png"]
        
        found_path = None
        for p in possible_names:
            full_path = os.path.join(base_dir, p)
            if os.path.isfile(full_path):
                found_path = full_path
                break
                
        if found_path:
            try:
                with Image.open(found_path) as img:
                    img = img.convert("RGBA")
                    pixels = numpy.array(img)
                    alpha = pixels[:, :, 3]
                    mask = alpha >= 128
                    if mask.any():
                        avg_color = pixels[mask][:, :3].mean(axis=0)
                        atlas[key] = tuple(int(x) for x in avg_color)
            except Exception:
                pass
                
    return atlas

def get_world_bounds(world_path):
    region_path = os.path.join(world_path, "region")
    if not os.path.isdir(region_path):
        raise RuntimeError("Could not find a region folder inside the selected world.")

    regions = []
    for file_name in os.listdir(region_path):
        match = REGION_PATTERN.match(file_name)
        if match:
            regions.append((int(match.group(1)), int(match.group(2))))

    if not regions:
        raise RuntimeError("No .mca region files were found in the world's region folder.")

    region_x_values = [region[0] for region in regions]
    region_z_values = [region[1] for region in regions]
    return (
        min(region_x_values),
        max(region_x_values),
        min(region_z_values),
        max(region_z_values),
    )


def _region_entries(world_path):
    region_path = os.path.join(world_path, "region")
    if not os.path.isdir(region_path):
        raise RuntimeError("Could not find a region folder inside the selected world.")

    entries = []
    for file_name in sorted(os.listdir(region_path)):
        match = REGION_PATTERN.match(file_name)
        if not match:
            continue
        entries.append(
            (
                int(match.group(1)),
                int(match.group(2)),
                os.path.join(region_path, file_name),
            )
        )
    if not entries:
        raise RuntimeError("No .mca region files were found in the world's region folder.")
    return entries


def _world_signature(world_path):
    hasher = hashlib.sha1()
    # Do not include session.lock so live server worlds can reuse cached maps
    # across restarts and normal gameplay sessions.
    for name in ("level.dat", "level.dat_old"):
        file_path = os.path.join(world_path, name)
        if os.path.isfile(file_path):
            stat = os.stat(file_path)
            hasher.update(f"{name}:{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8"))

    region_path = os.path.join(world_path, "region")
    if os.path.isdir(region_path):
        for file_name in sorted(os.listdir(region_path)):
            if not REGION_PATTERN.match(file_name):
                continue
            file_path = os.path.join(region_path, file_name)
            stat = os.stat(file_path)
            hasher.update(f"{file_name}:{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8"))

    return hasher.hexdigest()


def _world_cache_dir(world_path):
    os.makedirs(CACHE_ROOT, exist_ok=True)
    key = hashlib.sha1(os.path.abspath(world_path).encode("utf-8")).hexdigest()
    path = os.path.join(CACHE_ROOT, key)
    os.makedirs(path, exist_ok=True)
    return path


def _cache_paths(world_path, performance_mode):
    world_cache_dir = _world_cache_dir(world_path)
    return (
        os.path.join(world_cache_dir, f"map_{performance_mode}_v{MAP_CACHE_VERSION}.png"),
        os.path.join(world_cache_dir, f"map_{performance_mode}_v{MAP_CACHE_VERSION}.json"),
    )


def _region_cache_path(world_path, region_x, region_z):
    world_cache_dir = _world_cache_dir(world_path)
    return os.path.join(world_cache_dir, f"region_{region_x}_{region_z}_v{MAP_CACHE_VERSION}.npz")


def _session_cache_key(world_path, performance_mode, signature):
    return (os.path.abspath(world_path), performance_mode, signature, MAP_CACHE_VERSION)


def _clone_cached_result(result):
    image, scale_x, scale_z, origin_x, origin_z = result
    return (image.copy(), scale_x, scale_z, origin_x, origin_z)


def _load_session_cached_map(world_path, performance_mode, signature):
    key = _session_cache_key(world_path, performance_mode, signature)
    cached = _SESSION_MAP_CACHE.get(key)
    if cached is None:
        return None
    _SESSION_MAP_CACHE.move_to_end(key)
    return _clone_cached_result(cached)


def _save_session_cached_map(world_path, performance_mode, signature, result):
    key = _session_cache_key(world_path, performance_mode, signature)
    _SESSION_MAP_CACHE[key] = _clone_cached_result(result)
    _SESSION_MAP_CACHE.move_to_end(key)
    while len(_SESSION_MAP_CACHE) > SESSION_MAP_CACHE_LIMIT:
        _SESSION_MAP_CACHE.popitem(last=False)


def _clear_session_cached_maps(world_path=None):
    if world_path is None:
        cleared = len(_SESSION_MAP_CACHE)
        _SESSION_MAP_CACHE.clear()
        return cleared

    abs_world = os.path.abspath(world_path)
    keys_to_remove = [key for key in _SESSION_MAP_CACHE if key[0] == abs_world]
    for key in keys_to_remove:
        _SESSION_MAP_CACHE.pop(key, None)
    return len(keys_to_remove)


def _region_signature(region_file_path):
    stat = os.stat(region_file_path)
    return f"{os.path.basename(region_file_path)}:{stat.st_size}:{stat.st_mtime_ns}"


def clear_cached_maps(world_path=None):
    session_removed = _clear_session_cached_maps(world_path)
    if world_path:
        removed = 0
        world_cache_dir = _world_cache_dir(world_path)
        for file_name in os.listdir(world_cache_dir):
            path = os.path.join(world_cache_dir, file_name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed += 1
                except Exception:
                    pass
        try:
            os.rmdir(world_cache_dir)
        except Exception:
            pass
        return removed + session_removed

    if not os.path.isdir(CACHE_ROOT):
        return session_removed

    removed = 0
    for entry_name in os.listdir(CACHE_ROOT):
        path = os.path.join(CACHE_ROOT, entry_name)
        if os.path.isdir(path):
            try:
                removed += sum(len(files) for _root, _dirs, files in os.walk(path))
                shutil.rmtree(path, ignore_errors=True)
            except Exception:
                pass
        elif os.path.isfile(path):
            try:
                os.remove(path)
                removed += 1
            except Exception:
                pass
    return removed + session_removed


def _load_cached_map(world_path, performance_mode, signature):
    session_cached = _load_session_cached_map(world_path, performance_mode, signature)
    if session_cached is not None:
        return session_cached

    image_path, meta_path = _cache_paths(world_path, performance_mode)
    if not (os.path.isfile(image_path) and os.path.isfile(meta_path)):
        return None

    try:
        with open(meta_path, "r", encoding="utf-8") as meta_file:
            meta = json.load(meta_file)
        if meta.get("signature") != signature or meta.get("cache_version") != MAP_CACHE_VERSION:
            return None

        with Image.open(image_path) as cached:
            image = cached.convert("RGB")
        result = (
            image,
            float(meta["scale_x"]),
            float(meta["scale_z"]),
            int(meta["origin_x"]),
            int(meta["origin_z"]),
        )
        _save_session_cached_map(world_path, performance_mode, signature, result)
        return _clone_cached_result(result)
    except Exception:
        return None


def _load_cached_region_tile(world_path, region_x, region_z, signature):
    cache_path = _region_cache_path(world_path, region_x, region_z)
    if not os.path.isfile(cache_path):
        return None
    try:
        with numpy.load(cache_path, allow_pickle=False) as data:
            if str(data["signature"]) != signature:
                return None
            colors = data["colors"].astype(numpy.uint8, copy=False)
            heights = data["heights"].astype(numpy.int16, copy=False)
            return colors, heights
    except Exception:
        return None


def _save_cached_region_tile(world_path, region_x, region_z, signature, colors, heights):
    cache_path = _region_cache_path(world_path, region_x, region_z)
    numpy.savez_compressed(
        cache_path,
        signature=numpy.array(signature),
        colors=colors.astype(numpy.uint8, copy=False),
        heights=heights.astype(numpy.int16, copy=False),
    )


def _save_cached_map(world_path, performance_mode, signature, result):
    image, scale_x, scale_z, origin_x, origin_z = result
    image_path, meta_path = _cache_paths(world_path, performance_mode)
    meta = {
        "signature": signature,
        "cache_version": MAP_CACHE_VERSION,
        "scale_x": scale_x,
        "scale_z": scale_z,
        "origin_x": origin_x,
        "origin_z": origin_z,
    }
    image.save(image_path, format="PNG")
    with open(meta_path, "w", encoding="utf-8") as meta_file:
        json.dump(meta, meta_file)
    _save_session_cached_map(world_path, performance_mode, signature, result)


def _create_world_snapshot(world_path):
    snapshot_parent = os.path.dirname(os.path.abspath(world_path)) or None
    try:
        snapshot_dir = tempfile.mkdtemp(prefix="mcib_world_", dir=snapshot_parent)
    except Exception:
        snapshot_dir = tempfile.mkdtemp(prefix="mcib_world_")

    for file_name in ("level.dat", "level.dat_old"):
        source = os.path.join(world_path, file_name)
        if os.path.isfile(source):
            try:
                shutil.copy2(source, os.path.join(snapshot_dir, file_name))
            except Exception:
                pass

    source_region = os.path.join(world_path, "region")
    target_region = os.path.join(snapshot_dir, "region")
    os.makedirs(target_region, exist_ok=True)
    for file_name in os.listdir(source_region):
        source = os.path.join(source_region, file_name)
        target = os.path.join(target_region, file_name)
        if not os.path.isfile(source):
            continue
        try:
            os.link(source, target)
        except Exception:
            try:
                shutil.copy2(source, target)
            except Exception:
                # If a live server briefly locks a region file while writing,
                # we leave that region out of the snapshot and let cached/live
                # regions continue rendering instead of failing the whole load.
                continue
    return snapshot_dir

def _choose_dimension(level):
    if "minecraft:overworld" in level.dimensions:
        return "minecraft:overworld"
    if level.dimensions:
        return level.dimensions[0]
    raise RuntimeError("This world does not expose any readable dimensions.")

def _visible_block_name(block):
    for layer in reversed(block.block_tuple):
        if layer.namespaced_name != "minecraft:air":
            return layer.namespaced_name
    return "minecraft:air"


def _classify_block_name(block_name):
    short = block_name.replace("minecraft:", "")
    if short in {"water", "ice", "packed_ice", "blue_ice"}:
        return KIND_WATER
    if any(token in short for token in ("sand", "sandstone", "gravel", "clay")):
        return KIND_SAND
    if short in {"snow", "snow_block", "powder_snow"}:
        return KIND_SNOW
    if any(token in short for token in ("leaves", "grass", "moss", "azalea", "vine")):
        return KIND_GRASS
    if any(token in short for token in ("log", "planks", "wood", "stem", "hyphae")):
        return KIND_WOOD
    if any(token in short for token in ("dirt", "mud", "podzol", "mycelium", "farmland", "path")):
        return KIND_DIRT
    if any(token in short for token in ("netherrack", "nether", "soul_", "magma", "basalt", "blackstone")):
        return KIND_NETHER
    if any(
        token in short
        for token in (
            "stone",
            "deepslate",
            "andesite",
            "diorite",
            "granite",
            "calcite",
            "tuff",
            "cobblestone",
            "obsidian",
            "ore",
            "brick",
        )
    ):
        return KIND_STONE
    return KIND_DEFAULT


def _infer_terrain_color(block_name):
    if block_name in TERRAIN_COLOR_MAP:
        return TERRAIN_COLOR_MAP[block_name]

    short = block_name.replace("minecraft:", "")

    family_map = (
        (("water",), (52, 128, 214)),
        (("ice",), (142, 196, 255)),
        (("snow",), (245, 250, 252)),
        (("grass", "moss", "leaves", "vine", "azalea"), (88, 138, 60)),
        (("sand", "gravel", "clay"), (205, 193, 148)),
        (("dirt", "mud", "podzol", "mycelium"), (129, 95, 69)),
        (("log", "wood", "planks", "stem", "hyphae"), (128, 96, 60)),
        (("stone", "deepslate", "andesite", "diorite", "granite", "tuff", "cobblestone", "brick"), (150, 150, 150)),
        (("terracotta",), (162, 112, 86)),
        (("concrete",), (155, 155, 155)),
        (("wool",), (170, 170, 170)),
        (("copper",), (171, 117, 91)),
        (("quartz", "calcite"), (226, 224, 220)),
        (("netherrack", "nether", "magma", "soul"), (114, 61, 54)),
    )
    for tokens, rgb in family_map:
        if any(token in short for token in tokens):
            return rgb

    return (120, 120, 120)

def _build_palette_lookups(chunk, custom_atlas):
    palette_blocks = list(chunk.block_palette.blocks)
    palette_size = len(palette_blocks)
    solid_lookup = numpy.zeros(palette_size, dtype=bool)
    water_lookup = numpy.zeros(palette_size, dtype=bool)
    color_lookup = numpy.full((palette_size, 3), 100, dtype=numpy.uint8)
    kind_lookup = numpy.full(palette_size, KIND_DEFAULT, dtype=numpy.uint8)

    for index, block in enumerate(palette_blocks):
        block_name = _visible_block_name(block)
        if block_name == "minecraft:water":
            water_lookup[index] = True
        elif block_name != "minecraft:air":
            solid_lookup[index] = True
        base_color = custom_atlas.get(block_name) or _infer_terrain_color(block_name)
        color_lookup[index] = base_color
        kind_lookup[index] = _classify_block_name(block_name)

    return solid_lookup, water_lookup, color_lookup, kind_lookup


def _gather_chunk_block_ids(chunk, heights):
    x_grid = numpy.broadcast_to(numpy.arange(16, dtype=numpy.int32)[:, None], (16, 16))
    z_grid = numpy.broadcast_to(numpy.arange(16, dtype=numpy.int32)[None, :], (16, 16))
    block_ids = numpy.zeros((16, 16), dtype=numpy.int32)

    valid = heights >= 0
    if not valid.any():
        return block_ids

    sub_chunk_y = numpy.floor_divide(heights, 16).astype(numpy.int32)
    local_y = numpy.mod(heights, 16).astype(numpy.int32)

    for sub_y in numpy.unique(sub_chunk_y[valid]):
        mask = valid & (sub_chunk_y == sub_y)
        try:
            sub_chunk = chunk.blocks.get_sub_chunk(int(sub_y))
        except Exception:
            continue
        block_ids[mask] = sub_chunk[x_grid[mask], local_y[mask], z_grid[mask]]

    return block_ids


def _iter_region_chunk_coords(min_region_x, max_region_x, min_region_z, max_region_z):
    for region_z in range(min_region_z, max_region_z + 1):
        chunk_z_start = region_z * 32
        for region_x in range(min_region_x, max_region_x + 1):
            chunk_x_start = region_x * 32
            for local_z in range(32):
                chunk_z = chunk_z_start + local_z
                for local_x in range(32):
                    yield chunk_x_start + local_x, chunk_z


def _maybe_unload_level(level):
    if hasattr(level, "unload"):
        try:
            level.unload()
        except Exception:
            pass
    gc.collect()


def _polish_map_image(image):
    """Reduce noisy terrain speckle while keeping coastlines and terrain edges crisp."""
    try:
        softened = image.filter(ImageFilter.MedianFilter(3))
        softened = softened.filter(ImageFilter.ModeFilter(3))
        polished = Image.blend(image, softened, 0.58)
        polished = ImageEnhance.Color(polished).enhance(1.08)
        polished = ImageEnhance.Contrast(polished).enhance(1.06)
        polished = polished.filter(ImageFilter.UnsharpMask(radius=0.8, percent=135, threshold=4))
        return polished
    except Exception:
        return image


def _build_current_map_result(pixels, heights, scale_x, scale_z, origin_x, origin_z):
    north_heights = numpy.roll(heights, shift=1, axis=1)
    west_heights = numpy.roll(heights, shift=1, axis=0)

    diff_n = heights - north_heights
    diff_w = heights - west_heights
    diff_n[:, 0] = 0
    diff_w[0, :] = 0

    valid_shading = (heights != -2000) & (north_heights != -2000) & (west_heights != -2000)
    diff_n[~valid_shading] = 0
    diff_w[~valid_shading] = 0

    total_slope = diff_n + diff_w
    slope_up = total_slope > 0
    slope_down = total_slope < 0

    shaded_pixels = pixels.astype(numpy.float32)
    up_mult = 1.0 + numpy.minimum(total_slope[slope_up] * 0.08, 0.25)
    shaded_pixels[slope_up] *= up_mult[:, None]

    down_mult = 1.0 + numpy.maximum(total_slope[slope_down] * 0.08, -0.40)
    shaded_pixels[slope_down] *= down_mult[:, None]

    ao = numpy.clip((total_slope * -1), 0, 5) * 0.02
    shaded_pixels *= (1.0 - ao[:, :, None])

    shaded_pixels = numpy.clip(shaded_pixels, 0, 255).astype(numpy.uint8)
    return (
        _polish_map_image(Image.fromarray(numpy.transpose(shaded_pixels, (1, 0, 2)))),
        scale_x,
        scale_z,
        origin_x,
        origin_z,
    )


def _render_region_tile(
    level,
    dimension,
    region_x,
    region_z,
    custom_atlas=None,
    progress_callback=None,
    progress_start=0,
    progress_total=0,
):
    custom_atlas = custom_atlas or {}
    tile_colors = numpy.full((512, 512, 3), 17, dtype=numpy.uint8)
    tile_heights = numpy.full((512, 512), -2000, dtype=numpy.int16)

    base_chunk_x = region_x * 32
    base_chunk_z = region_z * 32

    for local_chunk_z in range(32):
        chunk_z = base_chunk_z + local_chunk_z
        z0 = local_chunk_z * 16
        z1 = z0 + 16
        for local_chunk_x in range(32):
            chunk_x = base_chunk_x + local_chunk_x
            try:
                if not level.has_chunk(chunk_x, chunk_z, dimension):
                    continue
            except Exception:
                continue

            try:
                chunk = level.get_chunk(chunk_x, chunk_z, dimension)
                chunk_colors, chunk_heights = _top_colors_for_chunk(chunk, chunk_x, chunk_z, custom_atlas)
            except Exception:
                continue

            x0 = local_chunk_x * 16
            x1 = x0 + 16
            tile_colors[x0:x1, z0:z1] = chunk_colors
            tile_heights[x0:x1, z0:z1] = chunk_heights.astype(numpy.int16, copy=False)

        if progress_callback is not None and progress_total:
            completed = progress_start + (local_chunk_z + 1) * 32
            progress_callback(min(completed, progress_total), progress_total)

    return tile_colors, tile_heights

def _stylize_chunk_surface(colors, heights, kinds, world_x_grid, world_z_grid, depths, water_is_top):
    styled = colors.astype(numpy.float32)

    wx = world_x_grid.astype(numpy.int64)
    wz = world_z_grid.astype(numpy.int64)
    macro = (
        numpy.sin(wx * 0.031)
        + numpy.sin(wz * 0.027)
        + numpy.sin((wx + wz) * 0.015)
    ) * 0.5
    grain = (((wx * 73428767) ^ (wz * 912931)) & 1023).astype(numpy.float32) / 1023.0 - 0.5
    height_wave = numpy.clip((heights.astype(numpy.float32) - 62.0) / 70.0, -0.45, 0.45)

    water_mask = water_is_top | (kinds == KIND_WATER)
    sand_mask = kinds == KIND_SAND
    grass_mask = kinds == KIND_GRASS
    stone_mask = kinds == KIND_STONE
    snow_mask = kinds == KIND_SNOW
    wood_mask = kinds == KIND_WOOD
    dirt_mask = kinds == KIND_DIRT
    nether_mask = kinds == KIND_NETHER

    shoreline = numpy.roll(water_mask, 1, axis=0) | numpy.roll(water_mask, -1, axis=0) | numpy.roll(water_mask, 1, axis=1) | numpy.roll(water_mask, -1, axis=1)
    shoreline &= ~water_mask

    if water_mask.any():
        depth_factor = numpy.clip(depths.astype(numpy.float32) / 12.0, 0.0, 1.0)
        ripples = 0.028 * macro + 0.018 * grain
        styled[water_mask, 2] *= 1.10 + depth_factor[water_mask] * 0.18
        styled[water_mask, 1] *= 0.95 + (1.0 - depth_factor[water_mask]) * 0.18
        styled[water_mask, 0] *= 0.90 + (1.0 - depth_factor[water_mask]) * 0.10
        styled[water_mask] *= (1.0 + ripples[water_mask])[:, None]

    if sand_mask.any():
        styled[sand_mask, 0] *= 1.025 + grain[sand_mask] * 0.015
        styled[sand_mask, 1] *= 1.015 + macro[sand_mask] * 0.015
        styled[sand_mask, 2] *= 0.968 + grain[sand_mask] * 0.01

    if grass_mask.any():
        styled[grass_mask, 1] *= 1.028 + macro[grass_mask] * 0.026 + height_wave[grass_mask] * 0.024
        styled[grass_mask, 0] *= 0.988 + grain[grass_mask] * 0.012
        styled[grass_mask, 2] *= 0.955 + grain[grass_mask] * 0.008

    if stone_mask.any():
        styled[stone_mask] *= (0.955 + macro[stone_mask] * 0.026 + height_wave[stone_mask] * 0.045)[:, None]
        styled[stone_mask, 0] *= 1.02
        styled[stone_mask, 1] *= 1.01

    if snow_mask.any():
        styled[snow_mask, 0] *= 0.99 + macro[snow_mask] * 0.02
        styled[snow_mask, 1] *= 1.01 + grain[snow_mask] * 0.01
        styled[snow_mask, 2] *= 1.04 + macro[snow_mask] * 0.03

    if wood_mask.any():
        styled[wood_mask, 0] *= 1.03 + grain[wood_mask] * 0.03
        styled[wood_mask, 1] *= 0.99 + macro[wood_mask] * 0.02
        styled[wood_mask, 2] *= 0.88

    if dirt_mask.any():
        styled[dirt_mask, 0] *= 1.02 + grain[dirt_mask] * 0.03
        styled[dirt_mask, 1] *= 0.97
        styled[dirt_mask, 2] *= 0.90

    if nether_mask.any():
        styled[nether_mask, 0] *= 1.05 + macro[nether_mask] * 0.04
        styled[nether_mask, 1] *= 0.88
        styled[nether_mask, 2] *= 0.86

    if shoreline.any():
        styled[shoreline, 0] *= 1.05
        styled[shoreline, 1] *= 1.05
        styled[shoreline, 2] *= 0.98

    return numpy.clip(styled, 0, 255).astype(numpy.uint8)


def _top_colors_for_chunk(chunk, chunk_x, chunk_z, custom_atlas):
    solid_lookup, water_lookup, color_lookup, kind_lookup = _build_palette_lookups(chunk, custom_atlas)
    
    world_x, world_z = chunk_x * 16, chunk_z * 16
    temperature = (math.sin(world_x * 0.003) + math.sin(world_z * 0.003)) * 0.5
    
    if temperature > 0.6:
        grass_col, leaf_col = (191, 183, 85), (150, 165, 75)
    elif temperature > 0.3:
        grass_col, leaf_col = (180, 160, 60), (120, 140, 40)
    elif temperature < -0.6:
        grass_col, leaf_col = (130, 150, 120), (100, 130, 100)
    elif temperature < -0.2:
        grass_col, leaf_col = (140, 160, 130), (120, 140, 110)
    else:
        grass_col, leaf_col = (120, 180, 70), (80, 150, 40)
        
    palette_blocks = list(chunk.block_palette.blocks)
    for index, block in enumerate(palette_blocks):
        name = _visible_block_name(block)
        if name == "minecraft:grass_block":
            color_lookup[index] = grass_col
        elif name.endswith("_leaves"):
            color_lookup[index] = leaf_col

    top_solid_y = numpy.full((16, 16), -2000, dtype=numpy.int16)
    final_colors = numpy.full((16, 16, 3), 100, dtype=numpy.uint8)
    final_kinds = numpy.full((16, 16), KIND_DEFAULT, dtype=numpy.uint8)
    depths = numpy.zeros((16, 16), dtype=numpy.int16)
    water_is_top = numpy.zeros((16, 16), dtype=bool)

    height_map = chunk.misc.get("height_mapC") if hasattr(chunk, "misc") else None
    if isinstance(height_map, dict) and "WORLD_SURFACE" in height_map:
        surface_heights = numpy.array(height_map["WORLD_SURFACE"], dtype=numpy.int16) - 1
        ocean_floor = numpy.array(height_map.get("OCEAN_FLOOR", height_map["WORLD_SURFACE"]), dtype=numpy.int16) - 1
        surface_ids = _gather_chunk_block_ids(chunk, surface_heights)
        surface_colors = color_lookup[surface_ids]
        surface_kinds = kind_lookup[surface_ids]

        top_solid_y = surface_heights
        final_colors = surface_colors.copy()
        final_kinds = surface_kinds.copy()
        water_is_top = surface_kinds == KIND_WATER
        depths = numpy.clip(surface_heights - ocean_floor, 0, 12)

        t = (depths / 12.0)[:, :, None]
        shallow = numpy.array([64, 180, 220], dtype=numpy.float32)
        deep = numpy.array([10, 30, 120], dtype=numpy.float32)
        water_color = (shallow * (1 - t) + deep * t).astype(numpy.uint8)
        final_colors[water_is_top] = water_color[water_is_top]
    else:
        top_water_y = numpy.full((16, 16), -2000, dtype=numpy.int16)
        solid_colors = numpy.full((16, 16, 3), 100, dtype=numpy.uint8)
        solid_kinds = numpy.full((16, 16), KIND_DEFAULT, dtype=numpy.uint8)

        unresolved_solid = numpy.ones((16, 16), dtype=bool)
        unresolved_water = numpy.ones((16, 16), dtype=bool)

        for sub_chunk_y in sorted(chunk.blocks.sub_chunks, reverse=True):
            if not (unresolved_solid.any() or unresolved_water.any()):
                break

            try:
                sub_chunk = chunk.blocks.get_sub_chunk(sub_chunk_y)
            except Exception:
                continue

            base_y = sub_chunk_y * 16

            if unresolved_solid.any():
                solid_mask = solid_lookup[sub_chunk]
                visible_solid = unresolved_solid & solid_mask.any(axis=1)
                if visible_solid.any():
                    highest_y = 15 - solid_mask[:, ::-1, :].argmax(axis=1)
                    block_ids = numpy.take_along_axis(
                        sub_chunk,
                        highest_y[:, None, :],
                        axis=1,
                    )[:, 0, :]
                    solid_colors[visible_solid] = color_lookup[block_ids][visible_solid]
                    solid_kinds[visible_solid] = kind_lookup[block_ids][visible_solid]
                    top_solid_y[visible_solid] = base_y + highest_y[visible_solid]
                    unresolved_solid[visible_solid] = False

            if unresolved_water.any():
                water_mask = water_lookup[sub_chunk]
                visible_water = unresolved_water & water_mask.any(axis=1)
                if visible_water.any():
                    highest_y = 15 - water_mask[:, ::-1, :].argmax(axis=1)
                    top_water_y[visible_water] = base_y + highest_y[visible_water]
                    unresolved_water[visible_water] = False

        water_is_top = top_water_y > top_solid_y
        depths = numpy.clip(top_water_y - top_solid_y, 0, 12)

        t = (depths / 12.0)[:, :, None]
        shallow = numpy.array([64, 180, 220], dtype=numpy.float32)
        deep = numpy.array([10, 30, 120], dtype=numpy.float32)
        water_color = (shallow * (1 - t) + deep * t).astype(numpy.uint8)

        final_colors = solid_colors.copy()
        final_colors[water_is_top] = water_color[water_is_top]
        final_kinds = solid_kinds.copy()
        final_kinds[water_is_top] = KIND_WATER

    world_x_grid = chunk_x * 16 + numpy.broadcast_to(numpy.arange(16, dtype=numpy.int32)[:, None], (16, 16))
    world_z_grid = chunk_z * 16 + numpy.broadcast_to(numpy.arange(16, dtype=numpy.int32)[None, :], (16, 16))
    final_colors = _stylize_chunk_surface(
        final_colors,
        top_solid_y,
        final_kinds,
        world_x_grid,
        world_z_grid,
        depths,
        water_is_top,
    )

    return final_colors, top_solid_y

def render_world_map(
    world_path,
    output_size=None,
    progress_callback=None,
    use_cache=True,
    performance_mode="Balanced",
    partial_callback=None,
    interactive_chunk_target=12000,
):
    level = None
    snapshot_dir = None
    signature = None
    try:
        region_entries = _region_entries(world_path)
        region_x_values = [entry[0] for entry in region_entries]
        region_z_values = [entry[1] for entry in region_entries]
        min_region_x = min(region_x_values)
        max_region_x = max(region_x_values)
        min_region_z = min(region_z_values)
        max_region_z = max(region_z_values)
        performance_mode = performance_mode if performance_mode in OUTPUT_SIZE_BY_MODE else "Balanced"
        output_size = output_size or OUTPUT_SIZE_BY_MODE[performance_mode]
        signature = _world_signature(world_path)

        if use_cache:
            cached = _load_cached_map(world_path, performance_mode, signature)
            if cached is not None:
                if progress_callback:
                    progress_callback(0, 1)
                    progress_callback(1, 1)
                return cached

        snapshot_dir = _create_world_snapshot(world_path)
        level = amulet.load_level(snapshot_dir)

        dimension = _choose_dimension(level)
        origin_x = min_region_x * 512
        origin_z = min_region_z * 512
        world_width = (max_region_x - min_region_x + 1) * 512
        world_depth = (max_region_z - min_region_z + 1) * 512

        max_dimension = max(world_width, world_depth)
        if max_dimension <= output_size:
            render_width = world_width
            render_height = world_depth
            scale_x = 1.0
            scale_z = 1.0
        else:
            if world_width >= world_depth:
                render_width = output_size
                render_height = max(1, int(round(world_depth * output_size / world_width)))
            else:
                render_height = output_size
                render_width = max(1, int(round(world_width * output_size / world_depth)))
            scale_x = render_width / world_width
            scale_z = render_height / world_depth

        pixels = numpy.full((render_width, render_height, 3), 17, dtype=numpy.uint8)
        heights = numpy.full((render_width, render_height), -2000, dtype=numpy.int16)
        total_chunks = max(1, len(region_entries) * 1024)

        if progress_callback:
            progress_callback(0, total_chunks)

        chunk_progress = 0
        partial_target = max(2048, min(total_chunks, int(interactive_chunk_target)))
        next_partial_update = partial_target
        partial_sent = False
        for region_index, (region_x, region_z, region_path) in enumerate(region_entries, start=1):
            region_signature = _region_signature(region_path)
            cached_tile = _load_cached_region_tile(world_path, region_x, region_z, region_signature) if use_cache else None

            if cached_tile is not None:
                region_colors, region_heights = cached_tile
                chunk_progress = min(total_chunks, region_index * 1024)
                if progress_callback:
                    progress_callback(chunk_progress, total_chunks)
            else:
                region_start = (region_index - 1) * 1024
                region_colors, region_heights = _render_region_tile(
                    level,
                    dimension,
                    region_x,
                    region_z,
                    {},
                    progress_callback=progress_callback,
                    progress_start=region_start,
                    progress_total=total_chunks,
                )
                if use_cache:
                    _save_cached_region_tile(
                        world_path,
                        region_x,
                        region_z,
                        region_signature,
                        region_colors,
                        region_heights,
                    )

            start_x = region_x * 512
            start_z = region_z * 512
            region_px0 = max(0, min(render_width - 1, int(round((start_x - origin_x) * scale_x))))
            region_pz0 = max(0, min(render_height - 1, int(round((start_z - origin_z) * scale_z))))
            region_px1 = max(region_px0 + 1, min(render_width, int(round(((start_x + 512) - origin_x) * scale_x))))
            region_pz1 = max(region_pz0 + 1, min(render_height, int(round(((start_z + 512) - origin_z) * scale_z))))
            region_render_width = region_px1 - region_px0
            region_render_height = region_pz1 - region_pz0

            if region_render_width == 512 and region_render_height == 512:
                target_colors = region_colors
                target_heights = region_heights
            else:
                color_image = Image.fromarray(numpy.transpose(region_colors, (1, 0, 2)))
                resample = Image.BICUBIC if performance_mode != "Peak" else Image.LANCZOS
                resized_colors = color_image.resize((region_render_width, region_render_height), resample)
                target_colors = numpy.transpose(numpy.array(resized_colors, dtype=numpy.uint8), (1, 0, 2))

                height_image = Image.fromarray(region_heights.astype(numpy.float32), mode="F")
                resized_heights = height_image.resize((region_render_width, region_render_height), Image.BILINEAR)
                target_heights = numpy.transpose(
                    numpy.rint(numpy.array(resized_heights, dtype=numpy.float32)).astype(numpy.int16),
                    (1, 0),
                )

            pixels[region_px0:region_px1, region_pz0:region_pz1] = target_colors
            heights[region_px0:region_px1, region_pz0:region_pz1] = target_heights

            chunk_progress = min(total_chunks, region_index * 1024)
            if progress_callback:
                progress_callback(chunk_progress, total_chunks)

            if partial_callback and (
                (not partial_sent and chunk_progress >= partial_target)
                or chunk_progress >= next_partial_update
            ):
                partial_sent = True
                next_partial_update = min(total_chunks, chunk_progress + 4096)
                partial_result = _build_current_map_result(
                    pixels.copy(),
                    heights.copy(),
                    scale_x,
                    scale_z,
                    origin_x,
                    origin_z,
                )
                partial_callback(partial_result, chunk_progress, total_chunks, False)

            _maybe_unload_level(level)

        result = _build_current_map_result(
            pixels,
            heights,
            scale_x,
            scale_z,
            origin_x,
            origin_z,
        )
        if partial_callback:
            partial_callback(result, total_chunks, total_chunks, True)
        if use_cache and signature:
            _save_cached_map(world_path, performance_mode, signature, result)
        return result
    except Exception as exc:
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(f"Could not render the world map: {exc}") from exc
    finally:
        if level is not None:
            try:
                level.close()
            except Exception:
                pass
        if snapshot_dir:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
