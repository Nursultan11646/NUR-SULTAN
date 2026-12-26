"""Authorized Windows/Linux PC agent for ADMINS-PRO."""

from __future__ import annotations

import asyncio
import ctypes
import json
import platform
import socket
import subprocess
import sys
import uuid
from typing import Any
from urllib.parse import quote

import psutil
import websockets
from websockets.exceptions import ConnectionClosed

# The builder replaces these values when producing a configured copy.
SERVER_URL = "__SERVER_URL__"
CLIENT_TOKEN = "__CLIENT_TOKEN__"
REPORT_INTERVAL = 10


def _mac_address() -> str:
    return ":".join(f"{(uuid.getnode() >> shift) & 0xff:02x}" for shift in range(40, -1, -8))


def _local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 80))
            return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def _telemetry() -> dict[str, Any]:
    battery = psutil.sensors_battery()
    return {
        "type": "telemetry",
        "device_id": f"{platform.node()}-{_mac_address().replace(':', '')}",
        "name": platform.node() or "PC",
        "platform": f"{platform.system()} {platform.release()}",
        "ip": _local_ip(),
        "mac": _mac_address(),
        "cpu_percent": psutil.cpu_percent(interval=None),
        "battery_percent": round(battery.percent, 1) if battery else None,
    }


def _shutdown() -> None:
    if sys.platform == "win32":
        subprocess.run(["shutdown", "/s", "/t", "0"], check=True)
    elif sys.platform.startswith("linux"):
        subprocess.run(["systemctl", "poweroff"], check=True)
    else:
        raise OSError("Бұл операциялық жүйеде өшіру қолдау көрсетілмейді.")


def _restart() -> None:
    if sys.platform == "win32":
        subprocess.run(["shutdown", "/r", "/t", "0"], check=True)
    elif sys.platform.startswith("linux"):
        subprocess.run(["systemctl", "reboot"], check=True)
    else:
        raise OSError("Бұл операциялық жүйеде қайта іске қосу қолдау көрсетілмейді.")


def _lock_screen() -> None:
    if sys.platform == "win32":
        if not ctypes.windll.user32.LockWorkStation():
            raise OSError("Windows жұмыс станциясын құлыптау сәтсіз аяқталды.")
    elif sys.platform.startswith("linux"):
        subprocess.run(["loginctl", "lock-session"], check=True)
    else:
        raise OSError("Бұл операциялық жүйеде экранды құлыптау қолдау көрсетілмейді.")


def _handle_command(message: dict[str, Any]) -> dict[str, str]:
    command = message.get("command")
    payload = message.get("payload", {})
    try:
        if command == "shutdown":
            _shutdown()
        elif command == "restart":
            _restart()
        elif command == "lock_screen":
            _lock_screen()
        elif command == "send_message":
            text = payload.get("text") if isinstance(payload, dict) else None
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Хабарлама бос.")
            print(f"\n[Әкімшінің хабарламасы] {text[:500]}\n", flush=True)
        else:
            raise ValueError("Белгісіз пәрмен.")
        return {"type": "command_result", "status": "ok", "message": "Орындалды."}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Пәрмен орындалмады: {exc}", file=sys.stderr, flush=True)
        return {"type": "command_result", "status": "error", "message": str(exc)[:300]}


async def _run() -> None:
    if SERVER_URL.startswith("__") or CLIENT_TOKEN.startswith("__"):
        raise RuntimeError("Алдымен builder/generate_client.py арқылы бапталған клиент жасаңыз.")
    uri = f"{SERVER_URL.rstrip('/')}/ws/client?token={quote(CLIENT_TOKEN, safe='')}"
    while True:
        try:
            async with websockets.connect(uri, max_size=64 * 1024) as websocket:
                while True:
                    await websocket.send(json.dumps(_telemetry()))
                    try:
                        raw = await asyncio.wait_for(websocket.recv(), timeout=REPORT_INTERVAL)
                    except asyncio.TimeoutError:
                        continue
                    message = json.loads(raw)
                    if isinstance(message, dict) and message.get("type") == "command":
                        await websocket.send(json.dumps(_handle_command(message)))
        except (OSError, ConnectionClosed, asyncio.TimeoutError) as exc:
            print(f"Сервермен байланыс жоқ: {exc}; 5 секундтан кейін қайталап көремін.", file=sys.stderr)
            await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(_run())

