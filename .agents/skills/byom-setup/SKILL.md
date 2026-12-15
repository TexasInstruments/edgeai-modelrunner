---
name: byom-setup
description: Set up or check the environment for the TI BYOM flow - Python environments, edgeai-tidlrunner installation on PC or EVM, tidl-tools version and SDK compatibility. Use when tidlrunner-cli is not installed, when choosing a setup script, when the user asks which tidl-tools or SDK version to use, or when artifacts fail because of a version mismatch.
---

# BYOM setup and version check

## 1. Check what is already there

Run the check script from the repository root, inside the environment the user intends to use for tidlrunner:

```bash
python tools/agent/check_env.py --device <DEVICE> --sdk <EVM_SDK_VERSION>
```

It reports the Python version, active environment, `tidlrunner-cli`, the tidl-tools version this branch expects, the versions installed per device, and whether they match the SDK. It exits with 1 if any line is `FAIL`. Summarize the `FAIL` and `WARN` lines for the user and fix them in the order below.

The compile log also prints a `[Version Summary]` table with the TIDL Tools and C7x firmware versions; `parse_compile_log.py` extracts it.

## 2. Version compatibility (check before installing)

- Each branch is tied to one tidl-tools version. `r11.2.16` → `11_02_16_00`. `r11.2` → `11_02_04_00`.
- The tidl-tools version used to compile must match the SDK on the EVM. Ask the user for the SDK version if unknown.
- If they differ, the preferred fix is to use the matching branch of this repository. As an alternative, `TIDL_TOOLS_VERSION="X.Y" ./setup_runner_pc.sh` installs another version, but this may not work for every version. A firmware update on the device is the other option.
- Details: `edgeai-tidlrunner/tidlrunner/docs/setup.md` (sections "Branching and versioning strategy" and "Version compatibility") and the [compatibility table](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/sdk_version_compatibility_table.md).

## 3. Create the environments

Use one environment per component. The docs are tested with pyenv; venv or conda also work.

| Environment | Python | Used for |
|---|---|---|
| `tidlrunner` | 3.10 (required by tidl-tools on PC) | compile, infer, evaluate, inspect |
| `modelhub` | per the model's README | `prepare_model.py` |
| `lmopt` | per `edgeai-modeloptimizer/lmopt/setup.sh` | LLM / VLM / VLA export and quantization |
| `torchmodelopt` | ≥ 3.7 | PyTorch quantization, sparsity, distillation |

Example for tidlrunner (ask before installing Python versions):

```bash
pyenv install 3.10
pyenv virtualenv 3.10 tidlrunner
pyenv activate tidlrunner
```

## 4. Install edgeai-tidlrunner

Run from `edgeai-tidlrunner/` inside the `tidlrunner` environment. Pick one:

| Where | Script |
|---|---|
| PC, CPU (default) | `./setup_runner_pc.sh` |
| PC, GPU (faster compile) | `./setup_runner_pc_gpu.sh` |
| PC, optional dataset extras | `./setup_runner_extra_pc.sh` |
| EVM | `./setup_runner_evm.sh` |
| AM62D (audio, TVM) | see `edgeai-tidlrunner/tidlrunner/docs/setup_am62d.md` |

The PC setup downloads tidl-tools and takes several minutes. Run it in the background and report when it finishes.

To measure accuracy, the example datasets are needed: `./examples/example_download_datasets.sh` (ask first; it is a large download).

## 5. Confirm

```bash
tidlrunner-cli help
```

Then report: environment, Python version, tidl-tools version, devices installed, and whether it matches the user's SDK.
