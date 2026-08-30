#!/usr/bin/env python3
"""
parse_snoop.py — pull the SCUF profile writes out of a Bluetooth capture.

This is the single most important tool in the project. When the official SCUF
app sends a profile to your controller, it does it over Bluetooth Low Energy
(BLE) by *writing bytes* to the controller. If we can see those bytes, we can
send them ourselves — which is the whole game.

This script reads an Android "btsnoop_hci.log" file (see capture/README.md for
how to record one, no special hardware needed) and prints every BLE write the
phone sent to the controller: which attribute handle it wrote, and the raw
bytes. It reassembles long writes (Prepare/Execute Write) and ACL fragments,
which is exactly how a big profile blob gets sent.

Then you capture a second time after changing ONE button, run --diff on the two,
and the bytes that changed tell you where that button lives in the format.

Zero dependencies. Runs on any Python 3.8+. Usage at the bottom / --help.
"""

import argparse
import json
import struct
import sys
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

# ---- btsnoop file format -------------------------------------------------
# Header: 8-byte magic "btsnoop\0", 4-byte version (BE), 4-byte datalink (BE).
# Records: origlen(4 BE), incllen(4 BE), flags(4 BE), drops(4 BE),
#          timestamp_us(8 BE), then <incllen> bytes of packet data.
BTSNOOP_MAGIC = b"btsnoop\x00"

# Datalink types we understand. Android almost always uses 1002 (HCI UART/H4),
# where each packet's data starts with a 1-byte HCI packet-type indicator.
DL_H4 = 1002       # HCI UART (H4): 0x01=CMD 0x02=ACL 0x03=SCO 0x04=EVENT 0x05=ISO
DL_H1 = 1001       # Unencapsulated HCI: no type byte; flags tell cmd vs data

# HCI packet types (H4)
HCI_ACL = 0x02

# L2CAP fixed channel for the Attribute protocol (ATT / GATT)
CID_ATT = 0x0004

# ATT opcodes we care about (all the ways a client can push bytes to a device)
ATT_WRITE_REQ = 0x12       # handle(2) + value
ATT_WRITE_CMD = 0x52       # handle(2) + value  (no response; common for streaming)
ATT_PREPARE_WRITE_REQ = 0x16  # handle(2) + offset(2) + value  (long writes, chunked)
ATT_EXEC_WRITE_REQ = 0x18     # flags(1): 0x01=commit, 0x00=cancel
ATT_HANDLE_NOTIFY = 0x1B      # device -> phone; handle(2) + value
ATT_HANDLE_INDICATE = 0x1D    # device -> phone; handle(2) + value

ATT_NAMES = {
    ATT_WRITE_REQ: "Write Request",
    ATT_WRITE_CMD: "Write Command",
    ATT_PREPARE_WRITE_REQ: "Prepare Write",
    ATT_EXEC_WRITE_REQ: "Execute Write",
    ATT_HANDLE_NOTIFY: "Notification",
    ATT_HANDLE_INDICATE: "Indication",
}


@dataclass
class AttEvent:
    seq: int                 # order within the capture (per direction we track "sent")
    opcode: int
    op_name: str
    direction: str           # "phone->ctrl" (write) or "ctrl->phone" (notify)
    handle: Optional[int]    # attribute handle, if applicable
    value: bytes = b""
    note: str = ""

    def to_dict(self):
        d = asdict(self)
        d["value_hex"] = self.value.hex()
        d.pop("value")
        d["handle_hex"] = None if self.handle is None else f"0x{self.handle:04x}"
        return d


class _AclReassembler:
    """Reassembles L2CAP PDUs from ACL fragments, per connection handle."""

    def __init__(self):
        # conn_handle -> {"buf": bytearray, "need": int}
        self._partial: Dict[int, dict] = {}

    def feed(self, conn_handle: int, pb_flag: int, payload: bytes) -> Optional[bytes]:
        # pb_flag 0b10 (2) or 0b00 (0) = first fragment of a higher-layer packet
        # pb_flag 0b01 (1) = continuation fragment
        if pb_flag in (0b00, 0b10):
            if len(payload) < 4:
                return None
            l2cap_len = struct.unpack_from("<H", payload, 0)[0]
            total = l2cap_len + 4  # + 2 bytes length + 2 bytes CID
            if len(payload) >= total:
                return bytes(payload[:total])
            self._partial[conn_handle] = {"buf": bytearray(payload), "need": total}
            return None
        elif pb_flag == 0b01:
            st = self._partial.get(conn_handle)
            if not st:
                return None
            st["buf"].extend(payload)
            if len(st["buf"]) >= st["need"]:
                out = bytes(st["buf"][: st["need"]])
                del self._partial[conn_handle]
                return out
            return None
        return None


