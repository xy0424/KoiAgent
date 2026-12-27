# KoiAgent — Terminal-Bench 2.0 Evaluation Report

## Summary

| Metric | Value |
| :--- | :--- |
| **Benchmark** | `terminal-bench@2.0` (`69671fba`) |
| **Agent** | `KoiAgent` (`eval.agent:KoiHarborAgent`, v0.1.0) |
| **Model** | `deepseek/deepseek-flash` (official default thinking enabled) |
| **Pass Rate** | **73 / 89 (82.02%)** |
| **Avg Prefix Cache Hit Rate** | **98.78%** (across cache-tracked trials) |
| **Host / Runtime** | macOS Apple Silicon (ARM64) · Docker (10 CPUs, 8 GB RAM) · Harbor 0.28.0 |

## Failure Breakdown (16 Failed Tasks)

| Category | Count | Tasks | Notes |
| :--- | :---: | :--- | :--- |
| `test_assertion_failed` | 8 | `adaptive-rejection-sampler`, `dna-assembly`, `filter-js-from-html`, `install-windows-3.11`, `qemu-alpine-ssh`, `sam-cell-seg`, `torch-pipeline-parallelism`, `winning-avg-corewars` | Verifier pytest assertions failed |
| `agent_timeout` | 3 | `caffe-cifar-10`, `extract-moves-from-video`, `make-doom-for-mips` | Agent reached execution timeout limit |
| `env_arm64_emulation_timeout` | 2 | `compile-compcert`, `fix-ocaml-gc` | Apple Silicon ARM64 x86 emulation timeout during OCaml/Coq compilation |
| `env_image_pull_timeout` | 1 | `mteb-retrieve` | 8.4 GB Docker image pull timed out during environment start (unexecuted) |
| `env_upstream_repo_404` | 1 | `qemu-startup` | Upstream Debian 11 security APT package 404 (expired archive) |
| `verifier_network_tls_error` | 1 | `train-fasttext` | Agent trained 0.6389 accuracy model (>=0.62), verifier uvx hit transient TLS handshake EOF before pytest ran |

## Per-Task Results (All 89 Tasks)

Each task directory under [`trials/`](trials/) contains the sanitized Harbor `result.json` and raw pytest verifier output (`test-stdout.txt`, when verifier executed).

