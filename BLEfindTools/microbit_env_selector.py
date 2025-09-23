#!/usr/bin/env python3
"""
microbit_env_selector.py

Unified tool to:
- Scan nearby BLE devices and find BBC micro:bit by advertisement (UUID-based and/or name-based)
- Optionally verify connectivity and presence of Nordic UART Service (NUS)
- Let user select one or multiple micro:bits
- Print shell commands to export MICROBIT_ADDRESSES and MICROBIT_ADDRESS_1..4
  (or write them to a file)

Usage (interactive):
  python BLEfindTools/microbit_env_selector.py
  # Follow the prompt, then copy & paste the printed exports into your shell

Options:
  --timeout SECONDS         Scan timeout (default: 10)
  --verify                  Connect to selected devices and verify NUS service / RX prop
  --list-all                Show all devices seen (for debugging)
  --non-interactive         Select all candidates automatically (no prompt)
  --max N                   Limit number of selections/exports (default: 4)
  --shell {zsh,bash,fish,powershell}   Format exports for specific shell (default: zsh)
  --write PATH              Write exports to a file (e.g., .env.microbit); also prints to stdout
  --prefer-name             Prefer name-based filter ("BBC micro:bit") over UUID scan (default is UUID-first)
"""

import asyncio
import argparse
from typing import Dict, Any, Set, List, Tuple

from bleak import BleakScanner, BleakClient

NUS_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"  # micro:bit UART service UUID (Nordic UART)
KNOWN_UUIDS = {NUS_UUID}
DEFAULT_MAX = 4


def parse_args():
    p = argparse.ArgumentParser(description="Find/select micro:bit devices and output env exports for multiple addresses.")
    p.add_argument("--timeout", type=float, default=10.0, help="Scan duration in seconds")
    p.add_argument("--verify", action="store_true", help="Verify by connecting to selected devices and checking services")
    p.add_argument("--list-all", action="store_true", help="List all scanned devices (debug)")
    p.add_argument("--non-interactive", action="store_true", help="Automatically select all candidates (no prompt)")
    p.add_argument("--max", type=int, default=DEFAULT_MAX, help=f"Maximum number of addresses to export (default: {DEFAULT_MAX})")
    p.add_argument("--shell", choices=["zsh", "bash", "fish", "powershell"], default="zsh", help="Shell type for export printing")
    p.add_argument("--write", help="Write exports to a file path (e.g., .env.microbit)")
    p.add_argument("--prefer-name", action="store_true", help='Prefer name-based filter "BBC micro:bit" over UUID-based detection')
    return p.parse_args()


async def scan(timeout: float, prefer_name: bool) -> Dict[str, Dict[str, Any]]:
    """
    Scan for BLE devices and collect advertisement info (name, service_uuids, rssi).
    Return dict keyed by address with info.
    """
    found: Dict[str, Dict[str, Any]] = {}

    def detection_callback(device, advertisement_data):
        addr = device.address
        info = found.get(addr, {"address": addr, "name": None, "uuids": set(), "rssi": None})
        name = advertisement_data.local_name or device.name or info["name"]
        info["name"] = name
        uuids: Set[str] = set(info["uuids"])
        if advertisement_data.service_uuids:
            uuids |= set(u.lower() for u in advertisement_data.service_uuids)
        info["uuids"] = uuids
        info["rssi"] = advertisement_data.rssi
        found[addr] = info

    scanner = BleakScanner(detection_callback)
    await scanner.start()
    try:
        await asyncio.sleep(timeout)
    finally:
        await scanner.stop()

    # Classify micro:bit candidates:
    # UUID-based (NUS present) preferred; optionally fall back to name-based.
    def is_microbit(info: Dict[str, Any]) -> bool:
        name = (info["name"] or "") if info["name"] else ""
        uuids = info["uuids"]
        by_uuid = bool(uuids & KNOWN_UUIDS)
        by_name = ("micro:bit" in name) or ("BBC micro:bit" in name)
        if prefer_name:
            return by_name or by_uuid
        else:
            return by_uuid or by_name

    return {addr: info for addr, info in found.items() if is_microbit(info)}


async def verify_services(address: str) -> Tuple[bool, bool, bool]:
    """
    Return tuple: (connected, nus_present, rx_writable)
    """
    connected = False
    nus_present = False
    rx_writable = False
    try:
        async with BleakClient(address, timeout=8.0) as client:
            connected = client.is_connected
            if not connected:
                return connected, nus_present, rx_writable
            # Attempt to fetch services
            services = None
            try:
                if hasattr(client, "get_services"):
                    services = await client.get_services()
                else:
                    services = getattr(client, "services", None)
            except Exception:
                services = getattr(client, "services", None)

            if services is None:
                return connected, nus_present, rx_writable

            for s in services:
                su = s.uuid.lower()
                if su == NUS_UUID:
                    nus_present = True
                    for c in getattr(s, "characteristics", []):
                        props = set(getattr(c, "properties", []))
                        if "write" in props or "write-without-response" in props:
                            rx_writable = True
                    break
    except Exception:
        pass
    return connected, nus_present, rx_writable


