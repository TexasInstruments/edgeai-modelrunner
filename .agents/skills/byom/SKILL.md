---
name: byom
description: Entry point for the end-to-end Bring Your Own Model (BYOM) flow on TI MPUs with the C7x NPU. Use when the user wants to run, compile, benchmark or deploy a model (ONNX, TFLite, PyTorch, HuggingFace LLM/VLM/VLA, or a modelhub/modelzoo model) on a TI device such as AM62A, AM67A, AM68A, AM69A, TDA4VM, or asks "how do I get my model running on TI hardware".
---

# BYOM: end-to-end flow

Guide the user from a model to inference on a TI device. This skill decides the route and hands off to the stage skills. Do not repeat their content here.

## 1. Collect the facts only the user can supply

Ask in one message, and skip anything already known:

1. **Model source**: modelhub / modelzoo model name, ONNX or TFLite file, PyTorch model, or HuggingFace model ID.
2. **Target device**: one of `AM62A`, `AM67A` / `J722S`, `TDA4VM` / `J721E`, `AM68A` / `J721S2`, `AM69A` / `J784S4` (others: `TDA4VEN`, `TDA4AEN`, `TDA4VL`, `TDA4AL`, `TDA4VH`, `TDA4AH`, `AM62D`, `AM62`).
3. **SDK version on the EVM** (for example 11.2). Needed for version matching.
4. **Goal**: does the model only need to compile and report latency, or must outputs and accuracy be correct? The second needs real calibration and validation data.
5. **Task type** if not obvious: classification, detection, segmentation, LLM, VLM, VLA, audio, other.

Then run `python tools/agent/check_env.py --device <DEVICE> --sdk <SDK>` from the repository root. If it reports `FAIL`, start with `byom-setup`.

## 2. Pick the route

| Model source | Route |
|---|---|
| edgeai-modelhub model | `byom-setup` → `byom-prepare-model` (runs `prepare_model.py`; config already exists) → `byom-compile` → `byom-validate` → `byom-evm` |
| edgeai-modelzoo model | `byom-setup` → `byom-compile` with configs in `edgeai-tidlrunner/data/configs/modelzoo` (or the pre-compiled artifacts in `edgeai-modelzoo/modelartifacts`) → `byom-evm` |
| ONNX / TFLite file | `byom-setup` → `byom-config` → `byom-compile` → `byom-validate` → `byom-evm` |
| PyTorch model | `byom-prepare-model` (export to ONNX, optional torchmodelopt) → then as ONNX |
| HuggingFace LLM / VLM / VLA | `byom-prepare-model` (lmopt export and quantize) → see the language-model notes in `byom-prepare-model` |

On any error, use `byom-troubleshoot`.

## 3. Guardrails that apply to every stage

- **Version match.** This branch (`r11.2.16`) installs tidl-tools `11_02_16_00`. Artifacts run only on an SDK with the same tidl-tools version (at minimum the same first two numbers, 11.2). If the user's SDK differs, stop and resolve this first (see `byom-setup`).
- **Device match.** Compile with the same `--target_device` as the EVM. Artifacts are device-specific.
- **Separate Python environments.** edgeai-tidlrunner uses its own environment (Python 3.10). edgeai-modelhub and edgeai-modeloptimizer use different ones. Never install them into the same environment.
- **Random calibration data is not accuracy.** A compile with only `--model_path` is useful to check that a model compiles, to count subgraphs and to measure latency. It does not give usable outputs or accuracy.
- **PC timing is not real.** Latency and FPS from PC emulation are estimates. Real numbers come only from the EVM.
- **Ask before** large downloads (datasets, model checkpoints), long multi-model compiles, installing packages, SSH or copying to an EVM, and NFS or `/etc/exports` changes.

## 4. Track progress

Keep a short running summary for the user: model, device, SDK, environment, config path, work_dir of the last compile, and current stage. Repeat it when moving to the next stage.

## 5. Python environment guidance

Use a separate Python environment for edgeai-tidlrunner. It does not share an environment with edgeai-modelhub or edgeai-modeloptimizer, and it has its own Python version requirement. 

See the [setup guide](edgeai-tidlrunner/tidlrunner/docs/setup.md#python-environment).

## Reference

- Overview: `README.md`
- tidlrunner development flow (diagram): `edgeai-tidlrunner/tidlrunner/docs/faq.md`, section "What should be my development flow?"
