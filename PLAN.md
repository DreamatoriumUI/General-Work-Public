# Plan — from "3 slots, hand-entered" to "unlimited, one tap"

Small steps, in order. Each one is finishable on its own so ADHD can't derail
the whole thing — you always have a next single action, and stopping between
steps loses nothing.

## ✅ Phase 0 — Foundation (DONE, in this repo)
- [x] Confirm how the controller is configured (BLE from the SCUF app).
- [x] Build the profile **library** app (store/search/backup unlimited layouts).
- [x] Build the **capture + diff** tool that decodes the byte format.
- [x] Build the **sender** scaffolds (web + desktop) with the format isolated to
      one file each, so the last step is a fill-in-the-blanks, not a rewrite.

## ⬜ Phase 1 — Use the library today (5 minutes, no hardware)
- [ ] Open the app, add a few of your most-played games' layouts.
- [ ] Export a backup. Now your layouts live somewhere other than your memory.
> Payoff already: you stop *forgetting* layouts. You still hand-enter for now.

## ⬜ Phase 2 — The one capture session (the unlock)
Needs: your controller + the SCUF app + an Android phone (yours or borrowed).
- [ ] Turn on Bluetooth HCI snoop logging (`tools/capture/README.md` step 2).
- [ ] Use the official app to send a profile to the **Blue** slot; pull the log.
- [ ] Run `parse_snoop.py` — find the write that carries the profile.
- [ ] Capture again with **one** button changed; `--diff` the two.
- [ ] Capture "save to Blue" vs "save to Red" to find the slot byte.
- [ ] Fill in `docs/protocol-notes.md`.
> This is the only step I can't do for you. Bring the diffs back and we finish.

## ⬜ Phase 3 — Wire it up (fill in the blanks)
- [ ] Put the real service/characteristic UUIDs + byte layout into
      `app/protocol.js` and `sender/send_profile.py`.
- [ ] Set `CONFIGURED = true`.
- [ ] Test: send a profile, confirm the controller's slot changes like the real
      app does.
- [ ] Handle any handshake writes (if the capture shows an unlock/commit step).

## ⬜ Phase 4 — Make it yours
- [ ] Host on GitHub Pages, install to your phone's home screen.
- [ ] Rename the 8 inputs to match how you think about your controller.
- [ ] Optional niceties: duplicate-a-profile, per-game folders, a "recently
      sent" list, an "apply to whichever slot is active" shortcut.

---

### If you get stuck at the capture
Common snags and fixes are in `tools/capture/README.md`. The two most likely:
- **Log file is empty** → toggle Bluetooth off/on after enabling the snoop log,
  then redo the save.
- **Too much noise in the log** → keep the session tiny: connect, send one
  profile, stop. Then `--writes-only` and look at the longest writes.

### The core idea, in one sentence
The SCUF app sending a profile is just *"write these bytes to this Bluetooth
characteristic."* We watch it do that once, then do the same thing ourselves —
for as many layouts as you like.
