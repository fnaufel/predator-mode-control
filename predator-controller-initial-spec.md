# Predator Linux Controller — initial specification and engineering hand-off

**Status:** Initial specification for refinement with Codex and Matt Pocock's development skills

**Date:** 2026-12-05

**Target:** Acer Predator Helios Neo 16 PHN16-73-96SW, Lubuntu 26.04.1 LTS

**Working project name:** `predator-mode-control` (provisional); proposed command: `predator`

## 0. How to use this document

This is a standalone hand-off from the conversation in which we installed Lubuntu on the new Predator, investigated its native Linux hardware controls, and experimentally validated the important interfaces. It is intended as the input to a local coding agent, not as a claim that any controller or GUI has already been implemented.

Distinguish throughout:

- **Observed / validated:** directly reported by the owner from this machine, including command output and physical observations.
- **Reference / hypothesis:** findings from source inspection or another owner's machine, or an interpretation of observations. Do not treat these as local measurements.
- **Proposed:** design decisions recommended during the conversation or made to make this hand-off actionable. They are open to refinement before implementation.
- **Pending:** not yet tested or not known.

The main decision already made is to implement our own lightweight controller and GUI rather than install Predator Sense for Linux or replace the native Acer driver. Do not start by writing a large monolithic application. Use the spec to derive a small initial vertical slice, refine requirements with the owner where necessary, then create testable issues and implement incrementally. The owner uses Codex locally and Matt Pocock's skills; do not assume a specific version or name of a skill, or a particular repository layout already exists.

## 1. Problem and goals

Acer's Windows PredatorSense application is no longer available on this machine because Windows has been erased. The stock Linux `acer_wmi` driver, with one opt-in module parameter, already provides most of the important firmware controls. However:

1. The firmware profile cannot be read immediately after boot until a valid profile is explicitly written.
2. The dedicated physical performance-mode button emits a raw HID report, but Linux does not cycle the profiles in response to it.
3. The separate PredatorSense key is recognized by evdev as `KEY_PRESENTATION` (425), which is outside the traditional X11 keycode range; a desktop shortcut needs a compatible mapping or an event bridge.
4. The native sensor labels are generic; there is no convenient unified GUI or CLI for the validated interfaces.
5. Generic NVIDIA telemetry tools can wake the sleeping discrete GPU, wasting power; the Acer hwmon interface provides a way to monitor its temperature without preventing suspension.

### Desired outcome

A small, auditable Linux controller and unprivileged graphical dashboard that make the Predator's existing firmware functionality convenient to use. The controller should initialize a sensible boot profile, implement physical mode-button cycling, provide a scriptable CLI, and support a GUI that can be launched by the PredatorSense key. It should be suitable for reproducible scientific-computing benchmarks and for normal desktop usage.

### Non-goals for the initial implementation

- Replacing, patching, blacklisting, or unloading the stock Acer driver as part of normal operation.
- Installing `facer`, Linuwu-Sense, a companion DKMS module, or unofficial kernel patches.
- Reimplementing PredatorSense's entire feature set or supporting every Acer model.
- Direct embedded-controller writes, ACPI method experimentation, arbitrary raw HID output, or undocumented register writes.
- Setting CPU MSR/MMIO power limits directly, NVIDIA power limits, clock offsets, governors, EPP, CPU turbo, fan PWM, or custom curves.
- Changing Secure Boot, CPU vulnerability mitigations, GPU driver versions, PRIME configuration, or BIOS settings.
- Automatic workload/game detection or AC/battery-triggered profile changes in the initial version.
- Running benchmarks as part of the GUI, or implementing a full benchmark suite, Conky migration, battery control, keyboard RGB control, or tray app in the MVP.

## 2. Environment and constraints

### 2.1 Hardware inventory

| Item | Value |
|---|---|
| Manufacturer / family | Acer Predator Helios Neo 16 |
| Commercial model | PHN16-73-96SW |
| Acer P/N | NH.U2PAL.002 (previously confirmed against Acer product page) |
| DMI product | Predator PHN16-73 |
| Motherboard | Macan_ARX |
| BIOS | Insyde V1.28, 2026-07-20 |
| Embedded controller | 1.08 (pre-install inventory) |
| CPU | Intel Core Ultra 9 275HX, Arrow Lake-HX, 8 P-cores + 16 E-cores, 24 cores / 24 threads |
| RAM | One 32 GiB Micron DDR5 SO-DIMM, MTC16C2085S1VC64BD1, 6400 MT/s |
| dGPU | NVIDIA GeForce RTX 5070 Laptop GPU (Blackwell), nominal 8 GiB GDDR7, 8151 MiB reported by driver |
| iGPU | Intel Graphics, PCI ID 8086:7d67; `i915` initialized in the Linux log |
| dGPU PCI ID | 10de:2d58; PCI BDF on this installation `0000:01:00.0` |
| Display | 2560 × 1600; advertised maximum 240 Hz (actual operation not yet validated) |
| SSD | HFS001TEJ9X125N, 1 TB class, 953.87 GiB, NVMe |
| Wi-Fi | Killer Wi-Fi 6E AX1675i, `iwlwifi` |
| Ethernet | Killer E3100G 2.5 GbE, `r8169` |
| Audio | Realtek ALC245; Intel SOF |
| Power adapter | Original 230 W AC adapter (Acer specification) |
| Battery | 90 Wh (Acer specification) |

Unique serial numbers, network addresses, and BitLocker recovery information are deliberately omitted; none is needed to implement the controller. The owner primarily uses the machine plugged into AC power on a desk, including scientific Python/PyTorch development, and wants a dependable, minimally modified Linux baseline.

### 2.2 Software baseline

