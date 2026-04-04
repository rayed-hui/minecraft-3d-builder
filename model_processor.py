import math
import os
import io
import struct
import shutil
import subprocess
import tempfile
import string
import colorsys
import re
from collections import Counter, deque
import numpy
from PIL import Image

def _parse_index(token):
    value = token.split("/")[0]
    if not value:
        raise ValueError("OBJ face entry is missing a vertex index.")
    return int(value)

def _load_obj_geometry(obj_path):
    vertices = []
    triangles = []
    uvs = []
    face_uv_indices = []
    texture_image = None
    materials = {}
    current_material = None
    base_dir = os.path.dirname(obj_path)

    with open(obj_path, "r", encoding="utf-8", errors="ignore") as obj_file:
        for raw_line in obj_file:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if line.startswith("mtllib "):
                mtl_file = line.split()[1]
                mtl_path = os.path.join(base_dir, mtl_file)
                if os.path.isfile(mtl_path):
                    with open(mtl_path, "r", encoding="utf-8", errors="ignore") as mtl:
                        active_mtl = None
                        for mline in mtl:
                            mline = mline.strip()
                            if mline.startswith("newmtl "):
                                active_mtl = mline.split()[1]
                            elif mline.startswith("map_Kd ") and active_mtl:
                                tex_path = os.path.join(base_dir, mline.split()[1])
                                if os.path.isfile(tex_path):
                                    materials[active_mtl] = tex_path

            elif line.startswith("v "):
                parts = line.split()
                if len(parts) >= 4:
                    vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
                    
            elif line.startswith("vt "):
                parts = line.split()
                if len(parts) >= 3:
                    uvs.append((float(parts[1]), float(parts[2])))

            elif line.startswith("usemtl "):
                current_material = line.split()[1]
                if current_material in materials and texture_image is None:
                    try:
                        texture_image = Image.open(materials[current_material]).convert("RGBA")
                    except Exception:
                        pass

            elif line.startswith("f "):
                parts = line.split()[1:]
                if len(parts) < 3:
                    continue

                v_idx = []
                vt_idx = []
                for p in parts:
                    sub = p.split("/")
                    idx = int(sub[0])
                    v_idx.append(len(vertices) + idx if idx < 0 else idx - 1)
                    if len(sub) > 1 and sub[1]:
                        idx_uv = int(sub[1])
                        vt_idx.append(len(uvs) + idx_uv if idx_uv < 0 else idx_uv - 1)

                for i in range(1, len(v_idx) - 1):
                    triangles.append((v_idx[0], v_idx[i], v_idx[i + 1]))
                    if len(vt_idx) == len(v_idx):
                        face_uv_indices.append((vt_idx[0], vt_idx[i], vt_idx[i + 1]))
                    else:
                        face_uv_indices.append(None)

    if not vertices:
        raise RuntimeError("The OBJ file does not contain any vertices.")
    if not triangles:
        raise RuntimeError("The OBJ file does not contain any faces.")

    return vertices, triangles, uvs, face_uv_indices, texture_image


def _load_stl_geometry(stl_path):
    with open(stl_path, "rb") as stl_file:
        header = stl_file.read(84)
        if len(header) < 84:
            raise RuntimeError("The STL file is too small to parse.")

        triangle_count = struct.unpack("<I", header[80:84])[0]
        expected_size = 84 + triangle_count * 50
        stl_file.seek(0, os.SEEK_END)
        actual_size = stl_file.tell()

        if actual_size == expected_size:
            stl_file.seek(84)
            vertices = []
            triangles = []
            for _ in range(triangle_count):
                stl_file.read(12)  # normal
                tri = []
                for _vertex in range(3):
                    tri.append(struct.unpack("<fff", stl_file.read(12)))
                stl_file.read(2)  # attribute byte count
                base = len(vertices)
                vertices.extend(tri)
                triangles.append((base, base + 1, base + 2))
            return vertices, triangles, [], [None] * len(triangles), None

    vertices = []
    triangles = []
    with open(stl_path, "r", encoding="utf-8", errors="ignore") as stl_file:
        current = []
        for raw_line in stl_file:
            line = raw_line.strip()
            if line.startswith("vertex "):
                _, x, y, z = line.split(maxsplit=3)
                current.append((float(x), float(y), float(z)))
                if len(current) == 3:
                    base = len(vertices)
                    vertices.extend(current)
                    triangles.append((base, base + 1, base + 2))
                    current = []

    if not vertices or not triangles:
        raise RuntimeError("The STL file does not contain any readable triangles.")

    return vertices, triangles, [], [None] * len(triangles), None


