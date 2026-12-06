"""Passive CLI status backed by the Linux sysfs interfaces."""

import errno
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


DISPLAY_NAMES = {
    "low-power": "Eco",
    "quiet": "Quiet",
    "balanced": "Balanced",
    "balanced-performance": "Performance",
    "performance": "Turbo",
}


def _read(path):
    return path.read_text(encoding="utf-8").strip()


def _named_device(root, pattern, name, kind):
    matches = []
    unreadable = False
    for path in root.glob(pattern):
        try:
            if _read(path / "name") == name:
                matches.append(path)
        except (OSError, UnicodeError):
            unreadable = True
    if len(matches) == 1:
        return matches[0], None
    reason = "ambiguous" if matches else "unreadable" if unreadable else "missing"
    return None, f"{kind}_{reason}"


def _gpu_device(root):
    matches = []
    for path in root.glob("sys/bus/pci/devices/*"):
        try:
            if int(_read(path / "vendor"), 16) == 0x10DE and int(_read(path / "class"), 16) >> 16 == 0x03:
                matches.append(path)
        except (OSError, UnicodeError, ValueError):
            continue
    if len(matches) == 1:
        return matches[0], None
    return None, f"nvidia_gpu_{'missing' if not matches else 'ambiguous'}"


def _reading(path, divisor, unit):
    try:
        raw_value = int(_read(path))
    except FileNotFoundError:
        return _unavailable_reading(unit, "reading_missing")
    except (OSError, UnicodeError):
        return _unavailable_reading(unit, "reading_unreadable")
    except ValueError:
        return _unavailable_reading(unit, "reading_invalid")
    return {"value": raw_value / divisor if divisor != 1 else raw_value, "unit": unit, "status": "available", "reason": None}


def _unavailable_reading(unit, reason):
    return {"value": None, "unit": unit, "status": "unavailable", "reason": reason}


def _snapshot(root, now):
    profile_path, profile_reason = _named_device(root, "sys/class/platform-profile/platform-profile-*", "acer-wmi", "acer_profile_handler")
    if profile_path is None:
        profile = {"status": "unavailable", "canonical": None, "display_name": None, "choices": [], "reason": profile_reason}
    else:
        try:
            choices = _read(profile_path / "choices").split()
            choices_reason = None if choices else "profile_choices_unreadable"
        except (OSError, UnicodeError):
            choices = []
            choices_reason = "profile_choices_unreadable"
        try:
            profile_value = _read(profile_path / "profile")
        except OSError as exc:
            reason = "profile_not_supported" if exc.errno == errno.EOPNOTSUPP else "profile_unreadable"
            profile = {"status": "unavailable", "canonical": None, "display_name": None, "choices": choices, "reason": reason}
        except UnicodeError:
            profile = {"status": "unavailable", "canonical": None, "display_name": None, "choices": choices, "reason": "profile_unreadable"}
        else:
            if choices_reason is not None:
                profile = {"status": "unavailable", "canonical": None, "display_name": None, "choices": choices, "reason": choices_reason}
            elif profile_value in DISPLAY_NAMES and profile_value in choices:
                profile = {"status": "available", "canonical": profile_value, "display_name": DISPLAY_NAMES[profile_value], "choices": choices, "reason": None}
            else:
                profile = {"status": "unavailable", "canonical": None, "display_name": None, "choices": choices, "reason": "profile_unknown"}

    acer, acer_reason = _named_device(root, "sys/class/hwmon/hwmon*", "acer", "acer_hwmon")
    gpu, gpu_reason = _gpu_device(root)
    if gpu is None:
        gpu_asleep = False
        gpu_status = {"status": "unavailable", "power_state": None, "runtime_status": None, "reason": gpu_reason}
    else:
        try:
            power_state = _read(gpu / "power_state")
            runtime_status = _read(gpu / "power/runtime_status")
        except (OSError, UnicodeError):
            gpu_asleep = False
            gpu_status = {"status": "unavailable", "power_state": None, "runtime_status": None, "reason": "gpu_state_unreadable"}
        else:
            gpu_asleep = power_state == "D3cold" and runtime_status == "suspended"
            gpu_active = power_state == "D0" and runtime_status == "active"
            gpu_status = {
                "status": "asleep" if gpu_asleep else "active" if gpu_active else "unavailable",
                "power_state": power_state,
                "runtime_status": runtime_status,
                "reason": None if gpu_asleep or gpu_active else "gpu_state_inconsistent",
            }
    sensor_files = {
        "cpu_fan": ("fan1_input", 1, "rpm"),
        "gpu_fan": ("fan2_input", 1, "rpm"),
        "cpu_temperature": ("temp1_input", 1000, "celsius"),
        "gpu_temperature": ("temp2_input", 1000, "celsius"),
        "external_temperature": ("temp3_input", 1000, "celsius"),
    }
    sensors = {
        key: _reading(acer / filename, divisor, unit) if acer is not None else _unavailable_reading(unit, acer_reason)
        for key, (filename, divisor, unit) in sensor_files.items()
    }
    if gpu_asleep and sensors["gpu_temperature"]["status"] == "available":
        sensors["gpu_temperature"] = {"value": None, "unit": "celsius", "status": "asleep", "reason": "GPU is suspended"}
    elif gpu is None:
        sensors["gpu_temperature"] = _unavailable_reading("celsius", gpu_reason)
    elif gpu_status["status"] == "unavailable":
        sensors["gpu_temperature"] = _unavailable_reading("celsius", gpu_status["reason"])
    elif sensors["gpu_temperature"]["value"] == 0:
        sensors["gpu_temperature"] = _unavailable_reading("celsius", "gpu_temperature_invalid")
    if gpu is not None and gpu_status["status"] != "unavailable":
        try:
            state_after = (_read(gpu / "power_state"), _read(gpu / "power/runtime_status"))
        except (OSError, UnicodeError):
            reason = "gpu_state_unreadable"
        else:
            reason = "gpu_state_changed" if state_after != (power_state, runtime_status) else None
        if reason is not None:
            gpu_status = {"status": "unavailable", "power_state": None, "runtime_status": None, "reason": reason}
            sensors["gpu_temperature"] = _unavailable_reading("celsius", reason)
    return {"schema_version": 1, "observed_at": now().astimezone(timezone.utc).isoformat().replace("+00:00", "Z"), "profile": profile, "sensors": sensors, "gpu": gpu_status}


def main(argv=None, *, root=Path("/"), now=None, stdout=None, stderr=None):
    """Run the passive status command; injected inputs are for hardware-free tests."""
    argv = sys.argv[1:] if argv is None else argv
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    now = (lambda: datetime.now(timezone.utc)) if now is None else now
    if argv != ["status", "--json"]:
        print("usage: predator status --json", file=stderr)
        return 2
    print(json.dumps(_snapshot(root, now), sort_keys=True), file=stdout)
    return 0


def entrypoint():
    raise SystemExit(main())