| Item | Observed configuration |
|---|---|
| OS | Lubuntu 26.04.1 LTS, x86-64 |
| Kernel | `7.0.0-44-generic` |
| Desktop | LXQt / Xorg (Xorg observed in `nvidia-smi`); owner has experience with Openbox and custom keyboard mappings |
| Boot | UEFI, Secure Boot/lockdown active during testing |
| Acer kernel driver | Stock `acer_wmi`, in-tree, GPL, signed |
| NVIDIA driver | `620.73.04`, open kernel module, Ubuntu packaged |
| NVIDIA package | `nvidia-driver-620-open`; prebuilt `linux-modules-nvidia-620-open-7.0.0-44-generic` |
| NVIDIA kernel license | `Dual MIT/GPL` |
| NVIDIA CUDA UMD version | 13.5 (driver capability, NOT proof of installed CUDA toolkit) |
| PRIME | `on-demand` |
| `nvidia-powerd` | enabled and running, daemon version 2.0 (build 1) |
| `lm-sensors` | available and working |
| `evtest` | available and working |
| `powerprofilesctl` | not found when tested |
| Owner tooling | Python, uv, Codex CLI, Emacs, Kitty, Conky; prefers not to use conda |

Do not change this baseline to install the controller. The NVIDIA open kernel module is open source, not the entire NVIDIA userspace stack. No CUDA toolkit is required by the controller.

### 2.3 Installation history relevant to the baseline

