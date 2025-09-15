import asyncio
from bleak import BleakScanner, BleakClient

async def main():
    print("Scanning for devices...")
    devices = await BleakScanner.discover()

    # 名前が None でないものだけ扱う
    microbits = [d for d in devices if d.name and "BBC micro:bit" in d.name]

    if not microbits:
        print("No micro:bit found")
        return

    # 見つかった micro:bit をリスト表示
    for i, d in enumerate(microbits):
        print(f"{i}: {d.name} [{d.address}]")

    # ユーザー選択
    idx = int(input("Select device index: "))
    address = microbits[idx].address

    # 接続してみる
    async with BleakClient(address) as client:
        if client.is_connected:
            print(f"Connected to {d.name} [{address}]")

asyncio.run(main())