class _PrepareBuffer:
    """Collects Prepare Write chunks and emits the assembled value on Execute."""

    def __init__(self):
        # handle -> list of (offset, value)
        self._chunks: Dict[int, List] = {}

    def add(self, handle: int, offset: int, value: bytes):
        self._chunks.setdefault(handle, []).append((offset, value))

    def commit(self) -> List[tuple]:
        """Return list of (handle, assembled_bytes) and clear."""
        out = []
        for handle, chunks in self._chunks.items():
            chunks.sort(key=lambda c: c[0])
            blob = bytearray()
            for offset, value in chunks:
                if offset == len(blob):
                    blob.extend(value)
                elif offset < len(blob):
                    blob[offset:offset + len(value)] = value
                else:
                    blob.extend(b"\x00" * (offset - len(blob)))
                    blob.extend(value)
            out.append((handle, bytes(blob)))
        self._chunks.clear()
        return out

    def cancel(self):
        self._chunks.clear()


def parse_btsnoop(path: str, include_notifications: bool = True) -> List[AttEvent]:
    with open(path, "rb") as f:
        data = f.read()

    if data[:8] != BTSNOOP_MAGIC:
        raise ValueError(
            f"{path} is not a btsnoop file (bad magic). "
            "If you exported from Wireshark, save as 'btsnoop' or use --tshark-json."
        )
    version, datalink = struct.unpack_from(">II", data, 8)
    if datalink not in (DL_H4, DL_H1):
        print(f"warning: unusual datalink type {datalink}; assuming H4 framing",
              file=sys.stderr)

    pos = 16
    events: List[AttEvent] = []
    reasm = _AclReassembler()
    prep = _PrepareBuffer()
    seq = 0

    while pos + 24 <= len(data):
        orig_len, incl_len, flags, drops, ts = struct.unpack_from(">IIIIq", data, pos)
        pos += 24
        pkt = data[pos:pos + incl_len]
        pos += incl_len
        if len(pkt) < 1:
            continue

        if datalink == DL_H4:
            hci_type = pkt[0]
            body = pkt[1:]
        else:  # DL_H1: flags bit1 distinguishes cmd/event from data; assume ACL for data
            hci_type = HCI_ACL
            body = pkt

        if hci_type != HCI_ACL or len(body) < 4:
            continue

        handle_flags = struct.unpack_from("<H", body, 0)[0]
        conn_handle = handle_flags & 0x0FFF
        pb_flag = (handle_flags >> 12) & 0x3
        acl_len = struct.unpack_from("<H", body, 2)[0]
        acl_payload = body[4:4 + acl_len]

        l2cap = reasm.feed(conn_handle, pb_flag, acl_payload)
        if l2cap is None or len(l2cap) < 4:
            continue

        l2cap_len, cid = struct.unpack_from("<HH", l2cap, 0)
        if cid != CID_ATT:
            continue
        att = l2cap[4:4 + l2cap_len]
        if not att:
            continue

        opcode = att[0]

        if opcode in (ATT_WRITE_REQ, ATT_WRITE_CMD):
            if len(att) < 3:
                continue
            handle = struct.unpack_from("<H", att, 1)[0]
            value = att[3:]
            events.append(AttEvent(seq, opcode, ATT_NAMES[opcode],
                                   "phone->ctrl", handle, value))
            seq += 1

        elif opcode == ATT_PREPARE_WRITE_REQ:
            if len(att) < 5:
                continue
            handle = struct.unpack_from("<H", att, 1)[0]
            offset = struct.unpack_from("<H", att, 3)[0]
            value = att[5:]
            prep.add(handle, offset, value)

        elif opcode == ATT_EXEC_WRITE_REQ:
            commit = len(att) >= 2 and att[1] == 0x01
            if commit:
                for handle, blob in prep.commit():
                    events.append(AttEvent(seq, ATT_PREPARE_WRITE_REQ,
                                           "Prepare+Execute Write (assembled)",
                                           "phone->ctrl", handle, blob,
                                           note="reassembled long write"))
                    seq += 1
            else:
                prep.cancel()

        elif include_notifications and opcode in (ATT_HANDLE_NOTIFY, ATT_HANDLE_INDICATE):
            if len(att) < 3:
                continue
            handle = struct.unpack_from("<H", att, 1)[0]
            value = att[3:]
            events.append(AttEvent(seq, opcode, ATT_NAMES[opcode],
                                   "ctrl->phone", handle, value))
            seq += 1

    return events


