"""Windows 11 implementation of the platform layer.

Rules followed here:
- subprocess always gets an argument list, never a shell string;
- PowerShell is only ever started with fixed scripts, never with
  transcribed or otherwise untrusted text interpolated into them;
- keyboard input uses ctypes SendInput, so text is typed as data, not as
  something a shell could interpret.
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import tempfile
from ctypes import wintypes
from pathlib import Path
from typing import Any

from .base import Platform

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# --- PowerShell helper -----------------------------------------------------


def _powershell(script: str, timeout: int = 20) -> str:
    """Run a fixed PowerShell script. `script` must never contain user text."""
    completed = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
        creationflags=_NO_WINDOW,
    )
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "powershell failed").strip()
        raise OSError(message[:500])
    return completed.stdout


# --- Input injection (ctypes) ---------------------------------------------

_INPUT_KEYBOARD = 1
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004

# 64-bit correctness matters: dwExtraInfo must be pointer sized or the
# INPUT struct is too small and SendInput silently fails.
_ULONG_PTR = getattr(wintypes, "ULONG_PTR", ctypes.c_size_t)


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTunion(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]


_user32 = ctypes.windll.user32
_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT

_MODIFIERS = {"ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B}
_KEYS = {
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}
_MEDIA_KEYS = {
    "volume_up": 0xAF,
    "volume_down": 0xAE,
    "mute": 0xAD,
    "play_pause": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
    "stop": 0xB2,
}


def _key_input(vk: int, *, up: bool = False, extended: bool = False) -> _INPUT:
    flags = 0
    if up:
        flags |= _KEYEVENTF_KEYUP
    if extended:
        flags |= _KEYEVENTF_EXTENDEDKEY
    return _INPUT(
        type=_INPUT_KEYBOARD,
        u=_INPUTunion(
            ki=_KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
        ),
    )


def _send_inputs(inputs: list[_INPUT]) -> None:
    if not inputs:
        return
    array = (_INPUT * len(inputs))(*inputs)
    sent = _user32.SendInput(len(inputs), array, ctypes.sizeof(_INPUT))
    if sent != len(inputs):
        raise OSError(
            f"SendInput sent {sent} of {len(inputs)} events "
            "(is the desktop session interactive?)"
        )


class WindowsPlatform(Platform):
    name = "windows"

    # -- processes ---------------------------------------------------------

    def open_process(self, argv: list[str]) -> None:
        if not argv:
            raise OSError("empty command")
        subprocess.Popen(
            list(argv),
            shell=False,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def close_process(self, image_name: str) -> None:
        completed = subprocess.run(
            ["taskkill", "/IM", image_name, "/F"],
            capture_output=True,
            text=True,
            timeout=15,
            shell=False,
            creationflags=_NO_WINDOW,
        )
        if completed.returncode != 0:
            output = (completed.stdout + completed.stderr).strip()
            raise OSError(output[:300] or f"could not close {image_name}")

    # -- opening things ----------------------------------------------------

    def open_url(self, url: str) -> None:
        # Validated http(s) URL; starts the default browser.
        os.startfile(url)  # type: ignore[attr-defined]  # Windows only

    def open_path(self, path: Path) -> None:
        os.startfile(str(path))  # type: ignore[attr-defined]  # Windows only

    # -- keyboard ----------------------------------------------------------

    def type_text(self, text: str) -> None:
        """Type unicode text via SendInput (works for any character)."""
        data = text.encode("utf-16-le")
        inputs: list[_INPUT] = []
        for index in range(0, len(data), 2):
            scan = int.from_bytes(data[index : index + 2], "little")
            for flags in (_KEYEVENTF_UNICODE, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP):
                inputs.append(
                    _INPUT(
                        type=_INPUT_KEYBOARD,
                        u=_INPUTunion(
                            ki=_KEYBDINPUT(
                                wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0
                            )
                        ),
                    )
                )
        _send_inputs(inputs)

    def press_keys(self, keys: str) -> None:
        parts = [part.strip().lower() for part in keys.split("+") if part.strip()]
        if not parts:
            raise OSError("no keys given")
        modifiers = []
        for part in parts[:-1]:
            if part not in _MODIFIERS:
                raise OSError(f"unsupported modifier: {part}")
            modifiers.append(_MODIFIERS[part])
        key = parts[-1]
        vk = _KEYS.get(key)
        if vk is None:
            if len(key) == 1 and key.isalnum():
                vk = ord(key.upper())
            else:
                raise OSError(f"unsupported key: {key}")
        inputs = [_key_input(mod) for mod in modifiers]
        inputs += [_key_input(vk), _key_input(vk, up=True)]
        inputs += [_key_input(mod, up=True) for mod in reversed(modifiers)]
        _send_inputs(inputs)

    def media_key(self, key: str) -> None:
        vk = _MEDIA_KEYS.get(key)
        if vk is None:
            raise OSError(f"unknown media key: {key}")
        _send_inputs([_key_input(vk, extended=True), _key_input(vk, up=True, extended=True)])

    # -- display -----------------------------------------------------------

    def set_brightness(self, percent: int) -> None:
        # `percent` is an int validated by the tool, so embedding it in the
        # fixed script cannot inject anything.
        if not 0 <= percent <= 100:
            raise OSError("brightness must be between 0 and 100")
        _powershell(
            "(Get-WmiObject -Namespace root/WMI -Class "
            f"WmiMonitorBrightnessMethods).WmiSetBrightness(1, {int(percent)})"
        )

    def take_screenshot(self, target: Path) -> Path:
        # Fixed script: the image goes to the OS temp dir, then Python moves
        # it to the (already validated) target path.
        script = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
            "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
            "$g = [System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); "
            "$p = Join-Path $env:TEMP 'voice-agent-screenshot.png'; "
            "$bmp.Save($p); "
            "$g.Dispose(); $bmp.Dispose()"
        )
        _powershell(script, timeout=30)
        temp = Path(tempfile.gettempdir()) / "voice-agent-screenshot.png"
        if not temp.exists():
            raise OSError("screenshot was not created")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(temp), str(target))
        return target

    # -- system info -------------------------------------------------------

    def system_info(self) -> dict[str, Any]:
        script = (
            "$os = Get-CimInstance Win32_OperatingSystem; "
            "$disk = Get-PSDrive C; "
            "$battery = $null; try { $battery = Get-CimInstance Win32_Battery "
            "-ErrorAction Stop | Select-Object -First 1 } catch {}; "
            "$net = $null; try { $net = Get-NetAdapter -ErrorAction Stop | "
            "Where-Object Status -eq 'Up' | Select-Object -First 1 } catch {}; "
            "[pscustomobject]@{ "
            "ram_free_gb = [math]::Round($os.FreePhysicalMemory / 1MB, 1); "
            "disk_free_gb = [math]::Round($disk.Free / 1GB, 1); "
            "battery_percent = $battery.EstimatedChargeRemaining; "
            "battery_charging = ($battery.BatteryStatus -eq 2); "
            "network_adapter = $net.Name; "
            "uptime_hours = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1) "
            "} | ConvertTo-Json -Compress"
        )
        output = _powershell(script)
        try:
            info = json.loads(output)
        except json.JSONDecodeError as exc:
            raise OSError(f"unexpected system info output: {output[:200]}") from exc
        if not isinstance(info, dict):
            raise OSError("unexpected system info output")
        return info
