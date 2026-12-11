"""External commands, logged so that a run can be read back as a shell script, with the resources each used."""

import json
import logging
import os
import resource
import shlex
import socket
import subprocess
import time
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path

import psutil

logger = logging.getLogger(__name__)
resource_logger = logging.getLogger(f"{__name__}.resources")
# The JSON records go to resources.jsonl only, not to the console
resource_logger.propagate = False

# Ties the records of one process together, since several Slurm jobs may append to the same resources.jsonl
_SESSION = uuid.uuid4().hex[:12]
_MEMORY_POLL_S = 1.0


def run_command(cmd: Sequence[object], env: Mapping[str, str] | None = None) -> None:
    """Log a command, then run it, record its time and peak memory, and raise if it fails.

    :param cmd: the program and its arguments, converted to strings
    :param env: environment of the command; if None, the current one
    """
    cmd = [str(arg) for arg in cmd]
    logger.info(shlex.join(cmd))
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
    log_resources(
        {
            "record": "command",
            "start": start.isoformat(timespec="seconds"),
            "tool": Path(cmd[0]).name,
            "command": shlex.join(cmd),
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


def log_resources(record: dict) -> None:
    """Append a record, tagged with the session, to resources.jsonl if `log_commands_to` was called."""
    resource_logger.info(json.dumps({"session": _SESSION, **record}))


def log_commands_to(script_file: str | Path, header: str = "", context: dict | None = None) -> None:
    """Append every command run from now on to a shell script, and its resources to resources.jsonl beside it.

    The first record of resources.jsonl for this process describes the machine, the Slurm allocation and `context`.

    :param script_file: path to the script, created if needed
    :param header: lines written once before the commands, such as a comment naming the run
    :param context: what the run processes, such as its configuration, to relate the resources to it
    """
    script_file = Path(script_file)
    script_file.parent.mkdir(parents=True, exist_ok=True)
    with open(script_file, "a") as file:
        file.write(header)
    handler = logging.FileHandler(script_file)
    handler.setFormatter(logging.Formatter("# %(asctime)s\n%(message)s"))
    logger.addHandler(handler)

    resource_logger.setLevel(logging.INFO)
    resource_logger.addHandler(logging.FileHandler(script_file.with_name("resources.jsonl")))
    log_resources(
        {
            "record": "session",
            "start": datetime.now().isoformat(timespec="seconds"),
            "host": socket.gethostname(),
            "cpu_count": os.cpu_count(),
            "memory_gb": round(psutil.virtual_memory().total / 2**30, 1),
            **{
                key.lower(): os.environ.get(key)
                for key in ["SLURM_JOB_ID", "SLURM_ARRAY_TASK_ID", "SLURM_CPUS_PER_TASK", "SLURM_MEM_PER_NODE"]
            },
            "context": context or {},
        }
    )
