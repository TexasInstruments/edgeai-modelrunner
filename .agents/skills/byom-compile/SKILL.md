---
name: byom-compile
description: Compile a model with edgeai-tidlrunner (tidlrunner-cli compile) for a TI device, read the compile log, count subgraphs, find layers not offloaded to the C7x NPU, and fix compile failures with deny lists, model surgery, 16-bit layers or mixed precision. Use when compiling a model, when compilation fails, or when a compiled model has many subgraphs or runs slowly.
---

# BYOM: compile

Run everything from `edgeai-tidlrunner/` in the tidlrunner environment. Confirm the target device and SDK version match first (`byom-setup`).

## 1. Compile

```bash
cd edgeai-tidlrunner
# Recommended: with a config (real calibration data)
tidlrunner-cli compile --target_device <DEVICE> --config_path /path/to/<model>_config.yaml
# Quick check: model only, random calibration data (not for accuracy)
tidlrunner-cli compile --target_device <DEVICE> --model_path /path/to/model.onnx
# Compile and run on PC in one step
tidlrunner-cli compile+infer --target_device <DEVICE> --config_path /path/to/<model>_config.yaml
```

- Compilation can take minutes to much longer for large models. Run it in the background and wait for completion.
- An aggregate config (`configs.yaml`) compiles many models in parallel. Ask before starting one; use `--model_selection <regex>` to limit it.
- Output goes to `./work_dirs/{run_label}/compile/{target_device}/{tensor_bits}bits/<run_dir>/`. It contains `run.log`, `config.yaml` (the final resolved config), `param.yaml`, the artifacts folder, and `inspect/modelinspector.html`.

#### Notes
- edgeai-tidlrunner commands such as compile, infer etc can be run from any folder, but it is best that it is run from inside edgeai-tidlrunner 
- See example config files given in [edgeai-tidlrunner/data/configs/samples/models](../../../edgeai-tidlrunner/data/configs/samples/models/), [edgeai-tidlrunner/data/configs/modelzoo/models](../../../edgeai-tidlrunner/data/configs/modelzoo/models/) and [edgeai-modelhub/models](../../../edgeai-modelhub/models/)
- To check quickly whether any ONNX model compiles, run `tidlrunner-cli compile --model_path /path/to/model.onnx --target_device AM62A`. This uses random calibration data, so the outputs may not be as expected and are not suitable for measuring accuracy. It is still useful to see how the model compiles (for example, how many subgraphs it has) and to measure inference time on the device.
- For correct outputs, use a config file with suitable input dataset or dataloader settings. See the [user guide](../../../edgeai-tidlrunner/tidlrunner/docs/user_guide.md) and the [options reference](../../../edgeai-tidlrunner/tidlrunner/docs/options.md).


## 2. Read the result

Summarize the run with the helper script (from the repository root):

```bash
python tools/agent/parse_compile_log.py edgeai-tidlrunner/work_dirs/<...>/<run_dir>
python tools/agent/parse_compile_log.py edgeai-tidlrunner/work_dirs --json   # all runs, machine-readable
```

It reads `run.log`, `artifacts/tempDir/graphvizInfo.txt` and `result.yaml`, and gives the status (exit 1 on `FAIL`), errors, the last traceback line, TIDL versions, subgraph count, and the nodes that run on Arm grouped by op type and reason. Read `run.log` directly only when you need more context around an error.

**Report to the user:**

1. Success or failure, and the first real error.
2. tidl-tools version used (must match the EVM SDK).
3. **Number of subgraphs.** 1 is ideal. More than 3-4 needs attention. Above 16, layers beyond the 16th subgraph are not accelerated at all.
4. Layers that did not go to the NPU and the reason. The per-layer reasons are in the compile output, and the layer names TIDL used are in `artifacts/tempDir/*tidl_net.bin_netLog.txt`.
5. Point the user to `inspect/modelinspector.html` for an interactive view.
6. **Note**: When running only one model with tidlrunner-cli, the log is not written to run.log by default, but instead it is printed to the terminal. This is to make it easier to see the output in real time. If you want to save it to a file, redirect the output using `>` or `tee` or use the option --capture_log=1

## 3. Fix common problems

| Symptom | Fix |
|---|---|
| `Unknown input dimension, not supported by TIDL` | Re-export with static shapes (`byom-prepare-model`). |
| Unsupported operator | Check the version-specific [supported operators](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/operators.md). Model surgery (`--enable_model_surgery 1`, on by default) replaces some patterns; see [tidl-onnx-model-optimizer](https://github.com/TexasInstruments/edgeai-tidl-tools/tree/master/model-tools/tidl-onnx-model-optimizer). Otherwise change the model, or deny-list the layer. |
| One layer breaks compile or accuracy | `--deny_list_layer_type <OpType>` or `--deny_list_layer_name <name>` runs it on Arm. It works but is slower and adds subgraphs. |
| Many subgraphs | Replace or remove the unsupported ops in the model, so the graph stays on the NPU. |
| ONNX IR version too new | `--downgrade_onnx_ir_version` (temporary workaround). |
| Accuracy loss after quantization | Hand over to `byom-validate` (16-bit layers, mixed precision, calibration settings). |
| Detection model output wrong | Check `meta_arch_type` and the meta-architecture file ([od_meta_arch.md](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/od_meta_arch.md)). |

More detail: add `--debug_level 1` (or 2) and re-run. For everything else, `byom-troubleshoot`.

## 4. Precision options

| Option | Effect |
|---|---|
| `--tensor_bits 8` | Default. Fastest. |
| `--tensor_bits 16` | Whole model in 16-bit. More accurate, slower. |
| `--output_feature_16bit_names_list "<layer> <layer>"` | Only selected layers in 16-bit. Common for the last layers of regression or box outputs. |
| `--mixed_precision_mode 1` | Automatic selection of 16-bit layers (ONNX, `tensor_bits 8`). |
| `--preset_selection SPEED / ACCURACY / BALANCED` | Preset trade-off. |

Each option change needs a re-compile. Use `--run_label <name>` to keep runs apart in `work_dirs`.

## Hand-off

Give the user the work_dir path, subgraph count, offload issues and the tidl-tools version. Then continue with `byom-validate`.

Reference: `edgeai-tidlrunner/tidlrunner/docs/user_guide.md`, `options.md`, `faq.md`.
