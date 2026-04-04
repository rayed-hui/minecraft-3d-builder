import functools
import colorsys

import numpy

# Full block palette — (R, G, B) → block id (Expanded for better color matching)
BLOCK_MAP = [
    # Wools
    ((234, 236, 237), "minecraft:white_wool"),
    ((241, 118, 20), "minecraft:orange_wool"),
    ((189, 68, 179), "minecraft:magenta_wool"),
    ((58, 175, 217), "minecraft:light_blue_wool"),
    ((248, 198, 39), "minecraft:yellow_wool"),
    ((112, 185, 25), "minecraft:lime_wool"),
    ((237, 141, 172), "minecraft:pink_wool"),
    ((62, 68, 71), "minecraft:gray_wool"),
    ((142, 142, 134), "minecraft:light_gray_wool"),
    ((21, 137, 145), "minecraft:cyan_wool"),
    ((121, 42, 172), "minecraft:purple_wool"),
    ((53, 57, 157), "minecraft:blue_wool"),
    ((114, 71, 40), "minecraft:brown_wool"),
    ((84, 109, 27), "minecraft:green_wool"),
    ((161, 39, 34), "minecraft:red_wool"),
    ((20, 21, 25), "minecraft:black_wool"),
    
    # Concretes
    ((207, 213, 214), "minecraft:white_concrete"),
    ((224, 97, 0), "minecraft:orange_concrete"),
    ((169, 48, 159), "minecraft:magenta_concrete"),
    ((36, 137, 199), "minecraft:light_blue_concrete"),
    ((241, 175, 21), "minecraft:yellow_concrete"),
    ((94, 168, 24), "minecraft:lime_concrete"),
    ((214, 101, 143), "minecraft:pink_concrete"),
    ((54, 57, 61), "minecraft:gray_concrete"),
    ((125, 125, 115), "minecraft:light_gray_concrete"),
    ((21, 119, 136), "minecraft:cyan_concrete"),
    ((100, 31, 156), "minecraft:purple_concrete"),
    ((44, 46, 143), "minecraft:blue_concrete"),
    ((96, 59, 31), "minecraft:brown_concrete"),
    ((73, 91, 36), "minecraft:green_concrete"),
    ((142, 32, 32), "minecraft:red_concrete"),
    ((8, 10, 15), "minecraft:black_concrete"),
    
    # Terracottas
    ((209, 178, 161), "minecraft:white_terracotta"),
    ((161, 83, 37), "minecraft:orange_terracotta"),
    ((149, 88, 108), "minecraft:magenta_terracotta"),
    ((113, 108, 137), "minecraft:light_blue_terracotta"),
    ((186, 133, 35), "minecraft:yellow_terracotta"),
    ((103, 117, 53), "minecraft:lime_terracotta"),
    ((160, 77, 78), "minecraft:pink_terracotta"),
    ((57, 42, 35), "minecraft:gray_terracotta"),
    ((135, 107, 98), "minecraft:light_gray_terracotta"),
    ((86, 91, 91), "minecraft:cyan_terracotta"),
    ((118, 70, 86), "minecraft:purple_terracotta"),
    ((74, 59, 91), "minecraft:blue_terracotta"),
    ((77, 51, 35), "minecraft:brown_terracotta"),
    ((76, 83, 42), "minecraft:green_terracotta"),
    ((143, 61, 47), "minecraft:red_terracotta"),
    ((37, 23, 16), "minecraft:black_terracotta"),
    ((152, 94, 67), "minecraft:terracotta"),
    
    # Glazed Terracottas
    ((235, 230, 211), "minecraft:white_glazed_terracotta"),
    ((154, 163, 178), "minecraft:light_gray_glazed_terracotta"),
    ((83, 89, 93), "minecraft:gray_glazed_terracotta"),
    ((30, 27, 33), "minecraft:black_glazed_terracotta"),
    ((111, 71, 57), "minecraft:brown_glazed_terracotta"),
    ((180, 52, 43), "minecraft:red_glazed_terracotta"),
    ((218, 118, 54), "minecraft:orange_glazed_terracotta"),
    ((237, 199, 61), "minecraft:yellow_glazed_terracotta"),
    ((162, 197, 65), "minecraft:lime_glazed_terracotta"),
    ((73, 91, 36), "minecraft:green_glazed_terracotta"),
    ((52, 118, 125), "minecraft:cyan_glazed_terracotta"),
    ((93, 166, 198), "minecraft:light_blue_glazed_terracotta"),
    ((45, 50, 143), "minecraft:blue_glazed_terracotta"),
    ((104, 49, 152), "minecraft:purple_glazed_terracotta"),
    ((207, 105, 165), "minecraft:magenta_glazed_terracotta"),
    ((244, 140, 168), "minecraft:pink_glazed_terracotta"),

    # Concrete Powders
    ((225, 227, 227), "minecraft:white_concrete_powder"),
    ((154, 154, 148), "minecraft:light_gray_concrete_powder"),
    ((76, 81, 84), "minecraft:gray_concrete_powder"),
    ((25, 27, 32), "minecraft:black_concrete_powder"),
    ((125, 84, 53), "minecraft:brown_concrete_powder"),
    ((168, 54, 50), "minecraft:red_concrete_powder"),
    ((227, 131, 31), "minecraft:orange_concrete_powder"),
    ((232, 199, 54), "minecraft:yellow_concrete_powder"),
    ((125, 189, 41), "minecraft:lime_concrete_powder"),
    ((97, 119, 44), "minecraft:green_concrete_powder"),
    ((36, 147, 157), "minecraft:cyan_concrete_powder"),
    ((74, 180, 213), "minecraft:light_blue_concrete_powder"),
    ((70, 73, 166), "minecraft:blue_concrete_powder"),
    ((131, 55, 177), "minecraft:purple_concrete_powder"),
    ((192, 83, 184), "minecraft:magenta_concrete_powder"),
    ((228, 153, 171), "minecraft:pink_concrete_powder"),

    # Planks & Logs (Top/Stripped)
    ((162, 130, 79), "minecraft:oak_planks"),
    ((114, 84, 48), "minecraft:spruce_planks"),
    ((195, 179, 123), "minecraft:birch_planks"),
    ((154, 110, 77), "minecraft:jungle_planks"),
    ((168, 90, 50), "minecraft:acacia_planks"),
    ((66, 43, 20), "minecraft:dark_oak_planks"),
    ((118, 54, 49), "minecraft:mangrove_planks"),
    ((228, 181, 179), "minecraft:cherry_planks"),
    ((193, 169, 87), "minecraft:bamboo_planks"),
    ((43, 114, 101), "minecraft:warped_planks"),
    ((101, 48, 70), "minecraft:crimson_planks"),
    ((143, 119, 72), "minecraft:stripped_oak_log"),
    ((104, 76, 40), "minecraft:stripped_spruce_log"),
    ((195, 176, 118), "minecraft:stripped_birch_log"),
    ((152, 106, 70), "minecraft:stripped_jungle_log"),
    ((163, 88, 42), "minecraft:stripped_acacia_log"),
    ((73, 56, 36), "minecraft:stripped_dark_oak_log"),
    ((112, 49, 44), "minecraft:stripped_mangrove_log"),
    ((225, 170, 167), "minecraft:stripped_cherry_log"),
    ((91, 116, 36), "minecraft:oak_leaves"),
    ((86, 104, 40), "minecraft:spruce_leaves"),
    ((128, 167, 85), "minecraft:birch_leaves"),
    ((83, 120, 21), "minecraft:jungle_leaves"),
    ((110, 123, 54), "minecraft:acacia_leaves"),
    ((60, 85, 38), "minecraft:dark_oak_leaves"),

    # Stones & Minerals
    ((125, 125, 125), "minecraft:stone"),
    ((118, 118, 118), "minecraft:cobblestone"),
    ((92, 92, 92), "minecraft:andesite"),
    ((154, 154, 154), "minecraft:diorite"),
    ((112, 79, 68), "minecraft:granite"),
    ((103, 103, 107), "minecraft:tuff"),
    ((73, 73, 74), "minecraft:deepslate"),
    ((55, 55, 61), "minecraft:cobbled_deepslate"),
    ((84, 86, 90), "minecraft:smooth_basalt"),
    ((42, 35, 40), "minecraft:blackstone"),
    ((218, 210, 200), "minecraft:calcite"),
    ((235, 232, 225), "minecraft:dripstone_block"),
    ((94, 98, 91), "minecraft:mud_bricks"),
    ((222, 222, 225), "minecraft:quartz_block"),
    ((197, 192, 185), "minecraft:bone_block"),
    ((216, 203, 156), "minecraft:sandstone"),
    ((169, 88, 33), "minecraft:red_sandstone"),
    ((137, 126, 126), "minecraft:gravel"),
    ((219, 211, 160), "minecraft:sand"),
    ((190, 102, 31), "minecraft:red_sand"),
    ((134, 96, 67), "minecraft:dirt"),
    ((119, 85, 59), "minecraft:coarse_dirt"),
    ((140, 101, 75), "minecraft:rooted_dirt"),
    ((60, 57, 58), "minecraft:mud"),
    ((160, 166, 179), "minecraft:clay"),
    ((106, 127, 53), "minecraft:grass_block"),
    ((94, 105, 55), "minecraft:moss_block"),
    ((89, 75, 43), "minecraft:podzol"),
    ((107, 98, 105), "minecraft:mycelium"),

    # Precious Blocks
    ((20, 21, 25), "minecraft:coal_block"),
    ((220, 220, 220), "minecraft:iron_block"),
    ((249, 236, 78), "minecraft:gold_block"),
    ((96, 219, 213), "minecraft:diamond_block"),
    ((66, 174, 150), "minecraft:emerald_block"),
    ((41, 81, 153), "minecraft:lapis_block"),
    ((166, 28, 22), "minecraft:redstone_block"),
    ((192, 107, 79), "minecraft:copper_block"),
    ((164, 119, 83), "minecraft:exposed_copper"),
    ((100, 160, 119), "minecraft:weathered_copper"),
    ((80, 187, 150), "minecraft:oxidized_copper"),
    ((20, 18, 29), "minecraft:obsidian"),
    ((48, 30, 48), "minecraft:crying_obsidian"),

    # Amethyst, Prismarine, End
    ((134, 97, 191), "minecraft:amethyst_block"),
    ((98, 152, 149), "minecraft:prismarine"),
    ((74, 114, 101), "minecraft:prismarine_bricks"),
    ((52, 92, 92), "minecraft:dark_prismarine"),
    ((221, 224, 165), "minecraft:end_stone"),
    ((112, 108, 138), "minecraft:purpur_block"),

    # Glass / Transparent hints
    ((175, 212, 219), "minecraft:glass"),
    ((209, 221, 224), "minecraft:white_stained_glass"),
    ((242, 127, 34), "minecraft:orange_stained_glass"),
    ((196, 78, 203), "minecraft:magenta_stained_glass"),
    ((102, 153, 216), "minecraft:light_blue_stained_glass"),
    ((229, 229, 51), "minecraft:yellow_stained_glass"),
    ((127, 204, 25), "minecraft:lime_stained_glass"),
    ((242, 140, 172), "minecraft:pink_stained_glass"),
    ((76, 76, 76), "minecraft:gray_stained_glass"),
    ((153, 153, 153), "minecraft:light_gray_stained_glass"),
    ((76, 127, 153), "minecraft:cyan_stained_glass"),
    ((127, 63, 178), "minecraft:purple_stained_glass"),
    ((51, 76, 178), "minecraft:blue_stained_glass"),
    ((102, 76, 51), "minecraft:brown_stained_glass"),
    ((102, 127, 51), "minecraft:green_stained_glass"),
    ((153, 51, 51), "minecraft:red_stained_glass"),
    ((25, 25, 25), "minecraft:black_stained_glass"),
    ((43, 47, 56), "minecraft:tinted_glass"),
    ((249, 255, 254), "minecraft:snow_block"),
    ((138, 196, 255), "minecraft:ice"),
    ((141, 180, 250), "minecraft:packed_ice"),
    ((116, 167, 253), "minecraft:blue_ice"),

    # Nether
    ((111, 54, 52), "minecraft:netherrack"),
    ((45, 21, 26), "minecraft:nether_bricks"),
    ((32, 14, 18), "minecraft:red_nether_bricks"),
    ((84, 64, 51), "minecraft:soul_sand"),
    ((75, 57, 46), "minecraft:soul_soil"),
    ((128, 26, 26), "minecraft:crimson_nylium"),
    ((42, 110, 106), "minecraft:warped_nylium"),
    ((142, 58, 20), "minecraft:magma_block"),
    ((142, 118, 70), "minecraft:glowstone"),
    ((173, 221, 224), "minecraft:sea_lantern"),
    ((32, 23, 22), "minecraft:ancient_debris"),

    # Extra Decorative
    ((180, 160, 131), "minecraft:mushroom_stem"),
    ((202, 39, 36), "minecraft:red_mushroom_block"),
    ((208, 164, 115), "minecraft:brown_mushroom_block"),
    ((191, 172, 142), "minecraft:hay_block"),
    ((24, 18, 16), "minecraft:dried_kelp_block"),
    ((181, 141, 123), "minecraft:target"),
    ((254, 216, 63), "minecraft:sponge"),
    ((202, 193, 73), "minecraft:wet_sponge"),
    ((229, 148, 29), "minecraft:honeycomb_block"),
    ((234, 181, 59), "minecraft:honey_block"),
    ((181, 175, 144), "minecraft:melon"),
    ((226, 119, 21), "minecraft:pumpkin"),

]

