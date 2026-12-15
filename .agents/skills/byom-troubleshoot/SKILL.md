---
name: byom-troubleshoot
description: Diagnose errors in the TI BYOM flow - tidlrunner-cli compile or infer failures, TIDL unsupported layers, dynamic shapes, VX_ZONE_ERROR on the EVM, version mismatches, ONNX Runtime CHECK failed errors, wrong outputs or accuracy loss. Use whenever a tidlrunner, TIDL, lmopt or prepare_model.py step fails or gives unexpected results.
---

# BYOM troubleshooting

## Method

1. Get the **exact** error text and the command that produced it. Run `python tools/agent/parse_compile_log.py <run_dir>` for a summary (errors, last traceback line, versions, layers on Arm), then read `run.log` around the first real error.
2. Collect the context: `python tools/agent/check_env.py --device <DEVICE> --sdk <SDK>` for the environment and versions, plus the branch, the config used, and whether it ran on PC or EVM.
3. Match against the table below. If it is not there, search the docs listed at the end.
4. Explain the cause in plain words, propose one fix, apply it after the user agrees, and re-run the same command to confirm.

## Known problems

| Symptom | Likely cause | Fix |
|---|---|---|
| `tidlrunner-cli: command not found` | Wrong environment, or setup not run | Activate the tidlrunner env, run the setup script (`byom-setup`). |
| `Unrecognized configuration option` | Option name typo, or not valid for this command | `tidlrunner-cli <command> --help`, `docs/options.md`. |
| `invalid pipeline name` | Command not registered on this branch (e.g. `lmevaluate`, `lmdemo`, `analyze`) | Use a listed command (`tidlrunner-cli help`). Use `inspect` for layer-level accuracy analysis. |
| `Unknown input dimension, not supported by TIDL` | Dynamic shapes | Re-export with static shapes (`byom-prepare-model`). |
| Layer `not supported by TIDL` | Operator or configuration not supported in this version | Check [operators.md](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/operators.md), model surgery, change the model, or `--deny_list_layer_type` / `--deny_list_layer_name`. |
| Many subgraphs, slow model | Layers falling back to Arm | Find them in the compile output and `artifacts/tempDir/*tidl_net.bin_netLog.txt`, then fix the model (`byom-compile`). |
| Outputs wrong both with and without TIDL | Preprocessing / postprocessing | Compare with `--tidl_offload 0`; fix the config (`byom-config`). |
| Accuracy drops only with TIDL | Quantization | `byom-validate` step 4. |
| `VX_ZONE_ERROR` on EVM, zeros or random outputs | Artifacts from another tidl-tools version or device, compile warnings ignored, or not enough memory | Check version and device match, re-read compile log. Re-run with `--debug_level 2` after `source /opt/vision_apps/vision_apps_init.sh` on the EVM. |
| EVM accuracy differs from PC emulation | Bug, or different model / config | Confirm identical artifacts and config; collect logs for an E2E or issue report. |
| `CHECK failed: (index) < (current_size_)` in your own app | Different `.onnx` than the one compiled, or different `graph_optimization_level` | Use the model from the work_dir and the session options from its `config.yaml`. |
| EVM can't clone the repo | Proxy | Set `HTTPS_PROXY`, or use the NFS option (`byom-evm`). |
| Inference times on PC look wrong | PC emulation gives estimates | Measure on the EVM. |
| nvfp4 LLM fails in ONNX Runtime | ORT version | See the note in `edgeai-tidlrunner/data/configs/samples/llm_evaluate.yaml` and `lmopt/README.md` (`convert-for-onnxrt`). |

## More logs

- `--debug_level 1`: layer-level details (and layer performance on the EVM).
- `--debug_level 2`: more detail; on the EVM run `/opt/vision_apps/vision_apps_init.sh` in another terminal to see C7x messages.
- `--debug_level 3`–`6`: layer traces in `/tmp/`, for comparing fixed and float layer outputs.

## Where to look next

- `edgeai-tidlrunner/tidlrunner/docs/faq.md`
- [edgeai-tidl-tools FAQ](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/faq.md) and [debugging.md](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/debugging.md)
- `edgeai-modeloptimizer/lmopt/README.md` for language model export
- If still unresolved: [TI E2E forum](https://e2e.ti.com/support/processors-group/processors/f/processors-forum). Offer to draft the report with the exact command, versions, device and log excerpt. Do not post it for the user.
