#!/usr/bin/env python3
# Version-tolerant GATT service/characteristic lister for bleak (CoreBluetooth/macOS)
# - Works with old/new bleak APIs (get_services vs services property)
# - Prints characteristic properties to confirm write/no-response availability
#
# Usage:
#   python check_service.py
#   (edit TARGET below as needed)

import asyncio
from typing import Iterable, List
from bleak import BleakClient

# ← 試したいアドレス（スキャンで得たUUID様の文字列）
TARGET = "0F158426-702F-4B0A-C8BE-8B1B70C3A9CF"

# Nordic UART Service (micro:bit UART)
NUS_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
RX_UUID  = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # write (central -> peripheral)
TX_UUID  = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # notify (peripheral -> central)

async def main():
    async with BleakClient(TARGET) as client:
        print("Connected:", client.is_connected)
        if not client.is_connected:
            return

        # Get services (bleak API differences handled)
        services = None
        try:
            if hasattr(client, "get_services"):
                services = await client.get_services()
            else:
                services = client.services  # older bleak exposes .services directly
        except Exception as e:
            print("Error retrieving services:", e)
            services = getattr(client, "services", None)

        if services is None:
            print("No services found.")
            return

        # Iterate services robustly
        try:
            svc_iter = list(services)  # some versions make services iterable
        except TypeError:
            svc_iter = list(getattr(services, "services", []))

        found_nus = False
        found_rx = False
        found_tx = False

        for s in svc_iter:
            su = s.uuid.lower()
            print("Service:", su)
            chars = getattr(s, "characteristics", [])
            for c in chars:
                cu = c.uuid.lower()
                props = getattr(c, "properties", [])
                print(f"   Char: {cu}  props={list(props)}")
                if su == NUS_UUID:
                    found_nus = True
                    if cu == RX_UUID:
                        found_rx = True
                    elif cu == TX_UUID:
                        found_tx = True

        print("\nSummary:")
        print(f"  NUS service present: {found_nus}")
        print(f"  NUS RX (write) present: {found_rx}")
        print(f"  NUS TX (notify) present: {found_tx}")

        if found_rx:
            print("\nNote:")
            print("- RX should have 'write' and/or 'write-without-response' in props.")
            print("- Use ble_bridge.py without --write-response if only 'write-without-response' is present.")
        else:
            print("\nWARNING: NUS RX characteristic not found. Ensure micro:bit firmware calls bluetooth.startUartService().")

if __name__ == "__main__":
    asyncio.run(main())