def _find_blender_executable():
    blender_path = shutil.which("blender")
    if blender_path and os.path.isfile(blender_path):
        return blender_path

    try:
        completed = subprocess.run(
            ["where", "blender"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        for line in completed.stdout.splitlines():
            candidate = line.strip()
            if candidate and os.path.isfile(candidate):
                return candidate
    except Exception:
        pass

    try:
        import winreg

        registry_keys = (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\blender.exe",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\blender.exe",
        )
        for key_path in registry_keys:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                    candidate, _ = winreg.QueryValueEx(key, None)
                if candidate and os.path.isfile(candidate):
                    return candidate
            except OSError:
                continue
    except Exception:
        pass

    roots = {
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LocalAppData"),
    }
    for letter in string.ascii_uppercase:
        drive_root = f"{letter}:\\"
        if os.path.isdir(drive_root):
            roots.add(drive_root)

    candidate_dirs = []
    for root in sorted(path for path in roots if path):
        candidate_dirs.extend(
            [
                os.path.join(root, "Blender"),
                os.path.join(root, "Blender Foundation"),
            ]
        )
        try:
            for entry in os.listdir(root):
                if "blender" in entry.lower():
                    candidate_dirs.append(os.path.join(root, entry))
        except Exception:
            pass

    for directory in candidate_dirs:
        if not os.path.isdir(directory):
            continue
        direct_candidate = os.path.join(directory, "blender.exe")
        if os.path.isfile(direct_candidate):
            return direct_candidate
        try:
            for entry in os.listdir(directory):
                nested_candidate = os.path.join(directory, entry, "blender.exe")
                if os.path.isfile(nested_candidate):
                    return nested_candidate
        except Exception:
            pass

    return None


def _convert_with_blender(source_path):
    blender_exe = _find_blender_executable()
    if not blender_exe:
        raise RuntimeError(
            "Blender was not found on this PC. Add Blender to PATH or install it in a normal folder, then try again."
        )

    temp_dir = tempfile.mkdtemp(prefix="mcib_blend_")
    obj_path = os.path.join(temp_dir, "converted.obj")
    script_path = os.path.join(temp_dir, "export_obj.py")
    script = """import bpy
import sys

args = sys.argv
if "--" not in args:
    raise SystemExit("Missing export path.")
source_path = args[args.index("--") + 1]
out_path = args[args.index("--") + 2]

try:
    if source_path.lower().endswith(".fbx"):
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False)
        bpy.ops.import_scene.fbx(filepath=source_path)
    else:
        bpy.ops.wm.open_mainfile(filepath=source_path)
    bpy.ops.wm.obj_export(filepath=out_path, export_selected_objects=False)
except Exception:
    bpy.ops.export_scene.obj(filepath=out_path, use_selection=False)
"""
    with open(script_path, "w", encoding="utf-8") as script_file:
        script_file.write(script)

    command = [
        blender_exe,
        "-b",
        "--factory-startup",
        "--python",
        script_path,
        "--",
        source_path,
        obj_path,
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if completed.returncode != 0 or not os.path.isfile(obj_path):
        error_text = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(
            f"Blender could not convert the file. {error_text or 'No export output was produced.'}"
        )
    return obj_path, temp_dir

def _quaternion_to_matrix(quaternion):
    x, y, z, w = quaternion
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z

    return numpy.array(
        [
            [1 - 2 * (yy + zz), 2 * (xy - wz), 2 * (xz + wy), 0],
            [2 * (xy + wz), 1 - 2 * (xx + zz), 2 * (yz - wx), 0],
            [2 * (xz - wy), 2 * (yz + wx), 1 - 2 * (xx + yy), 0],
            [0, 0, 0, 1],
        ],
        dtype=numpy.float64,
    )


def _node_transform_matrix(node):
    if getattr(node, "matrix", None):
        return numpy.array(node.matrix, dtype=numpy.float64).reshape((4, 4), order="F")

    translation = numpy.eye(4, dtype=numpy.float64)
    rotation = numpy.eye(4, dtype=numpy.float64)
    scale = numpy.eye(4, dtype=numpy.float64)

    if getattr(node, "translation", None):
        translation[:3, 3] = numpy.array(node.translation[:3], dtype=numpy.float64)
    if getattr(node, "rotation", None):
        rotation = _quaternion_to_matrix(node.rotation)
    if getattr(node, "scale", None):
        sx, sy, sz = node.scale[:3]
        scale[0, 0] = sx
        scale[1, 1] = sy
        scale[2, 2] = sz

    return translation @ rotation @ scale


def _transform_positions(positions, matrix):
    ones = numpy.ones((len(positions), 1), dtype=numpy.float64)
    hom = numpy.concatenate((positions.astype(numpy.float64), ones), axis=1).T
    transformed = (matrix @ hom).T[:, :3]
    return transformed.astype(numpy.float32)


def _gltf_buffer_bytes(gltf, buffer_index, buffer_cache):
    if buffer_index in buffer_cache:
        return buffer_cache[buffer_index]

    buffer = gltf.buffers[buffer_index]
    if buffer.uri:
        data = gltf.get_data_from_buffer_uri(buffer.uri)
    else:
        data = gltf.binary_blob()
    buffer_cache[buffer_index] = data
    return data


def _read_gltf_accessor(gltf, accessor_index, buffer_cache):
    component_dtypes = {
        5120: numpy.int8,
        5121: numpy.uint8,
        5122: numpy.int16,
        5123: numpy.uint16,
        5125: numpy.uint32,
        5126: numpy.float32,
    }
    component_counts = {
        "SCALAR": 1,
        "VEC2": 2,
        "VEC3": 3,
        "VEC4": 4,
        "MAT2": 4,
        "MAT3": 9,
        "MAT4": 16,
    }

    accessor = gltf.accessors[accessor_index]
    buffer_view = gltf.bufferViews[accessor.bufferView]
    raw = _gltf_buffer_bytes(gltf, buffer_view.buffer, buffer_cache)

    component_dtype = numpy.dtype(component_dtypes[accessor.componentType]).newbyteorder("<")
    component_count = component_counts[accessor.type]
    item_size = component_dtype.itemsize * component_count
    stride = buffer_view.byteStride or item_size
    start_offset = (buffer_view.byteOffset or 0) + (accessor.byteOffset or 0)

    if stride == item_size:
        array = numpy.frombuffer(
            raw,
            dtype=component_dtype,
            count=accessor.count * component_count,
            offset=start_offset,
        ).reshape((accessor.count, component_count))
    else:
        array = numpy.ndarray(
            shape=(accessor.count, component_count),
            dtype=component_dtype,
            buffer=raw,
            offset=start_offset,
            strides=(stride, component_dtype.itemsize),
        ).copy()

    if accessor.normalized:
        array = array.astype(numpy.float32)
        if accessor.componentType == 5120:
            array = numpy.maximum(array / 127.0, -1.0)
        elif accessor.componentType == 5121:
            array = array / 255.0
        elif accessor.componentType == 5122:
            array = numpy.maximum(array / 32767.0, -1.0)
        elif accessor.componentType == 5123:
            array = array / 65535.0

    if component_count == 1:
        return array[:, 0]
    return array


def _load_gltf_image(gltf, image_index, glb_path, buffer_cache, image_cache):
    if image_index in image_cache:
        return image_cache[image_index]

    image_obj = gltf.images[image_index]
    image = None

    if image_obj.bufferView is not None:
        buffer_view = gltf.bufferViews[image_obj.bufferView]
        raw = _gltf_buffer_bytes(gltf, buffer_view.buffer, buffer_cache)
        start = buffer_view.byteOffset or 0
        end = start + buffer_view.byteLength
        image = Image.open(io.BytesIO(raw[start:end])).convert("RGBA")
    elif image_obj.uri:
        if image_obj.uri.startswith("data:"):
            import base64
            image_data = base64.b64decode(image_obj.uri.split(",", 1)[1])
            image = Image.open(io.BytesIO(image_data)).convert("RGBA")
        else:
            image_path = os.path.join(os.path.dirname(glb_path), image_obj.uri)
            image = Image.open(image_path).convert("RGBA")

    image_cache[image_index] = image
    return image


def _downsample_triangle_indices(indices, target_triangles):
    triangle_count = len(indices) // 3
    if triangle_count <= target_triangles or target_triangles <= 0:
        return indices
    tri_view = indices[: triangle_count * 3].reshape((-1, 3))
    step = max(1, int(math.ceil(triangle_count / float(target_triangles))))
    return tri_view[::step].reshape(-1)


def _remap_indexed_primitive(positions, indices, uvs=None):
    if len(indices) == 0:
        return positions[:0], indices, uvs[:0] if uvs is not None else None
    used, inverse = numpy.unique(indices, return_inverse=True)
    remapped_positions = positions[used]
    remapped_uvs = uvs[used] if uvs is not None and len(uvs) == len(positions) else uvs
    return remapped_positions, inverse.astype(numpy.int64, copy=False), remapped_uvs


def _sample_texture_average(texture_image, uvs, triangle, factor):
    barycentric_samples = (
        (1 / 3, 1 / 3, 1 / 3),
        (0.60, 0.20, 0.20),
        (0.20, 0.60, 0.20),
        (0.20, 0.20, 0.60),
    )
    width, height = texture_image.size
    samples = []

    tri_uv = uvs[list(triangle)]
    for wa, wb, wc in barycentric_samples:
        uv = tri_uv[0] * wa + tri_uv[1] * wb + tri_uv[2] * wc
        px = int(uv[0] * width) % max(width, 1)
        py = int((1.0 - uv[1]) * height) % max(height, 1)
        r, g, b, a = texture_image.getpixel((px, py))
        if a < 16:
            continue
        samples.append(
            (
                int(r * factor[0]),
                int(g * factor[1]),
                int(b * factor[2]),
                int(a * factor[3]),
            )
        )

    if not samples:
        return None

    rgb = numpy.array([[s[0], s[1], s[2]] for s in samples], dtype=numpy.float32)
    alpha = numpy.array([max(1, s[3]) for s in samples], dtype=numpy.float32)
    weights = alpha / alpha.sum()
    avg = (rgb * weights[:, None]).sum(axis=0)
    return int(avg[0]), int(avg[1]), int(avg[2]), int(alpha.mean())


def _lift_textured_color(r, g, b, palette_mode="default"):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if s > 0.22:
        lift_scale = 1.08 + s * 0.18
        sat_scale = 1.08
        if palette_mode == "creature":
            lift_scale += 0.10
            sat_scale = 1.16
        elif palette_mode == "architecture":
            lift_scale += 0.04
            sat_scale = 1.10
        v = min(1.0, v * lift_scale)
        s = min(1.0, s * sat_scale)
        if 0.08 <= h <= 0.18:
            v = min(1.0, v * (1.14 if palette_mode == "creature" else 1.08))
    rr, gg, bb = colorsys.hsv_to_rgb(h, s, v)
    return int(rr * 255), int(gg * 255), int(bb * 255)


def _palette_block_from_rgb(r, g, b, palette_mode):
    from color_map import (
        get_nearest_architecture_block,
        get_nearest_character_block,
        get_nearest_creature_block,
        get_nearest_model_block,
    )

    if palette_mode == "creature":
        return get_nearest_creature_block(r, g, b)
    if palette_mode == "character":
        return get_nearest_character_block(r, g, b)
    if palette_mode == "architecture":
        return get_nearest_architecture_block(r, g, b)
    return get_nearest_model_block(r, g, b)


def _sample_material_block(
    gltf,
    material_index,
    glb_path,
    uvs,
    triangle,
    buffer_cache,
    image_cache,
    material_cache,
    fast_mode=False,
    palette_mode="default",
):
    from color_map import (
        get_nearest_emissive_block,
        get_nearest_transparent_block,
    )

    cache_key = None
    if uvs is None or len(uvs) == 0:
        cache_key = ("material", material_index, palette_mode)
    elif fast_mode:
        tri_uv = uvs[list(triangle)]
        uv_center = tri_uv.mean(axis=0)
        cache_key = (
            "uv",
            material_index,
            palette_mode,
            int(max(0, min(31, uv_center[0] * 32))),
            int(max(0, min(31, uv_center[1] * 32))),
        )

    if cache_key is not None and cache_key in material_cache:
        return material_cache[cache_key]

    if material_index is None or material_index >= len(gltf.materials):
        return None

    material = gltf.materials[material_index]
    pbr = material.pbrMetallicRoughness
    material_name = (getattr(material, "name", "") or "").lower()
    factor = [1.0, 1.0, 1.0, 1.0]
    if pbr and pbr.baseColorFactor:
        factor = list(pbr.baseColorFactor)

    prefers_transparent = any(token in material_name for token in ("window", "glass", "windscreen", "windshield", "screen"))
    prefers_emissive = any(token in material_name for token in ("light", "lamp", "head", "tail"))
    transparent_alpha_threshold = 96 if palette_mode == "creature" else 72 if palette_mode == "character" else 110

    if pbr and pbr.baseColorTexture and uvs is not None and len(uvs):
        texture_index = pbr.baseColorTexture.index
        image_index = gltf.textures[texture_index].source
        texture_image = _load_gltf_image(gltf, image_index, glb_path, buffer_cache, image_cache)
        if texture_image is not None:
            sampled = _sample_texture_average(texture_image, uvs, triangle, factor)
            if sampled is None:
                return None
            r, g, b, a = sampled
            if prefers_transparent or a < transparent_alpha_threshold:
                block_name = get_nearest_transparent_block(r, g, b)
                if cache_key is not None:
                    material_cache[cache_key] = block_name
                return block_name
            if prefers_emissive:
                block_name = get_nearest_emissive_block(r, g, b)
                if cache_key is not None:
                    material_cache[cache_key] = block_name
                return block_name
            r, g, b = _lift_textured_color(r, g, b, palette_mode=palette_mode)
            block_name = _palette_block_from_rgb(r, g, b, palette_mode)
            if cache_key is not None:
                material_cache[cache_key] = block_name
            return block_name

    r = int(factor[0] * 255)
    g = int(factor[1] * 255)
    b = int(factor[2] * 255)
    if prefers_transparent:
        block_name = get_nearest_transparent_block(r, g, b)
    elif prefers_emissive:
        block_name = get_nearest_emissive_block(r, g, b)
    else:
        block_name = _palette_block_from_rgb(r, g, b, palette_mode)
    if cache_key is not None:
        material_cache[cache_key] = block_name
    return block_name


def load_glb_geometry(glb_path, fast_mode=False, progress_callback=None, palette_mode="default"):
    from pygltflib import GLTF2

    gltf = GLTF2().load(glb_path)
    if not gltf.meshes:
        raise RuntimeError("No meshes found in GLB/GLTF.")

    scene_index = gltf.scene if gltf.scene is not None else 0
    scene = gltf.scenes[scene_index]

    vertex_chunks = []
    triangle_chunks = []
    triangle_blocks = []
    buffer_cache = {}
    image_cache = {}
    material_cache = {}
    primitive_count = sum(len(mesh.primitives or []) for mesh in gltf.meshes or [])
    processed_primitives = 0
    primitive_budget = max(360, min(2400, int(120000 / max(1, primitive_count)))) if fast_mode else None
    vertex_total = 0

    def report(progress, message):
        if progress_callback is not None:
            try:
                progress_callback(progress, message)
            except Exception:
                pass

    def visit_node(node_index, parent_matrix):
        nonlocal processed_primitives, vertex_total
        node = gltf.nodes[node_index]
        world_matrix = parent_matrix @ _node_transform_matrix(node)

        if node.mesh is not None:
            mesh = gltf.meshes[node.mesh]
            for primitive in mesh.primitives:
                if primitive.attributes.POSITION is None:
                    continue

                positions = _read_gltf_accessor(gltf, primitive.attributes.POSITION, buffer_cache).astype(numpy.float32)
                positions = _transform_positions(positions, world_matrix)

                if primitive.indices is not None:
                    indices = _read_gltf_accessor(gltf, primitive.indices, buffer_cache).astype(numpy.int64).reshape(-1)
                else:
                    indices = numpy.arange(len(positions), dtype=numpy.int64)

                if len(indices) < 3:
                    continue

                uvs = None
                if getattr(primitive.attributes, "TEXCOORD_0", None) is not None:
                    uvs = _read_gltf_accessor(gltf, primitive.attributes.TEXCOORD_0, buffer_cache).astype(numpy.float32)

                if fast_mode:
                    indices = _downsample_triangle_indices(indices, target_triangles=primitive_budget)
                    positions, indices, uvs = _remap_indexed_primitive(positions, indices, uvs)

                base_index = vertex_total
                vertex_chunks.append(positions.astype(numpy.float32, copy=False))
                vertex_total += len(positions)

                local_tri_array = indices[: (len(indices) // 3) * 3].reshape((-1, 3)).astype(numpy.int64, copy=False)
                if len(local_tri_array):
                    triangle_chunks.append(local_tri_array + base_index)

                for tri in local_tri_array:
                    triangle_blocks.append(
                        _sample_material_block(
                            gltf,
                            primitive.material,
                            glb_path,
                            uvs,
                            (int(tri[0]), int(tri[1]), int(tri[2])),
                            buffer_cache,
                            image_cache,
                            material_cache,
                            fast_mode=fast_mode,
                            palette_mode=palette_mode,
                        )
                    )

                processed_primitives += 1
                if primitive_count:
                    report(processed_primitives / primitive_count, "Loading geometry...")

        for child_index in getattr(node, "children", []) or []:
            visit_node(child_index, world_matrix)

    identity = numpy.eye(4, dtype=numpy.float64)
    for root_index in scene.nodes or []:
        visit_node(root_index, identity)

    if not vertex_chunks or not triangle_chunks:
        raise RuntimeError("The GLB/GLTF scene did not produce any triangles.")

    vertices = numpy.concatenate(vertex_chunks, axis=0)
    triangles = numpy.concatenate(triangle_chunks, axis=0)
    return vertices, triangles, triangle_blocks


def _normalize_vertices(vertices, resolution):
    vertices = numpy.asarray(vertices, dtype=numpy.float32)
    if vertices.ndim != 2 or vertices.shape[1] != 3:
        raise RuntimeError("The model geometry could not be normalized.")

    mins = vertices.min(axis=0)
    maxs = vertices.max(axis=0)
    size_x, size_y, size_z = (maxs - mins).tolist()
    max_size = max(size_x, size_y, size_z)
    if max_size == 0:
        raise RuntimeError("The model has zero size and cannot be voxelized.")

    target_span = max(1.0, resolution - 3)
    scale = target_span / max_size
    normalized = (vertices - mins) * scale + 1.0
    max_voxels = normalized.max(axis=0)
    offsets = ((resolution - 1) - max_voxels) / 2.0
    return normalized + offsets

def _mark_voxel(grid, blocks_grid, size, x, y, z, block):
    ix = int(round(x))
    iy = int(round(y))
    iz = int(round(z))
    if 0 <= ix < size and 0 <= iy < size and 0 <= iz < size:
        grid[ix, iy, iz] = True
        blocks_grid[ix, iy, iz] = block


def _mark_voxel_sparse(voxels, size, x, y, z, block):
    ix = int(round(x))
    iy = int(round(y))
    iz = int(round(z))
    if 0 <= ix < size and 0 <= iy < size and 0 <= iz < size:
        voxels[(ix, iy, iz)] = block


def _rasterize_triangle(grid, blocks_grid, size, vertices, block):
    v1, v2, v3 = vertices
    edge_lengths = (
        math.dist(v1, v2),
        math.dist(v2, v3),
        math.dist(v3, v1),
    )
    max_edge = max(edge_lengths)

    if max_edge <= 0.85:
        centroid = (
            (v1[0] + v2[0] + v3[0]) / 3.0,
            (v1[1] + v2[1] + v3[1]) / 3.0,
            (v1[2] + v2[2] + v3[2]) / 3.0,
        )
        _mark_voxel(grid, blocks_grid, size, *v1, block)
        _mark_voxel(grid, blocks_grid, size, *v2, block)
        _mark_voxel(grid, blocks_grid, size, *v3, block)
        _mark_voxel(grid, blocks_grid, size, *centroid, block)
        return

    steps = min(56, max(4, int(math.ceil(max_edge * 2.1))))

    points = numpy.arange(steps + 1)
    i, j = numpy.meshgrid(points, points, indexing='ij')
    mask = (i + j) <= steps
    
    a = i[mask] / steps
    b = j[mask] / steps
    c = 1.0 - a - b
    
    v1_arr = numpy.array(v1)
    v2_arr = numpy.array(v2)
    v3_arr = numpy.array(v3)
    
    coords = numpy.outer(a, v1_arr) + numpy.outer(b, v2_arr) + numpy.outer(c, v3_arr)
    coords = numpy.around(coords).astype(numpy.int32)
    
    valid = (coords >= 0) & (coords < size)
    valid_mask = valid.all(axis=1)
    
    final_coords = coords[valid_mask]
    if len(final_coords) > 0:
        idx_tuple = tuple(final_coords.T)
        grid[idx_tuple] = True
        blocks_grid[idx_tuple] = block


def _rasterize_triangle_sparse(voxels, size, vertices, block):
    v1, v2, v3 = vertices
    edge_lengths = (
        math.dist(v1, v2),
        math.dist(v2, v3),
        math.dist(v3, v1),
    )
    max_edge = max(edge_lengths)

    if max_edge <= 0.85:
        centroid = (
            (v1[0] + v2[0] + v3[0]) / 3.0,
            (v1[1] + v2[1] + v3[1]) / 3.0,
            (v1[2] + v2[2] + v3[2]) / 3.0,
        )
        _mark_voxel_sparse(voxels, size, *v1, block)
        _mark_voxel_sparse(voxels, size, *v2, block)
        _mark_voxel_sparse(voxels, size, *v3, block)
        _mark_voxel_sparse(voxels, size, *centroid, block)
        return

    if size >= 384:
        steps = min(20, max(2, int(math.ceil(max_edge * 0.95))))
    elif size >= 256:
        steps = min(28, max(2, int(math.ceil(max_edge * 1.10))))
    else:
        steps = min(36, max(3, int(math.ceil(max_edge * 1.35))))

    points = numpy.arange(steps + 1)
    i, j = numpy.meshgrid(points, points, indexing="ij")
    mask = (i + j) <= steps

    a = i[mask] / steps
    b = j[mask] / steps
    c = 1.0 - a - b

    v1_arr = numpy.array(v1)
    v2_arr = numpy.array(v2)
    v3_arr = numpy.array(v3)

    coords = numpy.outer(a, v1_arr) + numpy.outer(b, v2_arr) + numpy.outer(c, v3_arr)
    coords = numpy.around(coords).astype(numpy.int32)

    valid = (coords >= 0) & (coords < size)
    final_coords = coords[valid.all(axis=1)]
    for x, y, z in final_coords:
        voxels[(int(x), int(y), int(z))] = block

def _fill_interior(grid, blocks_grid, size, fallback_block):
    try:
        from scipy.ndimage import binary_fill_holes
        filled = binary_fill_holes(grid)
        new_voxels = filled & ~grid
        if new_voxels.any():
            blocks_grid[new_voxels] = fallback_block
        grid[:] = filled
    except ImportError:
        padded_size = size + 2
        solid = [[[False for _ in range(padded_size)] for _ in range(padded_size)] for _ in range(padded_size)]
        visited = [[[False for _ in range(padded_size)] for _ in range(padded_size)] for _ in range(padded_size)]

        for x in range(size):
            for y in range(size):
                for z in range(size):
                    if grid[x, y, z]:
                        solid[x + 1][y + 1][z + 1] = True

        queue = deque([(0, 0, 0)])
        visited[0][0][0] = True
        directions = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))

        while queue:
            x, y, z = queue.popleft()
            for dx, dy, dz in directions:
                nx, ny, nz = x + dx, y + dy, z + dz
                if not (0 <= nx < padded_size and 0 <= ny < padded_size and 0 <= nz < padded_size):
                    continue
                if visited[nx][ny][nz] or solid[nx][ny][nz]:
                    continue
                visited[nx][ny][nz] = True
                queue.append((nx, ny, nz))

        for x in range(size):
            for y in range(size):
                for z in range(size):
                    if not solid[x + 1][y + 1][z + 1] and not visited[x + 1][y + 1][z + 1]:
                        if not grid[x, y, z]:
                            grid[x, y, z] = True
                            blocks_grid[x, y, z] = fallback_block


def _deduplicate_surface_voxels(grid, blocks_grid):
    occupied = numpy.argwhere(grid)
    if len(occupied) == 0:
        return

    neighbor_counts = numpy.zeros(len(occupied), dtype=numpy.int16)
    occupied_set = {tuple(cell) for cell in occupied}
    directions = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))

    for index, (x, y, z) in enumerate(occupied):
        count = 0
        for dx, dy, dz in directions:
            if (x + dx, y + dy, z + dz) in occupied_set:
                count += 1
        neighbor_counts[index] = count

    fully_enclosed = occupied[neighbor_counts >= 6]
    if len(fully_enclosed):
        coords = tuple(fully_enclosed.T)
        grid[coords] = False
        blocks_grid[coords] = None


def _should_fill_model_interior(triangle_count, resolution, file_path):
    lower = file_path.lower()
    if lower.endswith((".glb", ".gltf")) and triangle_count > 90000:
        return False
    if triangle_count > 140000:
        return False
    if resolution >= 96 and triangle_count > 60000:
        return False
    return True


_ARCHITECTURE_HINT_TOKENS = (
    "stadium",
    "castle",
    "arena",
    "building",
    "tower",
    "fort",
    "loarre",
    "temple",
    "house",
    "palace",
)
_CREATURE_HINT_TOKENS = (
    "bee",
    "hornet",
    "wasp",
    "insect",
    "bug",
    "dragonfly",
    "butterfly",
    "spider",
    "ant",
    "beetle",
)
_CHARACTER_HINT_TOKENS = (
    "character",
    "hero",
    "human",
    "humanoid",
    "person",
    "girl",
    "woman",
    "man",
    "valorant",
    "reyna",
    "agent",
)


def _is_architecture_model(file_path):
    name = os.path.basename(file_path).lower()
    parts = _filename_hint_tokens(file_path)
    return any(token in parts for token in _ARCHITECTURE_HINT_TOKENS) or any(token in name for token in _ARCHITECTURE_HINT_TOKENS if "_" in token)


def _is_creature_model(file_path):
    parts = _filename_hint_tokens(file_path)
    return any(token in parts for token in _CREATURE_HINT_TOKENS)


def _is_character_model(file_path):
    parts = _filename_hint_tokens(file_path)
    return any(token in parts for token in _CHARACTER_HINT_TOKENS)


def _filename_hint_tokens(file_path):
    stem = os.path.splitext(os.path.basename(file_path).lower())[0]
    return {part for part in re.split(r"[^a-z0-9]+", stem) if part}


def _clean_large_model_block(block_name, architecture_mode=False, creature_mode=False):
    if "_glazed_terracotta" in block_name:
        color_name = block_name.replace("minecraft:", "").replace("_glazed_terracotta", "")
        if color_name:
            block_name = f"minecraft:{color_name}_concrete"
    elif block_name.endswith("_terracotta") and block_name != "minecraft:terracotta":
        block_name = block_name.replace("_terracotta", "_concrete")
    if block_name.endswith("_wool"):
        block_name = block_name.replace("_wool", "_concrete")

    if creature_mode:
        creature_replacements = {
            "minecraft:granite": "minecraft:brown_concrete",
            "minecraft:red_sandstone": "minecraft:orange_concrete",
            "minecraft:sandstone": "minecraft:yellow_concrete",
            "minecraft:end_stone": "minecraft:yellow_concrete",
            "minecraft:redstone_block": "minecraft:red_concrete",
            "minecraft:copper_block": "minecraft:orange_concrete",
            "minecraft:exposed_copper": "minecraft:yellow_concrete",
            "minecraft:weathered_copper": "minecraft:lime_concrete",
            "minecraft:oxidized_copper": "minecraft:cyan_concrete",
            "minecraft:stone": "minecraft:light_gray_concrete",
            "minecraft:cobblestone": "minecraft:gray_concrete",
            "minecraft:andesite": "minecraft:light_gray_concrete",
        }
        block_name = creature_replacements.get(block_name, block_name)

    if not architecture_mode:
        return block_name

    replacements = {
        "minecraft:moss_block": "minecraft:oak_leaves",
        "minecraft:grass_block": "minecraft:oak_leaves",
        "minecraft:podzol": "minecraft:brown_concrete",
        "minecraft:stone": "minecraft:light_gray_concrete",
        "minecraft:cobblestone": "minecraft:gray_concrete",
        "minecraft:andesite": "minecraft:light_gray_concrete",
        "minecraft:cyan_concrete": "minecraft:light_gray_concrete",
        "minecraft:cyan_glazed_terracotta": "minecraft:light_gray_concrete",
        "minecraft:white_stained_glass": "minecraft:white_concrete",
        "minecraft:light_gray_stained_glass": "minecraft:light_gray_concrete",
        "minecraft:gray_stained_glass": "minecraft:gray_concrete",
        "minecraft:black_stained_glass": "minecraft:black_concrete",
        "minecraft:light_blue_stained_glass": "minecraft:light_blue_concrete",
        "minecraft:cyan_stained_glass": "minecraft:light_gray_concrete",
        "minecraft:blue_stained_glass": "minecraft:blue_concrete",
        "minecraft:brown_stained_glass": "minecraft:brown_concrete",
    }
    return replacements.get(block_name, block_name)


def _dominant_neighbor_block(voxels, x, y, z, fallback_block):
    counts = Counter()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if dx == 0 and dy == 0 and dz == 0:
                    continue
                block = voxels.get((x + dx, y + dy, z + dz))
                if block is not None:
                    counts[block] += 1
    if counts:
        return counts.most_common(1)[0][0]
    return fallback_block


def _solidify_sparse_voxels(voxels, fallback_block, close_shell=False):
    if not voxels:
        return voxels

    coords = numpy.array(list(voxels.keys()), dtype=numpy.int32)
    mins = coords.min(axis=0)
    maxs = coords.max(axis=0)
    shape = tuple((maxs - mins + 1).tolist())
    volume = int(shape[0] * shape[1] * shape[2])
    if volume <= 0 or volume > 4_500_000:
        return voxels

    local = coords - mins
    grid = numpy.zeros(shape, dtype=bool)
    grid[tuple(local.T)] = True

    try:
        from scipy.ndimage import binary_closing, binary_fill_holes

        processed = grid
        if close_shell:
            processed = binary_closing(processed, structure=numpy.ones((3, 3, 3), dtype=bool), iterations=1)
        processed = binary_fill_holes(processed)
    except Exception:
        return voxels

    new_coords = numpy.argwhere(processed & ~grid)
    if len(new_coords) == 0:
        return voxels

    for lx, ly, lz in new_coords:
        gx, gy, gz = (mins + numpy.array((lx, ly, lz), dtype=numpy.int32)).tolist()
        voxels[(gx, gy, gz)] = _dominant_neighbor_block(voxels, gx, gy, gz, fallback_block)
    return voxels


def _smooth_sparse_voxels(voxels, iterations=1, architecture_mode=False):
    if not voxels:
        return voxels

    horizontal = (
        (1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1),
        (1, 0, 1), (1, 0, -1), (-1, 0, 1), (-1, 0, -1),
    )
    vertical = ((0, 1, 0), (0, -1, 0))
    directions = horizontal + vertical

    for _ in range(max(1, iterations)):
        updates = {}
        removals = []
        items = list(voxels.items())
        for (x, y, z), block in items:
            counts = Counter()
            neighbor_count = 0
            for dx, dy, dz in directions:
                other = voxels.get((x + dx, y + dy, z + dz))
                if other is None:
                    continue
                neighbor_count += 1
                counts[other] += 1

            if architecture_mode and neighbor_count <= 1:
                removals.append((x, y, z))
                continue

            if not counts:
                continue

            dominant_block, dominant_count = counts.most_common(1)[0]
            threshold = 4 if architecture_mode else 5
            if dominant_block != block and dominant_count >= threshold and dominant_count >= counts[block] + 2:
                updates[(x, y, z)] = dominant_block

        if not updates and not removals:
            break

        for key, value in updates.items():
            voxels[key] = value
        for key in removals:
            voxels.pop(key, None)

    return voxels

def process_obj_model(obj_path, resolution, block_name_fallback, stabilize_blocks=True, detail_mode="Auto", progress_callback=None):
    from color_map import stabilize_block

    cleanup_dir = None
    source_path = obj_path
    lower_path = obj_path.lower()

    try:
        def report(progress, message):
            if progress_callback is not None:
                try:
                    progress_callback(progress, message)
                except Exception:
                    pass

        report(0.02, "Preparing 3D model...")
        if lower_path.endswith((".blend", ".fbx")):
            report(0.05, "Converting model...")
            source_path, cleanup_dir = _convert_with_blender(obj_path)
            lower_path = source_path.lower()

        detail_mode = detail_mode or "Auto"
        file_size = os.path.getsize(source_path) if os.path.isfile(source_path) else 0
        huge_model_mode = file_size >= 250 * 1024 * 1024
        requested_resolution = resolution
        architecture_mode = _is_architecture_model(lower_path)
        creature_mode = _is_creature_model(lower_path)
        character_mode = _is_character_model(lower_path)
        palette_mode = (
            "creature"
            if creature_mode
            else "character"
            if character_mode
            else "architecture"
            if architecture_mode
            else "default"
        )
        if detail_mode == "Fast":
            huge_model_mode = True
            if file_size >= 1024 * 1024 * 1024:
                resolution = min(resolution, 96)
            elif file_size >= 500 * 1024 * 1024:
                resolution = min(resolution, 112)
            else:
                resolution = min(resolution, 160)
        elif detail_mode == "Detailed":
            huge_model_mode = file_size >= 700 * 1024 * 1024
        else:
            if file_size >= 1024 * 1024 * 1024:
                resolution = min(resolution, 112)
            elif file_size >= 500 * 1024 * 1024:
                resolution = min(resolution, 128)
            elif huge_model_mode:
                resolution = min(resolution, 192)

        sparse_mode = resolution > 128 or (huge_model_mode and requested_resolution > 128)

        report(0.08, "Loading geometry...")
        if lower_path.endswith((".glb", ".gltf")):
            vertices, triangles, triangle_blocks = load_glb_geometry(
                source_path,
                fast_mode=huge_model_mode,
                palette_mode=palette_mode,
                progress_callback=lambda p, m: report(0.08 + p * 0.16, m),
            )
            uvs = []
            face_uv_indices = []
            texture_image = None
        elif lower_path.endswith(".stl"):
            vertices, triangles, uvs, face_uv_indices, texture_image = _load_stl_geometry(source_path)
            triangle_blocks = []
        else:
            vertices, triangles, uvs, face_uv_indices, texture_image = _load_obj_geometry(source_path)
            triangle_blocks = []

        report(0.26, "Normalizing geometry...")
        normalized_vertices = _normalize_vertices(vertices, resolution)
        size = max(4, resolution)
        grid = None
        blocks_grid = None
        sparse_voxels = None
        if sparse_mode:
            sparse_voxels = {}
        else:
            grid = numpy.zeros((size, size, size), dtype=bool)
            blocks_grid = numpy.empty((size, size, size), dtype=object)
        micro_triangle_cache = set()
        huge_model = huge_model_mode or (len(triangles) > (180000 if detail_mode == "Detailed" else 120000))
        total_triangles = max(1, len(triangles))
        progress_step = max(64, total_triangles // 240)

        for i, face in enumerate(triangles):
            triangle_vertices = (
                normalized_vertices[face[0]],
                normalized_vertices[face[1]],
                normalized_vertices[face[2]],
            )

            block_for_face = triangle_blocks[i] if i < len(triangle_blocks) and triangle_blocks[i] else block_name_fallback
            face_uvs_idx = face_uv_indices[i] if len(face_uv_indices) > i else None

            if texture_image and face_uvs_idx and len(uvs) and all(idx is not None for idx in face_uvs_idx):
                u_coords = [uvs[idx][0] for idx in face_uvs_idx]
                v_coords = [uvs[idx][1] for idx in face_uvs_idx]
                avg_u = sum(u_coords) / 3
                avg_v = sum(v_coords) / 3

                width, height = texture_image.size
                px = int(avg_u * width) % width

                if lower_path.endswith((".glb", ".gltf")):
                    py = int(avg_v * height) % height
                else:
                    py = int((1 - avg_v) * height) % height

                r, g, b = texture_image.getpixel((px, py))[:3]
                r, g, b = _lift_textured_color(r, g, b, palette_mode=palette_mode)
                block_for_face = _palette_block_from_rgb(r, g, b, palette_mode)

            if stabilize_blocks:
                block_for_face = stabilize_block(block_for_face)
            if huge_model or architecture_mode or creature_mode:
                block_for_face = _clean_large_model_block(
                    block_for_face,
                    architecture_mode=architecture_mode,
                    creature_mode=creature_mode,
                )

            edge_lengths = (
                math.dist(triangle_vertices[0], triangle_vertices[1]),
                math.dist(triangle_vertices[1], triangle_vertices[2]),
                math.dist(triangle_vertices[2], triangle_vertices[0]),
            )
            max_edge = max(edge_lengths)
            if huge_model and max_edge <= 1.4:
                centroid = (
                    int(round((triangle_vertices[0][0] + triangle_vertices[1][0] + triangle_vertices[2][0]) / 3.0)),
                    int(round((triangle_vertices[0][1] + triangle_vertices[1][1] + triangle_vertices[2][1]) / 3.0)),
                    int(round((triangle_vertices[0][2] + triangle_vertices[1][2] + triangle_vertices[2][2]) / 3.0)),
                    block_for_face,
                )
                if centroid in micro_triangle_cache:
                    continue
                micro_triangle_cache.add(centroid)
                if sparse_mode:
                    _mark_voxel_sparse(sparse_voxels, size, centroid[0], centroid[1], centroid[2], block_for_face)
                else:
                    _mark_voxel(grid, blocks_grid, size, centroid[0], centroid[1], centroid[2], block_for_face)
                continue

            if sparse_mode:
                _rasterize_triangle_sparse(sparse_voxels, size, triangle_vertices, block_for_face)
            else:
                _rasterize_triangle(grid, blocks_grid, size, triangle_vertices, block_for_face)

            if i == total_triangles - 1 or i % progress_step == 0:
                report(0.30 + (0.58 * ((i + 1) / total_triangles)), "Voxelizing model...")

        fallback_block = stabilize_block(block_name_fallback) if stabilize_blocks else block_name_fallback
        report(0.90, "Optimizing voxels...")
        if sparse_mode:
            if character_mode or (not huge_model and resolution <= 320):
                report(0.92, "Solidifying model shell...")
                _solidify_sparse_voxels(
                    sparse_voxels,
                    fallback_block,
                    close_shell=character_mode,
                )
            if len(sparse_voxels) >= 12000:
                report(0.93, "Smoothing large model...")
                _smooth_sparse_voxels(
                    sparse_voxels,
                    iterations=2 if architecture_mode else 1,
                    architecture_mode=architecture_mode,
                )
            placements = [
                (x, y, z, block or fallback_block)
                for (x, y, z), block in sparse_voxels.items()
            ]
        elif detail_mode != "Fast" and _should_fill_model_interior(len(triangles), resolution, lower_path):
            _fill_interior(grid, blocks_grid, size, fallback_block)
            report(0.97, "Finalizing blocks...")
            coords = numpy.argwhere(grid)
            placements = [
                (
                    int(x),
                    int(y),
                    int(z),
                    blocks_grid[x, y, z] or fallback_block,
                )
                for x, y, z in coords
            ]
        else:
            _deduplicate_surface_voxels(grid, blocks_grid)
            report(0.97, "Finalizing blocks...")
            coords = numpy.argwhere(grid)
            placements = [
                (
                    int(x),
                    int(y),
                    int(z),
                    blocks_grid[x, y, z] or fallback_block,
                )
                for x, y, z in coords
            ]

        if not placements:
            raise RuntimeError("The model produced no voxels at this size.")

        report(1.0, "Model ready...")
        return placements
    finally:
        if cleanup_dir:
            shutil.rmtree(cleanup_dir, ignore_errors=True)