# Pre-compute palette as a numpy array for fast vectorized distance matching.
# Shape: (N, 3) — one RGB row per block.
_PALETTE_COLORS = numpy.array([color for color, _ in BLOCK_MAP], dtype=numpy.int32)
_PALETTE_NAMES = [name for _, name in BLOCK_MAP]
_PALETTE_HSV = numpy.array(
    [colorsys.rgb_to_hsv(color[0] / 255.0, color[1] / 255.0, color[2] / 255.0) for color, _ in BLOCK_MAP],
    dtype=numpy.float32,
)
_NAME_TO_INDEX = {name: index for index, (_color, name) in enumerate(BLOCK_MAP)}
_TRANSPARENT_NAMES = [
    "minecraft:glass",
    "minecraft:tinted_glass",
    "minecraft:white_stained_glass",
    "minecraft:orange_stained_glass",
    "minecraft:magenta_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:yellow_stained_glass",
    "minecraft:lime_stained_glass",
    "minecraft:pink_stained_glass",
    "minecraft:gray_stained_glass",
    "minecraft:light_gray_stained_glass",
    "minecraft:cyan_stained_glass",
    "minecraft:purple_stained_glass",
    "minecraft:blue_stained_glass",
    "minecraft:brown_stained_glass",
    "minecraft:green_stained_glass",
    "minecraft:red_stained_glass",
    "minecraft:black_stained_glass",
    "minecraft:ice",
    "minecraft:packed_ice",
    "minecraft:blue_ice",
]
_EMISSIVE_NAMES = [
    "minecraft:glowstone",
    "minecraft:sea_lantern",
    "minecraft:gold_block",
    "minecraft:yellow_concrete",
    "minecraft:orange_concrete",
    "minecraft:white_concrete",
]
_TRANSPARENT_INDICES = numpy.array([_NAME_TO_INDEX[name] for name in _TRANSPARENT_NAMES if name in _NAME_TO_INDEX], dtype=numpy.int32)
_EMISSIVE_INDICES = numpy.array([_NAME_TO_INDEX[name] for name in _EMISSIVE_NAMES if name in _NAME_TO_INDEX], dtype=numpy.int32)
_FOLIAGE_NAMES = [
    "minecraft:oak_leaves",
    "minecraft:spruce_leaves",
    "minecraft:birch_leaves",
    "minecraft:jungle_leaves",
    "minecraft:moss_block",
    "minecraft:green_wool",
    "minecraft:lime_wool",
    "minecraft:green_concrete",
    "minecraft:lime_concrete",
    "minecraft:green_terracotta",
    "minecraft:lime_terracotta",
]
_FOLIAGE_INDICES = numpy.array([_NAME_TO_INDEX[name] for name in _FOLIAGE_NAMES if name in _NAME_TO_INDEX], dtype=numpy.int32)
_MODEL_EXCLUDED_TOKENS = (
    "glazed_terracotta",
    "concrete_powder",
    "planks",
    "_log",
    "_wood",
    "stem",
    "hyphae",
    "netherrack",
    "soul_",
    "nylium",
    "magma",
    "ancient_debris",
    "mud",
    "dirt",
    "podzol",
    "mycelium",
    "moss_block",
    "dried_kelp",
    "mushroom",
    "sponge",
    "hay_block",
    "melon",
    "pumpkin",
    "target",
    "wet_sponge",
)
_MODEL_INDICES = numpy.array(
    [
        index
        for index, name in enumerate(_PALETTE_NAMES)
        if not any(token in name for token in _MODEL_EXCLUDED_TOKENS)
    ],
    dtype=numpy.int32,
)
_ARCHITECTURE_ALLOWED_TOKENS = ("_concrete", "_wool", "_terracotta", "_stained_glass")
_ARCHITECTURE_EXTRA_NAMES = {
    "minecraft:glass",
    "minecraft:tinted_glass",
    "minecraft:stone",
    "minecraft:cobblestone",
    "minecraft:andesite",
    "minecraft:diorite",
    "minecraft:deepslate",
    "minecraft:cobbled_deepslate",
    "minecraft:blackstone",
    "minecraft:calcite",
    "minecraft:quartz_block",
    "minecraft:bone_block",
    "minecraft:sandstone",
    "minecraft:red_sandstone",
    "minecraft:end_stone",
    "minecraft:iron_block",
    "minecraft:oak_leaves",
    "minecraft:spruce_leaves",
    "minecraft:birch_leaves",
    "minecraft:jungle_leaves",
    "minecraft:acacia_leaves",
    "minecraft:dark_oak_leaves",
}
_ARCHITECTURE_INDICES = numpy.array(
    [
        index
        for index, name in enumerate(_PALETTE_NAMES)
        if (
            (any(token in name for token in _ARCHITECTURE_ALLOWED_TOKENS) and "glazed_terracotta" not in name and "concrete_powder" not in name)
            or name in _ARCHITECTURE_EXTRA_NAMES
        )
    ],
    dtype=numpy.int32,
)
_CREATURE_ALLOWED_TOKENS = ("_concrete", "_wool", "_terracotta")
_CREATURE_EXTRA_NAMES = {
    "minecraft:honeycomb_block",
    "minecraft:honey_block",
    "minecraft:glass",
    "minecraft:white_stained_glass",
    "minecraft:light_gray_stained_glass",
    "minecraft:gray_stained_glass",
    "minecraft:black_stained_glass",
    "minecraft:yellow_stained_glass",
    "minecraft:orange_stained_glass",
    "minecraft:brown_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:cyan_stained_glass",
    "minecraft:quartz_block",
    "minecraft:bone_block",
    "minecraft:iron_block",
}
_CREATURE_INDICES = numpy.array(
    [
        index
        for index, name in enumerate(_PALETTE_NAMES)
        if (
            (any(token in name for token in _CREATURE_ALLOWED_TOKENS) and "glazed_terracotta" not in name and "concrete_powder" not in name)
            or name in _CREATURE_EXTRA_NAMES
        )
    ],
    dtype=numpy.int32,
)
_CHARACTER_EXTRA_NAMES = {
    "minecraft:white_concrete",
    "minecraft:orange_concrete",
    "minecraft:magenta_concrete",
    "minecraft:light_blue_concrete",
    "minecraft:yellow_concrete",
    "minecraft:pink_concrete",
    "minecraft:gray_concrete",
    "minecraft:light_gray_concrete",
    "minecraft:cyan_concrete",
    "minecraft:purple_concrete",
    "minecraft:blue_concrete",
    "minecraft:brown_concrete",
    "minecraft:red_concrete",
    "minecraft:black_concrete",
    "minecraft:white_terracotta",
    "minecraft:orange_terracotta",
    "minecraft:pink_terracotta",
    "minecraft:light_gray_terracotta",
    "minecraft:gray_terracotta",
    "minecraft:cyan_terracotta",
    "minecraft:purple_terracotta",
    "minecraft:blue_terracotta",
    "minecraft:brown_terracotta",
    "minecraft:red_terracotta",
    "minecraft:black_terracotta",
    "minecraft:terracotta",
    "minecraft:white_wool",
    "minecraft:pink_wool",
    "minecraft:light_gray_wool",
    "minecraft:gray_wool",
    "minecraft:cyan_wool",
    "minecraft:purple_wool",
    "minecraft:blue_wool",
    "minecraft:brown_wool",
    "minecraft:red_wool",
    "minecraft:black_wool",
    "minecraft:quartz_block",
    "minecraft:bone_block",
    "minecraft:iron_block",
}
_CHARACTER_INDICES = numpy.array(
    [index for index, name in enumerate(_PALETTE_NAMES) if name in _CHARACTER_EXTRA_NAMES],
    dtype=numpy.int32,
)


