"""External commands, logged so that a run can be read back as a shell script."""

import logging
import shlex
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

logger = logging.getLogger(__name__)


def run_command(cmd: Sequence[object], env: Mapping[str, str] | None = None) -> None:
    """Log a command, then run it and raise if it fails.

    :param cmd: the program and its arguments, converted to strings
    :param env: environment of the command; if None, the current one
    """
    cmd = [str(arg) for arg in cmd]
    logger.info(shlex.join(cmd))
    subprocess.run(cmd, check=True, env=env)


def log_commands_to(script_file: str | Path, header: str = "") -> None:
    """Append every command run from now on to a shell script, each preceded by its start time.

    :param script_file: path to the script, created if needed
    :param header: lines written once before the commands, such as a comment naming the run
    """
    script_file = Path(script_file)
    script_file.parent.mkdir(parents=True, exist_ok=True)
    with open(script_file, "a") as file:
        file.write(header)
    handler = logging.FileHandler(script_file)
    handler.setFormatter(logging.Formatter("# %(asctime)s\n%(message)s"))
    logger.addHandler(handler)
