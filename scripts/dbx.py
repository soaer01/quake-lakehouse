"""Deploy and run the pipeline from the command line with the Databricks CLI.

Needs the Databricks CLI on PATH and a logged-in profile:
    databricks auth login --host https://<workspace-host> --profile quake

Usage (from the repository root):
    python scripts/dbx.py deploy                 import databricks/*.py as notebooks, plus src/ for 00b_extract
    python scripts/dbx.py upload-sample 1        copy sample file 1 (raw + manifest) into the volume
    python scripts/dbx.py run 01_bronze          run one notebook on serverless compute and wait
    python scripts/dbx.py run-all                extract -> bronze -> silver -> gold -> checks, stop on first failure
    python scripts/dbx.py sql "SELECT ..."       run a query on the SQL warehouse and print the rows
    python scripts/dbx.py counts                 row counts of the bronze, silver and quarantine tables
    python scripts/dbx.py reset --yes            DROP the whole schema (tables, volume, files) to start again
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "quake")
CATALOG = os.environ.get("QUAKE_CATALOG", "workspace")
SCHEMA = os.environ.get("QUAKE_SCHEMA", "quake")
VOLUME = f"/Volumes/{CATALOG}/{SCHEMA}/landing"
ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ["00b_extract", "01_bronze", "02_silver", "03_gold", "04_checks"]


def cli(*args: str, parse: bool = True):
    """Run a Databricks CLI command and return its JSON output (or raw text)."""
    exe = shutil.which("databricks") or os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\databricks.exe")
    cmd = [exe, *args, "--profile", PROFILE] + (["--output", "json"] if parse else [])
    done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise RuntimeError(f"{' '.join(args[:3])} failed:\n{done.stderr.strip() or done.stdout.strip()}")
    return json.loads(done.stdout) if parse and done.stdout.strip() else done.stdout


def workspace_dir() -> str:
    return f"/Users/{cli('current-user', 'me')['userName']}/quake-lakehouse"


def deploy() -> None:
    target = workspace_dir()
    cli("workspace", "import-dir", str(ROOT / "databricks"), target, "--overwrite", parse=False)
    # 00b_extract imports the extractor package from a `src` folder next to the notebooks.
    cli("workspace", "import-dir", str(ROOT / "src"), f"{target}/src", "--overwrite", parse=False)
    print("imported notebooks and src/ into", target)


def upload_sample(number: str) -> None:
    for kind, ext in (("raw", "ndjson"), ("manifests", "json")):
        relative = f"{kind}/usgs/ingest_date=2026-11-16/usgs_sample_{number}.{ext}"
        cli("fs", "mkdirs", f"dbfs:{VOLUME}/{relative.rsplit('/', 1)[0]}", parse=False)
        cli("fs", "cp", str(ROOT / "sample_data" / relative), f"dbfs:{VOLUME}/{relative}", "--overwrite", parse=False)
        print("uploaded", relative)


def run(notebook: str) -> bool:
    """Submit a one-time serverless run of one notebook, wait, and print the outcome."""
    spec = {
        "run_name": f"quake {notebook}",
        "tasks": [{
            "task_key": notebook,
            "notebook_task": {
                "notebook_path": f"{workspace_dir()}/{notebook}",
                "base_parameters": {"catalog": CATALOG, "schema": SCHEMA},
            },
        }],
    }
    run_id = cli("jobs", "submit", "--no-wait", "--json", json.dumps(spec))["run_id"]
    print(f"{notebook}: run {run_id} submitted", flush=True)
    while True:
        info = cli("jobs", "get-run", str(run_id))
        state = info["state"]
        if state["life_cycle_state"] in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR"):
            break
        time.sleep(10)
    result = state.get("result_state", state["life_cycle_state"])
    seconds = round((info.get("end_time", 0) - info.get("start_time", 0)) / 1000)
    print(f"{notebook}: {result} in {seconds}s")
    output = cli("jobs", "get-run-output", str(info["tasks"][0]["run_id"]))
    if output.get("notebook_output", {}).get("result"):
        print("  exit value:", output["notebook_output"]["result"])
    if output.get("error"):
        print("  error:", output["error"])
        print("  trace:", (output.get("error_trace") or "")[-3000:])
    return result == "SUCCESS"


def sql(statement: str) -> None:
    warehouse = cli("warehouses", "list")[0]["id"]
    body = {"warehouse_id": warehouse, "statement": statement, "wait_timeout": "50s"}
    response = cli("api", "post", "/api/2.0/sql/statements", "--json", json.dumps(body), parse=False)
    response = json.loads(response)
    while response["status"]["state"] in ("PENDING", "RUNNING"):
        time.sleep(5)
        response = json.loads(cli("api", "get", f"/api/2.0/sql/statements/{response['statement_id']}", parse=False))
    if response["status"]["state"] != "SUCCEEDED":
        raise RuntimeError(response["status"].get("error", {}).get("message", response["status"]["state"]))
    columns = [c["name"] for c in response["manifest"]["schema"]["columns"]]
    print(" | ".join(columns))
    for row in response.get("result", {}).get("data_array", []) or []:
        print(" | ".join("" if v is None else str(v) for v in row))


if __name__ == "__main__":
    command, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if command == "deploy":
        deploy()
    elif command == "upload-sample":
        upload_sample(args[0])
    elif command == "run":
        sys.exit(0 if run(args[0]) else 1)
    elif command == "run-all":
        sys.exit(0 if all(run(n) for n in PIPELINE) else 1)
    elif command == "sql":
        sql(args[0])
    elif command == "counts":
        prefix = f"{CATALOG}.{SCHEMA}"
        sql(
            f"SELECT 'bronze' AS table_name, COUNT(*) AS row_count FROM {prefix}.bronze_usgs_events "
            f"UNION ALL SELECT 'silver', COUNT(*) FROM {prefix}.silver_earthquakes "
            f"UNION ALL SELECT 'quarantine', COUNT(*) FROM {prefix}.silver_earthquakes_quarantine"
        )
    elif command == "reset":
        if args != ["--yes"]:
            print(f"This drops {CATALOG}.{SCHEMA} with every table, the volume and its files. Re-run with --yes.")
            sys.exit(2)
        sql(f"DROP SCHEMA IF EXISTS {CATALOG}.{SCHEMA} CASCADE")
        print("dropped. Run 00_setup again before anything else.")
    else:
        print(__doc__)
        sys.exit(2)
