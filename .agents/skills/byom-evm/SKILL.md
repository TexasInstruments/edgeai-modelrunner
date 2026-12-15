---
name: byom-evm
description: Run a compiled TIDL model on a TI EVM or device - install edgeai-tidlrunner on the EVM, copy the artifacts or mount them over NFS, run inference, evaluation and benchmarks with tidlrunner-cli, and explain the latency, FPS and DDR numbers. Use when moving a compiled model to hardware, measuring real performance, or deploying the artifacts in an application.
---

# BYOM: run on the EVM

**Every action on the EVM, SSH, file copy, NFS or `/etc/exports` change needs the user's confirmation first.** Ask for the EVM IP address and confirm the user owns the board.

## 1. Before starting

- The model was compiled for the same device as the EVM (`--target_device`).
- The tidl-tools version used to compile matches the SDK on the EVM (see `byom-setup`).
- The model ran correctly on PC (`byom-validate`).

## 2. Get tidlrunner and the artifacts onto the EVM

Pick one with the user.

**Option 1: copy** (the EVM needs network access to clone)

```bash
# On the EVM: clone edgeai-tidlrunner to /opt/edgeai-tidlrunner (same branch as the PC), then
cd /opt/edgeai-tidlrunner && ./setup_runner_evm.sh
# On the PC: copy artifacts and the model / input data
scp -r work_dirs/ root@<EVM_IP>:/opt/edgeai-tidlrunner/work_dirs/
scp -r data/ root@<EVM_IP>:/opt/edgeai-tidlrunner/data/
```

**Option 2: NFS mount** (no copying, good during development, works when the EVM can't reach GitHub)

```bash
# On the PC (needs sudo; ask first)
sudo apt install nfs-kernel-server
# add to /etc/exports:  /path/to/edgeai-tidlrunner <EVM_IP>(rw,sync,no_subtree_check,no_root_squash)
sudo exportfs -a && sudo systemctl restart nfs-kernel-server
# On the EVM
mkdir -p /opt/edgeai-tidlrunner
mount -t nfs <PC_IP>:/path/to/edgeai-tidlrunner /opt/edgeai-tidlrunner
cd /opt/edgeai-tidlrunner && ./setup_runner_evm.sh
```

Model loading over NFS can be slow at start-up. It does not affect inference time on the NPU.

Keep paths the same as on the PC, so the same config and work_dir are found.

## 3. Run

On the EVM, from `/opt/edgeai-tidlrunner`, with the same config or model path used to compile:

```bash
tidlrunner-cli infer --target_device <DEVICE> --config_path <config.yaml> --display_benchmark
tidlrunner-cli evaluate --target_device <DEVICE> --config_path <config.yaml>          # accuracy on device
tidlrunner-cli infer --target_device <DEVICE> --model_path <model.onnx> --data_name random_dataloader --display_benchmark   # latency only
```

`infer` needs the compiled artifacts in `work_dirs/`. It does not compile on the EVM.

## 4. Read the results

Results are saved in `result.yaml` in the model's work_dir. `python tools/agent/parse_compile_log.py <run_dir>` prints them along with the subgraph count. Present them as a table:

| Field | Meaning |
|---|---|
| `infer_time_core_ms` | Core model latency. Best case for an optimized application. Use this as the headline number. |
| `infer_time_invoke_ms` | Wall-clock time from Python, including overhead. |
| `infer_time_subgraph_ms` | Sum of subgraph times, without data copies. |
| `ddr_transfer_mb` | DDR read + write per inference. |
| `perfsim_gmacs` | Model compute after TIDL optimization. |

FPS ≈ 1000 / `infer_time_core_ms`. The C7x clock affects the numbers (AM62A defaults to 850 MHz). Check with `k3conf dump processors | grep C7`. System load, especially DDR, lowers performance in a real application.

If accuracy on the EVM differs from PC emulation, treat it as a bug (`byom-troubleshoot`).

## 5. Deploy in an application

- Use the same `.onnx` model file from the work_dir and the same artifacts.
- Use the same ONNX Runtime session options as tidlrunner, especially `onnxruntime:graph_optimization_level` (see `config.yaml` in the work_dir). A mismatch causes a protobuf `CHECK failed` error at start-up.
- Runtimes and examples: [edgeai-tidl-tools](https://github.com/TexasInstruments/edgeai-tidl-tools), and the SDK application examples (edgeai-gst-apps, edgeai-tiovx-apps).
- `tidlrunner-cli package` packages artifacts for deployment.

Reference: `edgeai-tidlrunner/tidlrunner/docs/running_on_evm.md`, `faq.md` ("How do I see my model's performance?").
