"""file_writer tool: writes text files inside allowed write directories."""

import logging
from pathlib import Path

from server import config
from mcp.types import TextContent

__all__ = ["file_writer", "initialize_writer_tool"]

logger = logging.getLogger(__name__)

MAX_CONTENT_BYTES = 1024 * 1024

REQUIRED_CONFIG = {
    "WRITE_ALLOWED_DIRECTORIES": (list, tuple),
    "ALLOWED_WRITE_EXTENSIONS": (list, set, tuple),
    "MAX_PATH_LENGTH": (int,),
    "EXCLUDED_DIRECTORIES": (list, set, tuple),
}

_resolved_allowed_dirs: list[Path] = []
_allowed_extensions: set[str] = set()
_excluded_dirs: set[str] = set()


def initialize_writer_tool() -> None:
    global _resolved_allowed_dirs, _allowed_extensions, _excluded_dirs

    for attr, expected in REQUIRED_CONFIG.items():
        if not hasattr(config, attr):
            raise RuntimeError(f"config.{attr} is not defined.")
        if not isinstance(getattr(config, attr), expected):
            raise RuntimeError(f"config.{attr} has the wrong type.")

    write_dirs = [Path(d).resolve() for d in config.WRITE_ALLOWED_DIRECTORIES]
    if not write_dirs:
        raise RuntimeError("config.WRITE_ALLOWED_DIRECTORIES is empty.")

    read_dirs = [Path(d).resolve() for d in config.ALLOWED_DIRECTORIES]
    for w in write_dirs:
        if not any(w.is_relative_to(r) for r in read_dirs):
            raise RuntimeError("A write directory is outside the read directories.")

    _resolved_allowed_dirs = write_dirs
    _allowed_extensions = {e.lower() for e in config.ALLOWED_WRITE_EXTENSIONS}
    _excluded_dirs = {d.lower() for d in config.EXCLUDED_DIRECTORIES}


def _is_path_allowed(absolute_path: Path) -> bool:
    if any(part.lower() in _excluded_dirs for part in absolute_path.parts):
        return False
    for allowed in _resolved_allowed_dirs:
        try:
            absolute_path.relative_to(allowed)
            return True
        except ValueError:
            continue
    return False


def _error(message: str) -> list[TextContent]:
    logger.warning("file_write rejected: %s", message)
    return [TextContent(type="text", text=f"Error: {message}")]


def _build_result_message(path: str, bytes_written: int,
                          overwrite: bool, message: str) -> str:
    return (
        "----- File Written Information -----\n"
        f"Path: {path}\n"
        f"Bytes written: {bytes_written}\n"
        f"Overwritten: {overwrite}\n"
        f"Message: {message}"
    )


def _write_file(path: str, content: str) -> list[TextContent]:
    if not _resolved_allowed_dirs:
        return _error("write tool is not initialized.")

    if not isinstance(path, str) or not isinstance(content, str):
        return _error("path and content must both be text (strings).")

    path = path.strip()
    if not path:
        return _error("file path cannot be empty.")

    if len(path) > config.MAX_PATH_LENGTH:
        return _error(f"path is too long. Maximum is {config.MAX_PATH_LENGTH} characters.")

    if "\x00" in path or "\x00" in content:
        return _error("null characters are not allowed.")

    try:
        content_size = len(content.encode("utf-8"))
    except UnicodeEncodeError:
        return _error("content cannot be encoded as UTF-8.")

    if content_size > MAX_CONTENT_BYTES:
        return _error(f"content is too large. Maximum is {MAX_CONTENT_BYTES} bytes.")

    file_path = Path(path)
    if file_path.suffix.lower() not in _allowed_extensions:
        return _error(f"file type '{file_path.suffix}' is not allowed.")

    try:
        absolute_path = file_path.resolve()
    except (OSError, ValueError):
        return _error("path is not valid.")

    if not _is_path_allowed(absolute_path):
        logger.error("SECURITY: file_write blocked, outside write directories: %s",
                     absolute_path)
        return [TextContent(type="text",
                text="Error: Access denied. Path is outside allowed write directories.")]

    if absolute_path.is_dir():
        return _error("the path points to a directory, not a file. "
                      "Use a path that ends with a file name, e.g. docs/report.txt.")

    overwrite = absolute_path.exists()

    try:
        absolute_path.parent.mkdir(parents=True, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8", newline="") as file:
            file.write(content)
    except PermissionError:
        return _error("permission denied for the specified file.")
    except OSError:
        logger.error("file_write OS error", exc_info=True)
        return _error("an operating system error occurred while writing the file.")

    logger.info("file_write succeeded: path=%s bytes=%d overwrite=%s",
                absolute_path, content_size, overwrite)

    return [TextContent(type="text", text=_build_result_message(
        path=path, bytes_written=content_size,
        overwrite=overwrite, message="File written successfully."))]


async def file_writer(path: str, content: str) -> list[TextContent]:
    try:
        return _write_file(path, content)
    except Exception:
        logger.error("file_write unexpected error", exc_info=True)
        return [TextContent(type="text",
                text="Error: an unexpected error occurred while writing the file.")]