# Passive status CLI: first slice

## Source and evidence

This slice refines `predator-controller-initial-spec.md` §§4, 6, 7, 9.1, 9.4, and 10. Values reported in that hand-off were observed on the Acer Predator Helios Neo 16 PHN16-73-96SW; they are not measurements from this development machine. The exact sysfs instance numbers and PCI address are examples, not identifiers to hardcode.

## User outcome

`predator status --json` returns a timestamped, machine-readable snapshot of the native Acer profile, Acer fan and temperature readings, and discrete GPU runtime state. It performs reads only, needs no root permission where sysfs permits reads, and does not start a controller service or invoke NVIDIA tools.

## Observable behavior

- Discover exactly one platform-profile handler named `acer-wmi`; read its choices and profile. If discovery is absent or ambiguous, report an unavailable profile with a reason. If the current profile read raises `EOPNOTSUPP`, report it as unreadable without attempting the boot workaround.
- Discover exactly one hwmon device named `acer`. Report `fan1_input` and `fan2_input` in RPM, and `temp1_input`, `temp2_input`, and `temp3_input` in degrees Celsius. A fan reading of zero is valid. Missing or invalid values are unavailable with a reason.
- Discover the NVIDIA display-controller PCI function by vendor and class. Read its runtime status and PCI power state through sysfs only. Missing or ambiguous matches are unavailable with a reason.
- When the GPU is confirmed asleep, report GPU temperature as unavailable/asleep even if Acer hwmon returns zero. When it is active but Acer hwmon returns zero, report temperature as invalid rather than declaring it asleep. Account for state changes during a snapshot by marking an inconsistent observation unavailable.
- Use stable JSON keys, a schema version, timestamp, explicit units, and `null` plus a reason for missing values. Keep diagnostics on stderr. An unsupported machine should produce a parseable snapshot rather than fabricated measurements.

## First-slice limits

The first slice exposes only `status --json`. Profile selection, boot initialization, HID input, GUI, RAPL limits, extra sensors, NVIDIA details, and installation are subsequent slices. No production command accepts an alternate sysfs root, and no privileged operation uses a caller-supplied path.

## Test and acceptance plan

The proposed test seam is the CLI entry point with an injected fake filesystem. Fake cases cover changed instance numbers, missing or ambiguous devices, `EOPNOTSUPP`, valid zero RPM, sleeping GPU with zero temperature, active GPU with zero temperature, read errors, and JSON schema stability. Owner-run tests on the Acer Predator must separately verify actual discovery, readings, and that repeated passive status calls leave the GPU in D3cold. Mocked tests alone cannot establish hardware acceptance.
