// protocol.js — the ONE place the SCUF Omega wire-format lives.
//
// Everything else in the app is done. This file is the last mile: it turns a
// profile (paddle -> button choices) into the exact bytes the controller
// expects, and names the Bluetooth characteristic to write them to.
//
// Right now it runs in MOCK mode, because we haven't captured the real format
// yet (see tools/capture/). In mock mode the app is fully usable — you can
// build, store, search and organise your whole library — and "Send" runs a
// realistic simulation so you can feel the flow. The moment you decode the
// real format, flip CONFIGURED to true and fill in the three marked spots.
//
// You do NOT need to touch any other file.

export const Protocol = {
  // ---- FLIP THIS TO true ONCE THE THREE ITEMS BELOW ARE REAL ----
  CONFIGURED: false,

  // (1) The controller's custom GATT service + characteristic the app writes to.
  //     Get these from your capture (Wireshark shows the 128-bit UUIDs; see
  //     tools/capture/README.md). Placeholders below are NOT real.
  SERVICE_UUID: "0000fff0-0000-1000-8000-00805f9b34fb",        // TODO: real value
  WRITE_CHARACTERISTIC_UUID: "0000fff1-0000-1000-8000-00805f9b34fb", // TODO: real value

  // The three on-controller slots, by their light colour.
  SLOTS: [
    { id: "blue",  label: "Blue",  color: "#2f6bff" },
    { id: "red",   label: "Red",   color: "#ff3b3b" },
    { id: "green", label: "Green", color: "#22c55e" },
  ],

  // The 8 remappable inputs on the Omega. Rename these to match how you think
  // about your controller — they're just labels + stable ids.
  SOURCES: [
    { id: "P1", label: "Paddle 1 (top-left)" },
    { id: "P2", label: "Paddle 2 (bottom-left)" },
    { id: "P3", label: "Paddle 3 (top-right)" },
    { id: "P4", label: "Paddle 4 (bottom-right)" },
    { id: "S1", label: "Side button — left (SAX)" },
    { id: "S2", label: "Side button — right (SAX)" },
    { id: "G1", label: "G-Key 1" },
    { id: "G2", label: "G-Key 2" },
  ],

  // What each input can be mapped to. PlayStation names, since it's a PS5 pad.
  // The `code` values are a GUESS for the mock; real codes come from capture.
  TARGETS: [
    { id: "NONE",     label: "— (disabled)", code: 0x00 },
    { id: "CROSS",    label: "Cross ✕",       code: 0x01 },
    { id: "CIRCLE",   label: "Circle ◯",      code: 0x02 },
    { id: "SQUARE",   label: "Square ▢",      code: 0x03 },
    { id: "TRIANGLE", label: "Triangle △",    code: 0x04 },
    { id: "L1",       label: "L1",            code: 0x05 },
    { id: "R1",       label: "R1",            code: 0x06 },
    { id: "L2",       label: "L2",            code: 0x07 },
    { id: "R2",       label: "R2",            code: 0x08 },
    { id: "L3",       label: "L3 (stick)",    code: 0x09 },
    { id: "R3",       label: "R3 (stick)",    code: 0x0a },
    { id: "DUP",      label: "D-Pad Up",      code: 0x0b },
    { id: "DDOWN",    label: "D-Pad Down",    code: 0x0c },
    { id: "DLEFT",    label: "D-Pad Left",    code: 0x0d },
    { id: "DRIGHT",   label: "D-Pad Right",   code: 0x0e },
  ],

  targetCode(targetId) {
    const t = this.TARGETS.find((x) => x.id === targetId);
    return t ? t.code : 0x00;
  },

  slotCode(slotId) {
    // GUESS for the mock. Real values almost certainly come from diffing a
    // "save to Blue" capture against "save to Red" — see capture README.
    return { blue: 0x00, red: 0x01, green: 0x02 }[slotId] ?? 0x00;
  },

  // (2) encodeProfile — turn a profile into the bytes to write.
  //
  // THIS LAYOUT IS A PLACEHOLDER. It produces something structurally sane so
  // the app is testable, but it is NOT the controller's real format. Replace
  // the body with what you learn from tools/capture, keeping the signature.
  //
  // returns: Uint8Array
  encodeProfile(profile, slotId) {
    const bytes = [];
    // Made-up framing so mock output looks like a real packet in the log.
    bytes.push(0xa5);                 // pretend "start of profile" marker
    bytes.push(this.slotCode(slotId));
    bytes.push(this.SOURCES.length);  // number of mappings
    for (const src of this.SOURCES) {
      const targetId = profile.map[src.id] || "NONE";
      bytes.push(this.targetCode(targetId));
    }
    // pretend "checksum" = XOR of everything so far
    let x = 0;
    for (const b of bytes) x ^= b;
    bytes.push(x);
    return new Uint8Array(bytes);
  },

  // (3) Nothing else to change. sendProfile below uses the above.
  //
  // Actually write to the controller over Web Bluetooth. Only called when
  // CONFIGURED is true. Returns a short status string.
  async sendProfileOverBluetooth(profile, slotId, logFn = () => {}) {
    if (!navigator.bluetooth) {
      throw new Error(
        "This browser has no Web Bluetooth. Use Chrome/Edge on Android or " +
        "desktop, or use the desktop Python sender in /sender."
      );
    }
    logFn("Requesting device…");
    const device = await navigator.bluetooth.requestDevice({
      // Once you know the controller's advertised name or service, tighten
      // this filter. acceptAllDevices lets you pick it from the list for now.
      acceptAllDevices: true,
      optionalServices: [this.SERVICE_UUID],
    });
    logFn(`Connecting to ${device.name || "controller"}…`);
    const server = await device.gatt.connect();
    logFn("Discovering service…");
    const service = await server.getPrimaryService(this.SERVICE_UUID);
    const char = await service.getCharacteristic(this.WRITE_CHARACTERISTIC_UUID);
    const payload = this.encodeProfile(profile, slotId);
    logFn(`Writing ${payload.length} bytes to ${slotId} slot…`);
    // Some devices want writeValueWithResponse; try with, fall back to without.
    if (char.writeValueWithResponse) {
      await char.writeValueWithResponse(payload);
    } else {
      await char.writeValue(payload);
    }
    logFn("Write complete. Disconnecting.");
    server.disconnect();
    return `Sent "${profile.name}" to ${slotId.toUpperCase()} slot.`;
  },
};
