"""Summarize the resources.jsonl of runs into one CSV per run, with one row per step and tool.

python scripts/summarize_resources.py <output_dir>/resources.jsonl [...]
"""

import argparse
import json
import re
from pathlib import Path

import pandas as pd

OUTPUT_DIR = Path(__file__).parents[1] / "docs" / "resources"


def summarize(resources_file: Path) -> pd.DataFrame:
    """Sum the time and take the peak memory of the commands of a run, by step and tool.

    Only the commands behind the current outputs count: failed and later redone ones are dropped.

    :param resources_file: resources.jsonl of a strip
    :return: one row per step and tool, with the description of the run repeated on each
    """
    sessions, commands = {}, {}
    for line in resources_file.read_text().splitlines():
        record = json.loads(line)
        if record["record"] == "session":
            sessions[record["session"]] = record
        elif record["returncode"] == 0:
            # A redone output may come from other options, but keeps its temporary path (see atomic_output)
            output = re.search(r"\S*/\.tmp-\S*", record["command"])
            commands[record["tool"], output.group() if output else record["command"]] = record

    rows = pd.DataFrame(commands.values())
    # A command reads from earlier steps and writes to its own, the latest one it names
    rows["step"] = [max(re.findall(r"/(0\d_\w+?)/", command)) for command in rows["command"]]
    rows["cpus"] = [int(sessions[s]["slurm_cpus_per_task"] or sessions[s]["cpu_count"]) for s in rows["session"]]
    rows["host"] = [sessions[s]["host"] for s in rows["session"]]

    table = rows.groupby(["step", "tool"], as_index=False).agg(
        n_commands=("wall_s", "size"),
        wall_s=("wall_s", "sum"),
        max_wall_s=("wall_s", "max"),
        cpu_s=("cpu_s", "sum"),
        peak_rss_gb=("peak_rss_gb", "max"),
        cpus=("cpus", "max"),
        host=("host", lambda hosts: " ".join(sorted(set(hosts)))),
    )

    context = list(sessions.values())[-1]["context"]
    config, sizes = context["config"], context["image_sizes"].values()
    run = {
        "strip": Path(config["output_dir"]).name,
        "sub_res": config["sub_res"],
        "gcp_res": config["gcp"]["res"],
        "n_images": len(sizes),
        "n_pairs": sum(table.loc[(table["step"] == "04_stereo_dem") & (table["tool"] == "parallel_stereo"), "n_commands"]),
        "raw_gpixels": round(sum(width * height for width, height in sizes) / 1e9, 2),
    }
    return table.assign(**run)[[*run, *table.columns]].round({"wall_s": 1, "max_wall_s": 1, "cpu_s": 1})


def main() -> None:
    """Write the summary of each resources.jsonl given on the command line to docs/resources."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resources_files", nargs="+", type=Path)
    OUTPUT_DIR.mkdir(exist_ok=True)
    for resources_file in parser.parse_args().resources_files:
        table = summarize(resources_file)
        outfile = OUTPUT_DIR / f"{table['strip'][0]}_sub{table['sub_res'][0]}.csv"
        table.to_csv(outfile, index=False)

        hours = table.groupby("step").agg({"wall_s": "sum", "cpu_s": "sum", "peak_rss_gb": "max"})
        hours[["wall_s", "cpu_s"]] /= 3600
        print(outfile)
        print(hours.rename(columns={"wall_s": "wall_h", "cpu_s": "cpu_h"}).round(2).to_string())
        print(f"total: {table['wall_s'].sum() / 3600:.2f} h wall, {table['cpu_s'].sum() / 3600:.1f} h CPU")


if __name__ == "__main__":
    main()
