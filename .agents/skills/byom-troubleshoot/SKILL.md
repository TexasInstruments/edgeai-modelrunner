---
name: byom-troubleshoot
description: Diagnose errors in the TI BYOM flow - tidlrunner-cli compile or infer failures, TIDL unsupported layers, dynamic shapes, VX_ZONE_ERROR on the EVM, version mismatches, ONNX Runtime CHECK failed errors, wrong outputs or accuracy loss. Use whenever a tidlrunner, TIDL or prepare_model.py step fails or gives unexpected results.
---

# BYOM troubleshooting

## Method

1. Get the **exact** error text and the command that produced it. Run `python tools/agent/parse_compile_log.py <run_dir>` for a summary, then read `run.log` around the first real error.
2. Collect the context: `python tools/agent/check_env.py --device <DEVICE> --sdk <SDK>` for the environment and versions, plus the branch, the config used, and whether it ran on PC or EVM.
3. Explain the cause in plain words, propose one fix, apply it after the user agrees, and re-run the same command to confirm.

## Common fixes

| Symptom | Likely fix |
|---|---|
| `tidlrunner-cli: command not found` | Activate the tidlrunner env; run the setup script (`byom-setup`). |
| `Unrecognized configuration option` | `tidlrunner-cli <command> --help`, `docs/options.md`. |
| `invalid pipeline name` | Use a listed command (`tidlrunner-cli help`). Use `inspect` for layer-level analysis. |
| `Unknown input dimension, not supported by TIDL` | Re-export with static shapes (`byom-prepare-model`). |
| Layer `not supported by TIDL` | Check [operators.md](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/operators.md), use model surgery, deny-list the layer, or change the model. |
| Outputs wrong both with and without TIDL | Compare with `--tidl_offload 0`; fix the config (`byom-config`). |
| Accuracy drops only with TIDL | `byom-validate` step 4 (quantization tuning). |
| `VX_ZONE_ERROR` on EVM, zeros or random outputs | Check version and device match; re-read compile log; re-run with `--debug_level 2`. |
| EVM accuracy differs from PC emulation | Confirm identical artifacts and config; collect logs for an issue report. |
| `CHECK failed: (index) < (current_size_)` in your own app | Use the model from the work_dir and the session options from its `config.yaml`. |
| EVM can't clone the repo | Set `HTTPS_PROXY`, or use the NFS option (`byom-evm`). |
| Inference times on PC look wrong | Measure on the EVM; PC emulation gives estimates only. |

## More logs

- `--debug_level 1`: layer-level details.
- `--debug_level 2`: more detail.
- `--debug_level 3`–`6`: layer traces in `/tmp/`.

## Where to look next

- `edgeai-tidlrunner/tidlrunner/docs/faq.md`
- [edgeai-tidl-tools FAQ](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/faq.md) and [debugging.md](https://github.com/TexasInstruments/edgeai-tidl-tools/blob/master/docs/debugging.md)
- If still unresolved: [TI E2E forum](https://e2e.ti.com/support/processors-group/processors/f/processors-forum). Offer to draft the report with the exact command, versions, device and log excerpt. Do not post it for the user.
