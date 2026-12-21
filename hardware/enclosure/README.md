# Outdoor sensor housing (v1 kit)

Two printed parts, no screws inside and no tools. **Status: designed, fit-checked and strength-checked in software
only. Not printed or tested yet.** The strength numbers below are hand calculations, not physical tests: print one
and run the test list at the bottom before kits use it. This replaces the earlier shell + insert case, which was
never adopted (decision #20 is still open).

![Assembled, cover, base and grille](img/overview.png)

| File | What | Print it |
|---|---|---|
| `stl/cover.stl` | Stays on the wall. Round body, curved (bell-shaped) roof with a drip edge, open bottom, back plate with 2 keyholes, 2 pairs of strap slots and 2 rails | Upright, open end down (as exported). No supports |
| `stl/base.stl` | Holds everything. Dust-sensor holder, WiFi-board rails, adapter bin, cable post, insect grille. Twists into the cover | Upright, grille down (as exported). No supports |

Size: body 81 mm across, drip edge 95 mm across, 141 mm tall; 101 mm deep including the back plate.

**Slimmed 2026-12-20 to print faster and use less plastic** (same look, same parts, same build steps):
about **135 g instead of 164 g** of plastic (−18%), and about **12 h instead of 14 h** on an ordinary printer at
0.2 mm layers (estimates from `print_estimate.py`; see "Print time and plastic"). What changed:

| Part | Before | Now | Why it's still fine |
|---|---|---|---|
| Cover wall | 2.4 mm | 1.8 mm (4 lines of a 0.4 mm nozzle) | Wind, straps and the lock all pass with room to spare |
| Roof | 2.5 mm | 2.25 mm | Thinnest that passes the 100 N hand-press check across layers |
| Back plate | 5 mm | 3 mm, still 5 mm at the strap bridges | Screw heads still stand 9 mm out from the wall |
| Click catch and lock band | catch 31–35 mm up | 4 mm lower, so the band and neck are 4 mm shorter | Same arm length, flex and strain; all fit checks pass |
| Base grip ring | 3.0 mm | 2.4 mm | Not load-bearing |
| Inside walls (holders, bin, rails) | 2.0 mm | 1.6 mm | Out of the weather; they hold a 42 g sensor |
| Insect grille | bars 5 mm deep | 3 mm deep | Same 2 mm slots, so the same insects are kept out |
| Sensor holder | solid walls | windows above the sensor's face | Easier to lift the sensor out; the air chambers below are unchanged |

The height can't drop without changing the build: it's set by the WiFi board standing in its rails, with its
wires and the USB cable's bend. The biggest time saver left is the printer settings (see below).

## Why it looks like this (PurpleAir-style, our own shape)
- **Sensors at the bottom, facing down, under a rain hood.** Same idea as PurpleAir's outdoor units, which say to
  mount theirs "with the open side facing down" and not to cover the base. The roof is curved and peaked so rain
  and snow slide off and birds can't sit on it. The **drip edge** sticks out 7 mm with a sharp lower edge, and its
  underside slopes up and back at 45°, so water drips off there instead of running back to the body.
- **The dust sensor's inlet and outlet both face down, separated.** It stands on its air-opening face over two small
  chambers. A divider wall runs from the grille up to the sensor's face, so the fan's exhaust can't be breathed in
  again (Plantower: "a shield between inlet and outlet"). The divider sits 25 mm from either end, so the sensor
  can go in either way round.
- **Nothing restricts the inlet.** Inlet restriction lowers readings: a 1 Pa restriction cut counts by 30%
  ([Ouimette et al. 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11236278/)). The grille under the inlet chamber has 250 mm² of opening, against the sensor's own
  ~20 mm² inlet, so the grille adds no measurable restriction. Its 2 mm slots keep out wasps, beetles and most
  spiders. It doesn't stop gnats or ants (nothing that leaves the airflow free would).
- **Electronics above, in still air.** The WiFi board stands in rails above the grille, inside the cover. Rain can't
  fall upward into the open bottom. The cover overlaps the base by 22 mm, and that joint drains outward.
- **The dust sensor sits below the WiFi board's heat**, in outside air. That matters for the PMS5003T's temperature
  and humidity reading (decision 2026-12-01).
- **Easy to build (4 steps, about 2 minutes) and to open again:** turn the base left and pull it down.

## Build steps (proposed: needs the founder's OK before the guide changes)
First do the kit's usual wiring: plug the sensor's cable into the adapter, connect the 4 coloured wires, and plug the
USB cable into the WiFi board.

![The four steps](img/steps.png)

1. **Sensor in.** Push the dust sensor down into its holder, **cable side up**. Either end can go left.
2. **Boards in.** Drop the small adapter board into the bin in front. Slide the WiFi board down the two rails,
   **USB plug first**. The plug hangs down between the rails, and the board can face either way.
3. **Cable.** Wrap the USB cable **3 times around the round post**. Then press it into the slot so it comes out of
   the notch at the back.
4. **Close.** Line up the **▲ on the base with the bar on the cover**. Push the base up into the cover, then turn it
   **right** (clockwise looking up at it from below) about a twelfth of a turn, until it **clicks** and the ▲ meets
   the ▼. The 3 lugs are different sizes, so it only goes in one way.

**Mounting.** Mount it 3–6 ft up, open side down, away from grills, dryer vents and AC units, in shade if you can.
- **Wall or eave:** use two #8 (4 mm) pan-head screws, one 36 mm above the other. Leave the heads standing 9 mm
  out from the wall. Hang the cover's keyholes over them and pull it down.
- **Pole or railing:** use 2 UV-resistant zip ties (up to 9 mm wide). Each goes in one strap slot, across the front
  of the plate and out of the other. The rails on the back centre it on a pole.
- **Cable:** let the cable hang in a **drip loop** lower than the sensor before it goes up to the charger, so
  water drips off the bottom of the loop.

The cover can go on the wall first. Do setup with the base in your hand, where the blue light is visible, then twist
it in. To change WiFi with a phone, turn the base off to reach the FLASH button. The light can't be seen once it's
closed, so the setup page and `/my` show the status, as before.

![Exploded view](img/exploded.png)

## Printing
- **Material: ASA, white or a light colour.**
  - ASA is UV-stable outdoors (Prusa, Bambu and Polymaker all rate it for outdoor use). Its heat-deflection
    temperature is 86–100 °C at 1.8 MPa, well above the ~60 °C a light case reaches in full sun.
  - ASA needs an **enclosed printer** and ventilation (fumes).
  - **PETG** works only for a sensor **in shade**. Its heat-deflection temperature is 62–75 °C, which is too close
    to 60 °C: it can creep or sag in direct summer sun (it fails the heat-margin check below). Makers make no UV
    claim for it.
  - **Not PLA:** it softens near 55–60 °C and breaks down in sunlight.
- **Settings:**
  - 0.4 mm nozzle, 0.2 mm layers, **4 walls**, 5 top and 5 bottom layers, 25% gyroid infill. Most walls are
    1.6–2.25 mm (4–5 lines), so they print solid; infill only fills the few thicker spots.
  - **Fast printers (Creality K1C, Bambu Lab and similar):** use the printer's standard 0.2 mm ASA profile. Each part
    takes about 2 h (cover) and 1 h (base). Thicker layers barely help on these, because the limit is how fast the
    hot end melts ASA, not the number of layers. With two printers, print the cover on one and the base on the other:
    a housing about every 2 h. ASA needs a closed printer: the K1C, P1S and X1 are closed, but the Bambu A1 and
    P1P are open, so use those for PETG test prints.
  - **Ordinary printers:** 0.28 mm layers (a "draft" profile) save about 3 h (see below). That's untested on this
    design: on the first print at 0.28, check that the base still turns and clicks smoothly. Keep the base at
    0.2 mm if it doesn't.
  - **No supports.** A 5 mm brim on the cover helps ASA stay flat. Put the seam at the rear.
  - Temperatures and fan: use the filament maker's settings (typically ASA 250–260 °C nozzle, 90–110 °C bed, fan
    0–30%).
