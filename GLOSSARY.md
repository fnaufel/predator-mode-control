# Predator controller

Terms used by the controller and its users.

## Language

**Profile**: One of the native Acer firmware modes exposed through the Linux platform-profile interface: Eco, Quiet, Balanced, Performance, or Turbo. Each has a canonical Linux profile string.
_Avoid_: Preset, power plan

**Display name**: The user-facing Acer name for a profile. Performance is the display name for Linux `balanced-performance`; Turbo is the display name for Linux `performance`.

**Canonical profile string**: The value read from or written to the Linux platform-profile interface: `low-power`, `quiet`, `balanced`, `balanced-performance`, or `performance`.

**Passive telemetry**: Hardware readings obtained without requesting NVIDIA GPU details or otherwise waking the discrete GPU.
