import numpy
from PIL import Image

from color_map import get_nearest_block, get_nearest_color_and_block, stabilize_block


def _pixel_height(r, g, b, max_height):
    brightness = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
    return max(1, int(round(brightness * (max_height - 1))) + 1)


def _average_visible_color(row_pixels):
    visible = [pixel for pixel in row_pixels if pixel[3] >= 128]
    if not visible:
        return None

    count = len(visible)
    red = int(sum(pixel[0] for pixel in visible) / count)
    green = int(sum(pixel[1] for pixel in visible) / count)
    blue = int(sum(pixel[2] for pixel in visible) / count)
    return red, green, blue


def _process_3d_cake(image, resolution, max_height, stabilize_blocks):
    side_view = image.convert("RGBA").resize((resolution, max_height), Image.LANCZOS)
    side_pixels = side_view.load()
    placements = []
    center = (resolution - 1) / 2

    for y_offset in range(max_height):
        row_pixels = [side_pixels[x, y_offset] for x in range(resolution)]
        visible_positions = [x for x, pixel in enumerate(row_pixels) if pixel[3] >= 128]
        average_color = _average_visible_color(row_pixels)
        if not visible_positions or average_color is None:
            continue

        row_width = visible_positions[-1] - visible_positions[0] + 1
        radius = max(1.0, (row_width / resolution) * (resolution / 2))
        block_name = get_nearest_block(*average_color)
        if stabilize_blocks:
            block_name = stabilize_block(block_name)

        world_y = max_height - 1 - y_offset
        for x_offset in range(resolution):
            dx = x_offset - center
            for z_offset in range(resolution):
                dz = z_offset - center
                if dx * dx + dz * dz <= radius * radius:
                    placements.append((x_offset, world_y, z_offset, block_name))

    return placements


def process_image(
    image_path,
    resolution,
    build_mode="flat",
    max_height=8,
    dither=False,
    stabilize_blocks=True,
):
    with Image.open(image_path) as image:
        if build_mode == "3d_cake":
            return _process_3d_cake(image, resolution, max_height, stabilize_blocks)

        resized = image.convert("RGBA").resize((resolution, resolution), Image.LANCZOS)
        
        # We need a float array if dithering is enabled because errors can accumulate past 255 or below 0
        img_array = numpy.array(resized, dtype=numpy.float32)

        placements = []

        for z_offset in range(resolution):
            for x_offset in range(resolution):
                r, g, b, a = img_array[z_offset, x_offset]
                
                if a < 128:
                    continue

                r, g, b = max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))

                if build_mode == "3d_relief":
                    block_name = get_nearest_block(r, g, b)
                    if stabilize_blocks:
                        block_name = stabilize_block(block_name)
                    column_height = _pixel_height(r, g, b, max_height)
                    for y_offset in range(column_height):
                        placements.append((x_offset, y_offset, z_offset, block_name))
                else:
                    if dither:
                        quantized_color, block_name = get_nearest_color_and_block(r, g, b)
                        err_r = r - quantized_color[0]
                        err_g = g - quantized_color[1]
                        err_b = b - quantized_color[2]

                        # Distribute error to neighbors (Floyd-Steinberg)
                        if x_offset + 1 < resolution:
                            img_array[z_offset, x_offset + 1, :3] += [err_r * 7/16, err_g * 7/16, err_b * 7/16]
                        if z_offset + 1 < resolution:
                            if x_offset > 0:
                                img_array[z_offset + 1, x_offset - 1, :3] += [err_r * 3/16, err_g * 3/16, err_b * 3/16]
                            img_array[z_offset + 1, x_offset, :3] += [err_r * 5/16, err_g * 5/16, err_b * 5/16]
                            if x_offset + 1 < resolution:
                                img_array[z_offset + 1, x_offset + 1, :3] += [err_r * 1/16, err_g * 1/16, err_b * 1/16]
                    else:
                        block_name = get_nearest_block(r, g, b)

                    if stabilize_blocks:
                        block_name = stabilize_block(block_name)

                    placements.append((x_offset, 0, z_offset, block_name))

    return placements