def _hexdump(b: bytes, width: int = 16) -> str:
    lines = []
    for i in range(0, len(b), width):
        chunk = b[i:i + width]
        hexpart = " ".join(f"{x:02x}" for x in chunk)
        asciipart = "".join(chr(x) if 32 <= x < 127 else "." for x in chunk)
        lines.append(f"    {i:04x}  {hexpart:<{width*3}}  {asciipart}")
    return "\n".join(lines)


def print_events(events: List[AttEvent], writes_only: bool, min_len: int):
    shown = 0
    for e in events:
        if writes_only and e.direction != "phone->ctrl":
            continue
        if len(e.value) < min_len:
            continue
        shown += 1
        hh = "----" if e.handle is None else f"{e.handle:04x}"
        arrow = "-->" if e.direction == "phone->ctrl" else "<--"
        note = f"   ({e.note})" if e.note else ""
        print(f"[{e.seq:04d}] {arrow} {e.op_name:<34} handle 0x{hh}  "
              f"len {len(e.value)}{note}")
        if e.value:
            print(_hexdump(e.value))
        print()
    print(f"--- {shown} event(s) shown "
          f"({sum(1 for e in events if e.direction=='phone->ctrl')} total writes) ---")


def diff_captures(a: List[AttEvent], b: List[AttEvent], writes_only: bool = True):
    """Compare two captures write-by-write, per handle, in order.

    Prints, for each pair of writes to the same handle at the same position,
    the bytes that differ. Those changed bytes are where the thing you changed
    between captures (one button) lives in the profile format.
    """
    def by_handle(evs):
        d: Dict[int, List[AttEvent]] = {}
        for e in evs:
            if writes_only and e.direction != "phone->ctrl":
                continue
            if e.handle is None:
                continue
            d.setdefault(e.handle, []).append(e)
        return d

    da, db = by_handle(a), by_handle(b)
    handles = sorted(set(da) | set(db))
    any_diff = False
    for h in handles:
        la, lb = da.get(h, []), db.get(h, [])
        n = max(len(la), len(lb))
        for i in range(n):
            va = la[i].value if i < len(la) else None
            vb = lb[i].value if i < len(lb) else None
            if va is None or vb is None:
                any_diff = True
                which = "A only" if vb is None else "B only"
                v = va if vb is None else vb
                print(f"handle 0x{h:04x} write #{i}: present in {which} "
                      f"(len {len(v)})")
                print(_hexdump(v))
                print()
                continue
            if va == vb:
                continue
            any_diff = True
            print(f"handle 0x{h:04x} write #{i}: {len(va)} vs {len(vb)} bytes "
                  f"— CHANGED BYTES:")
            m = max(len(va), len(vb))
            positions = []
            for j in range(m):
                x = va[j] if j < len(va) else None
                y = vb[j] if j < len(vb) else None
                if x != y:
                    xs = "--" if x is None else f"{x:02x}"
                    ys = "--" if y is None else f"{y:02x}"
                    positions.append(f"  offset {j:3d} (0x{j:02x}): {xs} -> {ys}")
            print("\n".join(positions))
            print()
    if not any_diff:
        print("No differences found in writes. (Did the two captures actually "
              "differ by one change? Try capturing a bigger change first.)")


def main():
    ap = argparse.ArgumentParser(
        description="Extract SCUF profile writes from a Bluetooth btsnoop capture.")
    ap.add_argument("logfile", nargs="?",
                    help="btsnoop_hci.log to parse (or first file for --diff)")
    ap.add_argument("--diff", metavar="LOG2",
                    help="second capture; show what changed between the two")
    ap.add_argument("--json", metavar="OUT",
                    help="also write parsed events to OUT as JSON")
    ap.add_argument("--writes-only", action="store_true",
                    help="hide controller->phone notifications, show only writes")
    ap.add_argument("--min-len", type=int, default=1,
                    help="ignore writes shorter than this many bytes (default 1)")
    args = ap.parse_args()

    if not args.logfile:
        ap.error("give a btsnoop_hci.log to parse")

    events = parse_btsnoop(args.logfile)

    if args.json:
        with open(args.json, "w") as f:
            json.dump([e.to_dict() for e in events], f, indent=2)
        print(f"wrote {len(events)} events to {args.json}", file=sys.stderr)

    if args.diff:
        events_b = parse_btsnoop(args.diff)
        print(f"=== DIFF: {args.logfile}  vs  {args.diff} ===\n")
        diff_captures(events, events_b)
    else:
        print_events(events, args.writes_only, args.min_len)


if __name__ == "__main__":
    main()
