#!/usr/bin/env python3
"""
send_profile.py — send a profile to the SCUF Omega from a PC over BLE.

This is the guaranteed-to-work path. The web app is nicer day to day, but some
browsers refuse to talk to a controller's Bluetooth HID service. A desktop
script has no such restriction, so this always works once the format is known.

It mirrors app/protocol.js exactly. Keep the two in sync: when you decode the
real format, update `encode_profile`, `SERVICE_UUID` and
`WRITE_CHARACTERISTIC_UUID` here AND in protocol.js.

Requires:  pip install bleak    (cross-platform BLE: Win/macOS/Linux)

Examples:
  # list nearby BLE devices to find your controller's name/address:
  python3 send_profile.py --scan

  # send a profile JSON file to the blue slot:
  python3 send_profile.py --profile elden_ring.json --slot blue

Profile JSON looks like (same shape the web app exports, one entry):
  {
    "name": "No-jump setup",
    "game": "Elden Ring",
    "map": { "P1": "CROSS", "P2": "SQUARE", "P3": "NONE", ... }
  }
"""
import argparse
import asyncio
import json
import sys

# ---- keep in sync with app/protocol.js ------------------------------------
CONFIGURED = False  # flip to True once the values below are real

SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"          # TODO real value
WRITE_CHARACTERISTIC_UUID = "0000fff1-0000-1000-8000-00805f9b34fb"  # TODO real

SLOT_CODE = {"blue": 0x00, "red": 0x01, "green": 0x02}
SOURCES = ["P1", "P2", "P3", "P4", "S1", "S2", "G1", "G2"]
TARGET_CODE = {
    "NONE": 0x00, "CROSS": 0x01, "CIRCLE": 0x02, "SQUARE": 0x03, "TRIANGLE": 0x04,
    "L1": 0x05, "R1": 0x06, "L2": 0x07, "R2": 0x08, "L3": 0x09, "R3": 0x0a,
    "DUP": 0x0b, "DDOWN": 0x0c, "DLEFT": 0x0d, "DRIGHT": 0x0e,
}


def encode_profile(profile: dict, slot: str) -> bytes:
    """PLACEHOLDER format — identical to protocol.js. Replace after capture."""
    out = bytearray()
    out.append(0xA5)
    out.append(SLOT_CODE.get(slot, 0x00))
    out.append(len(SOURCES))
    for src in SOURCES:
        target = (profile.get("map") or {}).get(src, "NONE")
        out.append(TARGET_CODE.get(target, 0x00))
    x = 0
    for b in out:
        x ^= b
    out.append(x)
    return bytes(out)
# ---------------------------------------------------------------------------


async def scan():
    from bleak import BleakScanner
    print("Scanning 8s for BLE devices…")
    devices = await BleakScanner.discover(timeout=8.0)
    if not devices:
        print("No BLE devices found. Is the controller in the right pairing mode?")
        return
    for d in devices:
        print(f"  {d.address}   {d.name or '(no name)'}")
    print("\nUse the address/name of your controller with --address or --name.")


async def send(profile_path: str, slot: str, address: str, name: str):
    with open(profile_path) as f:
        data = json.load(f)
    # Accept either a single profile object or a list (take first match by name).
    if isinstance(data, list):
        if not data:
            sys.exit("Profile file is an empty list.")
        profile = data[0]
    else:
        profile = data

    payload = encode_profile(profile, slot)
    hexs = " ".join(f"{b:02x}" for b in payload)
    print(f'Profile: "{profile.get("name","?")}"  ->  {slot.upper()} slot')
    print(f"Payload ({len(payload)} bytes): {hexs}")

    if not CONFIGURED:
        print("\nSIMULATION ONLY — real format not decoded yet (CONFIGURED=False).")
        print("Decode it with tools/capture, fill in the format above, set")
        print("CONFIGURED=True, and this will send for real.")
        return

    from bleak import BleakScanner, BleakClient

    target = address
    if not target and name:
        print(f"Looking for a device named '{name}'…")
        dev = await BleakScanner.find_device_by_name(name, timeout=10.0)
        if not dev:
            sys.exit(f"Couldn't find a device named '{name}'.")
        target = dev.address

    if not target:
        sys.exit("Give --address or --name so I know which controller to write to.")

    print(f"Connecting to {target}…")
    async with BleakClient(target) as client:
        print("Connected. Writing profile…")
        await client.write_gatt_char(WRITE_CHARACTERISTIC_UUID, payload, response=True)
        print("✅ Written.")


def main():
    ap = argparse.ArgumentParser(description="Send a SCUF Omega profile over BLE.")
    ap.add_argument("--scan", action="store_true", help="list nearby BLE devices and exit")
    ap.add_argument("--profile", help="path to a profile JSON file")
    ap.add_argument("--slot", choices=["blue", "red", "green"], default="blue")
    ap.add_argument("--address", help="controller BLE address (from --scan)")
    ap.add_argument("--name", help="controller BLE name (from --scan)")
    args = ap.parse_args()

    try:
        if args.scan:
            asyncio.run(scan())
        elif args.profile:
            asyncio.run(send(args.profile, args.slot, args.address, args.name))
        else:
            ap.print_help()
    except ModuleNotFoundError:
        sys.exit("bleak is not installed. Run:  pip install bleak")


if __name__ == "__main__":
    main()