| # | Task | Status | Reward | Duration (s) | Tool Calls | Input Tokens | Cache Hit % | Evidence |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | `adaptive-rejection-sampler` | **FAIL** | 0.0 | 513.1 | 57 | 1,124,022 | 98.7% | [result](trials/adaptive-rejection-sampler/result.json) · [stdout](trials/adaptive-rejection-sampler/test-stdout.txt) |
| 2 | `bn-fit-modify` | **PASS** | 1.0 | 414.0 | 40 | 707,895 | 98.0% | [result](trials/bn-fit-modify/result.json) · [stdout](trials/bn-fit-modify/test-stdout.txt) |
| 3 | `break-filter-js-from-html` | **PASS** | 1.0 | 120.0 | 15 | 95,248 | 96.0% | [result](trials/break-filter-js-from-html/result.json) · [stdout](trials/break-filter-js-from-html/test-stdout.txt) |
| 4 | `build-cython-ext` | **PASS** | 1.0 | 567.1 | 204 | 11,386,084 | 99.3% | [result](trials/build-cython-ext/result.json) · [stdout](trials/build-cython-ext/test-stdout.txt) |
| 5 | `build-pmars` | **PASS** | 1.0 | 170.6 | 47 | 1,040,350 | 97.1% | [result](trials/build-pmars/result.json) · [stdout](trials/build-pmars/test-stdout.txt) |
| 6 | `build-pov-ray` | **PASS** | 1.0 | 842.0 | 83 | 2,574,121 | 98.3% | [result](trials/build-pov-ray/result.json) · [stdout](trials/build-pov-ray/test-stdout.txt) |
| 7 | `caffe-cifar-10` | **FAIL** | 0.0 | 1200.0 | - | - | - | [result](trials/caffe-cifar-10/result.json) · [stdout](trials/caffe-cifar-10/test-stdout.txt) |
| 8 | `cancel-async-tasks` | **PASS** | 1.0 | 289.4 | 40 | 1,452,670 | 99.2% | [result](trials/cancel-async-tasks/result.json) · [stdout](trials/cancel-async-tasks/test-stdout.txt) |
| 9 | `chess-best-move` | **PASS** | 1.0 | 479.4 | 49 | 1,862,671 | 98.4% | [result](trials/chess-best-move/result.json) · [stdout](trials/chess-best-move/test-stdout.txt) |
| 10 | `circuit-fibsqrt` | **PASS** | 1.0 | 337.7 | 18 | 747,877 | 98.5% | [result](trials/circuit-fibsqrt/result.json) · [stdout](trials/circuit-fibsqrt/test-stdout.txt) |
| 11 | `cobol-modernization` | **PASS** | 1.0 | 900.0 | 78 | 4,788,589 | 99.3% | [result](trials/cobol-modernization/result.json) · [stdout](trials/cobol-modernization/test-stdout.txt) |
| 12 | `code-from-image` | **PASS** | 1.0 | 367.9 | 54 | 2,342,260 | 97.8% | [result](trials/code-from-image/result.json) · [stdout](trials/code-from-image/test-stdout.txt) |
| 13 | `compile-compcert` | **FAIL** | 0.0 | 2400.0 | 44 | 540,174 | 93.7% | [result](trials/compile-compcert/result.json) · [stdout](trials/compile-compcert/test-stdout.txt) |
| 14 | `configure-git-webserver` | **PASS** | 1.0 | 150.9 | 23 | 196,726 | 93.8% | [result](trials/configure-git-webserver/result.json) · [stdout](trials/configure-git-webserver/test-stdout.txt) |
| 15 | `constraints-scheduling` | **PASS** | 1.0 | 30.3 | 7 | 52,604 | 93.2% | [result](trials/constraints-scheduling/result.json) · [stdout](trials/constraints-scheduling/test-stdout.txt) |
| 16 | `count-dataset-tokens` | **PASS** | 1.0 | 293.3 | 29 | 272,560 | 93.0% | [result](trials/count-dataset-tokens/result.json) · [stdout](trials/count-dataset-tokens/test-stdout.txt) |
| 17 | `crack-7z-hash` | **PASS** | 1.0 | 655.4 | 71 | 6,133,088 | 96.2% | [result](trials/crack-7z-hash/result.json) · [stdout](trials/crack-7z-hash/test-stdout.txt) |
| 18 | `custom-memory-heap-crash` | **PASS** | 1.0 | 62.1 | 20 | 218,346 | 92.2% | [result](trials/custom-memory-heap-crash/result.json) · [stdout](trials/custom-memory-heap-crash/test-stdout.txt) |
| 19 | `db-wal-recovery` | **PASS** | 1.0 | 41.8 | 12 | 63,093 | 94.3% | [result](trials/db-wal-recovery/result.json) · [stdout](trials/db-wal-recovery/test-stdout.txt) |
| 20 | `distribution-search` | **PASS** | 1.0 | 43.0 | 7 | 58,604 | 93.0% | [result](trials/distribution-search/result.json) · [stdout](trials/distribution-search/test-stdout.txt) |
| 21 | `dna-assembly` | **FAIL** | 0.0 | 309.3 | 33 | 1,456,230 | 98.1% | [result](trials/dna-assembly/result.json) · [stdout](trials/dna-assembly/test-stdout.txt) |
| 22 | `dna-insert` | **PASS** | 1.0 | 129.4 | 24 | 327,560 | 96.2% | [result](trials/dna-insert/result.json) · [stdout](trials/dna-insert/test-stdout.txt) |
| 23 | `extract-elf` | **PASS** | 1.0 | 112.7 | 15 | 351,851 | 94.6% | [result](trials/extract-elf/result.json) · [stdout](trials/extract-elf/test-stdout.txt) |
| 24 | `extract-moves-from-video` | **FAIL** | 0.0 | 1800.0 | 89 | 1,864,012 | 98.5% | [result](trials/extract-moves-from-video/result.json) · [stdout](trials/extract-moves-from-video/test-stdout.txt) |
| 25 | `feal-differential-cryptanalysis` | **PASS** | 1.0 | 65.9 | 8 | 86,058 | 95.0% | [result](trials/feal-differential-cryptanalysis/result.json) · [stdout](trials/feal-differential-cryptanalysis/test-stdout.txt) |
| 26 | `feal-linear-cryptanalysis` | **PASS** | 1.0 | 226.3 | 11 | 456,884 | 98.6% | [result](trials/feal-linear-cryptanalysis/result.json) · [stdout](trials/feal-linear-cryptanalysis/test-stdout.txt) |
| 27 | `filter-js-from-html` | **FAIL** | 0.0 | 386.2 | 29 | 1,408,251 | 99.1% | [result](trials/filter-js-from-html/result.json) · [stdout](trials/filter-js-from-html/test-stdout.txt) |
| 28 | `financial-document-processor` | **PASS** | 1.0 | 286.9 | 33 | 442,550 | 96.1% | [result](trials/financial-document-processor/result.json) · [stdout](trials/financial-document-processor/test-stdout.txt) |
| 29 | `fix-code-vulnerability` | **PASS** | 1.0 | 26.2 | 29 | 256,521 | - | [result](trials/fix-code-vulnerability/result.json) · [stdout](trials/fix-code-vulnerability/test-stdout.txt) |
| 30 | `fix-git` | **PASS** | 1.0 | 10.0 | 7 | 31,883 | 83.5% | [result](trials/fix-git/result.json) · [stdout](trials/fix-git/test-stdout.txt) |
| 31 | `fix-ocaml-gc` | **FAIL** | 0.0 | 2270.3 | 50 | 1,914,560 | 96.4% | [result](trials/fix-ocaml-gc/result.json) |
| 32 | `gcode-to-text` | **PASS** | 1.0 | 594.9 | 82 | 6,545,466 | 98.9% | [result](trials/gcode-to-text/result.json) · [stdout](trials/gcode-to-text/test-stdout.txt) |
| 33 | `git-leak-recovery` | **PASS** | 1.0 | 26.4 | 10 | 48,713 | 89.3% | [result](trials/git-leak-recovery/result.json) · [stdout](trials/git-leak-recovery/test-stdout.txt) |
| 34 | `git-multibranch` | **PASS** | 1.0 | 91.2 | 29 | 328,880 | 97.3% | [result](trials/git-multibranch/result.json) · [stdout](trials/git-multibranch/test-stdout.txt) |
| 35 | `gpt2-codegolf` | **PASS** | 1.0 | 377.9 | 39 | 1,886,140 | 98.1% | [result](trials/gpt2-codegolf/result.json) · [stdout](trials/gpt2-codegolf/test-stdout.txt) |
| 36 | `headless-terminal` | **PASS** | 1.0 | 76.9 | 13 | 120,976 | 96.5% | [result](trials/headless-terminal/result.json) · [stdout](trials/headless-terminal/test-stdout.txt) |
| 37 | `hf-model-inference` | **PASS** | 1.0 | 249.1 | 20 | 68,485 | 93.8% | [result](trials/hf-model-inference/result.json) · [stdout](trials/hf-model-inference/test-stdout.txt) |
| 38 | `install-windows-3.11` | **FAIL** | 0.0 | 2086.0 | 210 | 25,800,788 | 99.5% | [result](trials/install-windows-3.11/result.json) · [stdout](trials/install-windows-3.11/test-stdout.txt) |
| 39 | `kv-store-grpc` | **PASS** | 1.0 | 39.3 | 13 | 64,767 | 93.7% | [result](trials/kv-store-grpc/result.json) · [stdout](trials/kv-store-grpc/test-stdout.txt) |
| 40 | `large-scale-text-editing` | **PASS** | 1.0 | 130.1 | 13 | 112,038 | 94.5% | [result](trials/large-scale-text-editing/result.json) · [stdout](trials/large-scale-text-editing/test-stdout.txt) |
| 41 | `largest-eigenval` | **PASS** | 1.0 | 452.7 | 60 | 1,910,996 | 99.2% | [result](trials/largest-eigenval/result.json) · [stdout](trials/largest-eigenval/test-stdout.txt) |
| 42 | `llm-inference-batching-scheduler` | **PASS** | 1.0 | 800.2 | 37 | 1,584,713 | 98.8% | [result](trials/llm-inference-batching-scheduler/result.json) · [stdout](trials/llm-inference-batching-scheduler/test-stdout.txt) |
| 43 | `log-summary-date-ranges` | **PASS** | 1.0 | 18.5 | 9 | 51,609 | 90.5% | [result](trials/log-summary-date-ranges/result.json) · [stdout](trials/log-summary-date-ranges/test-stdout.txt) |
| 44 | `mailman` | **PASS** | 1.0 | 464.6 | 96 | 3,824,990 | 98.7% | [result](trials/mailman/result.json) · [stdout](trials/mailman/test-stdout.txt) |
| 45 | `make-doom-for-mips` | **FAIL** | 0.0 | 900.0 | 102 | 9,229,149 | 99.1% | [result](trials/make-doom-for-mips/result.json) · [stdout](trials/make-doom-for-mips/test-stdout.txt) |
| 46 | `make-mips-interpreter` | **PASS** | 1.0 | 557.1 | 83 | 6,602,395 | 98.6% | [result](trials/make-mips-interpreter/result.json) · [stdout](trials/make-mips-interpreter/test-stdout.txt) |
| 47 | `mcmc-sampling-stan` | **PASS** | 1.0 | 1079.5 | 44 | 779,803 | 97.2% | [result](trials/mcmc-sampling-stan/result.json) · [stdout](trials/mcmc-sampling-stan/test-stdout.txt) |
| 48 | `merge-diff-arc-agi-task` | **PASS** | 1.0 | 82.2 | 19 | 134,955 | 95.7% | [result](trials/merge-diff-arc-agi-task/result.json) · [stdout](trials/merge-diff-arc-agi-task/test-stdout.txt) |
| 49 | `model-extraction-relu-logits` | **PASS** | 1.0 | 251.8 | 9 | 368,488 | 99.2% | [result](trials/model-extraction-relu-logits/result.json) · [stdout](trials/model-extraction-relu-logits/test-stdout.txt) |
| 50 | `modernize-scientific-stack` | **PASS** | 1.0 | 33.4 | 15 | 81,101 | 94.2% | [result](trials/modernize-scientific-stack/result.json) · [stdout](trials/modernize-scientific-stack/test-stdout.txt) |
| 51 | `mteb-leaderboard` | **PASS** | 1.0 | 776.1 | 94 | 3,234,210 | 98.0% | [result](trials/mteb-leaderboard/result.json) · [stdout](trials/mteb-leaderboard/test-stdout.txt) |
| 52 | `mteb-retrieve` | **FAIL** | 0.0 | 870.1 | - | - | - | [result](trials/mteb-retrieve/result.json) |
| 53 | `multi-source-data-merger` | **PASS** | 1.0 | 15.9 | 6 | 25,876 | 91.0% | [result](trials/multi-source-data-merger/result.json) · [stdout](trials/multi-source-data-merger/test-stdout.txt) |
| 54 | `nginx-request-logging` | **PASS** | 1.0 | 63.1 | 15 | 65,011 | 91.5% | [result](trials/nginx-request-logging/result.json) · [stdout](trials/nginx-request-logging/test-stdout.txt) |
| 55 | `openssl-selfsigned-cert` | **PASS** | 1.0 | 25.9 | 9 | 39,397 | 93.6% | [result](trials/openssl-selfsigned-cert/result.json) · [stdout](trials/openssl-selfsigned-cert/test-stdout.txt) |
| 56 | `overfull-hbox` | **PASS** | 1.0 | 217.5 | 17 | 289,910 | 93.4% | [result](trials/overfull-hbox/result.json) · [stdout](trials/overfull-hbox/test-stdout.txt) |
| 57 | `password-recovery` | **PASS** | 1.0 | 52.4 | 28 | 376,426 | 91.4% | [result](trials/password-recovery/result.json) · [stdout](trials/password-recovery/test-stdout.txt) |
| 58 | `path-tracing` | **PASS** | 1.0 | 83.7 | 14 | 291,596 | 88.8% | [result](trials/path-tracing/result.json) · [stdout](trials/path-tracing/test-stdout.txt) |
| 59 | `path-tracing-reverse` | **PASS** | 1.0 | 244.7 | 33 | 1,437,496 | 94.0% | [result](trials/path-tracing-reverse/result.json) · [stdout](trials/path-tracing-reverse/test-stdout.txt) |
| 60 | `polyglot-c-py` | **PASS** | 1.0 | 103.4 | 15 | 284,211 | 98.6% | [result](trials/polyglot-c-py/result.json) · [stdout](trials/polyglot-c-py/test-stdout.txt) |
| 61 | `polyglot-rust-c` | **PASS** | 1.0 | 35.2 | 4 | 26,665 | 95.5% | [result](trials/polyglot-rust-c/result.json) · [stdout](trials/polyglot-rust-c/test-stdout.txt) |
| 62 | `portfolio-optimization` | **PASS** | 1.0 | 63.9 | 10 | 21,983 | 81.5% | [result](trials/portfolio-optimization/result.json) · [stdout](trials/portfolio-optimization/test-stdout.txt) |
| 63 | `protein-assembly` | **PASS** | 1.0 | 266.0 | 33 | 836,037 | 97.7% | [result](trials/protein-assembly/result.json) · [stdout](trials/protein-assembly/test-stdout.txt) |
| 64 | `prove-plus-comm` | **PASS** | 1.0 | 5.8 | 4 | 9,537 | 75.2% | [result](trials/prove-plus-comm/result.json) · [stdout](trials/prove-plus-comm/test-stdout.txt) |
| 65 | `pypi-server` | **PASS** | 1.0 | 36.6 | 15 | 41,509 | 92.8% | [result](trials/pypi-server/result.json) · [stdout](trials/pypi-server/test-stdout.txt) |
| 66 | `pytorch-model-cli` | **PASS** | 1.0 | 90.8 | 16 | 103,884 | 93.6% | [result](trials/pytorch-model-cli/result.json) · [stdout](trials/pytorch-model-cli/test-stdout.txt) |
| 67 | `pytorch-model-recovery` | **PASS** | 1.0 | 51.2 | 9 | 68,838 | 93.2% | [result](trials/pytorch-model-recovery/result.json) · [stdout](trials/pytorch-model-recovery/test-stdout.txt) |
| 68 | `qemu-alpine-ssh` | **FAIL** | 0.0 | 497.0 | 56 | 1,462,079 | 97.3% | [result](trials/qemu-alpine-ssh/result.json) · [stdout](trials/qemu-alpine-ssh/test-stdout.txt) |
| 69 | `qemu-startup` | **FAIL** | 0.0 | 526.3 | 44 | 1,824,169 | 97.8% | [result](trials/qemu-startup/result.json) · [stdout](trials/qemu-startup/test-stdout.txt) |
| 70 | `query-optimize` | **PASS** | 1.0 | 665.1 | 51 | 1,050,516 | 98.7% | [result](trials/query-optimize/result.json) · [stdout](trials/query-optimize/test-stdout.txt) |
| 71 | `raman-fitting` | **PASS** | 1.0 | 844.9 | 47 | 1,650,924 | 97.9% | [result](trials/raman-fitting/result.json) · [stdout](trials/raman-fitting/test-stdout.txt) |
| 72 | `regex-chess` | **PASS** | 1.0 | 1288.5 | 45 | 2,490,952 | 98.9% | [result](trials/regex-chess/result.json) · [stdout](trials/regex-chess/test-stdout.txt) |
| 73 | `regex-log` | **PASS** | 1.0 | 145.3 | 11 | 214,787 | 98.2% | [result](trials/regex-log/result.json) · [stdout](trials/regex-log/test-stdout.txt) |
| 74 | `reshard-c4-data` | **PASS** | 1.0 | 137.4 | 32 | 667,362 | 97.5% | [result](trials/reshard-c4-data/result.json) · [stdout](trials/reshard-c4-data/test-stdout.txt) |
| 75 | `rstan-to-pystan` | **PASS** | 1.0 | 1800.0 | 47 | 998,892 | 97.6% | [result](trials/rstan-to-pystan/result.json) · [stdout](trials/rstan-to-pystan/test-stdout.txt) |
| 76 | `sam-cell-seg` | **FAIL** | 0.0 | 4627.0 | 93 | 5,840,686 | 99.3% | [result](trials/sam-cell-seg/result.json) · [stdout](trials/sam-cell-seg/test-stdout.txt) |
| 77 | `sanitize-git-repo` | **PASS** | 1.0 | 73.0 | 40 | 908,368 | 94.8% | [result](trials/sanitize-git-repo/result.json) · [stdout](trials/sanitize-git-repo/test-stdout.txt) |
| 78 | `schemelike-metacircular-eval` | **PASS** | 1.0 | 1811.6 | 79 | 7,071,310 | 99.4% | [result](trials/schemelike-metacircular-eval/result.json) · [stdout](trials/schemelike-metacircular-eval/test-stdout.txt) |
| 79 | `sparql-university` | **PASS** | 1.0 | 22.7 | 10 | 81,740 | 89.4% | [result](trials/sparql-university/result.json) · [stdout](trials/sparql-university/test-stdout.txt) |
| 80 | `sqlite-db-truncate` | **PASS** | 1.0 | 43.5 | 9 | 73,474 | 93.5% | [result](trials/sqlite-db-truncate/result.json) · [stdout](trials/sqlite-db-truncate/test-stdout.txt) |
| 81 | `sqlite-with-gcov` | **PASS** | 1.0 | 167.2 | 28 | 170,442 | 93.8% | [result](trials/sqlite-with-gcov/result.json) · [stdout](trials/sqlite-with-gcov/test-stdout.txt) |
| 82 | `torch-pipeline-parallelism` | **FAIL** | 0.0 | 836.7 | 39 | 1,557,122 | 99.0% | [result](trials/torch-pipeline-parallelism/result.json) · [stdout](trials/torch-pipeline-parallelism/test-stdout.txt) |
| 83 | `torch-tensor-parallelism` | **PASS** | 1.0 | 247.3 | 19 | 205,375 | 96.8% | [result](trials/torch-tensor-parallelism/result.json) · [stdout](trials/torch-tensor-parallelism/test-stdout.txt) |
| 84 | `train-fasttext` | **FAIL** | 0.0 | 5305.4 | 66 | 1,001,454 | 98.4% | [result](trials/train-fasttext/result.json) · [stdout](trials/train-fasttext/test-stdout.txt) |
| 85 | `tune-mjcf` | **PASS** | 1.0 | 473.4 | 49 | 1,876,850 | 98.9% | [result](trials/tune-mjcf/result.json) · [stdout](trials/tune-mjcf/test-stdout.txt) |
| 86 | `video-processing` | **PASS** | 1.0 | 659.3 | 96 | 9,906,539 | 98.8% | [result](trials/video-processing/result.json) · [stdout](trials/video-processing/test-stdout.txt) |
| 87 | `vulnerable-secret` | **PASS** | 1.0 | 10.6 | 8 | 48,698 | 83.3% | [result](trials/vulnerable-secret/result.json) · [stdout](trials/vulnerable-secret/test-stdout.txt) |
| 88 | `winning-avg-corewars` | **FAIL** | 0.0 | 2477.4 | 201 | 44,024,678 | 99.7% | [result](trials/winning-avg-corewars/result.json) · [stdout](trials/winning-avg-corewars/test-stdout.txt) |
| 89 | `write-compressor` | **PASS** | 1.0 | 197.7 | 25 | 782,083 | 98.7% | [result](trials/write-compressor/result.json) · [stdout](trials/write-compressor/test-stdout.txt) |