@functools.lru_cache(maxsize=8192)
def get_nearest_block(r, g, b):
    """Return the block id whose palette color is closest to (r, g, b)."""
    pixel = numpy.array((r, g, b), dtype=numpy.int32)
    diffs = _PALETTE_COLORS - pixel
    dist_sq = (diffs * diffs).sum(axis=1)
    return _PALETTE_NAMES[int(dist_sq.argmin())]


@functools.lru_cache(maxsize=8192)
def get_nearest_color_and_block(r, g, b):
    """Return ((r, g, b), block_id) of the closest palette color.
    Used for dithering where the exact quantized color is needed.
    """
    pixel = numpy.array((r, g, b), dtype=numpy.int32)
    diffs = _PALETTE_COLORS - pixel
    dist_sq = (diffs * diffs).sum(axis=1)
    best_idx = int(dist_sq.argmin())
    color = tuple(_PALETTE_COLORS[best_idx].tolist())
    return color, _PALETTE_NAMES[best_idx]


def _nearest_from_indices_rgb(r, g, b, indices):
    pixel = numpy.array((r, g, b), dtype=numpy.int32)
    palette = _PALETTE_COLORS[indices]
    diffs = palette - pixel
    dist_sq = (diffs * diffs).sum(axis=1)
    return _PALETTE_NAMES[int(indices[int(dist_sq.argmin())])]