- **Wall thicknesses:**

  | Part | Thickness |
  |---|---|
  | Cover body | 1.8 mm |
  | Cover lock band | 3.4 mm (1.8 behind the lug grooves) |
  | Roof | 2.25 mm (measured square to the surface) |
  | Back plate | 3.0 mm (5.0 at the two strap bridges) |
  | Webs and rails | 3–4 mm |
  | Base ring | 2.4 mm |
  | Base neck and click arms | 2.0 mm |
  | Divider | 2.0 mm |
  | Holders, bin, board rails | 1.6 mm |
  | Cable post | 13 mm across |
  | Insect-grille bars | 1.6 mm wide, 3 mm deep |
- **Clearances** (change them in `Fit` if your printer runs tight):

  | Where | Gap |
  |---|---|
  | Base to cover | 0.3 mm a side |
  | Around the dust sensor | 0.3 mm a side |
  | WiFi board in its rails | 0.2 mm a side |
  | Lugs | 0.4 mm |

  The click bump flexes 0.6 mm.
- **Plastic and cost:** about **135 g of ASA** (cover 95 g, base 40 g). That's roughly **$3.40–4.10 per housing**
  at an assumed $25–30 per kg spool (before the 2026-12-20 slimming: 164 g, $4.10–4.90). This changes the cost per
  kit (decision #20). Check the grams in your slicer.

### Print time and plastic
`hardware/.venv/bin/python hardware/enclosure/print_estimate.py [--layer 0.28] [--fast]` slices the STLs roughly the
way a slicer does (4 wall lines, 5 solid top and bottom layers, 25% infill) and times them at **assumed** speeds. Use it
to compare designs and settings. Your slicer, with your printer's profile, gives the real numbers.

| Printer and layers | Before (2026-12-01) | Now (2026-12-20) |
|---|---|---|
| Ordinary printer, 0.2 mm layers (assumed 25 mm/s outer wall, 45 inner, 80 infill) | 164 g, ~13.7 h | 135 g, ~11.7 h (cover 8.0 h, base 3.6 h) |
| Ordinary printer, 0.28 mm layers | ~9.8 h | ~8.4 h |
| Fast printer (assumed 150–250 mm/s, limited to 15 mm³/s of melted ASA) | ~3.2 h | ~2.7 h |

The two parts can print at the same time if both fit on the bed (cover 95 × 101 mm, base 81 mm across).

## Strength and geometry checks
Run `hardware/.venv/bin/python hardware/enclosure/check_strength.py`. It prints the full tables with the working,
and its exit code is 1 if any check fails for ASA.

**Method:**
- **Material values:** the lowest of three makers' data sheets (Prusament, Polymaker, Bambu) for each property.
- **Across layers (Z):** the lowest published layer-adhesion value. ASA is 11 MPa (Prusament's interlayer test);
  Polymaker and Bambu publish 31–32 MPa.
- **Hot derating at 60 °C:** ASA ×0.75 and PETG ×0.5. These factors are judgement, based on the cited HDT and DMA
  data, not a published curve.
- **Safety factors:** ×2 on lasting loads, and ×1.5 on break strain for a drop.
- **Direction:** every stress that pulls layers apart is checked against the Z values.

Snapshot (ASA, design material):

| Check | Value | Limit | Result |
|---|---|---|---|
| Wind 45 m/s (100 mph) on the 109 cm² side area, Cf 1.3 | 17.6 N | (load) | info |
| Keyhole: screw head pulling through (worst: 100 N pressed on the roof → 66 N per screw; 3 mm plate) | 1.01 MPa | 2.06 (layer shear) | PASS |
| Keyhole lips bending | 1.9 MPa | 13.9 | PASS |
| Strap slots: plate bridge, 5 mm (100 N hand-tightened zip tie + all the wind) | 2.94 MPa | 4.12 (across layers) | PASS |
| Webs, body to plate | 0.23 MPa | 2.06 | PASS |
| Twist-lock lugs, 50 N cable tug + weight (stress / limit) | 0.35 | 1.0 | PASS |
| Cover groove ledge + wall, same load | 0.31 | 1.0 | PASS |
| Twist-lock lugs, all the 45 m/s wind through the lock | 0.13 | 1.0 | PASS |
| Click arm strain (flexes 0.6 mm) | 0.92 % | 1.14 % (snap-fit, repeated use) | PASS |
| Roof, 100 N hand press, in-layer | 7.9 MPa | 13.9 | PASS |
| Roof, 100 N hand press, across layers | 3.95 MPa | 4.12 | PASS |
| Roof, 0.5 m wet snow (12 N) | 0.03 MPa | 4.12 | PASS |
| Cable: 50 N tug → force left at the USB plug (3 turns, μ 0.2) | 1.15 N | 4.0 (8 N plug hold / 2) | PASS |
| Cable post bending, across layers | 3.0 MPa | 4.12 | PASS |
| Drop 2 m: base stays locked (lugs unloaded; shoulder bearing) | 4.2 MPa | 27.8 | PASS |
| **Drop side-on onto the drip edge: crack-free height (conservative)** | **0.90 m** | 2 m | **WARN** |
| Heat: HDT margin above 60 °C | 26 °C | 15 °C | PASS |
| STLs watertight, walls ≥ 1.8 mm (cover) and ≥ 1.6 mm (base), overhangs ≤ 45° (widest flat ledge 1.0 mm, the lug undersides), fits 220×220×250 | | | PASS |
| Fit: every part clear, base slides in and turns, keyed, 57–59 × 30.5–31.5 mm boards held, divider misses the inlet and fan | | | PASS |
| Air: grille under the inlet chamber | 250 mm² | 20 mm² (sensor inlet) | PASS |

**The drop WARN:**
- **What the estimate says:** a 2 m side-on drop onto concrete, landing on the drip edge, may crack the drip edge.
  It is crack-free up to about 0.9 m (0.86 m before the slimming: the lighter housing hits with less energy).
- **Why it's conservative:** it treats the drip edge as a free ring squeezed across a diameter, ignoring the
  bracing from the curved roof.
- **Why the result is uncertain:** for a stiff edge like this, hand calculations can't say whether a dent or a
  crack happens.
- **What still holds:** the lock and the parts inside stay put in every drop direction.
- **What decides it:** the physical drop test.

PETG passes the same strength rows, but fails the heat margin (2 °C against 15 °C), hence shade-only.

## Test list for the first print (needed before kits use it)
1. **Fit.**
   - Measure 3 WiFi boards from *our supplier*: width, PCB thickness, and how close the RST/FLASH buttons are to
     the long edges near the USB end. The rails grip the outer 2 mm.
   - Check the dust sensor, adapter, board, plug and 3 turns of *our* USB cable fit.
   - The base must click in and come off by hand. Do it 20 times.
2. **Drop from 2 m onto concrete:**
   - **Drops:** side-on (drip edge first), roof first, and base first.
   - **Look for:** cracks (the drip edge is the expected weak spot), the base staying locked, and parts staying in.
     Repeat from 1 m if 2 m cracks it.
3. **Strap pull and cable tug:**
   - Zip-tie it to a pole and hang 5 kg from it for 1 minute.
   - Do the same hung on the two screws.
   - Tug the USB cable hard (about 5 kg). The sensor must keep running, with no restart in its health data.
4. **Rain:** 10 minutes of garden hose on "shower", from above and from the side at 45°. Then open it. Everything
   above the grille must be dry.
5. **A day in sun** in summer. Check the case temperature (the PMS5003T reports one) and that the sensor doesn't
   restart. Then check that the base still turns and clicks and nothing has sagged.
6. **Air:** run two sensors side by side for 24 h, one in the housing and one bare. Readings should match within
   the sensor's spec (±10 µg/m³ below 100).
7. **Outdoor soak:** 2–4 weeks outside. Check for insects, warping and the click.

## Regenerating
```bash
python3.12 -m venv hardware/.venv && hardware/.venv/bin/pip install -r hardware/requirements.txt
hardware/.venv/bin/python hardware/enclosure/make_enclosure.py --preview hardware/enclosure/img
hardware/.venv/bin/python hardware/enclosure/check_strength.py
hardware/.venv/bin/python hardware/enclosure/print_estimate.py   # grams and hours (estimate)
```
- **Generator:** prints the size and the fit checks, and exits with an error if anything clashes. The fit checks
  use stand-in blocks for the dust sensor, its plug, the adapter, the largest and smallest boards, the jumper wires,
  a Molex micro-USB plug, and 3 turns of a 5 mm cable.
- **Dependencies:** none new (manifold3d, numpy, matplotlib, as before).

## Part sizes (sources)
| Part | Size used | Source |
|---|---|---|
| **PMS5003T** (dust + temperature/humidity) | Same body, openings, M2 holes and 8-pin 1.25 mm connector as the PMS5003. The drawing pages are identical (50 × 38 × 20.9 mm) | Plantower spec "PMS5003T" PTQ3007-2015 V1.1, 2019 ([copy](https://sensor360.org/files/uploads/pdf/091982fd5ade26c58f1a993fe98f3a73.pdf)), compared page by page with the [PMS5003 manual V2.3](https://www.aqmd.gov/docs/default-source/aq-spec/resources-page/plantower-pms5003-manual_v2-3.pdf). 21.2 mm face used (PMS5003S drawing) for margin |
| Openings | Inlet: 4 holes, centres 6–18 mm from one end (diameter not dimensioned; ~2.2–2.5 mm). Fan outlet: 18 mm across, centre 35.8 mm from the same end, same face. Plug on the opposite face | Same drawings |
| Install rules | Openings flush to the wall, or a shield between inlet and outlet. Enclosure opening not smaller than the inlet. 2 cm clear around the outlet (PMS5003T only). Outdoor use needs protection from rain, snow and dust | Same specs |
| Adapter board | Sellers list 17–20 × 11–18 mm, no mounting holes, so the bin is 22 × 9.6 mm inside and 19 mm deep above the grille | [Pimoroni PIM477](https://shop.pimoroni.com/products/particulate-matter-sensor-breakout), RoboticsBD listing |
| NodeMCU V3 LoLin | 57–59 × 30.5–31.5 mm (no official drawing); header pins start ≥ 9.45 mm from the short edges | [Berrybase](https://www.berrybase.de/en/nodemcu-v3-esp8266-development-board-ch340g), [ocinside](https://ocinside.de/review/wlan_esp8266/2), fritzing/make-it.ca |
| Jumper space | 2.5 mm header + 14 mm Dupont housing + bend → 22.5 mm behind the board | [Pololu 1900](https://www.pololu.com/product/1900), [Pololu 965](https://www.pololu.com/product/965) |
| Micro-USB plug | Overmold 10.8 × 6.4 × 25.6 mm (Molex 68784). Holds ≥ 8 N after 10,000 cycles | Molex flyer; USB-IF Micro-USB spec 1.01 §6.3 |
| Masses | PMS5003 + cable + adapter 42.2 g; NodeMCU ~10 g | [Adafruit 3686](https://www.adafruit.com/product/3686); retailer listings |
| PurpleAir (inspiration only) | Open side down, don't cover the base, avoid vents and grills | [PurpleAir community: installation](https://community.purpleair.com/t/sensor-installation/3755), [mesh FAQ](https://community.purpleair.com/t/q-can-i-add-a-mesh-screen-to-my-sensor-to-keep-out-bugs-and-critters/845) |

## Not covered
- **The status light** can't be seen with the base in. Setup is done with the base in your hand.
- **Other boards:** the narrow NodeMCU "Amica" (CP2102, 49 × 26 mm) won't stay in the rails. Kits buy LoLin CH340
  boards.
- **Hail impact** isn't calculated (hailstones shatter, and hand calculations can't model that). Watch for it in
  the outdoor soak.
- **Wind tunnel or CFD:** the air path was checked by area only, not by measuring the airflow.
