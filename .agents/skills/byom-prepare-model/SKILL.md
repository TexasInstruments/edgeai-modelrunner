---
name: byom-prepare-model
description: Prepare a model for TIDL compilation - run a modelhub prepare_model.py, export a PyTorch model to ONNX, optimize it with torchmodelopt, or export and quantize a HuggingFace LLM, VLM or VLA with edgeai-lmopt. Use when the user has a model that is not yet an ONNX or TFLite file ready for compilation.
---

# BYOM: prepare a model

The output of this stage is an ONNX (or TFLite) model with static shapes. ONNX or TFLite files that the user already has skip this stage and go to `byom-config`.

> [!IMPORTANT]
> **Use a separate Python environment for edgeai-tidlrunner.** It does not share an environment with edgeai-modelhub or edgeai-modeloptimizer, and it has its own Python version requirement. See the [setup guide](edgeai-tidlrunner/tidlrunner/docs/setup.md#python-environment).

## A. edgeai-modelhub model

Use the `modelhub` environment, not the tidlrunner one.

```bash
cd edgeai-modelhub/models/vision/<task>/<model>/
cat README.md                                 # requirements, variants, validated devices
python prepare_model.py --list-models         # variants and local status
python prepare_model.py --model <variant>     # downloads / exports the ONNX
python prepare_model.py --model <variant> --verify --num-val-images 500   # optional float accuracy check (needs COCO etc.)
```

- The folder has a ready-made `<variant>_config.yaml`. Use it as `--config_path` in `byom-compile`. Skip `byom-config`.
- Some variants have no config (the model README says so). Treat those as a plain ONNX model.
- Check the model license in its README before the user ships it.

## B. Your own PyTorch model

1. Optional: optimize it with `edgeai-modeloptimizer/torchmodelopt` (quantization, sparsity, distillation in the training code). See `edgeai-modeloptimizer/torchmodelopt/README.md` and `edgeai_torchmodelopt/pt2e/`. This changes the training code, so confirm with the user first.
2. Export to ONNX with **static shapes** (fixed batch size and input size):

```python
model.eval()
x = torch.randn(1, 3, H, W)
torch.onnx.export(model, x, "model.onnx", opset_version=18, do_constant_folding=True,
                  input_names=["input"], output_names=["output"])
```

3. Check the export: load it with onnxruntime and compare against PyTorch on the same input.

Dynamic dimensions cause "Unknown input dimension, not supported by TIDL". Detection models are the exception for the number of detections (see the meta-architecture docs in edgeai-tidl-tools).

## C. HuggingFace LLM, VLM or VLA

Use the `lmopt` environment (`cd edgeai-modeloptimizer/lmopt && ./setup.sh`).

| Model type | Exporter |
|---|---|
| LLM, VLM | `mobius` (default) |
| From an NVIDIA TensorRT-Edge-LLM flow | `trt_edgellm` |
| VLA, or models the others don't support | `native` (`--model-type` e.g. `qwen3`, `qwen3-vl`, `smolvla`, `pi05`, `gr00t-n17`, `alpamayo1`, `cosmos-reason2`, `cosmos3-edge-reasoner`, `cosmos3-edge-policy`) |

```bash
# Export and quantize (default: NVFP4 weights in FP8 containers, FP8 activations)
edgeai-lmopt export <hf_model_id> --output-dir onnx/<name> --exporter mobius --quantize
# VLA example
edgeai-lmopt export lerobot/pi05_libero_finetuned_v044 --exporter native --output-dir onnxs/pi05
# Check the output on ONNX Runtime
python examples/llm_infer.py -m onnx/<name>/llm -p "What is Edge AI?"
```

- Check `edgeai-modeloptimizer/lmopt/examples/supported_models.md` for tested models before starting.
- Calibration data for VLAs: `edgeai_lmopt/tools/download_libero.py` or `download_droid_subset.py`. These are large downloads, so ask first.
- `--trust-remote-code` runs code from the HuggingFace repo. Use it only when the user confirms they trust the repo.
- **tidlrunner support on this branch:** the `lmevaluate` and `lmdemo` commands are documented in `options.md`, but the `lm` module is commented out in `edgeai-tidlrunner/tidlrunner/edgeai_tidlrunner/runner/pipelines.py`. Run `tidlrunner-cli help` to check whether they are available before planning on them. If not, validate with the lmopt example scripts on ONNX Runtime and tell the user.
- References: `edgeai-modeloptimizer/lmopt/README.md`, `lmopt/edgeai_lmopt/README.md` (CLI), `lmopt/examples/README.md`.

## D. TensorFlow / Keras

Export to TFLite, or to ONNX with tf2onnx. TIDL supports both; ONNX is preferred.

## Hand-off

Report: the model file path, input names and shapes, whether shapes are static, and whether a config already exists. Then continue with `byom-config` (no config) or `byom-compile` (config exists).