Intel VMD was disabled in BIOS to resolve SSD detection problems in the Lubuntu live environment (same symptoms as Launchpad bug #2166325). Calamares initially waited for its partition module and erroneously reported no Internet connection. NetworkManager reported full connectivity; the SSD was accessible and no NVMe timeout/reset/I/O errors were present in the supplied kernel log. The partition module eventually completed; the Internet requirement was nonmandatory. Lubuntu installation succeeded. These are historical issues, not tasks for the controller. Do not alter VMD or storage configuration.

## 3. Native Acer driver: validated setup

At first, `/sys/class/platform-profile/` existed but was empty, and `/sys/firmware/acpi/platform_profile*` did not exist. The stock `acer_wmi` was already loaded. `modinfo acer_wmi` showed the following parameters:

```text
mailled                         int
brightness                      int
threeg                          int
force_series                    int
force_caps                      int
ec_raw_mode                     bool
cycle_gaming_thermal_profile    bool
predator_v4                     bool
```

Initial live parameter values:

```text
brightness:-1
cycle_gaming_thermal_profile:Y
ec_raw_mode:N
force_caps:-1
force_series:0
mailled:-1
predator_v4:N
threeg:-1
```

Temporary test (performed successfully):

```bash
sudo modprobe -r acer_wmi && sudo modprobe acer_wmi predator_v4=1
```

This registered the platform-profile handler and Acer hwmon sensors. The owner subsequently made the change permanent and rebooted:

```bash
# Already performed. Do not overwrite blindly in an installer.
echo 'options acer_wmi predator_v4=1' | sudo tee /etc/modprobe.d/acer-predator.conf
sudo update-initramfs -u
```

After reboot, `cat /sys/module/acer_wmi/parameters/predator_v4` returned `Y`, and fan/temperature monitoring remained available. The project should check for this prerequisite; if absent, explain how to enable it rather than silently changing kernel configuration. Do not require `ec_raw_mode=1`, `force_caps`, or other undocumented options.

## 4. Platform profiles

### 4.1 Authoritative interface

The class-based interface is preferred:

```text
/sys/class/platform-profile/platform-profile-0/name       -> acer-wmi
/sys/class/platform-profile/platform-profile-0/choices    -> low-power quiet balanced balanced-performance performance
/sys/class/platform-profile/platform-profile-0/profile    -> current profile (read/write)
```

Legacy aggregate ACPI interface (also validated after initialization):

```text
/sys/firmware/acpi/platform_profile
/sys/firmware/acpi/platform_profile_choices
```

The class instance suffix `0` is not a stable identifier. Discover the handler by reading `name` and matching `acer-wmi`, then use that handler's `profile` and `choices`. If only a legacy interface is available, a fallback can be considered, but the aggregate interface can include other handlers; do not blindly write it when there are multiple providers. Do not assume another Acer laptop has identical choices. Reject missing, ambiguous, unsupported, or unwritable handlers clearly.

### 4.2 Human-readable mapping

| CLI / GUI name | Linux profile string | Acer commercial name | Firmware index (reference only) |
|---|---|---|---:|
| `eco` | `low-power` | Eco | 6 |
| `quiet` | `quiet` | Quiet | 0 |
| `balanced` | `balanced` | Balanced | 1 |
| `performance` | `balanced-performance` | Performance | 4 |
| `turbo` | `performance` | Turbo | 5 |

The firmware indices were reported in earlier source/reverse-engineering research, not independently read on this machine. The controller must **not use these raw numeric indices**. Use standard Linux profile strings. Pay special attention to the naming collision: the CLI `performance` means Acer Performance (`balanced-performance`), while the Linux string `performance` means Acer Turbo. Keep user aliases and raw values explicit and separate in the API, GUI and logs.

### 4.3 Boot-time read-back issue and workaround

Before the first explicit profile write after enabling `predator_v4`, both class and legacy `profile` files fail to read:

```text
Operation not supported
```

Kernel log:

```text
platform_profile: Failed to get profile for handler acer-wmi
```

Reading as root does not fix this. `choices` is readable. The error is consistent with `EOPNOTSUPP`, not permission denial. Earlier speculation that the firmware was in raw profile 2 / a 45 W boot state is **not established** and was weakened by the measured 70 W MMIO PL1. Do not infer a raw profile index or silently equate a 70 W limit with a successful profile read.

The validated workaround:

```bash
printf '%s\n' balanced | sudo tee /sys/class/platform-profile/platform-profile-0/profile
cat /sys/class/platform-profile/platform-profile-0/profile
cat /sys/firmware/acpi/platform_profile
```

Both reads subsequently return `balanced`. The issue returned on reboot even with `predator_v4=Y`, and the same explicit write fixed it again. It is reproducible on this installation. Initial CPU power limits before the first profile write during the original session were 70 W / 160 W / 291 W (MMIO); the analogous pre-write measurement after the reboot was requested but not supplied.

**Proposed behavior:** a system service selects Balanced once per service startup at boot (configurable default), verifies read-back, and then leaves profile decisions to the user. Whether to preserve a valid existing profile on later manual service restarts versus resetting to the default should be decided during refinement; recommended: do not overwrite a valid user-selected profile on daemon reconnect/resume or routine restart. Do not periodically force Balanced. If the profile becomes unreadable after resume, report it and provide a bounded recovery policy; post-resume behavior is not yet validated on hardware.

### 4.4 Confirmed profile changes

The owner tested all five profiles with AC connected, a light workload, and approximately 30 s after each change. Exact observed profile read-back succeeded for each. The physical performance-mode button changed color each time (individual colors not recorded). Firmware controls CPU power limits, GPU power ceilings and fan behavior together.

| Profile | Test time (local, 2026-12-05) | CPU PL1 (W) | CPU PL2 (W) | CPU PL4 (W) | GPU current ceiling (W) | GPU default (W) | GPU max (W) | CPU fan (RPM) | GPU fan (RPM) | CPU temp (°C) | GPU temp (°C) | External temp (°C) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Balanced | 19:25:45 | 70 | 160 | 291 | 93.81 | 80 | 115 | 1594 | 1621 | 53 | 44 | 42 |
| Quiet | 19:26:45 | 55 | 160 | 291 | 83.31 | 80 | 115 | 0 | 0 | 58 | 45 | 42 |
| Eco | 19:27:37 | 55 | 160 | 291 | 82.92 | 80 | 115 | 0 | 0 | 60 | 46 | 42 |
| Performance | 19:28:45 | 95 | 160 | 291 | 105.00 | 80 | 115 | 1715 | 1793 | 56 | 46 | 43 |
| Turbo | 19:29:51 | 115 | 160 | 291 | 115.00 | 80 | 115 | 1733 | 1777 | 57 | 45 | 42 |

These were sequential snapshots, not sustained-load tests. The GPU readings were obtained by `nvidia-smi -q -d POWER`, which wakes the GPU. The GPU ceiling is dynamic and is **not actual consumption or guaranteed sustained TGP**. Fan RPM and temperatures depend on recent activity, ambient temperature, firmware hysteresis, and sample order. Both fans reported 0 RPM in Quiet and Eco; this is consistent with passive cooling, not proof of a complete fan curve. Turbo does not imply maximum fan RPM at idle. The full 115 W GPU ceiling was observed, but sustained 115 W operation has not been tested.

The earlier reference from another PHN16-73 / BIOS V1.26 predicted Eco PL1=45 W / PL2=50 W and identical CPU limits for the other four profiles. On this machine with AC power, Eco instead gave 55 W / 160 W. Possible reasons include firmware changes, AC/battery policy, or different initialization. None has been proven. Do not enforce the reference values or treat this discrepancy as a failed write when read-back succeeds. Eco behavior on battery is pending.

## 5. RAPL CPU power limits and telemetry

Linux provides both MSR and MMIO package power-cap interfaces. Discover package domains using `name` (`package-0`) rather than assuming a universal path. The actual paths on this machine are:

```text
/sys/class/powercap/intel-rapl:0/                 package-0 (MSR)
/sys/class/powercap/intel-rapl:0:0/               core
/sys/class/powercap/intel-rapl:0:1/               uncore
/sys/class/powercap/intel-rapl:1/                 psys
/sys/class/powercap/intel-rapl-mmio:0/            package-0 (MMIO)
```

Before explicitly selecting a profile, both package `enabled` files were `1` (verified in the initial test session), and the following limits were observed:

| Constraint | MSR package | MMIO package |
|---|---:|---:|
| `long_term` / PL1 | 200 W | 70 W |
| `short_term` / PL2 | 160 W | 160 W |
| `peak_power` / PL4 | not exposed | 291 W |
| PL1 time window | 55.967744 s | 55.967744 s |
| PL2 time window | 0.002440 s | 0.002440 s |
| PL4 time window | — | unavailable (`No data available`) |

The tighter enabled MMIO PL1 is the useful indicator of the firmware profile on this machine. Do not display the MSR 200 W as the sustained CPU power budget or confuse the platform `psys` domain with package power. These are configured limits, not measurements of actual power.

Relevant files are `constraint_N_name`, `constraint_N_power_limit_uw`, `constraint_N_time_window_us`, `enabled`. Values are in microwatts and microseconds. Identify constraints by name, not by numeric suffix alone. A missing/unsupported time window is expected for peak power. Zero core/uncore limits are not evidence that the CPU is off. `psys` was reported as 310 W in the supplied output, but is not required by the MVP.

Optional later telemetry: CPU package power can be estimated from the difference in successive `energy_uj` readings divided by elapsed monotonic time, with wrap handling using `max_energy_range_uj`. Check actual file availability and access permissions; energy counters have not been tested in this conversation. Do not sum overlapping package and subdomain counters. Do not write any RAPL attribute.

## 6. Native hardware monitoring

After `predator_v4=1`, a hwmon device with name `acer` appeared (initially `hwmon9`; number is unstable). `sensors` identifies it as `acer-isa-0ace`. Locate it by reading `/sys/class/hwmon/hwmon*/name` and selecting exactly `acer`. Re-discover after reboot or device removal.

| Attribute | Meaning (upstream Linux 7.0 mapping) | Units | Access |
|---|---|---|---|
| `fan1_input` | CPU fan | RPM | read-only |
| `fan2_input` | GPU fan | RPM | read-only |
| `temp1_input` | CPU temperature | millidegrees Celsius | read-only |
| `temp2_input` | GPU temperature | millidegrees Celsius | read-only |
| `temp3_input` | External temperature sensor | millidegrees Celsius | read-only |

The driver exposed no `fan*_label`, `temp*_label`, or `pwm*` files in the observed directory. Sensor meanings were identified from upstream source; CPU/GPU temperature readings were cross-checked with `coretemp` / NVIDIA telemetry. The precise physical location of the external sensor is unknown. Label it **External sensor**, not ambient/room temperature. Manual fan control and custom curves are unavailable via this observed stock interface. RPM 0 is a valid measured reading; it is not a missing value.

Additional useful hwmon devices: `coretemp` (CPU package and individual cores), `nvme` (Composite temperature), `iwlwifi_1`, `r8169_0_8200:00`, `BAT1`, `acpitz`. Discover by name/labels and only expose validated semantics. `sensors` reported all 24 core temperatures, package high/crit 105 °C, typical idle core temperatures 40–44 °C, and NVMe composite ~44–46 °C. Those are observed baseline values, not universal alarm thresholds. The GUI need not expose every core in its first version.

### 6.1 Optional lm-sensors labels

A local config file such as `/etc/sensors.d/acer-predator.conf` could contain:

```conf
chip "acer-isa-*"
    label fan1 "CPU fan"
    label fan2 "GPU fan"
    label temp1 "CPU temperature"
    label temp2 "GPU temperature"
    label temp3 "External sensor"
```

This is a proposed convenience, not yet installed/tested. The controller should read sysfs directly and not depend on parsing localized `sensors` output or on this configuration. Verify `sensors` formatting after optional installation; do not overwrite existing user configuration.

## 7. NVIDIA runtime power management: critical invariant

The current NVIDIA stack supports fine-grained runtime D3 and powers off VRAM when idle. Observed:

```text
Runtime D3 status:          Enabled (fine-grained)
Video Memory:               Off
GPU Hardware Support:
 Video Memory Self Refresh: Supported
 Video Memory Off:          Supported
S0ix Power Management:
 Platform Support:          Supported
 Status:                    Disabled
Notebook Dynamic Boost:     Supported
```

`prime-select query` -> `on-demand`. `nvidia-powerd` is active with a D-Bus connection. Do not change these settings.

### 7.1 GPU identity and safe status

```text
/sys/bus/pci/devices/0000:01:00.0/power_state           -> D3cold when asleep
/sys/bus/pci/devices/0000:01:00.0/power/runtime_status  -> suspended when asleep
```

The NVIDIA BDF is known on this installation, but production discovery should use PCI vendor `0x10de` and display-controller class (not the NVIDIA HDMI audio function), with a clear override or error on ambiguity. Never invoke `nvidia-smi` merely to discover the GPU. The procfs path `/proc/driver/nvidia/gpus/*/power` was used for diagnostics; do not assume its directory name uses the same domain width as NVIDIA-SMI.

### 7.2 Non-invasive temperature monitoring experiment (validated)

| Measurement | Before `nvidia-smi` | After `nvidia-smi` |
|---|---:|---:|
| GPU PCI state | D3cold | GPU awakened by query |
| Acer CPU temperature | 46 °C | 53 °C |
| Acer GPU temperature | 0 °C | 41 °C |
| NVIDIA reported GPU temp | not queried | 42 °C |
| Acer external temp | 42 °C | 42 °C |
| CPU fan | 1594 RPM | 1596 RPM |
| GPU fan | 1629 RPM | 1618 RPM |

The owner subsequently left `watch` polling Acer sensors and PCI power state once per second, and confirmed the GPU returned to D3cold even while being monitored. GPU suspension also worked after the performance-profile tests. This is a key design requirement: our normal controller and GUI should preserve this behavior.

Display **Asleep / D3cold**, not `0 °C`, when the GPU is confirmed suspended. If the state is unknown or active but the temperature is zero, mark the reading unavailable or invalid rather than asserting the GPU is asleep. Handle races between reading state and reading the sensor; the device may change state during a snapshot.

### 7.3 NVIDIA telemetry policy

- Default status/GUI/tray/background monitoring must not run `nvidia-smi`, initialize NVML/CUDA/OpenGL on the dGPU, invoke `prime-run`, or hold a persistent dGPU session. Read safe sysfs and Acer hwmon only. Run the GUI on the ordinary integrated-graphics desktop.
- GPU utilization, current power draw, VRAM usage, clock speeds and current NVIDIA power ceiling are **not** available from the validated passive interface. Show unavailable / not sampled by default rather than substituting a guessed value or calling NVIDIA tools automatically.
- An explicit user action (e.g. `predator status --gpu-details` or GUI button “Query NVIDIA GPU (may wake GPU)”) may perform a bounded one-shot `nvidia-smi` query. Optional active-only detailed polling is a later enhancement and needs a real suspend test; a prior active-state check alone cannot guarantee a query won't wake the GPU due to races.
- Use a subprocess timeout and no shell interpolation; parse supported structured queries where feasible. Handle missing executable, failures and N/A. Distinguish power draw (W), current ceiling (W), default and maximum ceiling. Never call `nvidia-smi -pl` or modify NVIDIA settings.
- `nvidia-smi` earlier showed 8151 MiB total, 15 MiB used, 40–42 °C, about 11–14 W after wake, P2; the transient sample is not true suspended idle power. Max ceiling 115 W, default 80 W, current ~93 W in Balanced. Do not use these as constant live data.

## 8. Physical buttons and keyboard lighting events

### 8.1 Physical mode-switch button (not the PredatorSense keyboard key)

Stock profile selection works and changes the button's illumination. Pressing the physical button alone, briefly, held down, or combined with Shift/Ctrl/Alt/Meta/PredatorSense did not change the active profile. The stock module had `cycle_gaming_thermal_profile=Y`; nevertheless it did not act on this particular button. The raw HID mechanism was then confirmed locally.

HID discovery on the actual machine:

```text
/dev/hidraw0   HID_ID=0018:00002808:00000352  HID_NAME=3231303153435446:00 2808:0352
/dev/hidraw1   HID_ID=0018:00001025:0000174B  HID_NAME=1025174B:00 1025:174B
/dev/hidraw2   HID_ID=0018:00000CF2:00005130  HID_NAME=ENEK5130:00 0CF2:5130
```

Target `hidraw1` had:

```text
HID_ID=0018:00001025:0000174B
HID_NAME=1025174B:00 1025:174B
HID_PHYS=i2c-1025174B:00
MODALIAS=hid:b0018g0001v00001025p0000174B
```

`0018` is the I2C HID bus type. Discover the device by exact parsed vendor/product (and bus when applicable), not `hidraw1` or substring matching. If there are multiple matches, use stable identity / explicit selection; do not open arbitrary devices. Device numbers may change after suspend/reboot.

| Action | Observed input report |
|---|---|
| Physical mode-switch button press | `04 85 ff` (3 bytes; decimal 4,133,255) |
| Holding mode button | no repeated report |
| Pressing again | appears to have a refractory period of a couple seconds (not quantified) |
| Fn+F11 (decrease keyboard lighting) | `04 7d ff` |
| Fn+F12 (increase keyboard lighting) | `04 7c ff` |
| PredatorSense keyboard key | no report on this device |

Use a read-only open and one `os.read(fd, 4096)` per HID input report. Preserve boundaries, ignore unrelated reports, do not log arbitrary raw input by default, do not replay or write anything to the device. Exact match `bytes.fromhex('04 85 ff')` for the validated device. Prefer blocking I/O or selector/event-driven waiting with bounded retry/backoff on device absence/disconnect. No busy polling. A configurable software debounce may be useful, but avoid imposing an additional long delay without evidence; firmware already appears to debounce. One valid press should cause at most one cycle operation. Re-read the current profile for each press so external changes via CLI/GUI are reflected. Do not store a separate authoritative profile index.

### 8.2 Separate PredatorSense key

The keyboard key was detected by `evtest` on the internal AT keyboard, not on `hidraw1`:

```text
/dev/input/event2: AT Translated Set 2 keyboard
Input device ID: bus 0x11 vendor 0x1 product 0x1 version 0xab83
MSC_SCAN: f5
EV_KEY: code 425 (KEY_PRESENTATION), value 1 (press)
EV_KEY: code 425 (KEY_PRESENTATION), value 0 (release)
```

Three presses produced consistent press/release pairs. The Xorg keycode range cannot directly represent Linux keycode 425 using the usual XKB evdev offset. The owner specifically noted that F13 conflicts with Midnight Commander (Shift+F3). The proposed alternative is F24 (`KEY_F24` = 194, X keycode normally 202). F24 can still have terminal/application-specific encodings, so a desktop-global binding is preferable. Do not claim F24 is universally unused.

**Proposed simplest integration:** remap using a model-scoped local hwdb rule and bind F24 to launch/show the GUI via LXQt global shortcuts or Openbox. The owner has used xremap as another possible approach. The hwdb change has **not been performed or verified in the conversation**; neither `xev` outcome nor the exact DMI modalias has been supplied. Do not install it unconditionally. Validate the actual DMI string and keyboard device before applying.

Example proposed rule:

```conf
# /etc/udev/hwdb.d/99-acer-predator.hwdb
# Verify the actual DMI modalias and match first.
evdev:atkbd:dmi:*:svnAcer*:pn*PHN16-73*:*
 KEYBOARD_KEY_f5=f24
```

```bash
cat /sys/class/dmi/id/modalias
sudo systemd-hwdb update
systemd-hwdb query "evdev:atkbd:$(cat /sys/class/dmi/id/modalias)" | grep KEYBOARD_KEY_f5
# Use discovered current keyboard event path; event2 was observed, not guaranteed stable.
sudo udevadm trigger /sys/class/input/event2
# Reboot if needed; then verify evtest and xev.
```

Expected `evtest`: scan f5, `KEY_F24` code 194, press/release. Expected `xev`: F24 keysym if mapped by the running XKB configuration. Check actual result and configure a user-session shortcut. Do not run the GUI as root or launch it directly from a root daemon without a proper user-session mechanism. Remove the owned hwdb file, rebuild database and reboot to undo. If F24 is undesirable, choose another compatible key after testing or a narrowly scoped evdev bridge. Avoid a privileged daemon reading the entire internal keyboard stream when the simpler desktop approach works; never record ordinary keystrokes, and never grab the keyboard exclusively.

### 8.3 Expected behavior of keyboard lighting

Fn+F11/F12 HID reports are documented here for future extension. Do not intercept, consume, emulate, or write these reports; actual keyboard lighting behavior under Linux was not established by the report capture alone. RGB and lighting controls are out of scope initially.

## 9. Functional requirements and proposed architecture

The owner explicitly chose to implement a controller and GUI. The concrete architecture below is a proposal, not a fixed technology mandate. Prefer a Python standard-library core and system service plus an unprivileged Python/Qt GUI (PySide6 is a candidate; validate availability and packaging). Use `uv` for development/testing if convenient; do not require the privileged service to execute from a user-writable virtual environment or checkout. Keep the project small, with clean separation of discovery, hardware I/O, policy, transport, CLI and GUI.

### 9.1 Shared hardware abstraction

- Discover the Acer profile handler under `/sys/class/platform-profile/platform-profile-*` by reading `name` and matching `acer-wmi`; validate `choices`. Use the class-based `profile` file as the primary control. Use the legacy `/sys/firmware/acpi/platform_profile` only as a carefully validated fallback (avoid changing other platform handlers on a multi-handler machine).
- Discover `acer` hwmon by `name`, not `hwmon9`; likewise discover `coretemp`, package RAPL MMIO and GPU PCI device by identity. Require unambiguous discovery for writes. Return typed values with units, status and observation time, not just arbitrary strings.
- Support status reads without root wherever kernel permissions permit. Treat absent interfaces, `EOPNOTSUPP`, missing readings, permission errors and hot-unplug as explicit errors/unavailable states. Do not invent values, report success on failed writes or silently substitute MSR limits for MMIO limits.
- Read back every profile write and compare with requested value; serialize competing writes. A successful read-back confirms profile selection, not sustained performance under load. Do not modify RAPL, GPU, fan or frequency controls directly.
- Allow a fake sysfs/device backend for testing. Production paths must be trusted and not configurable by unprivileged callers of privileged operations.

### 9.2 Privileged controller service

Proposed name `predator.service` (or a project-specific name if collision). Run a small root-owned service under systemd to perform only narrowly defined firmware-profile operations and read the specific Acer HID input device. No desktop application, arbitrary command execution, network listener, raw EC access or broad keyboard monitoring in the privileged service.

Startup:

1. Discover the native profile handler with a bounded retry interval/timeout, allowing driver initialization. Do not force-unload drivers or load another module. If the system is unsupported, fail clearly rather than trying arbitrary hardware.
2. If configured to initialize a default profile at boot, set `balanced` once and verify. This addresses the observed boot-time read failure. A restart during a boot must not unexpectedly reset a user's selected profile: consider preserving a readable current profile on service restart, or a separate oneshot boot initializer plus listener. Specify exact semantics before implementation. If a valid profile is unreadable, only attempt the configured safe initialization, with bounded retries.
3. Discover the validated HID device and open read-only. Missing HID should be a degraded state, not necessarily disable CLI/GUI profile control. Reconnect after device removal/suspend with bounded backoff; do not overwrite a valid current profile just because the HID device reconnects.
4. For exact report `04 85 ff`, read current profile, select next configured profile, write, verify, log result. Ignore all other reports. If current profile is outside the configured cycle, select a documented fallback (proposed Balanced or first cycle entry); if unreadable, handle as above. The actual cycle is not yet agreed: proposed Quiet → Balanced → Performance → Turbo → Quiet, omitting Eco because measured AC limits equal Quiet. All five remain available via CLI/GUI. Make cycle order configurable and validate unique, recognized choices.
5. Stop cleanly on SIGTERM, close descriptors and IPC socket. Handle read/write errors without spinning. Use systemd journal for significant events, not raw keyboard/HID streams or continuous sensor dumps.

Systemd restart policy should be bounded (`Restart=on-failure` with delay/start limits), with meaningful exit statuses and no indefinite boot blocking. Add conservative hardening after verifying access to needed device nodes and sysfs writes; do not blindly enable options that make required sysfs files read-only or hide `/dev/hidraw*`. Installation paths, service file and privileged configuration must be root-owned and not writable by ordinary users. No setuid Python, broad passwordless sudo, world-writable sysfs files or device permissions.

### 9.3 Authorization and communication

Select one narrow privilege boundary during design. Recommended: local Unix-domain socket under a root-controlled `/run` directory, with explicit authorized local group and filesystem permissions, or a small Polkit-backed service. Use peer credentials where needed, bounded request sizes, timeouts and a versioned request/response schema. Only accept known operation names and exact profile enum values. Never accept a filesystem path, arbitrary command, arbitrary device report or arbitrary numeric power limit from clients. Document who can change profiles and how to grant/revoke access. A `sudo`-based narrow helper is an acceptable initial development slice, but the GUI must not run as root or prompt repeatedly for polling. Avoid an unnecessarily complex IPC system if a simple narrow helper suffices; document the final choice.

### 9.4 CLI

Proposed executable `predator`, with stable machine-readable output for benchmark scripts. Commands (names are provisional):

```text
predator status [--json] [--gpu-details]
predator profile
predator profiles
predator eco
predator quiet
predator balanced
predator performance
predator turbo
predator next
predator previous
predator sensors [--json]
```

Support canonical profile strings via e.g. `predator set balanced-performance`; resolve the important ambiguity that CLI `predator performance` means Acer Performance (`balanced-performance`), whereas kernel string `performance` means Acer Turbo. Document aliases and distinguish canonical values from display names. `status` and `sensors` should be passive by default and should not require a functioning service if reads are available directly. `--gpu-details` is explicit opt-in to waking the GPU. JSON should have stable keys, explicit units, null plus reason for unavailable values, timestamp and schema version. Exit nonzero on failed control operations or invalid arguments; stdout for structured output, stderr for diagnostics. Avoid machine-specific paths in public API.

### 9.5 GUI

An unprivileged, lightweight desktop dashboard for Lubuntu/LXQt/Xorg, suitable for use with Openbox as well. PySide6/Qt is suggested because of desktop fit; framework choice remains open. No browser/server dependency required for MVP. Provide a `.desktop` launcher and document a user-session global shortcut for the PredatorSense key (see §8.2). A single-instance/show-existing-window mechanism is desirable; avoid launching duplicate processes on every key press. Close should terminate or stop monitoring unless the user explicitly enables a tray/background mode.

Dashboard requirements:

| Area | Data/control |
|---|---|
| Profile | Current Acer name plus Linux canonical name, five available modes, explicit selection and confirmation/error feedback |
| CPU | Package temperature, optional per-core readings, MMIO PL1/PL2/PL4, optional package power from RAPL deltas |
| GPU | PCI runtime state, Acer temperature (unavailable/asleep when appropriate), optional explicitly requested NVIDIA details |
| Fans | CPU and GPU RPM including legitimate zero RPM |
| Other | Acer external sensor, SSD temperature, optional battery charge and AC state if readily accessible |
| Health/status | Native driver/interface availability, service connection, timestamp/stale readings, actionable error messages |

Refresh passive metrics at a reasonable interval (proposed 1–2 seconds, configurable), without blocking the GUI thread. Show stale or unavailable readings clearly, distinguish 0 RPM from missing data, and do not display an asleep GPU's 0 °C as a real temperature. Do not perform a profile change automatically when opening or closing the GUI, moving between pages, plugging/unplugging AC or refreshing. Display changes made by the physical button or CLI within a refresh cycle. No NVIDIA queries by default, no profile presets containing hardcoded wattage or fan curves. No root GUI. A graphical profile selector and telemetry dashboard are MVP; detailed charts, tray, notifications, RGB and battery controls may be later issues. If a graphical chart is added, label actual measurements versus configured limits; don't fabricate history before launch.

## 10. Testing and acceptance criteria

Use unit tests with a fake filesystem and fake HID reader/transport, plus documented integration tests on actual PHN16-73 hardware. Tests should run without root or actual Acer hardware except the explicit integration suite. Use deterministic fake clocks and inject read/write errors. No automated stress testing as part of normal CI. Never run hardware write tests on an unidentified machine.

| ID | Acceptance criterion |
|---|---|
| A01 | On a supported machine, discovers profile handler and Acer hwmon by name and GPU by PCI identity even if numbering changes. Missing or ambiguous devices fail safely. |
| A02 | On boot with unreadable profile (`EOPNOTSUPP`), configured initialization selects and verifies Balanced; no additional CPU/GPU/fan settings are written. |
| A03 | CLI and GUI can select all five recognized modes and read back correct canonical names. Invalid inputs and failed writes yield clear errors. |
| A04 | On AC, Quiet and Balanced yield the observed 55/70 W MMIO PL1 values; Performance and Turbo yield 95/115 W, subject to firmware/environment. Eco discrepancy is recorded rather than forced. PL2/PL4 readings are reported, not imposed. |
| A05 | Matching HID report cycles exactly once, using current read-back; holding or unrelated reports do not cause changes. LED changes as firmware normally does. |
| A06 | Missing HID, disconnect, reconnect and suspend/resume do not produce busy loops, uncontrolled cycling or surprise profile resets. Profile control remains available if feasible. |
| A07 | PredatorSense key can launch/show the unprivileged GUI through verified user-session mapping; ordinary typing, MC and other shortcuts remain functional. |
| A08 | Passive CLI status and a continuously open GUI allow GPU to reach and remain in D3cold, verified via PCI sysfs with no `nvidia-smi` monitoring. |
| A09 | Sleeping GPU is displayed as asleep/unavailable, not 0 °C; when explicitly awakened, valid Acer temperature is displayed; fan 0 RPM is accepted. |
| A10 | GPU detail query only on explicit request; it is bounded, reports failure safely and GPU can suspend afterward when no other client is active. |
| A11 | Profile writes via authorized IPC are serialized and verified; unprivileged unauthorized callers cannot change profiles or execute arbitrary commands/read arbitrary files. |
| A12 | CLI JSON remains parseable with explicit units/status and missing values; no sudo prompts for passive status, no desktop root process. |
| A13 | Installing, starting, stopping, restarting and uninstalling the service is documented and reversible. Existing native driver, Secure Boot and NVIDIA configuration remain untouched. |
| A14 | GUI updates after external profile selection; handles service loss gracefully, displays errors, and does not automatically tune hardware on launch. |
| A15 | Kernel logs after tests show no new concerning controller-induced errors; known pre-existing warnings are differentiated. |
| A16 | Tests cover HID parsing exact match, irrelevant reports, profile order/wrap, unknown current mode, errors, conversions, RAPL counter wrap if implemented, and safe discovery. |

### Hardware validation procedure

Before actual profile tests, connect original AC adapter, keep workload light, capture baseline and save work. For each profile, select via controller, wait ~30 seconds, verify read-back, inspect MMIO RAPL limits and Acer sensors. Record button color if useful (actual colors were not recorded earlier). Query NVIDIA power ceiling only when intentionally testing GPU wake, and allow it to suspend again afterward. Check physical button cycling with passive watch, test GUI launch key, return to Balanced, verify `D3cold` while GUI runs, and inspect journal since start of experiment. Reboot and verify service initialization, then test suspend/resume as a separate deliberate test. Do not interpret configured power ceilings as measured sustained draw.

```bash
cat /sys/firmware/acpi/platform_profile
cat /sys/class/powercap/intel-rapl-mmio:0/constraint_0_power_limit_uw
sensors acer-isa-0ace
cat /sys/bus/pci/devices/0000:01:00.0/power_state
cat /sys/bus/pci/devices/0000:01:00.0/power/runtime_status
sudo journalctl -k -b --since '15 minutes ago' -p warning --no-pager
```

The paths above are diagnostic examples from this installation; production code must discover devices. Run `nvidia-smi -q -d POWER` separately only if testing live GPU telemetry.

## 11. Installation, packaging and maintenance

- Development: suggested `pyproject.toml`, `uv` lockfile, tests, type hints, lint/format configuration, README and explicit support matrix. Keep Python core usable independently of the GUI dependency. Use small modules with dependency injection; proposed repository layout not mandated.
- Production: install root-owned service code and configuration in appropriate system paths (e.g. `/usr/local/lib/predator-controller`, `/etc/predator-controller`, `/etc/systemd/system`), and CLI/GUI launchers separately. Avoid running from a home checkout or downloading packages at boot. If using a runtime venv for privileged code, install it under a trusted root-owned location. No automatic `curl | sudo bash`.
- Document manual setup and provide an auditable install/uninstall mechanism. Existing `/etc/modprobe.d/acer-predator.conf` belongs to the current working system and must not be silently removed or overwritten. Verify it and document prerequisites. Optional hwdb file and permissions changes should be explicit, model-scoped and reversible.
- No changes to user desktop shortcuts without consent. No unnecessary telemetry/logging. Keep GUI and CLI usable offline. Choose project license explicitly before publishing; do not copy third-party code without checking license and attribution.
- On upgrades, validate module parameter, profile handler and sensors again; firmware/driver changes may alter semantics or eventually make forced `predator_v4` unnecessary. No compatibility claims for other models without testing.

## 12. External projects and source research

These references informed our design; they are not dependencies or proof of behavior on the target. Links and branch contents may change. Prior assistant source inspection was static, not a build or execution of third-party software.

- Native kernel driver: <https://github.com/torvalds/linux/blob/v7.0/drivers/platform/x86/acer-wmi.c> — `predator_v4`, fan and temperature mapping, profile enum mapping. Exact Ubuntu-patched driver source was not audited.
- Kernel platform-profile documentation: <https://docs.kernel.org/userspace-api/sysfs-platform_profile.html>
- Kernel hwmon ABI: <https://docs.kernel.org/hwmon/sysfs-interface.html>
- Kernel powercap/RAPL: <https://docs.kernel.org/power/powercap/powercap.html>
- PHN16-73 reverse engineering: <https://github.com/jlucaso1/acer-predator-re> ; particularly `docs/06-modes-and-mode-key.md` and `docs/07-firmware-profile-map.md`. Reference system used BIOS V1.26. Our exact HID report and four power profiles were independently confirmed on V1.28; Eco differs on AC.
- Linuwu-Sense issue on this model: <https://github.com/0x7375646F/Linuwu-Sense/issues/126> — useful background, not a required module.
- Predator Sense for Linux: <https://github.com/cleyton1986/predator-sense> ; issue <https://github.com/cleyton1986/predator-sense/issues/33> . The inspected development branch advertised GUI 0.4.8-preview. Standard installation uses modified `facer` driver; basic GUI backend accesses generic sysfs but setup detection expects `facer`/Linuwu-Sense. Hotkey daemon recognizes exact report and `KEY_PRESENTATION`, but cycling/boot restore depend on nonstandard `thermal_profile` / `thermal_profile_supported`. GPU monitoring has suspend-aware logic with explicit GPU-dashboard wake exception. It supports disabling CPU management (`manage_cpu_power=false`), but no equivalent global GPU disable was found; profile application attempts GPU wattage settings and can change fan policies. Automatic AC policy enabled by default. These findings motivate our native-only implementation. Relevant source tree: `predator-sense-gui/src/hardware/{setup,nvidia,gpu,nvml}.rs`, `src/config.rs`, and `installer/src/{hotkey,constants}.rs` under the GUI tree. Verify current paths and behavior if consulting upstream.
- Other alternatives considered: <https://github.com/fladirm/asense> and <https://github.com/FnnDK/acerctl> ; no decision to install them.
- NVIDIA warning reports previously identified: <https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1077> , <https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1233> , <https://bugs.launchpad.net/ubuntu/+source/linux-hwe-7.0/+bug/2161272> . These are references for baseline investigation, not controller implementation requirements.
- Original storage detection issue: <https://bugs.launchpad.net/bugs/2166325> (resolved locally by disabling VMD).

## 13. Known issues and unresolved questions

| Item | Status / action |
|---|---|
| Profile read-back immediately after boot | Reproduced even with permanent module parameter; explicit Balanced write fixes it. Root cause unknown. |
| Eco profile | Selectable and read-back succeeds, LED changes; on AC, observed limits equal Quiet rather than V1.26 reference. Battery behavior not tested. |
| Physical mode-switch button | Native handling fails; exact HID report independently confirmed. Controller implementation pending. |
| PredatorSense key | `KEY_PRESENTATION` confirmed; proposed F24 mapping and desktop shortcut not implemented/tested. |
| Button colors | Changed on each software selection; specific colors not recorded. |
| New kernel warnings after profile experiments | Requested check but result not supplied; do not mark as passed. |
| NVIDIA boot warning | `Unpatched return thunk in use`, call trace `nv_vasprintf` in `nvidia_modeset`; driver continued initializing. Known similar reports; actual security/performance implications unresolved. Do not disable mitigations or change driver to silence it. |
| Other pre-existing kernel warnings | ACPI missing I2C5, WMI WMBF/WQ00, I2C HID reset, Intel i915 refclk, SOF HDMI topology, NVMe NGUID fallback. Check actual peripheral behavior separately. |
| Ethernet runtime power warnings | An earlier [shared-chat inventory analysis](https://chatgpt.com/share/6b15f845-114c-83e9-a20a-695c270b9a32) reported `r8169` D3hot/D3cold-to-D0 failures and firmware/reset timeouts. The underlying journal was not included in this hand-off, and any suspend/resume connection remains unverified. Capture the current baseline on the Predator before attributing later warnings to the controller; do not change Ethernet power settings for this project. |
| Bluetooth warnings | The same shared-chat analysis reported `hci0` opcode failure `-112` and a `bluetoothd` UUID-removal failure. The underlying log and effect on Bluetooth operation are not yet verified here. Record the current baseline separately from controller-induced warnings. |
| Runtime GPU suspension | Confirmed D3cold and VRAM off, also after profile tests and while reading Acer sensors. GUI implementation must revalidate. |
| Hardware sensor physical placement | CPU/GPU mapping from kernel and local readings; exact external sensor location unknown. |
| System suspend/resume | Not validated; distinct from GPU runtime suspend. |
| CPU/GPU sustained load and CUDA | Not yet validated on Linux, despite successful NVIDIA driver setup and configured limits. |
| Manual fan, RGB, battery limit | Not exposed/validated via current native interfaces; out of scope for MVP. |
| Peripheral validation | Display 240 Hz, external monitors, brightness, sound/mic/HDMI, Bluetooth, webcam, Ethernet and special keys not fully validated. |
| Architecture decisions | The owner chose a root-owned Unix socket restricted to a `predator` group; the physical button cycles Quiet → Balanced → Performance → Turbo → Quiet, with Eco by explicit selection; service start preserves a readable valid profile and initializes unreadable state to Balanced, while post-resume unreadable state waits for explicit recovery. GUI toolkit, installer and license still require refinement. |

## 14. Suggested incremental issue breakdown for Codex

Use the owner's installed Matt Pocock skills to refine this spec, capture decisions, split it into independently verifiable vertical slices and create issues with acceptance criteria. Do not assume the exact skill commands or that a GitHub repository is already set up. Prefer test-first implementation and small commits.

1. **Discovery and passive status CLI** — typed hardware backend, fake sysfs fixture, JSON status, GPU sleep invariant. Validate actual sensors on the target. A01/A08/A09/A12.
2. **Safe profile control** — enum/aliases, authorization strategy, verified writes, CLI select/cycle; establish integration test. A03/A04/A11.
3. **Boot initialization and lifecycle** — implement chosen boot/restart behavior with systemd; handle absence/errors and install/uninstall. A02/A13.
4. **Physical mode-switch button** — exact HID discovery/read/filter, configurable cycle, reconnect handling, tests with fake reports. A05/A06.
5. **Unprivileged GUI dashboard** — passive refresh, profile selector, errors, service integration, desktop launcher. A08/A09/A14.
6. **PredatorSense key integration** — validate actual Xorg behavior, model-scoped hwdb/F24 (or chosen alternative), desktop shortcut/single instance, reversible setup. A07.
7. **Explicit GPU detail query** — safe timeout, structured parsing, no automatic wake, verify suspend again. A10.
8. **Packaging, regression and hardware acceptance** — audit privileges, verify reboot/suspend/resume, kernel log comparison, docs and release. A13/A15/A16.

MVP is complete when the owner can boot into a usable native profile, see passive telemetry via CLI and GUI, choose any supported profile, cycle profiles from the physical mode button, and launch the unprivileged GUI from the PredatorSense key, without breaking the already validated GPU suspension or changing non-profile firmware settings. Do not declare completion until actual hardware acceptance has been performed by the owner.

## 15. First prompt for the local coding agent

> **Important: the current machine is NOT the machine where the software will run. It is an Acer Nitro 5, whereas the object machine is an Acer Predator. So do not probe this machine's hardware or software. Instead, explicitly ask the user to run tests on the other machine.** Read this specification completely. Treat the measured output as evidence, distinguish hypotheses from requirements. Use the installed development skills to refine the spec and create small testable issues. Do not install alternative drivers, alter Secure Boot, or write to hardware until we agree on the test plan. Start with the passive CLI and mocked hardware tests; preserve D3cold. Explicitly resolve the privilege model, profile aliases, cycle order and boot/restart semantics before implementing the privileged service. Keep the GUI unprivileged and use the existing native acer_wmi driver. Ask for owner decisions only where materially needed. Hardware acceptance tests must be run on the actual Predator and recorded separately from unit-test success.
