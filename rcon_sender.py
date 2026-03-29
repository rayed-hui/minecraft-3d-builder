import socket
import ssl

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
    return value // 16


def _chunk_origin(chunk_x, chunk_z):
    return chunk_x * 16, chunk_z * 16


def _response_failed(response_text):
    response = (response_text or "").strip().lower()
    if not response:
        return False

    failure_markers = (
        "could not",
        "cannot",
        "not loaded",
        "out of world",
        "out of bounds",
        "failed",
        "error",
    )
    return any(marker in response for marker in failure_markers)


def send_to_minecraft(placements, start_x, build_y, start_z, progress_callback=None):
    total_blocks = len(placements)
    placed_blocks = 0

    try:
        with create_rcon_client(timeout=5) as rcon:
            chunk_groups = {}
            for x_offset, y_offset, z_offset, block in placements:
                world_x = start_x + x_offset
                world_y = build_y + y_offset
                world_z = start_z + z_offset
                chunk_key = (_chunk_coord(world_x), _chunk_coord(world_z))
                chunk_groups.setdefault(chunk_key, []).append((world_x, world_y, world_z, block))

            for (chunk_x, chunk_z), commands in chunk_groups.items():
                chunk_origin_x, chunk_origin_z = _chunk_origin(chunk_x, chunk_z)
                forceload_add = (
                    f"forceload add {chunk_origin_x} {chunk_origin_z} "
                    f"{chunk_origin_x} {chunk_origin_z}"
                )
                forceload_remove = (
                    f"forceload remove {chunk_origin_x} {chunk_origin_z} "
                    f"{chunk_origin_x} {chunk_origin_z}"
                )

                try:
                    rcon.command(forceload_add)

                    for world_x, world_y, world_z, block in commands:
                        response = rcon.command(
                            f"setblock {world_x} {world_y} {world_z} {block}"
                        )
                        if _response_failed(response):
                            raise RuntimeError(
                                f"Server rejected setblock at "
                                f"{world_x} {world_y} {world_z}: {response}"
                            )

                        placed_blocks += 1

                        if progress_callback and placed_blocks % 50 == 0:
                            progress_callback(placed_blocks, total_blocks)
                finally:
                    try:
                        rcon.command(forceload_remove)
                    except Exception:
                        pass
    except Exception as exc:
        if placed_blocks == 0:
            raise RuntimeError(RCON_ERROR_MESSAGE) from exc
        raise RuntimeError(f"Failed while sending setblock commands: {exc}") from exc

    if progress_callback:
        progress_callback(total_blocks, total_blocks)

    return placed_blocks
