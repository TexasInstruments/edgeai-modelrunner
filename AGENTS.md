# AGENTS.md

Guidance for AI coding agents working in this repository. Human-facing documentation starts at [README.md](README.md).

## What this repository is

EdgeAI ModelRunner packages TI's Edge AI model tools for the Bring Your Own Model (BYOM) flow on TI MPUs with the C7x NPU: prepare a model, compile it with TIDL, validate it on PC, and run it on the EVM.

| Folder | Role | Docs |
|---|---|---|
| `edgeai-modelhub/` | Recent pre-trained vision models, each with `prepare_model.py` and a compile config | `edgeai-modelhub/README.md` |
| `edgeai-modelzoo/` | Ready-to-use vision models, accuracy reports, pre-compiled artifacts | `edgeai-modelzoo/README.md` |
| `edgeai-modeloptimizer/lmopt/` | Export and quantize HuggingFace LLMs, VLMs, VLAs to ONNX (`edgeai-lmopt`) | `edgeai-modeloptimizer/lmopt/README.md` |
| `edgeai-modeloptimizer/torchmodelopt/` | PyTorch quantization, sparsity, distillation | `edgeai-modeloptimizer/torchmodelopt/README.md` |
| `edgeai-tidlrunner/` | `tidlrunner-cli`: compile, infer, evaluate, inspect, benchmark | `edgeai-tidlrunner/tidlrunner/docs/` |
| `tools/agent/` | Helper scripts for agents (see below) | this file |
| `.agents/skills/` | Step-by-step BYOM skills in the [Agent Skills](https://agentskills.io) format (`byom`, `byom-setup`, `byom-prepare-model`, `byom-config`, `byom-compile`, `byom-validate`, `byom-evm`, `byom-troubleshoot`) | each `SKILL.md` |
| `packaging/` | How the submodules are synced | `packaging/README.md` |

The skills live in `.agents/skills/`, the cross-tool location. `.claude/skills` is a symlink to it so Claude Code also finds them. Edit the files in `.agents/skills/` only. A skill's folder name must match its `name:` field.

Agents without skill support should read `.agents/skills/byom/SKILL.md` first and follow the stage skills it points to.

## Rules

1. **Do not edit files inside the component folders** (`edgeai-*`) unless the user asks. They are git subrepos synced from upstream with `packaging/git_subrepo_sync.sh`; local edits get overwritten or pushed upstream. Never edit or delete their `.gitrepo` files.
2. **One Python environment per component.** edgeai-tidlrunner needs its own environment with Python 3.10. edgeai-modelhub and edgeai-modeloptimizer use separate environments. Never install them together.
3. **Version match.** This branch (`r11.2.16`) uses tidl-tools `11_02_16_00`. Compiled artifacts run only on an EVM SDK with the matching tidl-tools version and on the device they were compiled for (`--target_device`).
4. **Random calibration is not accuracy.** `tidlrunner-cli compile --model_path ...` without a config calibrates on random data. It is fine to check compilation and latency, not to report accuracy.
5. **PC timing is not real.** Report latency and FPS only from runs on the EVM.
6. **Ask the user first** before large downloads (datasets, checkpoints), long multi-model compiles, installing packages or Python versions, `sudo`, SSH or copying to an EVM, NFS changes, and posting anything to an external site.
7. **Run tidlrunner-cli from `edgeai-tidlrunner/`.** Outputs go to `edgeai-tidlrunner/work_dirs/`.

## Commands available on this branch

`tidlrunner-cli` registers: `compile`, `infer`, `evaluate`, `compile+infer`, `compile+evaluate`, `inspect`, `report`, `package`, `surgery`, `extract`, `help`.

- `lmevaluate` and `lmdemo` are documented in `options.md`, but the `lm` module is commented out in `edgeai-tidlrunner/tidlrunner/edgeai_tidlrunner/runner/pipelines.py`. Check `tidlrunner-cli help` before using them.
- `analyze`, mentioned in the tidlrunner FAQ, is not a registered command. Use `inspect`.

All options: `edgeai-tidlrunner/tidlrunner/docs/options.md`, or `tidlrunner-cli <command> --help`.

## Helper scripts

Both use only the Python standard library and run in any environment.

```bash
# Environment, tidl-tools versions, device and SDK match (exit 1 on a FAIL)
python tools/agent/check_env.py [--device AM62A] [--sdk 11.2] [--json]

# Summary of a compile / infer run: status, errors, TIDL versions, subgraphs, layers on Arm, perf
python tools/agent/parse_compile_log.py edgeai-tidlrunner/work_dirs [--json]
python tools/agent/parse_compile_log.py <run_dir>
```

Prefer these over reading long logs by hand. Use `--json` when you need to process the output.

## Key documents

| Topic | File |
|---|---|
| Setup and version compatibility | `edgeai-tidlrunner/tidlrunner/docs/setup.md` |
| Usage, config files | `edgeai-tidlrunner/tidlrunner/docs/user_guide.md` |
| All options | `edgeai-tidlrunner/tidlrunner/docs/options.md` |
| Running on the EVM | `edgeai-tidlrunner/tidlrunner/docs/running_on_evm.md` |
| FAQ, development flow, accuracy, errors | `edgeai-tidlrunner/tidlrunner/docs/faq.md` |
| Sample configs | `edgeai-tidlrunner/data/configs/samples/`, `edgeai-tidlrunner/data/configs/modelzoo/` |
| TIDL operators, quantization, debugging | [edgeai-tidl-tools docs](https://github.com/TexasInstruments/edgeai-tidl-tools/tree/master/docs) |
