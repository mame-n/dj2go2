#!/usr/bin/env python3
"""
ble_bridge.py
- Read newline-delimited text commands from STDIN (e.g. "176,6,1\n")
- Connect to a BLE device (e.g. micro:bit) exposing Nordic UART Service (NUS)
- Write each line to the device's RX characteristic

Requirements:
  pip install bleak

micro:bit NUS UUIDs (default):
  Service:       6e400001-b5a3-f393-e0a9-e50e24dcca9e
  RX Character:  6e400002-b5a3-f393-e0a9-e50e24dcca9e  (write from central to peripheral)
  TX Character:  6e400003-b5a3-f393-e0a9-e50e24dcca9e  (notify from peripheral to central)
"""
import sys
import asyncio
import signal
import argparse
from typing import Optional, Deque
from collections import deque

try:
    from bleak import BleakClient, BleakScanner, BleakError
except Exception as e:
    sys.stderr.write("ERROR: bleak is not installed. Run: pip install bleak\n")
    raise

DEFAULT_SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
DEFAULT_RX_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
DEFAULT_TX_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"


def parse_args():
    p = argparse.ArgumentParser(description="STDIN->BLE UART(NUS) bridge")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--name", help="BLE device name to match (e.g. 'BBC micro:bit [xxxx]')")
    g.add_argument("--address", help="BLE address/UUID to connect directly (macOS uses UUID-like identifiers)")
    p.add_argument("--service-uuid", default=DEFAULT_SERVICE_UUID, help="UART/NUS Service UUID")
    p.add_argument("--rx-uuid", default=DEFAULT_RX_UUID, help="UART/NUS RX Characteristic UUID (write)")
    p.add_argument("--timeout", type=float, default=20.0, help="Connect timeout seconds")
    p.add_argument("--chunk", type=int, default=20, help="Max payload per GATT write (20 bytes typical without long write)")
    p.add_argument("--write-response", action="store_true", help="Use write-with-response (default: without response)")
    p.add_argument("--newline", choices=["lf", "crlf"], default="lf", help="Line ending to send")
    p.add_argument("--continue-on-error", action="store_true", help="Keep running even if a write fails")
    p.add_argument("--verbose", action="store_true", help="Verbose logs to stderr")
    p.add_argument("--auto-rx", action="store_true", help="Auto-detect RX characteristic under the UART service")
    p.add_argument("--tx-notify", action="store_true", help="Subscribe to TX notify and print received data")
    return p.parse_args()


async def find_device_by_name(name: str, timeout: float, verbose: bool):
    if verbose:
        sys.stderr.write(f"[ble_bridge] Scanning for name='{name}' (timeout={timeout}s)\n")
    devices = await BleakScanner.discover(timeout=timeout)
    for d in devices:
        if d.name == name:
            if verbose:
                sys.stderr.write(f"[ble_bridge] Found device: {d}\n")
            return d
    return None


def chunk_bytes(data: bytes, size: int):
    for i in range(0, len(data), size):
        yield data[i:i+size]


async def writer_loop(client: BleakClient, rx_uuid: str, queue: "asyncio.Queue[bytes]", chunk: int, verbose: bool, continue_on_error: bool, write_response: bool, newline_mode: str):
    while True:
        data = await queue.get()
        if data is None:
            if verbose:
                sys.stderr.write("[ble_bridge] Writer loop: stop signal\n")
            return
        try:
            send = data
            if newline_mode == "crlf" and data.endswith(b"\n"):
                send = data[:-1] + b"\r\n"
            for part in chunk_bytes(send, chunk):
                await client.write_gatt_char(rx_uuid, part, response=write_response)
            if verbose:
                sys.stderr.write(f"[ble_bridge] Wrote {len(send)} bytes\n")
        except Exception as e:
            sys.stderr.write(f"[ble_bridge] Write error: {e}\n")
            if not continue_on_error:
                raise


def start_stdin_reader(loop: asyncio.AbstractEventLoop, queue: "asyncio.Queue[bytes]", verbose: bool):
    """
    Start a background thread to read lines from stdin and enqueue them as bytes ending with newline.
    """
    import threading

    def run():
        if verbose:
            sys.stderr.write("[ble_bridge] STDIN reader started\n")
        try:
            for line in sys.stdin:
                # Ensure newline-terminated payload; micro:bit can parse line by line
                b = line.encode("utf-8", "replace")
                # If caller didn't include newline, add it
                if not b.endswith(b"\n"):
                    b = b + b"\n"
                loop.call_soon_threadsafe(queue.put_nowait, b)
        except Exception as e:
            loop.call_soon_threadsafe(queue.put_nowait, None)
            sys.stderr.write(f"[ble_bridge] STDIN reader error: {e}\n")
        finally:
            if verbose:
                sys.stderr.write("[ble_bridge] STDIN reader exiting\n")

    th = threading.Thread(target=run, daemon=True)
    th.start()
    return th


