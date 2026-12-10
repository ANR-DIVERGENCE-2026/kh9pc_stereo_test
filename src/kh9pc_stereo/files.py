"""Atomic and idempotent outputs, so that a failed run can be resumed without half-written files."""

import logging
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)


def skip_existing(path: str | Path, overwrite: bool) -> bool:
    """Return True, and log it, if `path` exists and `overwrite` is False."""
    path = Path(path)
    if not overwrite and path.exists():
        logger.info("%s - already exists, skipped (use overwrite to redo)", path.name)
        return True
    return False


@contextmanager
def atomic_output(path: str | Path) -> Iterator[Path]:
    """Yield a temporary sibling of `path` to write to; it replaces `path` only if the block succeeds.

    Works for files and directories.
    """
    path = Path(path)
    # Keep the suffix so that rasterio and savefig still infer the format from the name
    tmp = path.with_name(f".tmp-{path.name}")
    _remove(tmp)
    path.parent.mkdir(parents=True, exist_ok=True)

    try:
        yield tmp
    except BaseException:
        _remove(tmp)
        raise
    if path.is_dir():
        shutil.rmtree(path)
    tmp.replace(path)
    # ASP writes the logs of a single-file output beside it, as <output>-log-<time>.txt
    for sibling in tmp.parent.glob(f"{tmp.name}-*"):
        sibling.rename(path.with_name(path.name + sibling.name.removeprefix(tmp.name)))


def _remove(path: Path) -> None:
    """Delete a file or directory tree if it exists."""
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)
