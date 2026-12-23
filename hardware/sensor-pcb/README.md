# Air sensor board r1

One small board that replaces the NodeMCU, the dust-sensor adapter board and the four jumper wires. The builder plugs in
the dust sensor's own cable and a USB-C cable. Nothing to solder. Temperature and humidity are measured on the board.

**Status (2026-12-23): drawn, routed and passing KiCad's checks. Not ordered, not built, not tested on hardware. Its
firmware compiles and passes tests on a computer, but has never run on a board.** The v1 kit stays on the NodeMCU; this board changes nothing in it until the founder says so
(open decision #62 in `docs/decisions.md`).

![Board, top](pictures/board-top.png)

(The USB-C socket, the button and the temperature sensor show as bare pads because KiCad has no 3D model for them.)

## What's on it
| Part | What it does |
|---|---|
| ESP32-C3-WROOM-02-N4 (U1) | WiFi, processor and USB in one module that already has an FCC approval (2AC7Z-ESPC3WROOM) |
| SHT40 (U2) | Temperature and humidity, on a small island cut off from the board's heat by a 1 mm slot |
| Molex 53261-0871 socket (J1) | Takes the cable that comes with a **PMS5003 or PMS5003T** (same socket and pin order) |
| USB-C socket (J2) | Power, and setup from the browser. Works with either way up and with USB-C chargers |
| Resettable fuse, spike clamp, USB static protection (F1, D1, U4) | A short or a static zap shouldn't destroy the board |
| Blue light (D2), SETUP button (SW1) | Same jobs as on the NodeMCU. Holding SETUP while plugging in starts USB recovery mode |
| 7 test pads on the back | 5V, 3V3, GND, TX, RX, EN, BOOT, for bring-up and repairs |

31 x 58 x 1.6 mm, 2 layers, all parts on one side. That is the NodeMCU's size, so it fits the housing's board rails.

## Before ordering: check the socket's pin order with a meter (5 minutes)
**Done 2026-12-23: the founder checked the current adapter, and VCC is the contact at the far right, as this board expects.** The
check stays here for anyone using a different adapter or cable. Still do step 4 of the first-board test list.

**This is the one mistake that would put 5 V on the wrong wire.** Plantower and Molex number the pins from opposite ends:
Plantower's drawing puts pin 1 (5 V) on the right when you look into the sensor's socket, while Molex counts from the left.
The cable is wired straight through. So 5 V is on Molex pin **8**, not 1. This came from drawings, so it needed a check on real parts.

1. Lay the current adapter board flat, parts up, with its sensor socket's opening facing you.
2. Meter on continuity (beep). One probe on the adapter's **VCC** pin; touch the socket's contacts with the other.
3. **VCC must be the contact at the far right**, and GND the one next to it. If not, stop and don't order.

This works if the adapter's socket lies flat on the top side, like J1. If it stands upright or sits underneath, send a photo.

## Pinout
**J1, dust sensor** (looking into the socket, parts side up, from right to left):

| Position | Molex pin | Plantower pin | Signal | ESP32-C3 pin |
|---|---|---|---|---|
| Far right | 8 | 1 | 5 V | (after the fuse) |
| | 7 | 2 | GND | |
| | 6 | 3 | SET (high = running) | GPIO1, 100 ohm, 10k pull-up |
| | 5 | 4 | RXD (into the sensor) | GPIO3, 100 ohm |
| | 4 | 5 | TXD (out of the sensor) | GPIO10, 100 ohm |
| | 3 | 6 | RESET (low = reset) | GPIO0, 100 ohm, 10k pull-up |
| Far left | 2, 1 | 7, 8 | not connected | |

**Everything else:** SHT40 data GPIO4, clock GPIO5 (I2C address 0x44) · light GPIO6 (on when low) · SETUP button GPIO9 (low
when pressed) · USB GPIO18/19 · serial log TX GPIO21, RX GPIO20 (3.3 V) · GPIO2 and GPIO8 have pull-ups the chip needs to start.

## How accurate the temperature is
- **The chip:** typically within ±0.2 °C and ±1.8 %RH ([Sensirion](https://sensirion.com/products/catalog/SHT40)).
- **In the housing: worse, and not measured yet.** The WiFi module, regulator, dust sensor and sun all warm the air around
  it, so expect it to read **high**, with humidity reading low to match. At 90 %RH, 1 °C too warm means about 5 %RH too low.
- **What the board does about it:** the sensor sits at the bottom, 35 mm below the WiFi module, behind a slot, joined by four hair-thin
  tracks with no copper around it.
- **What's still needed:** run it for a few hours in the closed housing next to a known thermometer, indoors and then in
  the shade, and record the difference. Until then, treat it as a trend, not a weather reading. "Record first, switch
  later" (decision 2026-11-30) still applies to the public dust numbers.

## Cost (estimates from prices read 2026-12-23; not a quote)
| Boards | Total before shipping and tax | Each |
|---|---|---|
| **5 (chosen)** | about $70, or about $105-125 delivered | about $14 |
| 10 | about $95-100 | about $10 |
| 30 | about $195 | about $6.50 |

Roughly $33 of a small order is fixed: [JLCPCB's](https://jlcpcb.com/help/article/pcb-assembly-price) $8.18 setup, $1.53 stencil and $3.07 for each less-common part type. The parts
come to about $6 a board, mostly the WiFi module ($3.05) and SHT40 ($1.56).

**Per kit:** at 30 boards this is about $2 more than a NodeMCU alone (about $4.39), before counting the adapter board and wires it
removes. It uses a plain PMS5003, which should cost the same as or less than the PMS5003T (prices still unconfirmed, `docs/COSTS.md`).

## Parts
Exact list for the factory: [`jlcpcb/sensor-board-bom.csv`](jlcpcb/sensor-board-bom.csv). Prices are LCSC's at 10 pieces or the nearest step.

| Ref | Part | LCSC | About |
|---|---|---|---|
| U1 | Espressif ESP32-C3-WROOM-02-N4 | [C2934560](https://www.lcsc.com/product-detail/C2934560.html) | $2.66 |
| U2 | Sensirion SHT40-AD1B-R3 | [C2848306](https://www.lcsc.com/product-detail/C2848306.html) | $1.56 |
| J1 | Molex 53261-0871 | [C293349](https://www.lcsc.com/product-detail/C293349.html) | $0.27 |
| U3 | TI TLV75733PDBVR, 3.3 V 1 A regulator | [C485517](https://www.lcsc.com/product-detail/C485517.html) | $0.21 |
| J2 | HRO TYPE-C-31-M-12 | [C165948](https://www.lcsc.com/product-detail/C165948.html) | $0.19 |
| U4 | ST USBLC6-2SC6 | [C7519](https://www.lcsc.com/product-detail/C7519.html) | $0.16 |
| F1 | JK-nSMD075-16 resettable fuse, 0.75 A | [C409806](https://www.lcsc.com/product-detail/C409806.html) | $0.03 |
| D1 | SMF5.0A | [C19077497](https://www.lcsc.com/product-detail/C19077497.html) | $0.03 |
| SW1 | XKB TS-1187A-B-A-B | [C318884](https://www.lcsc.com/product-detail/C318884.html) | $0.02 |
| D2 | Blue 0603 LED, KT-0603B | [C2288](https://www.lcsc.com/product-detail/C2288.html) | $0.01 |
| 8 capacitors, 17 resistors | see the BOM | | under $0.10 together |

**Why this module:** the smaller ESP32-C3-MINI-1 needs JLCPCB's Standard assembly (X-ray, higher fees, 70 x 70 mm minimum).
The WROOM-02 is accepted on the cheaper Economic line.

## Ordering at JLCPCB (the founder does this)
1. The meter check above is done; repeat it only if the adapter or cable changes.
2. Upload [`jlcpcb/sensor-board-gerbers.zip`](jlcpcb/sensor-board-gerbers.zip). 2 layers, 1.6 mm, quantity 5; leave the rest at the defaults.
3. Turn on **PCB Assembly**: Economic, top side, 5 boards, and **Confirm Parts Placement: yes**.
4. Upload `sensor-board-bom.csv` and `sensor-board-cpl.csv`. All 17 part types should be found and in stock.
5. In the placement preview, compare with the picture above. U3, U4, J1 and J2 are already corrected for JLCPCB's own
   footprints, but nobody has seen the real preview. Check U1 (antenna at the top edge), J1 (opening to the right), J2
   (opening down), the pin-1 dots of U2, U3 and U4 (U3 top left, U4 bottom left), D1 (band to the left) and D2.
6. Stop and ask if it asks for Standard assembly, or if the total is far from $70.

## Firmware
Same firmware as the v1 kits (`firmware/`), built for this chip. **It has never run on a board**, so treat every line below as
unverified until the test list passes.
- **Build:** `pio run -d firmware -e release-sensor-board` (or `dev-sensor-board`). The first build downloads about 3.8 GB.
- **First flash:** hold SETUP while plugging in, then write `factory.bin` from `firmware/.pio/build/<env>/` at address 0, or let
  `python3 tools/provision.py --env dev --allow-dev` do it. It erases the board, so a used one loses its identity.
- **Same as v1:** setup page, browser setup over USB, signed uploads with pinned certificates, light, SETUP button (hold 5 s).
- **Extra way to set it up:** the ProseFire app over Bluetooth (`docs/USER_FLOW.md` Part 2 C). It is on only while the board waits
  for setup, and needs the setup password from the sticker. The setup WiFi and USB work as before, with or without it.
- **Different from v1:** pins and hardware serial (`firmware/src/config.h`), plain PMS5003 (`PMS_MODEL_T=0`), temperature and
  humidity from the SHT40, IDs like `esp32-402719235`, and updates that go back to the old version if the new one can't upload.
- **Where:** chip-specific code is in `firmware/src/esp32c3/`, its host-tested logic in `firmware/lib/core/src/{sht40,esp32_compat,ota_slots}.*`,
  the flash layout in `firmware/partitions_sensor_board.csv`.
- **Before a board can upload or be registered,** the founder has to deploy the backend and website with this change.

## First-board test list
Stop at the first failure. Use one board until step 6 passes.
1. **Look:** all parts present, none turned round, no solder bridges on J1, J2 or U2.
2. **No power, meter on ohms:** 5V to GND and 3V3 to GND (back pads) are not shorted.
3. **USB power, no dust sensor:** 5V pad reads 4.7-5.2 V, 3V3 pad reads 3.2-3.4 V. Nothing gets hot in a minute.
4. **Cable check, before the dust sensor:** plug only the cable into J1. At its loose end, 5 V and GND must be on the
   same two contacts as when that cable is plugged into the old adapter.
5. **Computer:** the board shows up as a USB serial port with the cable both ways up. SETUP held while plugging in starts recovery mode.
6. **Firmware (`dev-sensor-board`):** the light blinks, holding SETUP for 5 s logs `long_press`, and the `[sht]` log line shows a
   sensible temperature and humidity with `err=0`. The log keeps coming after a restart.
7. **Dust sensor:** 10 minutes of good frames; the 5V pad stays above 4.5 V (the sensor's minimum) while WiFi sends. With a
   weak charger or a long thin cable the margin is small, so test with the kit's real cable. Try a PMS5003T too, if there is one.
8. **WiFi:** signal within a few dB of a NodeMCU in the same spot, inside the housing.
9. **Temperature:** the comparison described above. Also log how much it rises in the first hour.
10. **Unplug and replug 20 times:** it starts every time, with the same ID and short code.
11. **Setup:** in the browser over USB and with a phone over the setup WiFi, each with a wrong password first (it must say so).
12. **Setup from the app over Bluetooth** (one iPhone, one phone with Android 12 or newer, one with Android 11 or older):
    - Set it up with the sticker, and once by typing the setup password. Note the `[ble] on ms=... heap=...` log line: how long the
      start took and the free memory. The setup page must still open on another phone while Bluetooth is on. Below about 90 KB
      Bluetooth doesn't start; adjust `kMinHeap` to what you measure.
    - Wrong setup password (refused), then wrong WiFi password (it must say so, and a second try must work).
    - No WiFi password, address, setup password or owner code in the serial log. The address shows on `/my`, not on the public map.
    - Setup page and app at the same time: whoever taps Connect first wins, and the other is told.
    - Refuse the permission, and switch Bluetooth off: the app says what to do and **Use the setup page instead** works. On
      Android 11 and older the reason for the location question shows first, refusing goes straight to the setup page, and it says so if
      location is switched off. Android 12 and newer must never ask for location.
    - After setup, `[ble] off` appears and a Bluetooth scanner app no longer sees the board. Reset and set up 10 times: free memory after each
      `[ble] off` must not keep falling.
    - Walk out of range in the middle, and close the app in the middle: the board can still be set up either way afterwards.
    - With a v1 kit instead: the app gives up after 15 seconds and offers the setup page.
13. **Uploads:** readings arrive for an hour with `ssl_err=0`; note `heap_during`. Then set the board up behind a router without
    internet and check that it recovers.
14. **Updates (dev key):** a signed update installs and is kept after its first upload; an unsigned and a tampered file are refused; an
    update that can't upload goes back to the old version after 45 minutes, and one that crashes at start goes back at once.
15. **Packing tool:** `tools/provision.py` flashes, registers and confirms an empty board, and refuses one that already has a code.
16. **Soak:** several days on home WiFi, like v1 had.

## Housing changes needed
The housing branch (`outdoor-housing`) is not changed here. From its current model:
- **USB opening:** modelled for a micro-USB plug, 10.8 x 6.4 mm, in the centre. A USB-C plug is about 12.4 x 6.5 mm (measure
  the real cable) and sits **4 mm to the left of centre**, seen from the parts side.
- **Cable room on the right:** the dust-sensor cable leaves sideways from the right edge at mid height. Keep about 10 mm free for the plug and bend.
- **Air at the bottom right corner:** the temperature sensor sits there. Keep walls and foam off it.
- **Adapter bin:** no longer needed.
- **Fits as is, on paper:** 31 x 58 x 1.6 mm is inside the rails' 30.5-31.5 x 57-59 mm range, and the parts are low enough (4.5 mm allowed).
- **SETUP and the light** need the base off to reach or see, as today.

## Checks
KiCad 10.0.9 and Freerouting 2.6.0, warnings counted as failures:
- **Schematic (ERC):** 0 violations. **Board (DRC, compared with the schematic):** 0 violations, 0 unconnected, 0 mismatches.
- **Own checks:** J1 pin order, nothing but the four thin tracks on the temperature island, power tracks at full width, every plated round hole on copper.
- **JLCPCB's limits** ([read 2026-12-23](https://jlcpcb.com/capabilities/pcb-capabilities)): copper to edge 0.4 mm (minimum 0.2), slot 1.0 mm (minimum 1.0), holes 0.2 mm (minimum 0.15).

- **Factory placement:** each main part's pads, placed the way JLCPCB's footprint data says, land on this board's pads (SHT40, module,
  sockets, regulator, protection, button, light).
- **Independent review** of every connection against the part data: no circuit errors. It found the placement corrections above, now fixed.

**Known limits, fine for 5 test boards, worth improving in r2:**
- The antenna is at the board's edge with no copper near it, but bare board sits under and beside it. Espressif prefers it to
  overhang, so expect somewhat less WiFi range.
- The two USB data tracks don't run side by side. That should be fine at this USB speed; look here first if USB is flaky.
- The spike clamp (D1) stops static and short spikes. It doesn't protect the regulator from a faulty charger that puts out more than 6 V.

**Not verified:** anything on real hardware, including this board with a real cable and sensor, the fit in a printed housing, WiFi range, temperature
offset and power draw. The module's FCC approval covers the module; what a finished product needs is open decision #23.

## Files
| File | What |
|---|---|
| `circuit.py` | **Change this one.** Every part, connection and position |
| `build.py`, `kigen.py` | Turn it into everything below and run the checks |
| `sensor-board.kicad_*`, `*-lib-table` | The KiCad project (generated) |
| `sensor-board-routed.ses`, `.ses.sha256` | Kept routes, reused while the layout is unchanged |
| `sensor-board-schematic.pdf`, `sensor-board-assembly.pdf` | Schematic and part-position drawing |
| `jlcpcb/`, `pictures/` | Factory files and renders |

Rebuild (about a minute; Freerouting is only needed after a layout change):
```
KICAD_APP=/Applications/KiCad/KiCad.app FREEROUTING=/path/to/freerouting-cli \
  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/sensor-pcb/build.py
```

## Sources
- Dust sensor sockets: Plantower PMS5003 manual V2.3 ([copy](https://www.aqmd.gov/docs/default-source/aq-spec/resources-page/plantower-pms5003-manual_v2-3.pdf)) and PMS5003T specification PTQ3007-2015 V1.1.
- Cable wired straight through: [Adafruit 4928](https://www.adafruit.com/product/4928). Same pin order on another maker's working board: [PMSX003-Breakout](https://github.com/AKstudios/PMSX003-Breakout).
- Temperature sensor layout: Sensirion's SHT4x datasheet and its design guide for humidity sensors.
