"""Batch runner and progress summarizer for Terminal-Bench 2.0 (10 tasks per batch)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

BATCH_SIZE = 10
DEFAULT_MODEL = "deepseek/deepseek-flash"
DEFAULT_CONCURRENCY = 3
DEFAULT_JOBS_DIR = Path("jobs")

TB2_TASKS: tuple[str, ...] = (
    "adaptive-rejection-sampler",
    "bn-fit-modify",
    "break-filter-js-from-html",
    "build-cython-ext",
    "build-pmars",
    "build-pov-ray",
    "caffe-cifar-10",
    "cancel-async-tasks",
    "chess-best-move",
    "circuit-fibsqrt",
    "cobol-modernization",
    "code-from-image",
    "compile-compcert",
    "configure-git-webserver",
    "constraints-scheduling",
    "count-dataset-tokens",
    "crack-7z-hash",
    "custom-memory-heap-crash",
    "db-wal-recovery",
    "distribution-search",
    "dna-assembly",
    "dna-insert",
    "extract-elf",
    "extract-moves-from-video",
    "feal-differential-cryptanalysis",
    "feal-linear-cryptanalysis",
    "filter-js-from-html",
    "financial-document-processor",
    "fix-code-vulnerability",
    "fix-git",
    "fix-ocaml-gc",
    "gcode-to-text",
    "git-leak-recovery",
    "git-multibranch",
    "gpt2-codegolf",
    "headless-terminal",
    "hf-model-inference",
    "install-windows-3.11",
    "kv-store-grpc",
    "large-scale-text-editing",
    "largest-eigenval",
    "llm-inference-batching-scheduler",
    "log-summary-date-ranges",
    "mailman",
    "make-doom-for-mips",
    "make-mips-interpreter",
    "mcmc-sampling-stan",
    "merge-diff-arc-agi-task",
    "model-extraction-relu-logits",
    "modernize-scientific-stack",
    "mteb-leaderboard",
    "mteb-retrieve",
    "multi-source-data-merger",
    "nginx-request-logging",
    "openssl-selfsigned-cert",
    "overfull-hbox",
    "password-recovery",
    "path-tracing",
    "path-tracing-reverse",
    "polyglot-c-py",
    "polyglot-rust-c",
    "portfolio-optimization",
    "protein-assembly",
    "prove-plus-comm",
    "pypi-server",
    "pytorch-model-cli",
    "pytorch-model-recovery",
    "qemu-alpine-ssh",
    "qemu-startup",
    "query-optimize",
    "raman-fitting",
    "regex-chess",
    "regex-log",
    "reshard-c4-data",
    "rstan-to-pystan",
    "sam-cell-seg",
    "sanitize-git-repo",
    "schemelike-metacircular-eval",
    "sparql-university",
    "sqlite-db-truncate",
    "sqlite-with-gcov",
    "torch-pipeline-parallelism",
    "torch-tensor-parallelism",
    "train-fasttext",
    "tune-mjcf",
    "video-processing",
    "vulnerable-secret",
    "winning-avg-corewars",
    "write-compressor",
)


def get_batches(batch_size: int = BATCH_SIZE) -> list[list[str]]:
    return [list(TB2_TASKS[i : i + batch_size]) for i in range(0, len(TB2_TASKS), batch_size)]


def _read_trial_results(batch_dir: Path) -> list[dict[str, Any]]:
    if not batch_dir.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for child in sorted(batch_dir.iterdir()):
        if not child.is_dir():
            continue
        result_path = child / "result.json"
        if not result_path.is_file():
            continue
        try:
            data = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        task_name = str(data.get("task_name") or child.name.rsplit("__", 1)[0])
        verifier = data.get("verifier_result") or {}
        rewards = verifier.get("rewards") or {}
        reward = float(rewards.get("reward", 0.0) or 0.0)
        agent_res = data.get("agent_result") or {}
        meta = agent_res.get("metadata") or {}
        records.append(
            {
                "task_name": task_name,
                "reward": reward,
                "passed": reward >= 1.0,
                "input_tokens": int(agent_res.get("n_input_tokens") or 0),
                "output_tokens": int(agent_res.get("n_output_tokens") or 0),
                "cache_tokens": int(agent_res.get("n_cache_tokens") or 0),
                "elapsed_seconds": float(meta.get("elapsed_seconds") or 0.0),
                "tool_calls": int(meta.get("tool_calls") or 0),
            }
        )
    return records


def cmd_list(jobs_dir: Path) -> int:
    batches = get_batches()
    print(f"Terminal-Bench 2.0: {len(TB2_TASKS)} tasks split into {len(batches)} batches\n")
    for idx, tasks in enumerate(batches, 1):
        batch_dir = jobs_dir / f"tb2_batch_{idx:02d}"
        results = _read_trial_results(batch_dir)
        passed = sum(1 for r in results if r["passed"])
        status = f"{passed}/{len(results)} passed" if results else "not started"
        print(f"Batch {idx:2d} ({len(tasks):2d} tasks) [{status}]")
        print(f"  {', '.join(tasks)}")
    return 0


def cmd_summary(jobs_dir: Path) -> int:
    batches = get_batches()
    all_records: list[dict[str, Any]] = []
    print("=== Terminal-Bench 2.0 Batch Summary ===\n")
    for idx, tasks in enumerate(batches, 1):
        batch_dir = jobs_dir / f"tb2_batch_{idx:02d}"
        results = _read_trial_results(batch_dir)
        if not results:
            print(f"Batch {idx:02d}: (not started, {len(tasks)} tasks)")
            continue
        passed = sum(1 for r in results if r["passed"])
        in_tok = sum(r["input_tokens"] for r in results)
        out_tok = sum(r["output_tokens"] for r in results)
        cache_tok = sum(r["cache_tokens"] for r in results)
        rate = (passed / len(results) * 100.0) if results else 0.0
        print(
            f"Batch {idx:02d}: {passed:2d}/{len(results):2d} ({rate:5.1f}%) | "
            f"in={in_tok:,} cache={cache_tok:,} out={out_tok:,}"
        )
        all_records.extend(results)

    if not all_records:
        print("\nNo completed batch results found yet under jobs/tb2_batch_*.")
        return 0

    total = len(all_records)
    total_passed = sum(1 for r in all_records if r["passed"])
    total_in = sum(r["input_tokens"] for r in all_records)
    total_out = sum(r["output_tokens"] for r in all_records)
    total_cache = sum(r["cache_tokens"] for r in all_records)
    total_sec = sum(r["elapsed_seconds"] for r in all_records)
    cache_rate = (total_cache / total_in * 100.0) if total_in else 0.0

    print("\n--- Overall ---")
    print(f"Completed : {total}/{len(TB2_TASKS)} tasks")
    print(f"Passed    : {total_passed}/{total} ({total_passed / total * 100.0:.2f}%)")
    print(f"Tokens    : input={total_in:,} (cache={total_cache:,}, {cache_rate:.1f}%), output={total_out:,}")
    print(f"Agent time: {total_sec:.1f}s total ({total_sec / total:.1f}s avg/task)")

    failed = [r for r in all_records if not r["passed"]]
    if failed:
        print(f"\nFailed tasks ({len(failed)}):")
        for r in failed:
            print(
                f"  - {r['task_name']} (tools={r['tool_calls']}, "
                f"time={r['elapsed_seconds']:.0f}s, out={r['output_tokens']:,})"
            )
    return 0


def cmd_run_batch(
    batch_num: int,
    *,
    concurrency: int,
    model: str,
    jobs_dir: Path,
    resume: bool,
    dry_run: bool,
) -> int:
    batches = get_batches()
    if batch_num < 1 or batch_num > len(batches):
        print(f"Error: batch number must be between 1 and {len(batches)}.", file=sys.stderr)
        return 2

    tasks = batches[batch_num - 1]
    job_name = f"tb2_batch_{batch_num:02d}"
    batch_dir = jobs_dir / job_name

    harbor_bin = shutil.which("harbor")
    if harbor_bin is None:
        candidate = Path(sys.executable).parent / "harbor"
        harbor_bin = str(candidate) if candidate.is_file() else "harbor"

    if resume:
        if not batch_dir.is_dir():
            print(f"Error: cannot resume; directory does not exist: {batch_dir}", file=sys.stderr)
            return 2
        cmd = [harbor_bin, "jobs", "resume", "-p", str(batch_dir)]
    else:
        if batch_dir.is_dir():
            print(
                f"Notice: {batch_dir} already exists. Use --resume to continue unfinished trials, "
                f"or remove {batch_dir} to re-run from scratch.",
                file=sys.stderr,
            )
            return 2
        cmd = [
            harbor_bin,
            "run",
            "-d",
            "terminal-bench@2.0",
            "--jobs-dir",
            str(jobs_dir),
            "--job-name",
            job_name,
            "-n",
            str(concurrency),
            "--agent",
            "eval.agent:KoiHarborAgent",
            "-m",
            model,
        ]
        for task_name in tasks:
            cmd.extend(["-i", task_name])

    if sys.platform == "darwin" and shutil.which("caffeinate"):
        cmd = ["caffeinate", "-i", *cmd]

    env = dict(os.environ)
    existing_py = env.get("PYTHONPATH", "")
    prefix = f".{os.pathsep}src"
    env["PYTHONPATH"] = f"{prefix}{os.pathsep}{existing_py}" if existing_py else prefix

    print(f"Batch {batch_num:02d} ({len(tasks)} tasks) -> {batch_dir}")
    print("Tasks:", ", ".join(tasks))
    print("Command:", " ".join(cmd))
    if dry_run:
        return 0

    jobs_dir.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(cmd, env=env, check=False)
    return completed.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m eval.batch",
        description="Run Terminal-Bench 2.0 in batches of 10 tasks and summarize results.",
    )
    parser.add_argument(
        "target",
        help="Batch number (1..9), 'list', or 'summary'.",
    )
    parser.add_argument("-n", "--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("-m", "--model", default=DEFAULT_MODEL)
    parser.add_argument("--jobs-dir", type=Path, default=DEFAULT_JOBS_DIR)
    parser.add_argument("--resume", action="store_true", help="Resume an existing batch directory.")
    parser.add_argument("--dry-run", action="store_true", help="Print command without executing.")

    args = parser.parse_args(argv)
    if args.target == "list":
        return cmd_list(args.jobs_dir)
    if args.target == "summary":
        return cmd_summary(args.jobs_dir)
    try:
        batch_num = int(args.target)
    except ValueError:
        parser.error("target must be a batch number (1..9), 'list', or 'summary'")
    return cmd_run_batch(
        batch_num,
        concurrency=args.concurrency,
        model=args.model,
        jobs_dir=args.jobs_dir,
        resume=args.resume,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
