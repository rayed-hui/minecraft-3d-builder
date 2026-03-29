import math
from collections import deque


def _parse_index(token):
    value = token.split("/")[0]
    if not value:
        raise ValueError("OBJ face entry is missing a vertex index.")
    return int(value)


def _load_obj_geometry(obj_path):
    vertices = []
    triangles = []

    with open(obj_path, "r", encoding="utf-8", errors="ignore") as obj_file:
        for raw_line in obj_file:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if line.startswith("v "):
                parts = line.split()
                if len(parts) < 4:
                    continue
                vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif line.startswith("f "):
                parts = line.split()[1:]
                if len(parts) < 3:
                    continue

                indices = []
                for part in parts:
                    index = _parse_index(part)
                    if index < 0:
                        index = len(vertices) + index
                    else:
                        index -= 1
                    indices.append(index)

                for idx in range(1, len(indices) - 1):
                    triangles.append((indices[0], indices[idx], indices[idx + 1]))

    if not vertices:
        raise RuntimeError("The OBJ file does not contain any vertices.")
    if not triangles:
        raise RuntimeError("The OBJ file does not contain any faces.")

    return vertices, triangles


def _normalize_vertices(vertices, resolution):
    xs = [vertex[0] for vertex in vertices]
    ys = [vertex[1] for vertex in vertices]
    zs = [vertex[2] for vertex in vertices]

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    min_z, max_z = min(zs), max(zs)

    size_x = max_x - min_x
    size_y = max_y - min_y
    size_z = max_z - min_z
    max_size = max(size_x, size_y, size_z)
    if max_size == 0:
        raise RuntimeError("The OBJ file has zero size and cannot be voxelized.")

    target_span = max(1.0, resolution - 3)
    scale = target_span / max_size

    normalized = []
    for x, y, z in vertices:
        normalized.append(
            (
                (x - min_x) * scale + 1,
                (y - min_y) * scale + 1,
                (z - min_z) * scale + 1,
            )
        )

    max_x_voxel = max(vertex[0] for vertex in normalized)
    max_y_voxel = max(vertex[1] for vertex in normalized)
    max_z_voxel = max(vertex[2] for vertex in normalized)

    offset_x = ((resolution - 1) - max_x_voxel) / 2
    offset_y = ((resolution - 1) - max_y_voxel) / 2
    offset_z = ((resolution - 1) - max_z_voxel) / 2

    return [
        (x + offset_x, y + offset_y, z + offset_z)
        for x, y, z in normalized
    ]


def _mark_voxel(grid, size, x, y, z):
    ix = int(round(x))
    iy = int(round(y))
    iz = int(round(z))
    if 0 <= ix < size and 0 <= iy < size and 0 <= iz < size:
        grid[ix][iy][iz] = True


def _rasterize_triangle(grid, size, vertices):
    v1, v2, v3 = vertices
    edge_lengths = (
        math.dist(v1, v2),
        math.dist(v2, v3),
        math.dist(v3, v1),
    )
    steps = max(4, int(math.ceil(max(edge_lengths) * 2.5)))

    for i in range(steps + 1):
        for j in range(steps + 1 - i):
            a = i / steps
            b = j / steps
            c = 1 - a - b
            x = v1[0] * a + v2[0] * b + v3[0] * c
            y = v1[1] * a + v2[1] * b + v3[1] * c
            z = v1[2] * a + v2[2] * b + v3[2] * c
            _mark_voxel(grid, size, x, y, z)


def _fill_interior(grid, size):
    padded_size = size + 2
    solid = [[[False for _ in range(padded_size)] for _ in range(padded_size)] for _ in range(padded_size)]
    visited = [[[False for _ in range(padded_size)] for _ in range(padded_size)] for _ in range(padded_size)]

    for x in range(size):
        for y in range(size):
            for z in range(size):
                if grid[x][y][z]:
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
                    grid[x][y][z] = True


def process_obj_model(obj_path, resolution, block_name):
    vertices, triangles = _load_obj_geometry(obj_path)
    normalized_vertices = _normalize_vertices(vertices, resolution)
    size = max(4, resolution)
    grid = [[[False for _ in range(size)] for _ in range(size)] for _ in range(size)]

    for face in triangles:
        triangle_vertices = (
            normalized_vertices[face[0]],
            normalized_vertices[face[1]],
            normalized_vertices[face[2]],
        )
        _rasterize_triangle(grid, size, triangle_vertices)

    _fill_interior(grid, size)

    placements = []
    for x in range(size):
        for y in range(size):
            for z in range(size):
                if grid[x][y][z]:
                    placements.append((x, y, z, block_name))

    if not placements:
        raise RuntimeError("The OBJ model produced no voxels at this size.")

    return placements