def print_devices(title: str, items: List[Tuple[int, Dict[str, Any]]]):
    print(title)
    for i, info in items:
        name = repr(info["name"])
        addr = info["address"]
        rssi = info["rssi"]
        uuids = sorted(info["uuids"])
        print(f"{i}: Name: {name:<24} Address: {addr} RSSI: {rssi} UUIDs: {uuids}")


def parse_selection(prompt: str, size: int, max_items: int) -> List[int]:
    """
    Parse selection input such as:
      - 'a' -> all
      - '0 2 3'
      - '0,2,3'
      - '0-2,4'
    Returns a list of indexes.
    """
    s = input(prompt).strip().lower()
    if s == "a":
        return list(range(min(size, max_items)))
    indices: Set[int] = set()
    for token in s.replace(",", " ").split():
        if "-" in token:
            try:
                a, b = token.split("-")
                a, b = int(a), int(b)
                for x in range(min(a, b), max(a, b) + 1):
                    if 0 <= x < size:
                        indices.add(x)
            except Exception:
                pass
        else:
            try:
                x = int(token)
                if 0 <= x < size:
                    indices.add(x)
            except Exception:
                pass
    out = sorted(indices)
    if len(out) > max_items:
        out = out[:max_items]
    return out


def format_exports(addresses: List[str], shell: str) -> str:
    # MICROBIT_ADDRESSES
    joined = " ".join(addresses)
    lines: List[str] = []
    if shell in ("zsh", "bash"):
        lines.append(f'export MICROBIT_ADDRESSES="{joined}"')
        for i, addr in enumerate(addresses, start=1):
            lines.append(f'export MICROBIT_ADDRESS_{i}="{addr}"')
    elif shell == "fish":
        lines.append(f'set -x MICROBIT_ADDRESSES "{joined}"')
        for i, addr in enumerate(addresses, start=1):
            lines.append(f'set -x MICROBIT_ADDRESS_{i} "{addr}"')
    elif shell == "powershell":
        lines.append(f'$env:MICROBIT_ADDRESSES = "{joined}"')
        for i, addr in enumerate(addresses, start=1):
            lines.append(f'$env:MICROBIT_ADDRESS_{i} = "{addr}"')
    return "\n".join(lines) + "\n"


async def amain():
    args = parse_args()
    print(f"Scanning for micro:bit devices (timeout={args.timeout}s)...")
    candidates = await scan(args.timeout, prefer_name=args.prefer_name)

    all_items = list(enumerate(candidates.values()))
    if args.list_all:
        print_devices("\nCandidates by scan (UUID/name based):", all_items)

    if not all_items:
        print("No micro:bit candidates found. Tips:")
        print("- Ensure micro:bit firmware enables UART (MakeCode: bluetooth.startUartService())")
        print("- Power-cycle and keep it advertising (not connected elsewhere)")
        print("- Move it closer and rescan with --timeout 15")
        return 2

    # Interactive selection
    if args.non_interactive:
        sel_idx = list(range(min(len(all_items), args.max)))
    else:
        print_devices("\nSelect devices:", all_items)
        sel_idx = parse_selection(
            f"\nSelect indexes (e.g. '0 2 3', '0-3', or 'a' for all up to {args.max}): ",
            size=len(all_items),
            max_items=args.max,
        )
        if not sel_idx:
            print("No selection. Aborting.")
            return 3

    selected = [all_items[i][1] for i in sel_idx]
    addrs = [info["address"] for info in selected]

    if args.verify:
        print("\nVerifying selection by connecting and checking NUS RX...")
        for info in selected:
            addr = info["address"]
            name = repr(info["name"])
            connected, nus_present, rx_writable = await verify_services(addr)
            print(f"- {name} [{addr}] connected={connected} NUS={nus_present} RX_writable={rx_writable}")

    exports = format_exports(addrs, args.shell)
    print("\n# Export these in your shell (copy & paste):")
    print(exports)
    if args.write:
        try:
            with open(args.write, "w", encoding="utf-8") as f:
                f.write(exports)
            print(f"Wrote exports to: {args.write}")
        except Exception as e:
            print(f"Failed to write exports: {e}")
    print("Done.")
    return 0


def main():
    try:
        rc = asyncio.run(amain())
    except KeyboardInterrupt:
        rc = 1
    raise SystemExit(rc)


if __name__ == "__main__":
    main()
