"""Record of a run: <log_dir>/commands.sh (its commands, as a shell script) and <log_dir>/resources.jsonl
(a `session` record per run, then the time and memory of each command). Nothing is written until `start` is called.
"""

import json
import os
import shlex
import socket
import uuid
from datetime import datetime
from pathlib import Path

import psutil

COMMANDS_FILE = "commands.sh"
RESOURCES_FILE = "resources.jsonl"

# Ties the records of one process together, since several Slurm jobs may append to the same resources.jsonl
_SESSION = uuid.uuid4().hex[:12]
_log_dir: Path | None = None


def start(log_dir: str | Path, title: str, bin_dir: str | Path | None = None, context: dict | None = None) -> None:
    """Record every command run from now on in `log_dir`, starting a new section and session.

    :param log_dir: directory of the two files, created if needed
    :param title: what is run, such as its command line
    :param bin_dir: directory of the ASP binaries, put on the PATH of the script
    :param context: what the run processes, such as its configuration, to relate the resources to it
    """
    global _log_dir
    _log_dir = Path(log_dir)
    _log_dir.mkdir(parents=True, exist_ok=True)

    header = f"\n# ===== {datetime.now():%Y-%m-%d %H:%M:%S} {title}\n"
    if bin_dir is not None:
        header += f"export PATH={shlex.quote(str(bin_dir))}:$PATH\n"
    _append(COMMANDS_FILE, header)

    add_resources(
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


def add_command(command: str) -> None:
    """Append a command, preceded by its start time, to commands.sh."""
    _append(COMMANDS_FILE, f"# {datetime.now():%Y-%m-%d %H:%M:%S}\n{command}\n")


def add_resources(record: dict) -> None:
    """Append a record, tagged with the session, to resources.jsonl."""
    _append(RESOURCES_FILE, json.dumps({"session": _SESSION, **record}) + "\n")


def _append(name: str, text: str) -> None:
    """Append text to a file of the log directory, if a run is being recorded."""
    if _log_dir is not None:
        with open(_log_dir / name, "a") as file:
            file.write(text)
