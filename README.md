# Omega Profiles — send unlimited SCUF Omega layouts to your controller

**The problem this solves:** the SCUF Omega only stores **3** profiles (Blue,
Red, Green). If you play 50+ games and each needs its own remap, you're stuck
re-entering button combinations by hand every time you switch games. That's
exhausting — especially the whole reason you bought the controller was to make
your hands hurt *less*, not to force finicky button-combo entry over and over.

This project fixes that: **store as many layouts as you want, then tap one to
push it into the Blue / Red / Green slot** — the same thing the SCUF app does,
but for your whole library instead of just 3.

---

## Is this actually possible? Honest answer: **yes — with one catch.**

The controller receives profiles over Bluetooth. The SCUF app just writes some
bytes to it. If we learn *which* bytes, we can write them too. That learning
step is a **one-time capture** you do with your own phone and controller
(no special hardware, no soldering). After that, the app does the rest forever.

So the plan is a normal, achievable reverse-engineering job — the kind people do
for fitness trackers and smart bulbs all the time — not magic. The catch is just
that **I (Claude) can't do the capture for you**: it needs your physical
controller. Everything *around* that step is already built and tested in this
repo, so the capture is the only thing standing between you and a working app.

> Legality: you own the controller and the app, and you're making an
> accessibility tool for your own use. Capturing your own Bluetooth traffic to
> make your own gear work for you is fine. Don't redistribute Corsair's app.

---

## What's in here (and what already works)

| Folder | What it is | Status |
|--------|-----------|--------|
| **`app/`** | The phone/desktop web app: store unlimited profiles by game, search them, back them up, and send. | **Library works now.** Sending is simulated until the capture is done. |
| **`tools/capture/`** | Step-by-step guide + a `parse_snoop.py` that reads a Bluetooth capture and shows exactly which bytes the SCUF app sends — with a diff mode to decode the format. | **Built & tested.** |
| **`sender/`** | A desktop Python sender (fallback if a browser won't talk to the controller). | **Built.** Simulated until capture. |
| **`docs/protocol-notes.md`** | The "recipe" — the handful of facts the capture needs to fill in. | Template ready. |

The important design point: the entire app is done **except** three small facts
(a Bluetooth address and the byte layout). Those live in exactly one file each
(`app/protocol.js`, `sender/send_profile.py`), clearly marked. Fill them in,
flip one switch, and it's live. Nothing else changes.

---

## Use it today (the part that already helps)

The app is a memory-replacement right now, before any Bluetooth work:

1. Open `app/index.html` (host it — see below — or open locally).
2. Add a profile per game: pick what each paddle / side button / G-Key maps to.
3. Search your library, edit anytime, and **Export** to a backup file so you
   never lose it or rely on memory again.

This alone kills the "I forgot my Elden Ring layout" problem. The Bluetooth step
then kills the "I have to re-enter it by hand" problem.

### Hosting it on your phone
Web Bluetooth needs `https`. The easy route is **GitHub Pages**:
- Push this repo, enable Pages on the `app/` folder (or move `app/` to root),
  and open the URL in **Chrome on Android**. Add it to your home screen — it
  installs like an app.

---

## The one-time capture (the unlock)

Full walkthrough in **[`tools/capture/README.md`](tools/capture/README.md)**.
Short version:

1. On an Android phone, turn on **Bluetooth HCI snoop log** (Developer options).
2. Use the *official* SCUF app to send a profile to the **Blue** slot.
3. Pull the log and run:
   ```
   python3 tools/capture/parse_snoop.py btsnoop_hci.log --writes-only
   ```
4. Change **one** button, capture again, and diff to see where it lives:
   ```
   python3 tools/capture/parse_snoop.py capA.log --diff capB.log
   ```
5. Write what you learn into `docs/protocol-notes.md`, then fill the two marked
   spots in `app/protocol.js` and set `CONFIGURED = true`.

Only have an iPhone? A borrowed Android phone or a ~$12 nRF52840 BLE sniffer
does the capture; see the capture guide.

---

## Roadmap

See **[`PLAN.md`](PLAN.md)** for the phase-by-phase plan and where we are.

**Right now:** everything is built except the capture. The next real-world
action is yours — one capture session — and then we finish the wiring together.
