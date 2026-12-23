<div align="center">

<img src="docs/assets/TXN-Logo.png" alt="Texas Instruments" width="72" height="72" />

# EdgeAI ModelRunner

**Bring Your Own Model (BYOM) to TI Edge AI**<br/>
Prepare, compile, benchmark and run deep learning models on TI processors with the C7x NPU.

![Release](https://img.shields.io/badge/release-11.2.16-green)
![Target](https://img.shields.io/badge/target-TI%20MPU%20%7C%20C7x%20NPU-blue)
![Models](https://img.shields.io/badge/models-Vision%20%7C%20LLM%20%7C%20VLM%20%7C%20VLA-purple)
![Workflow](https://img.shields.io/badge/workflow-BYOM-yellow)

[Overview](#-overview) ·
[Components](#-components) ·
[Workflow](#-workflow) ·
[Get the code](#-get-the-code) ·
[Quick start](#-quick-start) ·
[AI agents](#-ai-agent-support) ·
[Devices](#%EF%B8%8F-supported-devices) ·
[Documentation](#-documentation)

</div>

---

## 📌 Overview

EdgeAI ModelRunner is a single repository with TI's Edge AI model tools. It takes you from a trained model to accelerated inference on a TI microprocessor (MPU), with one consistent workflow:

| | Step | What you do | Tool |
|:-:|---|---|---|
| 🏪 | **Get a model** | Start from a pre-trained, edge-ready model, or bring your own | modelhub · modelzoo |
| 🛠️ | **Optimize** *(optional)* | Export, quantize, sparsify or distill for the edge | modeloptimizer |
| ⚙️ | **Compile** | Build TIDL artifacts for your target device | tidlrunner |
| 📊 | **Benchmark** | Measure latency, FPS and accuracy on PC emulation or on device | tidlrunner |
| 📟 | **Deploy** | Run inference on the EVM, or integrate the artifacts in your own application | tidlrunner · edgeai-tidl-tools |

---

## 🧩 Components

Each component is a self-contained folder with its own documentation.

| Component | Purpose | What you get |
|---|---|---|
| 🏪 **[edgeai-modelhub](https://github.com/TexasInstruments/edgeai-modelhub/tree/r11.2.16)**<br/>⭐ *recommended* | Recent pre-trained models | State-of-the-art vision models (YOLO, DETR, RT-DETR, RF-DETR, DEIM, ViT, ConvNeXt, DINO, DINOv2 and more). Each has a `prepare_model.py` export script and a ready-made compile config. LLM, VLM and VLA models are being added. |
| 🦁 **[edgeai-modelzoo](https://github.com/TexasInstruments/edgeai-modelzoo/tree/r11.2.16)** | Ready-to-use vision models - contains older/legacy models | Classification, detection, segmentation, depth estimation, 3D detection models, including TI-trained *lite* models. |
| 🛠️ **[edgeai-modeloptimizer](https://github.com/TexasInstruments/edgeai-modeloptimizer/tree/r11.2.16)** | Model optimization | 💬 **[edgeai-modeloptimizer/lmopt](https://github.com/TexasInstruments/edgeai-modeloptimizer/tree/r11.2.16/lmopt)**: exports LLMs, VLMs and VLAs from HuggingFace to TIDL-compatible ONNX, with 4-bit weight and FP8 activation quantization.<br/>🔥 **[edgeai-modeloptimizer/torchmodelopt](https://github.com/TexasInstruments/edgeai-modeloptimizer/tree/r11.2.16/torchmodelopt)**: quantization, sparsity and distillation for your own PyTorch training code. |
| ⚙️ **[edgeai-tidlrunner](https://github.com/TexasInstruments/edgeai-tidlrunner/tree/r11.2.16)** | Compile, benchmark, run | The `tidlrunner-cli` tool, built on [edgeai-tidl-tools](https://github.com/TexasInstruments/edgeai-tidl-tools). Compiles models, runs inference and accuracy evaluation on PC or EVM, benchmarks them, and inspects compiled models. Also evaluates LLMs and VLMs and runs chat demos with them. |

---

## 🧭 Workflow

```mermaid
flowchart LR
    subgraph P1["1 · Prepare"]
        direction TB
        A1["edgeai-modelhub"]
        A2["edgeai-modelzoo"]
        A3["Your own model"]
        O["edgeai-modeloptimizer<br/>(optional)"]
        A3 --> O
    end
    subgraph P2["2 · Compile & validate (PC)"]
        C["tidlrunner-cli compile"]
        V["tidlrunner-cli infer / evaluate"]
        C --> V
    end
    subgraph P3["3 · Deploy (EVM)"]
        D["Inference & benchmark"]
    end
    P1 -- "ONNX / TFLite" --> P2
    P2 -- "TIDL artifacts" --> P3
```

The full flow, step by step, is in the [Quick start](#-quick-start) below.

---

## 📥 Get the code

The components are [git submodules](https://git-scm.com/book/en/v2/Git-Tools-Submodules), so clone with `--recurse-submodules` to get them all:

```bash
git clone --recurse-submodules https://github.com/TexasInstruments/edgeai-modelrunner.git
cd edgeai-modelrunner
```

To update to the latest version later, run [submods_update.sh](packaging/submods_update.sh) from the repository. A plain `git pull` updates only this repository, not the components:

```bash
./packaging/submods_update.sh
```

It pulls this repository from `origin`, then moves every component to the commit that this repository records, also fetched from `origin`. If you already cloned without `--recurse-submodules`, `./packaging/submods_update.sh` also fetches the missing components.

`./packaging/submods_update.sh --no-pull` updates only the components, to match a version you checked out yourself, for example a release tag. Run `./packaging/submods_update.sh --help` for details.

> [!NOTE]
> If you have changed files or made commits inside a component, `submods_update.sh` stops and lists them without changing anything. Commit, stash or discard that work first.

---

## 🚀 Quick start

### 1 · Prepare a model

| If you have... | Do this |
|---|---|
| No model yet | Pick one from **edgeai-modelhub** (run its `prepare_model.py`) or **edgeai-modelzoo** (use it as is). |
| A HuggingFace LLM, VLM or VLA | Export and quantize it with **edgeai-modeloptimizer/lmopt**. |
| Your own PyTorch model | Optimize it with **edgeai-modeloptimizer/torchmodelopt** (optional), then export it to ONNX. |
| An ONNX or TFLite model | Go straight to step 2. |

Example with edgeai-modelhub, which ships a ready-made compile config for each model:

```bash
cd edgeai-modelhub/models/vision/<task>/<model>/
python prepare_model.py --model <variant>
```

### 2 · Install edgeai-tidlrunner on the PC

> [!IMPORTANT]
> **Use a separate Python environment for edgeai-tidlrunner.** It does not share an environment with edgeai-modelhub or edgeai-modeloptimizer, and it needs Python 3.10. See the [setup guide](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/setup.md#python-environment).

Create and activate the environment first, for example with pyenv, then run the setup script:

```bash
pyenv install 3.10
pyenv virtualenv 3.10 tidlrunner && pyenv activate tidlrunner

cd edgeai-tidlrunner
./setup_runner_pc.sh          # PC, CPU
# ./setup_runner_pc_gpu.sh    # PC, GPU
```

> [!IMPORTANT]
> **Compiled artifacts run only with the same tidl-tools version they were compiled with.** Each release branch is tied to one tidl-tools version, which must match the SDK on your EVM. Read the [setup guide](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/setup.md#version-compatibility-important-information) before you install anything.

### 3 · Compile and validate on the PC

Compile the model on a PC (typically Ubuntu Linux), then run it in PC host emulation to check its outputs and accuracy before you move to hardware. The commands work from any folder, but it is best to run them from the edgeai-tidlrunner folder:

```bash
tidlrunner-cli compile --target_device <device> --config_path /path/to/<model>_config.yaml
tidlrunner-cli infer   --target_device <device> --config_path /path/to/<model>_config.yaml
```

#### Notes
- See example config files given in [edgeai-tidlrunner/data/configs/samples/models](https://github.com/TexasInstruments/edgeai-tidlrunner/tree/r11.2.16/data/configs/samples/models), [edgeai-tidlrunner/data/configs/modelzoo/models](https://github.com/TexasInstruments/edgeai-tidlrunner/tree/r11.2.16/data/configs/modelzoo/models) and [edgeai-modelhub/models](https://github.com/TexasInstruments/edgeai-modelhub/tree/r11.2.16/models)
- To check quickly whether any ONNX model compiles, run `tidlrunner-cli compile --model_path /path/to/model.onnx --target_device AM62A`. This uses random calibration data, so the outputs may not be as expected and are not suitable for measuring accuracy. It is still useful to see how the model compiles (for example, how many subgraphs it has) and to measure inference time on the device.
- For correct outputs, use a config file with suitable input dataset or dataloader settings. See the [user guide](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/user_guide.md) and the [options reference](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/options.md).

### 4 · Infer and benchmark on the EVM

Install edgeai-tidlrunner on the EVM with `./setup_runner_evm.sh`, and make the compiled artifacts available there (copy them, or mount the PC folder over NFS). Then run inference, evaluation or benchmarks:

```bash
tidlrunner-cli infer --target_device <device> --config_path /path/to/<model>_config.yaml --display_benchmark
```

See [Running on EVM](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/running_on_evm.md) for the details.

### 5 · Deploy in your application

To build your own application, use the same artifacts with [edgeai-tidl-tools](https://github.com/TexasInstruments/edgeai-tidl-tools) runtimes, such as ONNX Runtime with TIDL acceleration. You can also start from the application examples in the TI Processor SDK and adapt them to your model.

---

## 🖥️ Supported devices

TI MPU devices with the C7x NPU:

| Device family | Devices | `--target_device` |
|---|---|---|
| **AM62A** | AM62A3 · AM62A7 | `AM62A` |
| **J722S** | AM67A · TDA4AEN | `AM67A` |
| **J721E** | TDA4VM | `TDA4VM` |
| **J721S2** | AM68A · TDA4VE · TDA4VL · TDA4AL | `AM68A` |
| **J784S4** | AM69A · TDA4VH · TDA4AH | `AM69A` |

For SDK versions and compatibility, see the [Edge AI developer landing page](https://github.com/TexasInstruments/edgeai/tree/main/edgeai-mpu) and the [edgeai-tidl-tools compatibility table](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/sdk_version_compatibility_table.md).

---

## 🤖 AI agent support

This repository includes skills that let an AI coding agent guide you through the BYOM flow above. The agent checks your setup, prepares and compiles the model, reads the compile results, checks accuracy, and helps you run the model on the EVM. 


### Using the agentic flow

Open the repository in your favourite AI harness such as Claude Code and describe what you want. Example prompts you can try:

```text
Try the BYOM flow on a ResNet50 model. Target device is TDA4VH.
Do a quick compile-only check with random inputs and tell me how many
subgraphs it has and whether any layers run on the Arm CPU.
```

```text
Compile my_model.onnx for AM62A, then check on the PC that the outputs are
correct. My calibration images are in /path/to/images.
```

```text
My compile of my_model.onnx failed. Find the first real error and suggest a fix.
```

> [!TIP]
> Say whether you only need a compile and latency check, or correct outputs and accuracy. The second needs real calibration and validation data, so the agent will ask you for a dataset.

### Details

Where the agent files are:

- **[AGENTS.md](AGENTS.md)**: repository map and rules for any agent. It also tells agents without skill support where to start.
- **[.agents/skills/](.agents/skills/)**: the skills, in the open [Agent Skills](https://agentskills.io) format.
- **[tools/agent/](tools/agent/)**: helper scripts that the skills use, which you can also run yourself. `check_env.py` checks your environment and versions, and `parse_compile_log.py` summarizes a compile run.

> [!NOTE]
> The agent asks before it starts large downloads, installs packages, or connects to your EVM. Check what it suggests before you approve it.

---

## 📚 Documentation

| Topic | Where to look |
|---|---|
| Setup and version compatibility | [Setup guide](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/setup.md) |
| Compiling, running and benchmarking models | [User guide](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/user_guide.md) · [Options](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/options.md) · [Running on EVM](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/running_on_evm.md) |
| Troubleshooting | [tidlrunner FAQ](https://github.com/TexasInstruments/edgeai-tidlrunner/blob/r11.2.16/tidlrunner/docs/faq.md) · [edgeai-tidl-tools FAQ](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/faq.md) |
| Model catalogs | [edgeai-modelhub](https://github.com/TexasInstruments/edgeai-modelhub/blob/r11.2.16/README.md) · [edgeai-modelzoo](https://github.com/TexasInstruments/edgeai-modelzoo/blob/r11.2.16/README.md) |
| Language model export and quantization | [edgeai-modeloptimizer/lmopt](https://github.com/TexasInstruments/edgeai-modeloptimizer/blob/r11.2.16/lmopt/README.md) |
| PyTorch model optimization | [edgeai-modeloptimizer/torchmodelopt](https://github.com/TexasInstruments/edgeai-modeloptimizer/blob/r11.2.16/torchmodelopt/README.md) |
| TIDL internals and supported operators | [edgeai-tidl-tools](https://github.com/TexasInstruments/edgeai-tidl-tools) |
| Using an AI agent for the BYOM flow | [AGENTS.md](AGENTS.md) · [.agents/skills](.agents/skills/) |


## Miscllaneous

- This repository uses git submodule - we have a small git tool to manage the changes between internal and external repositories. See it here [packaging/git-submods](./packaging/git-submods)
- To make changes in the components and publish them, see [packaging/README.md](packaging/README.md). For each release, follow [packaging/CHECKLIST.md](packaging/CHECKLIST.md).

---

## 🆕 What is new?

See the [CHANGELOG](./CHANGELOG.md) for release notes. Each component also has its own changelog or release notes in its folder.

---

## ⚖️ License

Each component is distributed under its own license. See the license files in each folder.

Models in edgeai-modelhub and edgeai-modelzoo come from many sources under various open-source licenses, and some licenses restrict commercial use or redistribution. Check each model's license before you use it in a product.

---

<div align="center">

**Texas Instruments · Edge AI**<br/>
[TI Edge AI](https://www.ti.com/edgeai) · [Developer landing page](https://github.com/TexasInstruments/edgeai/tree/main/edgeai-mpu) · [E2E support forum](https://e2e.ti.com/support/processors-group/processors/f/processors-forum)

</div>
