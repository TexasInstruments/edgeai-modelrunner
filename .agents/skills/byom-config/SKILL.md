---
name: byom-config
description: Write an edgeai-tidlrunner config YAML for a user's ONNX or TFLite model - preprocessing (resize, crop, mean, scale, layout), dataloader and calibration data, task type, detection meta-architecture and postprocessing. Use when a model has no config yet, when outputs or accuracy are wrong because of preprocessing, or before compiling with real calibration data.
---

# BYOM: write a tidlrunner config

A config file is the recommended way to compile. It sets the preprocessing and calibration data. Without it, tidlrunner calibrates on random data.

## 1. Inspect the model

Use the tidlrunner environment.

```bash
python - /path/to/model.onnx <<'EOF'
import onnx, sys
m = onnx.load(sys.argv[1])
init = {i.name for i in m.graph.initializer}
for t in m.graph.input:
    if t.name in init: continue
    print("input ", t.name, [d.dim_value or d.dim_param for d in t.type.tensor_type.shape.dim], t.type.tensor_type.elem_type)
for t in m.graph.output:
    print("output", t.name, [d.dim_value or d.dim_param for d in t.type.tensor_type.shape.dim])
print("opset", [(o.domain, o.version) for o in m.opset_import])
EOF
```

Report the inputs, outputs and opset. Flag any dynamic dimension (a name instead of a number). Fix it before compiling (see `byom-prepare-model`).

## 2. Ask for what can't be read from the model

Preprocessing comes from the training code, not the ONNX file. Ask the user, or read it from their training or inference code if they point to it:

- Resize and crop sizes, and resize with padding (letterbox) or not.
- Mean and scale per channel. TIDL uses `(x - mean) * scale`, so scale = 1 / std. ImageNet values on 0-255 input: mean `[123.675, 116.28, 103.53]`, scale `[0.017125, 0.017507, 0.017429]`.
- Channel order (RGB or BGR → `reverse_channels`) and layout (`NCHW` or `NHWC`).
- Calibration and validation data: a folder of images or a known dataset (ImageNet, COCO, ...).

Wrong preprocessing is the most common cause of bad accuracy. Do not guess silently. State any assumed value to the user.

## 3. Start from the closest sample

| Task | Sample config |
|---|---|
| Classification | `edgeai-tidlrunner/data/configs/samples/models/vision/classification/imagenet1k/torchvision/mobilenet_v2_tv_config.yaml` |
| Detection (transformer) | `edgeai-tidlrunner/data/configs/samples/models/vision/detection/coco/hf-transformers/detr_fb_resnet50_800x800_simp_new_config.yaml` |
| Detection (other), segmentation | browse `edgeai-tidlrunner/data/configs/samples/models/vision/` and `edgeai-tidlrunner/data/configs/modelzoo/` |
| Audio | `edgeai-tidlrunner/data/configs/samples/models/audio/` |
| A modelhub model of the same family | its `<variant>_config.yaml` |
| Blank template | `edgeai-tidlrunner/data/templates/configs/param_template_config.yaml` |

Copy it next to the user's model as `<model>_config.yaml`. Set `session.model_path` (relative to the config file), `task_type`, `preprocess`, `session.input_mean`, `session.input_scale`, `session.input_data_layout` and `dataloader`. Remove `model_info.metric_reference` and `model_id` values that belong to the sample model.

Key fields (config field ↔ CLI option, from `options.md`):

| Config field | CLI option | Notes |
|---|---|---|
| `task_type` | `--task_type` | classification, detection, segmentation, ... |
| `dataloader.name` / `dataloader.path` | `--data_name` / `--data_path` | e.g. `image_classification_dataloader`, `coco_detection_dataloader`, `coco_segmentation_dataloader`. Generic formats: `docs/generic_datasets.md` |
| `preprocess.resize`, `crop`, `data_layout`, `reverse_channels`, `resize_with_pad` | same names | |
| `session.input_mean`, `session.input_scale` | `--input_mean`, `--input_scale` | |
| `session.runtime_options.tensor_bits` | `--tensor_bits` | 8 (fast) or 16 (accurate) |
| `session.runtime_options.advanced_options:calibration_frames` | `--calibration_frames` | default 12 |
| `session.runtime_options.object_detection:meta_arch_type` / `meta_layers_names_list` | `--meta_arch_type` / `--meta_arch_file_path` | for detection heads with a meta-architecture (SSD, YOLO, ...) |

## 4. Check the config without compiling the whole thing

Run a quick float check that uses the config's preprocessing and dataloader but no TIDL:

```bash
cd edgeai-tidlrunner
tidlrunner-cli infer --config_path /path/to/<model>_config.yaml --target_device <DEVICE> --tidl_offload 0 --num_frames 10
```

If the float outputs are wrong, the preprocessing or postprocessing is wrong. Fix it before quantization.

## Hand-off

Give the user the config path and a summary of the values that were assumed rather than confirmed. Then continue with `byom-compile`.

Reference: `edgeai-tidlrunner/tidlrunner/docs/user_guide.md`, `options.md`, `generic_datasets.md`, `deep_dive.md`.

## Example config files

See example config files given in edgeai-tidlrunner and edgeai-modelhub

- [edgeai-tidlrunner/data/configs/samples/models](../../../edgeai-tidlrunner/data/configs/samples/models/)
- [edgeai-tidlrunner/data/configs/modelzoo/models](../../../edgeai-tidlrunner/data/configs/modelzoo/models/) 
- [edgeai-modelhub/models](../../../edgeai-modelhub/models/)


