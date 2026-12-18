#!/usr/bin/env python3
"""Self-checks for the Rockchip process plugin (no third-party deps).

    python tests/test_rockchip_plugin.py

Covers:
  * flasher.py command sequence for the Windows rkflash backend
    (ld -> db loader -> cs 1 -> wl 0 image -> rd), loader auto-resolution
    (boot/<soc>/loader.bin) and progress line reporting.
  * manifest carries the optional rkflash field and the bundled RK3588 loader.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLASHER = os.path.join(ROOT, "examples", "plugins", "rockchip", "flasher.py")
MANIFEST = os.path.join(ROOT, "examples", "plugins", "rockchip", "manifest.json")
LOADER_RK3588 = os.path.join(ROOT, "examples", "plugins", "rockchip", "boot", "rk3588", "loader.bin")


def make_fake_tool(tmpdir):
    log = os.path.join(tmpdir, "calls.log")
    if os.name == "nt":
        tool = os.path.join(tmpdir, "rkflash.cmd")
        with open(tool, "w", encoding="ascii", newline="\r\n") as f:
            f.write("@echo off\r\n")
            f.write('>>"%FAKE_RKFLASH_LOG%" echo %*\r\n')
            f.write('if "%1"=="ld" echo DevNo=1\tVid=0x2207,Pid=0x350b\tMaskrom\r\n')
            f.write('if "%1"=="wl" echo Write LBA from file (50%%)\r\n')
            f.write("exit /b 0\r\n")
    else:
        tool = os.path.join(tmpdir, "rkflash")
        with open(tool, "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/sh\n")
            f.write('echo "$*" >> "$FAKE_RKFLASH_LOG"\n')
            f.write('if [ "$1" = "ld" ]; then printf "DevNo=1\\tVid=0x2207,Pid=0x350b\\tMaskrom\\n"; fi\n')
            f.write('if [ "$1" = "wl" ]; then echo "Write LBA from file (50%)"; fi\n')
            f.write("exit 0\n")
        os.chmod(tool, 0o755)
    return tool, log


class RockchipPluginTests(unittest.TestCase):
    def test_manifest_and_loader(self):
        with open(MANIFEST, encoding="utf-8") as f:
            manifest = json.load(f)
        flash_form = next(fm for fm in manifest["forms"] if fm["id"] == "flash")
        names = [fld["name"] for fld in flash_form["fields"]]
        self.assertIn("rkflash", names)
        with open(LOADER_RK3588, "rb") as f:
            head = f.read(40)
        self.assertEqual(head[:4], b"LDR ")
        self.assertEqual(head[21:25], b"8853")  # RK3588 chip code

    def test_flash_sequence_and_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool, log = make_fake_tool(tmp)
            image = os.path.join(tmp, "image.img")
            with open(image, "wb") as f:
                f.write(b"\0" * 1024)
            env = dict(os.environ)
            env["FAKE_RKFLASH_LOG"] = log
            request = {
                "cmd": "flash",
                "mode": "flash",
                "image": image,
                "options": {
                    "soc": "rk3588",
                    "storage": "emmc",
                    "loader": "boot/rk3588/loader.bin",
                    "rkflash": tool,
                    "rkdeveloptool": tool,
                },
            }
            proc = subprocess.run(
                [sys.executable, FLASHER],
                input=json.dumps(request) + "\n",
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                cwd=ROOT,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
            self.assertTrue(any(ev.get("done") for ev in events))
            percents = [ev["progress"]["percent"] for ev in events if "progress" in ev]
            self.assertIn(50, percents)
            with open(log, encoding="utf-8") as f:
                calls = [line.strip() for line in f if line.strip()]
            self.assertEqual(calls[0], "ld")
            self.assertEqual(calls[1], "db " + LOADER_RK3588)
            self.assertEqual(calls[2], "cs 1")
            self.assertEqual(calls[3], "wl 0 " + image)
            self.assertEqual(calls[4], "rd")

    def test_detect_lists_maskrom(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool, log = make_fake_tool(tmp)
            env = dict(os.environ)
            env["FAKE_RKFLASH_LOG"] = log
            request = {
                "cmd": "detect",
                "options": {"rkflash": tool, "rkdeveloptool": tool},
            }
            proc = subprocess.run(
                [sys.executable, FLASHER],
                input=json.dumps(request) + "\n",
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                cwd=ROOT,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
            devices = next(ev["devices"] for ev in events if "devices" in ev)
            self.assertEqual(len(devices), 1)
            self.assertIn("Maskrom", devices[0]["name"])


if __name__ == "__main__":
    unittest.main()
