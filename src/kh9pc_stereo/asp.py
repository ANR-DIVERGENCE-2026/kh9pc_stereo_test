"""Run the command-line tools of the Ames Stereo Pipeline."""

import os
from collections.abc import Sequence
from pathlib import Path

from kh9pc_stereo.shell import run_command


def run(tool: str, args: Sequence[object], bin_dir: str | Path | None = None) -> None:
    """Run an ASP tool and raise if it fails.

    :param tool: name of the tool, e.g. "bundle_adjust"
    :param args: its arguments, converted to strings
    :param bin_dir: directory of the ASP binaries to use; if None, those found on the PATH
    """
    if bin_dir is None:
        run_command([tool, *args])
        return
    # The tools call other ASP binaries by name, e.g. parallel_stereo runs stereo_corr
    env = os.environ | {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    run_command([Path(bin_dir) / tool, *args], env)


def remove_logs(output_path: str | Path) -> None:
    """Delete the log files an ASP tool wrote next to `output_path`, an output file or prefix."""
    output_path = Path(output_path)
    for log_file in output_path.parent.glob(f"{output_path.name}-log-*"):
        log_file.unlink()
