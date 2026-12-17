"""Run external commands, measuring the resources each uses; `run_log` records them."""

import logging
import resource
import shlex
import subprocess
import time
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path

import psutil

from kh9pc_stereo import run_log

logger = logging.getLogger(__name__)
_MEMORY_POLL_S = 1.0


def run_command(cmd: Sequence[object], env: Mapping[str, str] | None = None) -> None:
    """Log a command, then run it, record its time and peak memory, and raise if it fails.

    :param cmd: the program and its arguments, converted to strings
    :param env: environment of the command; if None, the current one
    """
    cmd = [str(arg) for arg in cmd]
    command = shlex.join(cmd)
    logger.info(command)
    run_log.add_command(command)
    start, start_time = datetime.now(), time.monotonic()
    # Commands run one at a time, so the change in the CPU time of the children is that of this command
    cpu_before = resource.getrusage(resource.RUSAGE_CHILDREN)
    process = psutil.Popen(cmd, env=env)
    peak_rss = 0
    while True:
        peak_rss = max(peak_rss, _tree_rss(process))
        try:
            returncode = process.wait(timeout=_MEMORY_POLL_S)
            break
        except psutil.TimeoutExpired:
            pass
    cpu_after = resource.getrusage(resource.RUSAGE_CHILDREN)
    run_log.add_resources(
        {
            "record": "command",
            "start": start.isoformat(timespec="seconds"),
            "tool": Path(cmd[0]).name,
            "command": command,
            "returncode": returncode,
            "wall_s": round(time.monotonic() - start_time, 1),
            "cpu_s": round(
                cpu_after.ru_utime - cpu_before.ru_utime + cpu_after.ru_stime - cpu_before.ru_stime, 1
            ),
            "peak_rss_gb": round(peak_rss / 2**30, 2),
        }
    )
    if returncode:
        raise subprocess.CalledProcessError(returncode, cmd)


def _tree_rss(process: psutil.Process) -> int:
    """Resident memory of a process and all its descendants (bytes); parallel_stereo runs several at once."""
    total = 0
    try:
        processes = [process, *process.children(recursive=True)]
    except psutil.NoSuchProcess:
        return 0
    for proc in processes:
        try:
            total += proc.memory_info().rss
        except psutil.NoSuchProcess:
            pass
    return total
