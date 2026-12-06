# Predator mode control

This project is an incremental native Linux controller for the Acer Predator Helios Neo 16 PHN16-73-96SW. The current implementation contains only a passive JSON status command. Profile writes, the privileged service, HID button handling, and the dashboard are tracked in [GitHub issues](https://github.com/fnaufel/predator-mode-control/issues/1).

The CLI reads the stock `acer_wmi` platform-profile handler, Acer hwmon readings, and NVIDIA PCI runtime state from sysfs. It does not invoke `nvidia-smi`, NVML, CUDA, or a privileged service. A suspended GPU's Acer temperature is reported as unavailable instead of 0 °C. The command never applies the boot-time Balanced workaround; that belongs to a later, authorized service slice.

## Run without installing

From the repository root on the Acer Predator:

```bash
PYTHONPATH=src python3 -m predator_controller status --json
```

The command emits one JSON object with schema version, UTC observation time, profile, Acer sensors, and GPU runtime state. Each sensor carries a value or `null`, unit, status, and reason. Missing or ambiguous hardware is reported as unavailable. The initial command supports `status --json` only.

## Mocked tests

These tests use a temporary fake filesystem and do not need root or Acer hardware:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Predator-only passive validation

Run these checks on the actual Acer Predator, with its usual AC adapter connected and no workload that intentionally wakes the discrete GPU. They are read-only. Do not use `nvidia-smi` as a monitor during this check.

```bash
cat /sys/module/acer_wmi/parameters/predator_v4
cat /sys/bus/pci/devices/0000:01:00.0/power_state
cat /sys/bus/pci/devices/0000:01:00.0/power/runtime_status
PYTHONPATH=src python3 -m predator_controller status --json
cat /sys/bus/pci/devices/0000:01:00.0/power_state
cat /sys/bus/pci/devices/0000:01:00.0/power/runtime_status
```

The PCI address above was observed on the target and is a diagnostic example; the CLI discovers the display-controller function by vendor and class. Repeat the status command while the GPU is idle and confirm that its PCI state can remain or return to `D3cold` and `suspended`. Share the JSON and before/after states for hardware acceptance. If profile status is unavailable with `profile_not_supported` immediately after boot, record it; this read-only slice does not change the profile. Mocked test success does not establish hardware acceptance.