def _nearest_from_indices_hsv(r, g, b, indices):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    palette = _PALETTE_HSV[indices]
    hue_diff = numpy.abs(palette[:, 0] - h)
    hue_diff = numpy.minimum(hue_diff, 1.0 - hue_diff)
    sat_diff = palette[:, 1] - s
    val_diff = palette[:, 2] - v
    dist = (hue_diff * 3.2) ** 2 + (sat_diff * 1.4) ** 2 + (val_diff * 1.1) ** 2
    return _PALETTE_NAMES[int(indices[int(dist.argmin())])]


@functools.lru_cache(maxsize=8192)
def get_nearest_model_block(r, g, b):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if 0.18 <= h <= 0.42 and s >= 0.22 and g >= r * 0.95 and g >= b * 0.95 and len(_FOLIAGE_INDICES):
        return _nearest_from_indices_hsv(r, g, b, _FOLIAGE_INDICES)
    return _nearest_from_indices_hsv(r, g, b, _MODEL_INDICES)


@functools.lru_cache(maxsize=4096)
def get_nearest_architecture_block(r, g, b):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if 0.18 <= h <= 0.42 and s >= 0.28 and v <= 0.72 and g >= r * 1.05 and g >= b * 1.05 and len(_FOLIAGE_INDICES):
        return _nearest_from_indices_hsv(r, g, b, _FOLIAGE_INDICES)
    return _nearest_from_indices_hsv(r, g, b, _ARCHITECTURE_INDICES)