async def amain():
    args = parse_args()

    # Resolve device
    device = None
    address = None
    if args.address:
        address = args.address
        if args.verbose:
            sys.stderr.write(f"[ble_bridge] Using direct address: {address}\n")
    elif args.name:
        device = await find_device_by_name(args.name, args.timeout, args.verbose)
        if not device:
            sys.stderr.write(f"[ble_bridge] Device with name '{args.name}' not found\n")
            return 2
        address = device.address
    else:
        sys.stderr.write("ERROR: Specify --name or --address to connect to micro:bit\n")
        return 2

    # Prepare queue and stdin thread
    queue: "asyncio.Queue[bytes]" = asyncio.Queue()
    loop = asyncio.get_running_loop()
    stdin_thread = start_stdin_reader(loop, queue, args.verbose)

    # Connect
    try:
        if args.verbose:
            sys.stderr.write(f"[ble_bridge] Connecting to {address}...\n")
        async with BleakClient(address, timeout=args.timeout) as client:
            if not client.is_connected:
                sys.stderr.write("[ble_bridge] Failed to connect\n")
                return 3
            if args.verbose:
                sys.stderr.write("[ble_bridge] Connected\n")
            rx_uuid_local = args.rx_uuid

            # Optionally validate service/char exist and auto-detect RX/TX
            svcs = None
            try:
                if hasattr(client, "get_services"):
                    svcs = await client.get_services()
                else:
                    svcs = getattr(client, "services", None)
                if svcs is not None:
                    svc_uuids = [s.uuid.lower() for s in svcs]
                    if args.service_uuid.lower() not in svc_uuids and args.verbose:
                        sys.stderr.write(f"[ble_bridge] WARNING: Service {args.service_uuid} not found on device\n")
            except Exception as e:
                if args.verbose:
                    sys.stderr.write(f"[ble_bridge] get_services error (ignored): {e}\n")
                svcs = None

            tx_uuid_local = DEFAULT_TX_UUID

            # Auto-detect RX under NUS if requested
            if args.auto_rx and svcs is not None:
                try:
                    for s in svcs:
                        if s.uuid.lower() == args.service_uuid.lower():
                            for c in getattr(s, "characteristics", []):
                                props = set(getattr(c, "properties", []))
                                if "write" in props or "write-without-response" in props:
                                    rx_uuid_local = c.uuid
                                    if args.verbose:
                                        sys.stderr.write(f"[ble_bridge] Auto-selected RX: {rx_uuid_local} props={list(props)}\n")
                                    break
                            break
                except Exception as e:
                    if args.verbose:
                        sys.stderr.write(f"[ble_bridge] auto-rx error (ignored): {e}\n")

            # Optionally subscribe to TX notifications
            if args.tx_notify and svcs is not None:
                try:
                    # find TX char with notify
                    for s in svcs:
                        if s.uuid.lower() == args.service_uuid.lower():
                            for c in getattr(s, "characteristics", []):
                                props = set(getattr(c, "properties", []))
                                if "notify" in props:
                                    tx_uuid_local = c.uuid
                                    break
                            break
                    async def _on_notify(_, data: bytes):
                        sys.stderr.write(f"[ble_bridge] Notify: {data!r}\n")
                    await client.start_notify(tx_uuid_local, _on_notify)
                    if args.verbose:
                        sys.stderr.write(f"[ble_bridge] Subscribed TX notify on {tx_uuid_local}\n")
                except Exception as e:
                    if args.verbose:
                        sys.stderr.write(f"[ble_bridge] start_notify error (ignored): {e}\n")

            # Writer task
            writer = asyncio.create_task(writer_loop(client, rx_uuid_local, queue, args.chunk, args.verbose, args.continue_on_error, args.write_response, args.newline))

            # Handle signals: on SIGINT/SIGTERM, stop gracefully
            stop_event = asyncio.Event()

            def _signal_handler():
                if args.verbose:
                    sys.stderr.write("[ble_bridge] Signal received, shutting down\n")
                stop_event.set()

            for s in (signal.SIGINT, signal.SIGTERM):
                try:
                    loop.add_signal_handler(s, _signal_handler)
                except NotImplementedError:
                    # add_signal_handler may not be available on some platforms
                    pass

            await stop_event.wait()
            await queue.put(None)
            await writer
            if args.verbose:
                sys.stderr.write("[ble_bridge] Disconnected\n")
    except BleakError as e:
        sys.stderr.write(f"[ble_bridge] BLE error: {e}\n")
        return 4
    except Exception as e:
        sys.stderr.write(f"[ble_bridge] Unexpected error: {e}\n")
        return 5
    finally:
        # Ensure writer stops if stdin ends
        await queue.put(None)

    return 0


def main():
    try:
        rc = asyncio.run(amain())
    except KeyboardInterrupt:
        rc = 0
    sys.exit(rc)


if __name__ == "__main__":
    main()
