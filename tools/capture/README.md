# Capturing the SCUF profile protocol

**Goal of this step:** watch the *official* SCUF app send a profile to your
controller once, so we can learn the exact bytes it sends. After that, our own
app can send the same bytes — and you never hand-enter a layout again.

You only have to do this a handful of times, ever. It is a one-time decode, not
part of your daily routine.

> **Is this allowed?** Yes. You own the controller and the app, and you're
> capturing your *own* Bluetooth traffic to make an accessibility tool for your
> *own* use. That's interoperability for personal use. Don't redistribute
> Corsair's app or its internals; do build yourself a tool that talks to your
> own hardware.

There are two ways to capture. Start with Path A — it needs **no extra
hardware**, just an Android phone.

---

## Path A — Android built-in capture (recommended, free)

Android can record all Bluetooth traffic to a file. No root needed.

### 1. Turn on Developer Options
Settings → About phone → tap **Build number** 7 times.

### 2. Enable Bluetooth HCI snoop log
Settings → System → Developer options → **Enable Bluetooth HCI snoop log**
→ set to **Enabled** (on some phones it's a toggle; on others pick "Filtered"
vs "Full" — choose **Full**).

Then **turn Bluetooth off and on again** (this makes the log actually start).

### 3. Do the thing we want to record
Open the SCUF app, connect to your Omega, and **send a profile to the Blue
slot** — a simple one you can remember (e.g. paddle 1 = X, everything else
default). Watch it save. That's it.

Keep the session short and focused: connect → send one profile → done. A short
log is much easier to read.

### 4. Get the log file off the phone
The file is usually at `/sdcard/Android/data/btsnoop_hci.log` or
`/data/misc/bluetooth/logs/btsnoop_hci.log`. Two ways to grab it:

- **With a computer + USB (easiest):** install `adb` (Android Platform Tools),
  enable **USB debugging** in Developer options, plug in, then:
  ```
  adb pull /sdcard/Android/data/btsnoop_hci.log capA.log
  ```
  If that path 404s, try:
  ```
  adb bugreport bugreport.zip
  ```
  and find `btsnoop_hci.log` inside `FS/data/misc/bluetooth/logs/` in the zip.

- **No computer:** some phones let you generate a bug report
  (Developer options → **Take bug report**) and share the zip to yourself; the
  log is inside it.

### 5. Read it
```
python3 parse_snoop.py capA.log --writes-only
```
You'll see a list of writes the phone sent to the controller. One of them
(often a long one, or a burst of them right when you hit "save") is the profile.

### 6. Capture a SECOND time with ONE change
Repeat steps 3–4, but this time change **exactly one button** (e.g. paddle 1 =
X → paddle 1 = Square). Save it as `capB.log`. Then diff:
```
python3 parse_snoop.py capA.log --diff capB.log
```
The bytes it reports as **CHANGED** are where "paddle 1's target" lives in the
format. Do this a few times for different buttons and targets and the whole
layout falls out. Write what you learn into `../../docs/protocol-notes.md`.

---

## Path B — Hardware sniffer (if you only have an iPhone, or Path A misbehaves)

iOS doesn't expose a simple snoop log without a Mac. Two options:

- **Nordic nRF52840 dongle (~US$10–15)** + the free **nRF Sniffer for
  Bluetooth LE** plugin for **Wireshark**. It passively records BLE over the
  air. Export the capture and either read it in Wireshark (filter:
  `btatt.opcode.method == 0x12 || btatt.opcode == 0x52`) or save it as a
  `btsnoop` file and run `parse_snoop.py` on it.
- **Any cheap Android phone** borrowed for ten minutes does Path A for free.

Whichever you use, the output we need is the same: **which handle gets written,
and the bytes.**

---

## What to look for in the writes

- A **handle** that receives a **big-ish write** (dozens of bytes) exactly when
  you press "save profile" — that's almost certainly the profile blob.
- Repeatable structure: the same handle, similar length, each time you save.
- Which slot (Blue / Red / Green) you targeted probably shows up as **one byte
  that differs** between "save to Blue" vs "save to Red" — capture both and diff.
- The custom **service/characteristic UUIDs** — if your capture tool shows GATT
  discovery (Wireshark does; `parse_snoop.py` shows handles only), note the
  128-bit UUID of that characteristic. Our sender needs it. In Wireshark, look
  at the `Read By Type Response` / `Find Information Response` packets, or just
  right-click the write → follow the handle to its characteristic.

Record everything you find in **`docs/protocol-notes.md`** — that file is the
recipe our app follows.

---

## Then what?

Once `docs/protocol-notes.md` has (1) the characteristic UUID to write to and
(2) how the profile bytes are laid out, you fill those into:

- `app/protocol.js` — `encodeProfile()` and the `WRITE_CHARACTERISTIC` UUID, and
- `sender/send_profile.py` — the same two things,

and the "store 50 profiles, tap to send" app is live. Everything else is
already built and waiting for those bytes.
