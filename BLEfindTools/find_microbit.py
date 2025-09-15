#!/usr/bin/env python3
"""
find_microbit.py
- Scan nearby BLE devices and try to identify BBC micro:bit by Service UUIDs:
  * Nordic UART Service (NUS): 6e400001-b5a3-f393-e0a9-e50e24dcca9e
- Works even when the device name is None on macOS by checking advertisement service UUIDs.
- Optionally verify by connecting and reading services.

Usage:
  python find_microbit.py
  python find_microbit.py --timeout 12 --verify

Tips:
- Ensure the micro:bit firmware enables the service you want to detect:
  * MakeCode: bluetooth.startUartService()
  * Then power the device and keep it advertising (not already connected by other device).
"""

import asyncio
import argparse
from typing import Dict, Any, Set

from bleak import BleakScanner, BleakClient

NUS_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
MBIT_TEMP_UUID = "e95d6100-251d-470a-a062-fa1922dfa9a8"
KNOWN_UUIDS = {NUS_UUID}


def parse_args():
    p = argparse.ArgumentParser(description="Find micro:bit by BLE advertisement (UUID-based).")
    p.add_argument("--timeout", type=float, default=10.0, help="Scan duration (seconds)")
    p.add_argument("--verify", action="store_true", help="Connect to candidates and confirm services")
    p.add_argument("--list-all", action="store_true", help="List all seen devices (not only candidates)")
    return p.parse_args()


async def scan(timeout: float) -> Dict[str, Dict[str, Any]]:
    """
    Use a detection callback to capture advertisement_data including service_uuids and local_name.
    Returns a dict keyed by address with collected info.
    """
    found: Dict[str, Dict[str, Any]] = {}

    def detection_callback(device, advertisement_data):
        addr = device.address
        info = found.get(addr, {"address": addr, "name": None, "uuids": set(), "rssi": None})
        # Prefer advertisement local_name, fallback to device.name
        name = advertisement_data.local_name or device.name or info["name"]
        info["name"] = name
        # Merge service UUIDs from advertisement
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

    return found


async def verify_services(address: str) -> Set[str]:
    """
    Connect to a device by address and return the set of service UUIDs discovered.
    """
    svcs: Set[str] = set()
    try:
        async with BleakClient(address, timeout=8.0) as client:
            if not client.is_connected:
                return svcs
            services = await client.get_services()
            for s in services:
                svcs.add(s.uuid.lower())
    except Exception:
        pass
    return svcs


async def amain():
    args = parse_args()
    print(f"Scanning for {args.timeout} seconds...")
    found = await scan(args.timeout)

    # Classify candidates: devices that advertise known micro:bit UUIDs
    candidates = []
    for addr, info in found.items():
        uuids = info["uuids"]
        if uuids & KNOWN_UUIDS:
            candidates.append((addr, info))

    if args.list_all:
        print("\nAll devices seen:")
        for addr, info in found.items():
            name = repr(info["name"])
            uuids = sorted(info["uuids"])
            print(f"- Name: {name:<24} Address: {addr} RSSI: {info['rssi']} UUIDs: {uuids}")

    print("\nCandidates (advertising micro:bit UART service):")
    if not candidates:
        print("  None matched. Hints:")
        print("  - Ensure micro:bit firmware enables UART or Temperature service.")
        print("  - Power-cycle micro:bit; make sure it is not already connected elsewhere.")
        print("  - Move it closer to your Mac and rescan with a longer timeout, e.g., --timeout 15")
        return 2

    verified = []
    if args.verify:
        print("\nVerifying by connecting to each candidate (this may take a few seconds each)...")
        for addr, info in candidates:
            svcs = await verify_services(addr)
            info_verified = dict(info)
            info_verified["verified_services"] = sorted(svcs)
            verified.append((addr, info_verified))
        show_list = verified
    else:
        show_list = candidates

    for addr, info in show_list:
        name = repr(info["name"])
        uuids = sorted(info["uuids"])
        print(f"- Name: {name:<24} Address: {addr} RSSI: {info['rssi']} UUIDs: {uuids}")
        if args.verify:
            print(f"  Verified services: {info.get('verified_services', [])}")

    print("\nHow to use with the bridge (address-based):")
    print("  export MICROBIT_ADDRESS=\"<Address above>\"")
    print("  ruby midim/src/dj2go2.rb")

    print("\nIf you prefer name-based and the device shows a name, you can use:")
    print("  export MICROBIT_NAME=\"<Name above>\"")
    print("Note: On macOS, names may appear as None in passive scans; address-based is more reliable.")

    return 0


def main():
    try:
        rc = asyncio.run(amain())
    except KeyboardInterrupt:
        rc = 1
    raise SystemExit(rc)


if __name__ == "__main__":
    main()
