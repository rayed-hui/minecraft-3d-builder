import socket
import ssl
from collections import defaultdict

from mcrcon import MCRcon

from config import RCON_HOST, RCON_PASSWORD, RCON_PORT


RCON_ERROR_MESSAGE = (
    "Could not connect to RCON. Make sure your Minecraft server is running "
    "and server.properties has: enable-rcon=true, rcon.port=25575, "
    "rcon.password=<your password>"
)


class TimedMCRcon(MCRcon):
    def connect(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.settimeout(self.timeout)

        if self.tlsmode > 0:
            ctx = ssl.create_default_context()
            if self.tlsmode > 1:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            self.socket = ctx.wrap_socket(self.socket, server_hostname=self.host)
            self.socket.settimeout(self.timeout)

        self.socket.connect((self.host, self.port))
        self._send(3, self.password)


def create_rcon_client(timeout=5):
    return TimedMCRcon(RCON_HOST, RCON_PASSWORD, port=RCON_PORT, timeout=timeout)


def _chunk_coord(value):
    return value >> 4  # same as value // 16, faster


def _response_failed(response_text):
    response = (response_text or "").strip().lower()
    if not response:
        return False
    failure_markers = (
        "could not", "cannot", "not loaded",
        "out of world", "out of bounds", "failed", "error",
    )
    return any(marker in response for marker in failure_markers)


def _build_commands(placements, start_x, build_y, start_z):
    """Convert placements into /fill + /setblock commands.

    Groups blocks by (y_offset, block), merges x-runs inside each z row,
    merges identical runs across adjacent z rows into 2D rectangles,
    then merges identical rectangles across adjacent y layers into 3D cuboids.
    """
    rows = defaultdict(lambda: defaultdict(list))
    for x_offset, y_offset, z_offset, block in placements:
        rows[(y_offset, block)][z_offset].append(x_offset)

    block_rectangles = defaultdict(lambda: defaultdict(list))
    for (y_offset, block), z_rows in sorted(rows.items()):
        run_map = defaultdict(list)

        for z_offset, xs in z_rows.items():
            xs.sort()
            run_start = run_end = xs[0]
            for x in xs[1:]:
                if x == run_end + 1:
                    run_end = x
                else:
                    run_map[(run_start, run_end)].append(z_offset)
                    run_start = run_end = x
            run_map[(run_start, run_end)].append(z_offset)

        for (run_start, run_end), z_values in run_map.items():
            z_values.sort()
            z_start = z_end = z_values[0]
            for z_offset in z_values[1:]:
                if z_offset == z_end + 1:
                    z_end = z_offset
                else:
                    block_rectangles[block][(run_start, run_end, z_start, z_end)].append(y_offset)
                    z_start = z_end = z_offset
            block_rectangles[block][(run_start, run_end, z_start, z_end)].append(y_offset)

    commands = []
    for block, rectangles in sorted(block_rectangles.items()):
        for (run_start, run_end, z_start, z_end), y_values in sorted(rectangles.items()):
            y_values.sort()
            y_start = y_end = y_values[0]
            for y_offset in y_values[1:]:
                if y_offset == y_end + 1:
                    y_end = y_offset
                else:
                    _append_cmd(
                        commands,
                        start_x,
                        run_start,
                        run_end,
                        build_y + y_start,
                        build_y + y_end,
                        start_z + z_start,
                        start_z + z_end,
                        block,
                    )
                    y_start = y_end = y_offset
            _append_cmd(
                commands,
                start_x,
                run_start,
                run_end,
                build_y + y_start,
                build_y + y_end,
                start_z + z_start,
                start_z + z_end,
                block,
            )

    return commands


def _append_cmd(commands, start_x, run_start, run_end, world_y_start, world_y_end, world_z_start, world_z_end, block):
    wx1 = start_x + run_start
    wx2 = start_x + run_end
    if wx1 == wx2 and world_z_start == world_z_end and world_y_start == world_y_end:
        commands.append(f"setblock {wx1} {world_y_start} {world_z_start} {block}")
    else:
        commands.append(f"fill {wx1} {world_y_start} {world_z_start} {wx2} {world_y_end} {world_z_end} {block}")


def _forceload_commands(chunk_set, action):
    rows = defaultdict(list)
    for chunk_x, chunk_z in chunk_set:
        rows[chunk_z].append(chunk_x)

    commands = []
    for chunk_z, xs in sorted(rows.items()):
        xs.sort()
        run_start = run_end = xs[0]
        for chunk_x in xs[1:]:
            # Minecraft allows at most 256 chunks in a single forceload area.
            if chunk_x == run_end + 1 and (chunk_x - run_start + 1) <= 16:
                run_end = chunk_x
            else:
                commands.append(
                    f"forceload {action} {run_start * 16} {chunk_z * 16} {run_end * 16} {chunk_z * 16}"
                )
                run_start = run_end = chunk_x
        commands.append(
            f"forceload {action} {run_start * 16} {chunk_z * 16} {run_end * 16} {chunk_z * 16}"
        )
    return commands


def send_to_minecraft(placements, start_x, build_y, start_z, progress_callback=None):
    total_blocks = len(placements)
    if total_blocks == 0:
        return 0

    placed_blocks = 0

    try:
        with create_rcon_client(timeout=120) as rcon:
            # ── 1. Collect every chunk that will be touched ───────────────────
            chunk_set = set()
            for x_offset, y_offset, z_offset, _block in placements:
                world_x = start_x + x_offset
                world_z = start_z + z_offset
                chunk_set.add((_chunk_coord(world_x), _chunk_coord(world_z)))

            # ── 2. Forceload ALL chunks upfront in one pass ───────────────────
            # Avoids repeated forceload add/remove around every chunk group.
            # The server loads every chunk once and keeps them loaded until we
            # remove them all at the end — safe even while the server is live.
            for cmd in _forceload_commands(chunk_set, "add"):
                rcon.command(cmd)

            try:
                # ── 3. Build merged fill/setblock command list ────────────────
                commands = _build_commands(placements, start_x, build_y, start_z)
                total_commands = len(commands)

                if progress_callback:
                    progress_callback(0, total_blocks)

                # ── 4. Send commands; track progress in block-equivalent units ─
                blocks_per_cmd = total_blocks / max(total_commands, 1)
                for cmd_index, cmd in enumerate(commands, start=1):
                    response = rcon.command(cmd)
                    if _response_failed(response):
                        raise RuntimeError(
                            f"Server rejected command: {cmd!r} → {response!r}"
                        )
                    placed_blocks = min(total_blocks, int(cmd_index * blocks_per_cmd))
                    if progress_callback and (cmd_index % 20 == 0 or cmd_index == total_commands):
                        progress_callback(placed_blocks, total_blocks)

            finally:
                # ── 5. Remove all forceloads regardless of success/failure ────
                for cmd in _forceload_commands(chunk_set, "remove"):
                    try:
                        rcon.command(cmd)
                    except Exception:
                        pass

    except Exception as exc:
        if placed_blocks == 0:
            raise RuntimeError(RCON_ERROR_MESSAGE) from exc
        raise RuntimeError(f"Failed while sending commands: {exc}") from exc

    if progress_callback:
        progress_callback(total_blocks, total_blocks)

    return total_blocks  # all blocks accounted for via fill commands


def compute_bounding_box(placements, start_x, build_y, start_z):
    """Return (min_x, min_y, min_z, max_x, max_y, max_z) in world coords."""
    if not placements:
        return None
    min_x = min(start_x + p[0] for p in placements)
    max_x = max(start_x + p[0] for p in placements)
    min_y = min(build_y + p[1] for p in placements)
    max_y = max(build_y + p[1] for p in placements)
    min_z = min(start_z + p[2] for p in placements)
    max_z = max(start_z + p[2] for p in placements)
    return (min_x, min_y, min_z, max_x, max_y, max_z)


def clear_build_area(bounding_box, progress_callback=None):
    """Fill a bounding box with air to undo a build."""
    min_x, min_y, min_z, max_x, max_y, max_z = bounding_box

    try:
        with create_rcon_client(timeout=120) as rcon:
            chunk_set = set()
            for cx in range(min_x >> 4, (max_x >> 4) + 1):
                for cz in range(min_z >> 4, (max_z >> 4) + 1):
                    chunk_set.add((cx, cz))

            for cmd in _forceload_commands(chunk_set, "add"):
                rcon.command(cmd)

            try:
                total_y = max_y - min_y + 1
                for y_idx, y in enumerate(range(min_y, max_y + 1)):
                    for xs in range(min_x, max_x + 1, 32):
                        xe = min(xs + 31, max_x)
                        for zs in range(min_z, max_z + 1, 32):
                            ze = min(zs + 31, max_z)
                            rcon.command(f"fill {xs} {y} {zs} {xe} {y} {ze} air")

                    if progress_callback:
                        progress_callback(y_idx + 1, total_y)
            finally:
                for cmd in _forceload_commands(chunk_set, "remove"):
                    try:
                        rcon.command(cmd)
                    except Exception:
                        pass

    except Exception as exc:
        raise RuntimeError(f"Failed to clear build: {exc}") from exc
