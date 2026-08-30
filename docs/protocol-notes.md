# SCUF Omega — protocol notes (the recipe)

This is the living document that turns the mystery into a working app. Fill it
in as you capture (see `tools/capture/README.md`). When the sections marked
**NEEDED** are answered, the app sends profiles for real.

## What we already know

- **Maker:** Corsair (SCUF is a Corsair brand). Config app is the "SCUF App"
  (`com.corsair.scuf.theapp`).
- **USB identity (PC, PS5 mode):** VID `0x1B1C` (Corsair), PID `0x3A27`.
  As a gamepad it speaks DualSense-format HID. *This is the game data, not the
  config channel.*
- **Config channel:** the SCUF app talks to the controller over **Bluetooth LE
  (BLE / GATT)**, separate from gameplay. That's the channel we replicate.
- **On-controller storage:** exactly 3 profile slots, shown as **Blue / Red /
  Green** lights. Our whole job is: write a chosen layout into one of those 3.
- **Remappable inputs (8):** rear paddles, SAX side buttons, G-Keys. Each can be
  set to L1/R1, L2/R2, L3/R3, a D-Pad direction, or a face button.

## What we still need to capture — **NEEDED**

Fill each in from your capture. Until then the app runs in simulation mode.

### 1. The GATT write target
The custom service + characteristic the app writes profiles to.

- Service UUID: `________________________________`  (128-bit, e.g. from Wireshark)
- Write characteristic UUID: `________________________________`
- Write type: ☐ Write Request (0x12, with response)  ☐ Write Command (0x52, no response)
- Advertised device name (helps the app filter): `____________`

> Put these into `app/protocol.js` (`SERVICE_UUID`, `WRITE_CHARACTERISTIC_UUID`)
> and `sender/send_profile.py` (same names).

### 2. Which slot (Blue/Red/Green) is selected
Capture "save to Blue" and "save to Red", diff them. The one byte that differs
is the slot selector.

- Blue = `0x__`   Red = `0x__`   Green = `0x__`
- Slot byte lives at offset `___` of the write (or is it a different
  characteristic per slot? note here): `______________________`

### 3. The button-mapping layout
Capture a known profile, then change ONE input and re-capture, and diff. Repeat
for a few inputs/targets until the pattern is clear.

- Overall packet: length `___` bytes. Any header/marker bytes? `____________`
- Each input's target is 1 byte? `___`  Order of inputs in the packet:
  `P1,P2,P3,P4,S1,S2,G1,G2` ? (correct as you learn it)
- **Target codes** (what byte means "map to X"):
  | Target | byte |            | Target | byte |
  |--------|------|------------|--------|------|
  | Cross  | 0x__ |            | L2     | 0x__ |
  | Circle | 0x__ |            | R2     | 0x__ |
  | Square | 0x__ |            | L3     | 0x__ |
  | Triangle| 0x__ |           | R3     | 0x__ |
  | L1     | 0x__ |            | D-Up   | 0x__ |
  | R1     | 0x__ |            | D-Down | 0x__ |
  | (disabled) | 0x__ |        | D-Left/Right | 0x__ / 0x__ |
- Checksum / trailer at the end? How is it computed? `____________________`

### 4. Any handshake before the write?
Sometimes a device needs a "select edit mode" or "unlock" write first, or a
sequence: (a) notify-enable on a status characteristic, (b) write profile,
(c) write "commit/save". Note the full sequence of writes seen around a save:

```
(paste the ordered list of writes from parse_snoop.py here)
```

> If there's a handshake, add those extra writes to
> `sendProfileOverBluetooth()` in `protocol.js` and to `send()` in
> `send_profile.py`, before/after the main profile write.

## Sanity checks once configured
- App banner disappears (set `CONFIGURED = true`).
- Sending a profile makes the target slot's light behave like the official app.
- Re-capture your own app's write and confirm the bytes match the official
  app's for the same profile.