@functools.lru_cache(maxsize=4096)
def get_nearest_creature_block(r, g, b):
    return _nearest_from_indices_hsv(r, g, b, _CREATURE_INDICES)


@functools.lru_cache(maxsize=4096)
def get_nearest_character_block(r, g, b):
    return _nearest_from_indices_hsv(r, g, b, _CHARACTER_INDICES)


@functools.lru_cache(maxsize=4096)
def get_nearest_transparent_block(r, g, b):
    return _nearest_from_indices_hsv(r, g, b, _TRANSPARENT_INDICES)


@functools.lru_cache(maxsize=4096)
def get_nearest_emissive_block(r, g, b):
    return _nearest_from_indices_rgb(r, g, b, _EMISSIVE_INDICES)


SAFE_BLOCK_REPLACEMENTS = {
    "minecraft:white_concrete_powder": "minecraft:white_concrete",
    "minecraft:orange_concrete_powder": "minecraft:orange_concrete",
    "minecraft:magenta_concrete_powder": "minecraft:magenta_concrete",
    "minecraft:light_blue_concrete_powder": "minecraft:light_blue_concrete",
    "minecraft:yellow_concrete_powder": "minecraft:yellow_concrete",
    "minecraft:lime_concrete_powder": "minecraft:lime_concrete",
    "minecraft:pink_concrete_powder": "minecraft:pink_concrete",
    "minecraft:gray_concrete_powder": "minecraft:gray_concrete",
    "minecraft:light_gray_concrete_powder": "minecraft:light_gray_concrete",
    "minecraft:cyan_concrete_powder": "minecraft:cyan_concrete",
    "minecraft:purple_concrete_powder": "minecraft:purple_concrete",
    "minecraft:blue_concrete_powder": "minecraft:blue_concrete",
    "minecraft:brown_concrete_powder": "minecraft:brown_concrete",
    "minecraft:green_concrete_powder": "minecraft:green_concrete",
    "minecraft:red_concrete_powder": "minecraft:red_concrete",
    "minecraft:black_concrete_powder": "minecraft:black_concrete",
    "minecraft:sand": "minecraft:sandstone",
    "minecraft:red_sand": "minecraft:red_sandstone",
    "minecraft:gravel": "minecraft:stone",
}


def stabilize_block(block_name):
    return SAFE_BLOCK_REPLACEMENTS.get(block_name, block_name)
