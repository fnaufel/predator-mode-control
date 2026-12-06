import errno
import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from predator_controller.cli import main


class StatusCliTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def write(self, relative_path, value):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def status(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        code = main(
            ["status", "--json"],
            root=self.root,
            now=lambda: datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc),
            stdout=stdout,
            stderr=stderr,
        )
        return code, json.loads(stdout.getvalue()), stderr.getvalue()

    def test_status_reports_discovered_profile_sensors_and_sleeping_gpu(self):
        self.write("sys/class/platform-profile/platform-profile-7/name", "acer-wmi\n")
        self.write("sys/class/platform-profile/platform-profile-7/choices", "low-power quiet balanced balanced-performance performance\n")
        self.write("sys/class/platform-profile/platform-profile-7/profile", "balanced\n")
        self.write("sys/class/hwmon/hwmon12/name", "acer\n")
        self.write("sys/class/hwmon/hwmon12/fan1_input", "0\n")
        self.write("sys/class/hwmon/hwmon12/fan2_input", "1621\n")
        self.write("sys/class/hwmon/hwmon12/temp1_input", "53000\n")
        self.write("sys/class/hwmon/hwmon12/temp2_input", "0\n")
        self.write("sys/class/hwmon/hwmon12/temp3_input", "42000\n")
        self.write("sys/bus/pci/devices/0000:03:00.0/vendor", "0x10de\n")
        self.write("sys/bus/pci/devices/0000:03:00.0/class", "0x030200\n")
        self.write("sys/bus/pci/devices/0000:03:00.0/power_state", "D3cold\n")
        self.write("sys/bus/pci/devices/0000:03:00.0/power/runtime_status", "suspended\n")
        self.write("sys/bus/pci/devices/0000:03:00.1/vendor", "0x10de\n")
        self.write("sys/bus/pci/devices/0000:03:00.1/class", "0x040300\n")

        code, payload, diagnostics = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(diagnostics, "")
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["observed_at"], "2026-12-05T12:00:00Z")
        self.assertEqual(payload["profile"]["canonical"], "balanced")
        self.assertEqual(payload["profile"]["display_name"], "Balanced")
        self.assertEqual(payload["sensors"]["cpu_fan"], {"value": 0, "unit": "rpm", "status": "available", "reason": None})
        self.assertEqual(payload["sensors"]["cpu_temperature"]["value"], 53.0)
        self.assertEqual(payload["gpu"]["status"], "asleep")
        self.assertEqual(payload["gpu"]["power_state"], "D3cold")
        self.assertEqual(payload["sensors"]["gpu_temperature"]["value"], None)
        self.assertEqual(payload["sensors"]["gpu_temperature"]["status"], "asleep")

    def test_missing_hardware_returns_parseable_unavailable_snapshot(self):
        code, payload, diagnostics = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(diagnostics, "")
        self.assertEqual(payload["profile"]["status"], "unavailable")
        self.assertIsNone(payload["profile"]["canonical"])
        self.assertEqual(payload["profile"]["reason"], "acer_profile_handler_missing")
        self.assertEqual(payload["gpu"]["status"], "unavailable")
        self.assertEqual(payload["gpu"]["reason"], "nvidia_gpu_missing")
        for reading in payload["sensors"].values():
            self.assertEqual(reading["status"], "unavailable")
            self.assertIsNone(reading["value"])
            self.assertIsNotNone(reading["reason"])

    def test_active_gpu_with_zero_acer_temperature_is_invalid(self):
        self.write("sys/class/hwmon/hwmon4/name", "acer\n")
        self.write("sys/class/hwmon/hwmon4/temp2_input", "0\n")
        self.write("sys/bus/pci/devices/0000:04:00.0/vendor", "0x10de\n")
        self.write("sys/bus/pci/devices/0000:04:00.0/class", "0x030000\n")
        self.write("sys/bus/pci/devices/0000:04:00.0/power_state", "D0\n")
        self.write("sys/bus/pci/devices/0000:04:00.0/power/runtime_status", "active\n")

        code, payload, _ = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(payload["gpu"]["status"], "active")
        self.assertEqual(payload["sensors"]["gpu_temperature"]["status"], "unavailable")
        self.assertEqual(payload["sensors"]["gpu_temperature"]["reason"], "gpu_temperature_invalid")
        self.assertIsNone(payload["sensors"]["gpu_temperature"]["value"])

    def test_ambiguous_devices_are_reported_without_choosing_one(self):
        for suffix in ("3", "8"):
            self.write(f"sys/class/platform-profile/platform-profile-{suffix}/name", "acer-wmi\n")
            self.write(f"sys/class/hwmon/hwmon{suffix}/name", "acer\n")
            self.write(f"sys/bus/pci/devices/0000:0{suffix}:00.0/vendor", "0x10de\n")
            self.write(f"sys/bus/pci/devices/0000:0{suffix}:00.0/class", "0x030200\n")

        code, payload, _ = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(payload["profile"]["reason"], "acer_profile_handler_ambiguous")
        self.assertEqual(payload["gpu"]["reason"], "nvidia_gpu_ambiguous")
        self.assertEqual(payload["sensors"]["cpu_fan"]["reason"], "acer_hwmon_ambiguous")

    def test_unreadable_boot_profile_reports_reason_without_writing(self):
        self.write("sys/class/platform-profile/platform-profile-2/name", "acer-wmi\n")
        self.write("sys/class/platform-profile/platform-profile-2/choices", "quiet balanced performance\n")
        self.write("sys/class/platform-profile/platform-profile-2/profile", "\n")
        original_read_text = Path.read_text

        def read_with_profile_error(path, *args, **kwargs):
            if path.name == "profile":
                raise OSError(errno.EOPNOTSUPP, "Operation not supported")
            return original_read_text(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", read_with_profile_error), mock.patch.object(Path, "write_text", side_effect=AssertionError("passive status wrote sysfs")):
            code, payload, _ = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(payload["profile"]["status"], "unavailable")
        self.assertEqual(payload["profile"]["reason"], "profile_not_supported")
        self.assertEqual(payload["profile"]["choices"], ["quiet", "balanced", "performance"])

    def test_incomplete_sysfs_entries_do_not_abort_status(self):
        (self.root / "sys/class/hwmon/hwmon0").mkdir(parents=True)
        self.write("sys/class/hwmon/hwmon1/name", "acer\n")
        self.write("sys/class/hwmon/hwmon1/fan1_input", "0\n")
        self.write("sys/bus/pci/devices/0000:01:00.0/vendor", "0x10de\n")
        self.write("sys/bus/pci/devices/0000:02:00.0/vendor", "0x10de\n")
        self.write("sys/bus/pci/devices/0000:02:00.0/class", "0x030200\n")
        self.write("sys/bus/pci/devices/0000:02:00.0/power/runtime_status", "active\n")

        code, payload, _ = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(payload["gpu"]["status"], "unavailable")
        self.assertEqual(payload["gpu"]["reason"], "gpu_state_unreadable")
        self.assertEqual(payload["sensors"]["cpu_fan"]["value"], 0)
        self.assertEqual(payload["sensors"]["gpu_fan"]["reason"], "reading_missing")

    def test_gpu_state_change_during_snapshot_marks_temperature_unavailable(self):
        self.write("sys/class/hwmon/hwmon5/name", "acer\n")
        self.write("sys/class/hwmon/hwmon5/temp2_input", "41000\n")
        self.write("sys/bus/pci/devices/0000:05:00.0/vendor", "0x10de\n")
        self.write("sys/bus/pci/devices/0000:05:00.0/class", "0x030200\n")
        self.write("sys/bus/pci/devices/0000:05:00.0/power_state", "D3cold\n")
        self.write("sys/bus/pci/devices/0000:05:00.0/power/runtime_status", "suspended\n")
        original_read_text = Path.read_text
        power_reads = iter(("D3cold", "D0"))
        runtime_reads = iter(("suspended", "active"))

        def changing_state(path, *args, **kwargs):
            if path.name == "power_state":
                return next(power_reads)
            if path.name == "runtime_status":
                return next(runtime_reads)
            return original_read_text(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", changing_state):
            code, payload, _ = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(payload["gpu"]["status"], "unavailable")
        self.assertEqual(payload["gpu"]["reason"], "gpu_state_changed")
        self.assertEqual(payload["sensors"]["gpu_temperature"]["status"], "unavailable")

    def test_inconsistent_gpu_state_is_not_claimed_active_or_asleep(self):
        self.write("sys/class/hwmon/hwmon5/name", "acer\n")
        self.write("sys/class/hwmon/hwmon5/temp2_input", "41000\n")
        self.write("sys/bus/pci/devices/0000:05:00.0/vendor", "0x10de\n")
        self.write("sys/bus/pci/devices/0000:05:00.0/class", "0x030200\n")
        self.write("sys/bus/pci/devices/0000:05:00.0/power_state", "D0\n")
        self.write("sys/bus/pci/devices/0000:05:00.0/power/runtime_status", "suspended\n")

        code, payload, _ = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(payload["gpu"]["status"], "unavailable")
        self.assertEqual(payload["gpu"]["reason"], "gpu_state_inconsistent")
        self.assertEqual(payload["sensors"]["gpu_temperature"]["status"], "unavailable")

    def test_missing_acer_sensor_is_visible_even_when_gpu_is_asleep(self):
        self.write("sys/bus/pci/devices/0000:06:00.0/vendor", "0x10de\n")
        self.write("sys/bus/pci/devices/0000:06:00.0/class", "0x030200\n")
        self.write("sys/bus/pci/devices/0000:06:00.0/power_state", "D3cold\n")
        self.write("sys/bus/pci/devices/0000:06:00.0/power/runtime_status", "suspended\n")

        code, payload, _ = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(payload["gpu"]["status"], "asleep")
        self.assertEqual(payload["sensors"]["gpu_temperature"]["status"], "unavailable")
        self.assertEqual(payload["sensors"]["gpu_temperature"]["reason"], "acer_hwmon_missing")

    def test_missing_profile_choices_has_distinct_reason(self):
        self.write("sys/class/platform-profile/platform-profile-1/name", "acer-wmi\n")
        self.write("sys/class/platform-profile/platform-profile-1/profile", "balanced\n")

        code, payload, _ = self.status()

        self.assertEqual(code, 0)
        self.assertEqual(payload["profile"]["status"], "unavailable")
        self.assertEqual(payload["profile"]["reason"], "profile_choices_unreadable")


if __name__ == "__main__":
    unittest.main()
