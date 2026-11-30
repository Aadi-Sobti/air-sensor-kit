# First-time-user test (M10): how to run it

**Goal (PLAN.md M10 "Done when"):** at least 3 people who have never seen the kit build it and set it up **alone**,
**without scanning the wrong QR code**, and can find their sensor afterward on `/my`. Then we fix the top issues.

## Before the tests (founder)
- [ ] One kit per tester, prepared with `tools/provision.py` (both stickers on the card). Reuse kits between testers
      only after a FLASH long-press + re-provisioning, so each person starts from a fresh, unconfigured sensor.
- [ ] Mix of kit versions if #12 is still open: at least one "separate parts" kit.
- [ ] Mix of paths: at least one person with a computer (Chrome/Edge), at least one with a phone only. Ideally one
      iPhone and one Android user, and one Spanish speaker using the Spanish card and guide.
- [ ] Testers who fit the recipients: no electronics experience; ideally not tech-savvy.
- [ ] A home-like setting with 2.4 GHz WiFi you know the password for (the tester types it, as a recipient would).
- [ ] Print this page's observation sheet (one per tester) and the card draft (`docs/guides/card.md`).
- [ ] Optional: ask the tester if you may film their hands (no faces, no screens with passwords).

## During the test (observer)
Say only: "Please build and set up this air sensor using the card. Think out loud. I can't help, but you can stop
any time." Then **stay silent**. Don't point, don't explain, don't help unless something could break or the tester
asks to stop. Note the time at each milestone and every hesitation.

If the tester is stuck for more than 3 minutes, give the smallest hint you can, and write down exactly what you said.
A test that needed a hint counts as "not alone" for that step.

## Observation sheet (one per tester)
Tester # ____  · Path: computer / phone · Phone: iPhone / Android / – · Language: EN / ES · Kit: parts / pre-wired / built

| Milestone | Time (mm:ss) | Alone? | Notes (what they did, said, re-read, got wrong) |
|---|---|---|---|
| Opened the box, started reading the card | | | |
| Sensor cable into adapter | | | |
| 4 wires on the adapter (if needed) | | | |
| 4 wires on the WiFi board (colors right?) | | | |
| Light on (plugged in) | | | |
| Found the setup method (computer / phone) | | | |
| **Scanned the right QR** (SETUP for phone setup; OWNER only at the end) | | | Wrong one scanned? Y / N |
| Picked WiFi + typed password | | | Wrong password first? Y / N |
| Address + Outside/Inside | | | |
| "Connected!" / "You're all set!" | | | |
| Found their sensor on `/my` (OWNER sticker or typed code) | | | |
| Total build time (target ~10 min) | | | |
| Total setup time (target ~3 min) | | | |

**After the test, ask:** What was the most confusing moment? What did you expect to happen that didn't? Was any
word on the card or page unclear? Would you know what to do if the light double-blinks?

## Move / re-setup task (after the main test)
Do this with at least one phone tester and one computer tester. It checks the card's "Moving or new WiFi" lines
(decision 2026-11-30): plug in at the new place, wait about 3 minutes for the double blink, scan SETUP; or use
`<site>/setup` with a computer; FLASH only as the last resort.

**Before you say anything (observer):** unplug the sensor. Make its saved WiFi unreachable, as after a real move:
turn the home router's WiFi off, or take the sensor out of its range. Turn on a WiFi the sensor has never seen to be
the "new home" WiFi, for example a hotspot on the observer's phone (2.4 GHz if it has that option). Give the tester
its name and password, as a recipient would know their own.

Then say only: "Pretend you just moved to a new home with this new WiFi. Use the card to get the sensor working
again." Stay silent, as in the main test.

| Milestone | Time (mm:ss) | Alone? | Notes (what they did, said, re-read, got wrong) |
|---|---|---|---|
| Found the "Moving or new WiFi" lines on the card | | | |
| Picked a way (computer / phone / FLASH) | | | Which one, and why? |
| (Phone) Waited for the double blink (about 3 min) before scanning | | | Scanned too early? Y / N |
| (Phone) Joined the setup WiFi and the setup page opened | | | |
| (Computer) "Connected!" on `<site>/setup` | | | |
| Picked the new WiFi + typed its password | | | Wrong password first? Y / N |
| Typed the new address | | | |
| Working again ("Connected!" / "You're all set!", or "Working" on `/my`) | | | |
| Opened the box and pressed FLASH? (should not be needed here) | | | Pressed RST, or held FLASH while plugging in? Y / N |
| Total re-setup time | | | |

**Ask:** Was it clear which way to pick? Did you see the double blink? Would you have known to update the address on
`/my` if you had kept the same router?

## After all tests (founder → agent)
Send the sheets (photos are fine) to the agent. The agent records results in PLAN.md M10, lists the top issues by
how many testers hit them, and proposes fixes (card wording, guide, setup pages). Wording changes need your approval.

**Privacy:** testers' addresses go into the system like any recipient's. If a tester doesn't want that, use the
FLASH long-press + "Delete my data" on `/my` after the test, or give them a public place's address (e.g. a library).
