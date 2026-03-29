import os
import re

import amulet
import numpy
from PIL import Image


REGION_PATTERN = re.compile(r"^r\.(-?\d+)\.(-?\d+)\.mca$")


def _terrain_entries(entries):
    return {f"minecraft:{name}": rgb for name, rgb in entries.items()}


TERRAIN_COLOR_MAP = {}
TERRAIN_COLOR_MAP.update(
    _terrain_entries(
        {
            "grass_block": (106, 127, 53),
            "water": (64, 64, 255),
            "sand": (219, 207, 163),
            "snow": (255, 255, 255),
            "stone": (136, 136, 136),
            "dirt": (134, 96, 67),
            "gravel": (136, 126, 126),
            "oak_log": (102, 81, 51),
            "oak_leaves": (91, 116, 36),
            "spruce_leaves": (86, 104, 40),
            "birch_leaves": (128, 167, 85),
            "jungle_leaves": (83, 120, 21),
            "netherrack": (114, 2, 2),
            "soul_sand": (81, 62, 43),
            "nether_bricks": (48, 18, 18),
            "end_stone": (219, 219, 154),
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
        }
    )
)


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


def _build_palette_lookups(chunk):
    palette_blocks = list(chunk.block_palette.blocks)
    palette_size = len(palette_blocks)
    non_air_lookup = numpy.zeros(palette_size, dtype=bool)
    color_lookup = numpy.full((palette_size, 3), 100, dtype=numpy.uint8)

    for index, block in enumerate(palette_blocks):
        block_name = _visible_block_name(block)
        if block_name != "minecraft:air":
            non_air_lookup[index] = True
        color_lookup[index] = TERRAIN_COLOR_MAP.get(block_name, (100, 100, 100))

    return non_air_lookup, color_lookup


def _top_colors_for_chunk(chunk):
    top_colors = numpy.full((16, 16, 3), 100, dtype=numpy.uint8)
    unresolved = numpy.ones((16, 16), dtype=bool)
    x_index = numpy.arange(16)[:, None]
    z_index = numpy.arange(16)[None, :]
    non_air_lookup, color_lookup = _build_palette_lookups(chunk)

    for sub_chunk_y in sorted(chunk.blocks.sub_chunks, reverse=True):
        if not unresolved.any():
            break

        try:
            sub_chunk = chunk.blocks.get_sub_chunk(sub_chunk_y)
        except Exception:
            continue

        non_air_mask = non_air_lookup[sub_chunk]
        visible_here = unresolved & non_air_mask.any(axis=1)
        if not visible_here.any():
            continue

        reversed_mask = non_air_mask[:, ::-1, :]
        highest_y = 15 - reversed_mask.argmax(axis=1)
        block_ids = sub_chunk[x_index, highest_y, z_index]
        selected_colors = color_lookup[block_ids]
        top_colors[visible_here] = selected_colors[visible_here]
        unresolved[visible_here] = False

    return top_colors


def render_world_map(world_path, output_size=800, progress_callback=None):
    level = None
    try:
        get_world_bounds(world_path)
        level = amulet.load_level(world_path)
        dimension = _choose_dimension(level)
        chunk_coords = sorted(level.all_chunk_coords(dimension))

        if not chunk_coords:
            raise RuntimeError("No chunks were found in the selected world.")

        min_chunk_x = min(cx for cx, _ in chunk_coords)
        max_chunk_x = max(cx for cx, _ in chunk_coords)
        min_chunk_z = min(cz for _, cz in chunk_coords)
        max_chunk_z = max(cz for _, cz in chunk_coords)

        origin_x = min_chunk_x * 16
        origin_z = min_chunk_z * 16
        world_width = (max_chunk_x - min_chunk_x + 1) * 16
        world_depth = (max_chunk_z - min_chunk_z + 1) * 16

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

        image = Image.new("RGB", (render_width, render_height), (18, 18, 18))
        pixels = image.load()
        total_chunks = len(chunk_coords)

        if progress_callback:
            progress_callback(0, total_chunks)

        for chunk_index, (chunk_x, chunk_z) in enumerate(chunk_coords, start=1):
            start_x = chunk_x * 16
            start_z = chunk_z * 16

            try:
                chunk = level.get_chunk(chunk_x, chunk_z, dimension)
                chunk_colors = _top_colors_for_chunk(chunk)
            except Exception:
                chunk_colors = numpy.full((16, 16, 3), 100, dtype=numpy.uint8)

            for local_x in range(16):
                world_x = start_x + local_x
                pixel_x = min(render_width - 1, int((world_x - origin_x) * scale_x))

                for local_z in range(16):
                    world_z = start_z + local_z
                    pixel_z = min(render_height - 1, int((world_z - origin_z) * scale_z))
                    pixels[pixel_x, pixel_z] = tuple(chunk_colors[local_x, local_z])

            if progress_callback and (chunk_index == total_chunks or chunk_index % 8 == 0):
                progress_callback(chunk_index, total_chunks)

        return image, scale_x, scale_z, origin_x, origin_z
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
