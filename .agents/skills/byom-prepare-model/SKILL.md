---
name: byom-prepare-model
description: Prepare a model for TIDL compilation - run a modelhub prepare_model.py, export a PyTorch model to ONNX, or optimize it with torchmodelopt. Use when the user has a model that is not yet an ONNX or TFLite file ready for compilation.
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

Not yet supported in this release. Tell the user that, and do not try to export or compile these models. Offer the other paths (modelhub, modelzoo, or an ONNX file).

## D. TensorFlow / Keras

Export to TFLite, or to ONNX with tf2onnx. TIDL supports both; ONNX is preferred.

## Hand-off

Report: the model file path, input names and shapes, whether shapes are static, and whether a config already exists. Then continue with `byom-config` (no config) or `byom-compile` (config exists).
