---
name: byom-validate
description: Validate a compiled TIDL model on PC host emulation - compare float and TIDL outputs, measure accuracy with tidlrunner-cli evaluate, find the layers that lose accuracy with tidlrunner-cli inspect, and tune quantization (16-bit layers, mixed precision, calibration). Use when checking that outputs are correct, when accuracy is lower than expected, or before moving a model to the EVM.
---

# BYOM: validate on PC

Run from `edgeai-tidlrunner/` in the tidlrunner environment, with the same config and `--target_device` used to compile.

## 1. Run the compiled model on PC

```bash
tidlrunner-cli infer --target_device <DEVICE> --config_path /path/to/<model>_config.yaml
```

Check that it runs without errors and that the outputs look sensible for a few inputs. Results go in the model's work_dir (`result.yaml`).

Do not report PC latency as real performance. PC emulation gives estimates only.

## 2. Separate preprocessing problems from quantization problems

Run the same config without TIDL (float, ONNX Runtime on CPU):

```bash
tidlrunner-cli infer --target_device <DEVICE> --config_path /path/to/<model>_config.yaml --tidl_offload 0
```

| Float (no TIDL) | TIDL | Cause |
|---|---|---|
| wrong | wrong | Preprocessing, postprocessing or dataset settings. Go back to `byom-config`. |
| correct | wrong or lower | Quantization loss. Continue with step 4. |
| correct | correct | Good. Measure accuracy (step 3). |

## 3. Measure accuracy

Needs real validation data with labels (see `edgeai-tidlrunner/examples/example_download_datasets.sh`, or `docs/generic_datasets.md` for custom data).

```bash
tidlrunner-cli evaluate --target_device <DEVICE> --config_path /path/to/<model>_config.yaml
tidlrunner-cli evaluate --target_device <DEVICE> --config_path /path/to/<model>_config.yaml --num_frames 1000   # larger sample
```

- The default `num_frames` is small (10). Use more frames for a meaningful number, and tell the user how many frames were used.
- Compare with the float result (`--tidl_offload 0`) and with the reference value in the model's README or `model_info.metric_reference`.
- Detection accuracy needs a low detection threshold (`--postprocess_detection_threshold 0.05`, `--postprocess_detection_top_k 500`). That setting is for measuring accuracy, not for real-time use.

## 4. Find and fix accuracy loss

```bash
tidlrunner-cli inspect --target_device <DEVICE> --config_path /path/to/<model>_config.yaml
```

This compiles and runs the model in several modes (TIDL, no-TIDL, 32-bit TIDL) and writes layer-level comparisons and `inspect/modelinspector.html` in the work_dir. Use it to find the first layers where the error grows.

Then try, in this order, re-compiling each time with a new `--run_label`:

1. **More and better calibration data**: representative images, `--calibration_frames` and `--calibration_iterations` higher (default 12).
2. **16-bit for the sensitive layers**: `--output_feature_16bit_names_list "<layer names>"`. Typical for the last layers of regression or box outputs.
3. **Automatic mixed precision**: `--mixed_precision_mode 1`.
4. **Calibration method**: `--accuracy_level` (0, 1 default, 2). For transformers, `--enable_tfr_optimization`.
5. **Whole model in 16-bit**: `--tensor_bits 16`, as a reference for the best reachable accuracy.
6. **Quantization-aware training** with torchmodelopt, or a pre-quantized QDQ model (`--prequantized_model`), if PTQ is not enough.

Report the accuracy and the speed cost of each change in a small table.

## Hand-off

Report: float accuracy, TIDL accuracy, frames used, the settings chosen, and the work_dir. Then continue with `byom-evm`. Accuracy on the EVM is expected to match PC emulation exactly; a mismatch is a bug worth reporting.

Reference: `edgeai-tidlrunner/tidlrunner/docs/faq.md` ("Model Accuracy"), [quantization.md](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/quantization.md), [debugging.md](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/debugging.md), `edgeai-tidlrunner/tidlrunner/edgeai_tidlrunner/modelinspector/README.md`.
