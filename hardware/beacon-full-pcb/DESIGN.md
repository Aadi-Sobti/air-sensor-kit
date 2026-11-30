# Help-First beacon full board, spin 1: design package

Written 2026-11-28, revised the same day after three adversarial reviews (schematic, layout and JLCPCB files, this
document) and a check of every LCSC number. **Status: an exploration, drawn, routed and checked in KiCad 10.0.8; not
reviewed by an engineer, not ordered, not built.** The founder's chosen route stays the LilyGO + driver board (#44, `hardware/beacon-driver-pcb/`); this
folder answers "what would one board that replaces all three look like, and is it worth it?" ("Approach B" in
`docs/BEACON_PCB.md`).

`circuit.py` writes `design.json`; `build.py` turns it into the KiCad project, routes it (hand-placed copper plus
Freerouting, decision #55), runs KiCad's checks and writes the JLCPCB files. Results are in [Checks](#checks).

**Words used once and then freely** (the driver board's list still applies: PCB, spin, MOSFET, PTC, TVS, I2S, strapping
pin, Basic/Extended):
- **Module:** a small, pre-certified radio board soldered onto ours (ESP32-S3, modem, LoRa). Its FCC ID covers the radio,
  as long as we follow the maker's rules ("grant conditions").
- **u.FL:** a tiny snap-on antenna socket. **CPWG:** an antenna track with ground copper beside it and a ground layer
  under it, sized for 50 ohms.
- **Plane:** a whole copper layer (or part of one) used as ground or a power rail.
- **Footprint:** the copper pattern a part is soldered to. **LGA/LCC:** modules with pads underneath / on the edge;
  JLCPCB X-rays their joints.
- **SDoC:** the FCC "Supplier's Declaration of Conformity": you test, keep a file and label the box; no FCC filing.
- **PTCRB / INC:** the cell-industry test programs. A device built on a PTCRB-certified module goes through CTIA's
  "IoT Network Certified" (INC).
- **Standard / Economic PCBA:** JLCPCB's two assembly services. The ESP32 module is "Standard only".
- **TCB:** a private lab the FCC lets approve radio filings. **KDB:** the FCC's published guidance notes.
  **C2PC (Class II permissive change):** a paid update to a module's FCC grant, for uses it didn't cover.
- **MPE / SAR:** the two RF-exposure checks. MPE (maximum permissible exposure) is a calculation at 20 cm or more; SAR
  (specific absorption rate) is a lab measurement needed when a radio is used closer than 20 cm ("portable").
- **dBi:** antenna gain. **ERP/EIRP:** radiated power including the antenna's gain.
- **ESR:** a capacitor's internal resistance (low ESR = it can deliver current bursts). **NTC:** a thermistor whose
  resistance drops as it warms. **LDO:** a simple linear regulator. **Buck-boost:** a converter whose output can be
  below or above its input. **Pi network:** three pads (shunt, series, shunt) for tuning an antenna match.
- **IPEX:** the same tiny antenna socket as u.FL (different brand names).
- **Via-in-pad:** a via inside a solder pad; unless the via is filled, solder can drain into it.

## Short answer (recommendation)

- **Don't order this board yet.** The gates in `docs/BEACON_PCB.md` still apply, all of them: v1 ships first (#27);
  the two perfboard bench units settle the circuit; there is funding, including certification money; Hologram answers in
  writing whether module-level PTCRB covers us; Seeed gives a written OK to co-locate the Wio-SX1262 (or we switch to the
  Wio-S3); the SIM7080G footprint is checked 1:1 against a real module; JLCPCB quotes the corrected BOM; and an
  experienced engineer reviews the board (10-20 h of their time, about $1-4k if paid, estimate). This package makes that
  review possible; it doesn't replace it.
- **It is worth keeping as the path for beacons that are given out widely or sold.** It is the easier one to certify:
  we control and document every radio's integration, use certified modules only, and keep the antennas inside. The
  LilyGO board carries CE marks only and its radio layout isn't ours to document (R2).
- **Money (electronics only):** about **$120 / $65 / $49** per beacon at 5 / 50 / 500, against about **$83 / $65 / $58**
  for LilyGO + Waveshare + driver PCB: more at 5, **roughly break-even at 50**, a little less at 500. The gap moves by
  about $10-20 with import duty and the Wio-SX1262's price ([table below](#cost-per-beacon)). It doesn't pay for itself
  through parts.
- **BEACON_PCB.md's numbers, checked:**
  - **150-300+ hours:** the drafting is now done, so the founder's share is roughly **110-260 hours** over 3-6 months
    (footprint checks, ordering, bring-up, firmware, a new case, LoRa protocol work to fit the module's grant, a likely
    second spin, certification paperwork), plus **10-20 hours from an experienced reviewer**. The hard, risky part
    (bring-up and certification) is unchanged.
  - **$8-32k certification:** still about right. The research's lean US path (FCC SDoC with a composite radio spot
    check, INC) is **about $6-21k** if Seeed supports co-location and the lab accepts the beacon as a "mobile" device;
    **add $3.5-20k** if the Wio-SX1262 needs a C2PC, SAR testing ($3-30k, unsourced) if the lab rules it "portable", and
    **about $11-36k with one failed test**. Add **$5-25k** for a UL/IEC 62368-1 listing and a certified battery if
    retailers or insurers ask for it. Certify only the final layout: a changed cellular layout means paying INC again.
- **Matters even without this board:** no FCC ID was found for the Waveshare LoRa board on the bench (Waveshare's
  grantee code 2BHC7 lists none; `docs/BEACON_PCB.md` noted the same on 2026-11-27), and the LilyGO is CE-only. Giving
  pilot beacons built from them to households isn't covered by any exemption I found (47 CFR 15.23 is "five or less,
  personal use"; 2.805 and Part 5 require the units to stay yours and come back). See
  [pilot routes](#pilot-routes-open-decision-54) and open decision #59.

## What this board is

One 4-layer, 120 x 60 mm board that does the work of three:

| Today (bench units) | Full board |
|---|---|
| LilyGO T-SIM7080G-S3: ESP32-S3-WROOM-1-N16R8, SIM7080G modem, AXP2101 power chip, nano-SIM, USB-C | Same ESP32-S3 module and SIM7080G modem (#56); a TI BQ25895 charger with power path and battery ADC; a TPS63802 3.3 V buck-boost; nano-SIM holder; USB-C |
| Waveshare Pico-LoRa-SX1262-915M (no FCC ID found) | Seeed Wio-SX1262 module, FCC ID Z4T-WIO-SX1262 (#57), on its own IPEX antenna socket |
| Driver board (`hardware/beacon-driver-pcb/`) | The same blocks and values: reverse-battery P-FET, 10 mOhm shunt with Kelvin test points, Pololu U3V40F12 12 V boost (#42), 4 switched outputs with the high-side shaker (#47), PTC fuses and TVS (#45), buttons, green LED and the SILENCE pulse network on GPIO0 (#48), J4/J5/J6 harnesses, test points. The MAX98357A amplifier is now the bare chip, not the Adafruit breakout |

**What you would solder by hand:** the Pololu boost module (same as on the driver board), the shaker wires (J6) and the
pack thermistor's leads (J12, a 103AT taped to the pack). Everything else is placed by JLCPCB, the Wio-SX1262 from
modules you send them (JLCPCB shows 0 in stock, pre-order only at $15.04; LCSC "not available now").

**Same firmware pin plan as the bench units.** Every ESP32 GPIO keeps the job it has on the LilyGO (modem UART 4/5,
PWRKEY 41, DTR 42, RI 3, power chip I2C 15/7 and interrupt 6) and in the wiring plan (#46, LoRa 8-13/44, screen 1/2).
The three pins left over do the full board's extra jobs. What changes in firmware: the BQ25895 replaces the AXP2101
driver, the modem's power comes from a switch on GPIO40 instead of the AXP2101's DC3 (so it must be held through ESP32
resets and sleep, [block 5](#5-modem-u8-sim7080g-sheet-lte-m-modem-and-sim)), and the LoRa RF switch line is on GPIO39.
The full list is under [Firmware the board needs](#firmware-the-board-needs).

## Decisions

Decided 2026-11-28 (in `docs/decisions.md`): **#55** Freerouting for routing (laptop tool only), **#56** SIM7080G modem,
**#57** Seeed Wio-SX1262 LoRa module, **#58** antennas inside the case (Taoglas FXUB66 LTE flex, Molex 211140 915 MHz
flex). Kept from the driver board: #42 (U3V40F12), #45-#49.

Still open (added to `docs/decisions.md`):
- **#59 Pilot certification route** for gifted beacons: finish an SDoC first (about $2.5-8k) vs lend the units (owned by
  the nonprofit, labelled, collected at the end) vs build pilot units only after a certified LoRa module replaces the
  Waveshare.
- **#60 Whether and when to order full-board spin 1**, after the gates above.
- **Default chosen here for the reviewer to confirm:** the charger reads the **pack's own thermistor** (a 103AT taped
  to the pack, on J12, about $1-2 with its leads, estimate). The board's NTC (TH1) is not fitted: the pack sits in a
  cradle below the board, so TH1 would measure the board and the charger's own heat. With nothing on J12 the charger
  sees "too cold" and doesn't charge, which is the safe failure. Fit TH1 only for a bench unit.
- Smaller items with defaults chosen here: 12 V boost module vs a chip (TPS61178, about $7 less at volume, harder
  layout); 3.3 V buck-boost vs an LDO.
- **LoRa module alternatives** if Seeed won't support co-location: Seeed Wio-S3 (FCC ID Z4T-WIO-S3, its grant has
  multi-transmitter wording, about $8.99) or Wio-SX1262-1W; both would need a new footprint.

## Part choices (prices and stock read on JLCPCB/LCSC 2026-11-27, every LCSC number re-checked on its product page 2026-11-28; they change daily)

| Block | Part | LCSC | JLCPCB class | Stock | Price @10 / @500 | Why |
|---|---|---|---|---|---|---|
| Processor | Espressif ESP32-S3-WROOM-1-N16R8 | C2913202 | Extended, **Standard PCBA only** | 32,052 | $4.66 / $3.71 | Same module as the LilyGO: same firmware, FCC ID 2AC7Z-ESPS3WROOM1 (its filed manual lists N16R8) |
| Cell modem | SIMCom SIM7080G | C2943992 | Extended, X-ray | 2,543 | $16.75 (2026-11-28; $19.05 at 1) | #56. FCC ID 2AJYU-8VC0002, PTCRB (request 83721), on Verizon's approved-module list; SIMCom claims AT&T and T-Mobile |
| LoRa | Seeed Wio-SX1262 (IPEX) | C55348741 | Extended | **0** (JLCPCB pre-order $15.04; LCSC "not available now") | $4.39 at Seeed (reel listing, no quantity breaks shown) | #57. FCC ID Z4T-WIO-SX1262; send modules to JLCPCB |
| Charger | TI BQ25895RTWR | C80200 | Extended | 5,919 | $1.46 / $1.02 | Switching (less heat than the LilyGO's linear charger), power path, 20 h timer, battery ADC |
| 3.3 V | TI TPS63802DLAR | C2845237 | Extended | 12,589 | $0.81 / $0.59 | Buck-boost: 3.3 V holds from a full pack to its cut-off; 11 uA idle |
| Amplifier | MAX98357AETE+T | C910544 | Extended | 19,974 | $1.08 / $0.76 | Same chip as the Adafruit breakout |
| Level shifter | TI TXS0108EPWR | C17206 | Extended | 67,077 | $0.31 / $0.22 | Modem I/O is 1.8 V. Quectel's reference part; SIMCom's TXB0108 isn't stocked |
| SIM holder | GCT SIM8060-6-0-14-00-A | C6296715 | Extended | 1,856 | $1.66 / ~$1.06 at 1,500 | KiCad has its footprint. The cheaper push-push C7529384 ($0.29) needs a drawn footprint (spin 2) |
| LTE socket | Hirose U.FL-R-SMT-1(10) | C88373 | Extended | 20,207 | $0.21 / $0.12 | Genuine Hirose |
| USB-C | Hroparts TYPE-C-31-M-12 | C165948 | Extended | 393,322 | $0.19 / $0.13 | No Basic USB-C exists |
| Modem bulk | AISHI 100 uF 10 V polymer, 15 mOhm | C135491 | Extended | 10,555 | $0.37 / $0.25 | One low-ESR polymer at the VBAT pads; SIMCom's figure shows 3 x 100 uF (see block 5). The Basic tantalum has 1.7 ohm ESR |
| Inductors | cjiang FHD4020S-1R0MT 1 uH (11 A saturation, 23 mOhm); Murata DFE252012P-R47M 0.47 uH | C602028; C237552 | Extended | 13,880; 4,540 | $0.11; $0.12 | Values from the TI datasheets. The first pick (Sunlord SPH4018H1R0NT) doesn't exist at LCSC. **Check the FHD4020S land pattern** against the 4 x 4 mm FNR4020S footprint used |
| Protection | USBLC6-2SC6; Nexperia PESD5V0L5UY; SMAJ5.0A (x2); SMAJ13A | C7519; C179747; C19077523; C19077533 | Extended | plenty; 2,720 | $0.04-0.15 | USB ESD; SIM ESD (16 pF typical, under SIMCom's 50 pF limit; same pinout as the LilyGO's SMF05C, check it against Nexperia's current datasheet); VBUS and modem-VBAT TVS; shaker TVS |
| 12 V sense | MDD BZT52C6V2 6.2 V zener, SOD-123 | C173405 | Extended (no Basic 6.2 V SOD-123 exists) | 26,800 | $0.02 | Makes the 12 V-present line ignore a stopped boost (block 7) |
| Driver board parts | as in its DESIGN.md (AON7421, AO3400A, SS14, PTCs, shunt, JST connectors) | same | same | same | same | Unchanged blocks |

**60 different part numbers, 130 parts placed by JLCPCB** (plus the hand-soldered Pololu module, J6 and J12 wires). Every IC is Extended, and the ESP32 module needs Standard
PCBA, so the Basic/Preferred savings mostly disappear ($1.53 per part type on Standard).

## Pin plan (ESP32-S3)

| GPIO | Job | Same as the bench units? |
|---|---|---|
| 0 | SILENCE pulse network (#48); BOOT button | yes |
| 1 / 2 | Screen I2C SCL / SDA (Qwiic socket J7) | yes |
| 3 | Modem RI (wake), through the level shifter | yes (LilyGO) |
| 4 / 5 | ESP32 RX / TX to the modem UART | yes (LilyGO) |
| 6 | Charger interrupt (was the AXP2101's). Same pin; the BQ25895 sends a 256 us pulse, so use a falling-edge interrupt | yes (LilyGO) |
| 7 / 15 | Charger I2C SCL / SDA (was the AXP2101's) | yes (LilyGO) |
| 8 / 9 / 10 / 11 / 12 / 13 / 44 | LoRa DIO1 / RESET / NSS / MOSI / SCK / MISO / BUSY | yes (wiring plan) |
| 14 / 16 / 17 / 18 / 21 / 46 | Red light / HELP / OK / shaker / siren / LED strip | yes (#46) |
| 19 / 20 | USB D- / D+ (USB-C) | yes |
| 43 | Green LED | yes |
| 45 / 47 / 48 | I2S DIN / BCLK / LRC | yes (#46) |
| **38** | **12 V present** (low = +12V_INT is above about 7 V; a tripped F2, a missing boost or one that stopped switching reads high) | new |
| **39** | **LoRa RF_SW** (Seeed's reference wires it to a GPIO; Meshtastic drives it as RX-enable). Not an RTC pin: hold it in deep sleep | new |
| **40** | **Modem power switch** (high = on; off at reset). Not an RTC pin: firmware holds it through resets and sleep | new |
| 35 / 36 / 37 | Not usable (the N16R8's octal PSRAM) | - |

## The circuit, block by block

Schematic: `beacon-full-schematic.pdf` (8 pages: the top sheet + 7). Values come from the makers' reference designs
(sources at the end); where the board departs from them, the block says so.

### 1. Battery in (sheet "Battery, USB-C, charger, 3.3 V")
- J1 (JST-PH side entry, **pad 1 = pack +**, driver board fix 13) → R1 10 mOhm shunt (TP1/TP2 Kelvin sense) → Q11
  AON7421 reverse-battery P-FET → **VBAT_PROT**. Unchanged from the driver board.
- VBAT_PROT feeds the charger's BAT pins (charging flows back through Q11), the 12 V boost and the amplifier, through an
  In2 copper region along the bottom of the board. Q11's source pins reach it through a 1.8 mm stub with six vias; the
  charger's BAT capacitor reaches it through a 1.2 mm track with three vias (both hand-placed).
- **No battery voltage divider:** the BQ25895's ADC reads the battery, system and USB voltages and the charge current
  over I2C. **Limit:** on battery alone it measures only while the battery is above SYS_MIN, so firmware sets SYS_MIN to
  3.0 V and treats a conversion that never finishes as "battery low"; below 3.0 V there is no reading. A MAX17048 fuel
  gauge ($1.70) would cover that and add a charge percentage; left out to save a part type.
- **Battery plugged in backwards while USB is connected:** the charger pushes its 100 mA short-battery current into
  VBAT_PROT, Q11 runs at about 1 V and dissipates about 0.5 W, and the alarm can't run. Firmware must spot it (battery
  ADC at its floor, or pre-charge that never ends) and stop charging; bring-up step 2 tests it.

### 2. USB-C and charger (U4 BQ25895)
- USB-C with 5.1 kOhm on each CC pin (asks for 5 V), a USBLC6 ESD array on D+/D-, and an SMAJ5.0A on VBUS.
- **The charger's own D+/D- are left open.** If they were on the USB lines, its fast-charge handshake could ask a Quick
  Charge adapter for 9-12 V (on by default), and its port detection would clash with the ESP32's USB (R5 check).
- Datasheet values (SLUSC88C Table 6-1 and sections 9.2.2.2-9.2.2.3): 1 uF VBUS, 22 uF PMID (TI asks for at least
  8.2 uF; a 10 uF 0805 keeps only about 6 uF at 5 V), 4.7 uF REGN, 47 nF bootstrap, 1 uH inductor, 2 x 22 uF SYS,
  10 uF BAT.
- **Input limit:** with D+/D- open, the charger's adapter detection ends as "unknown" and sets IINLIM to **500 mA**; the
  input limit is the lower of IINLIM and ILIM (330 ohm = about 0.97-1.18 A). So before firmware runs it draws at most
  500 mA from USB (about 0.75 A into the pack). Firmware clears AUTO_DPDM_EN, then sets IINLIM to 1 A, and sets it again
  after every USB plug-in (a charger reset turns detection back on).
- **Temperature:** TS divider 5.23 k / 30.1 k for a 10 k B3435 NTC: charging starts between 0 and 40 C and stops at
  45 C. **The NTC is a 103AT taped to the pack, on J12** (the Adafruit pack has none, and it sits in a cradle below the
  board). TH1, an on-board NTC at the board's bottom edge beside J1, is not fitted (bench units only). Nothing on J12 =
  no charging (the charger sees "too cold").
- **Firmware must:** set the charge current to 1.024 A, CHG_TIMER to 20 h (a 10 Ah pack at 1 A needs more than the
  12 h default), SYS_MIN to 3.0 V, and disable the I2C watchdog (otherwise after 40 s it falls back to 2.048 A and
  12 h). Worst case: about 1.8 A into a 3.0 V pack, only if firmware has raised IINLIM to its 1.18 A maximum and the
  watchdog then resets the charge current; still under the pack's 2 A lead rating.
- Orange LED1 shows charging (blinks on a fault).

### 3. 3.3 V (U6 TPS63802)
- Buck-boost from VSYS: 0.47 uH, 10 uF in, 2 x 22 uF out, feedback 511 k / 91 k (3.30 V), MODE low (power save), EN
  tied to VIN. PG goes to a test pad. Package DLA0010A, 2.0 x 3.0 mm (the datasheet's "1.4 x 2.3 mm" is a typo). Its
  ground pin joins the input capacitor's ground pad on top copper, with two vias beside it (no via in the 0.25 mm pad).
- Peak load is about 0.6 A (ESP32 Wi-Fi 355 mA + LoRa 125 mA + screen + translator); the part gives 2 A.

### 4. ESP32-S3 (U3)
- 22 uF + 100 nF at 3V3; EN 10 k / 1 uF (Espressif's values) with a RESET button; BOOT button on GPIO0 (its native USB
  can also enter download mode on its own).
- **Antenna:** the module sits at the board's top-left corner with its PCB antenna hanging 6 mm past the top edge. The
  overhang is what Espressif recommends, but **Espressif's placement figure ticks only the top-right corner and the right
  edge** for this module (its feed point is on the right); top-left is drawn and not ticked. Moving it means swapping it
  with the modem and u.FL block, so it stays for spin 1 as an item for the reviewer. No tracks run under the module's
  antenna end or along the top edge beside it (keep-out areas; ground pour and stitching vias only), and the screw in H2,
  14 mm from the antenna, must be nylon.

### 5. Modem (U8 SIM7080G, sheet "LTE-M modem and SIM")
- **Power:** VSYS (an In2 copper region from the charger to the switch) → Q20 AO3401A switch → MDM_VBAT. **Soft start
  by Miller feedback:** 10 nF from Q20's gate to its drain (C66) limits the output slew to about 5 V/ms, so charging the
  ~145 uF on MDM_VBAT draws about 0.7 A for about 0.8 ms (estimate; measure it at bring-up). 100 nF gate-to-source (C56)
  keeps a battery plug-in from kicking the gate on. Turn-off takes about 50 ms, so a power cycle needs at least 0.3 s
  off. SIMCom's V1.04 guide requires that the host can cut the modem's power; GPIO40 does that. VBAT range 2.7-4.8 V, so
  it runs straight from the charger's system rail; peak about 0.5 A (typical, budget 1 A).
- **VBAT capacitors:** the 100 uF polymer sits right above VBAT pads 34/35 (a hand-placed 1 mm track), with 1 uF,
  100 nF, 33 pF and 10 pF beside it, and 22 uF + the SMAJ5.0A TVS about 10 mm away on the way in from the switch. **This
  departs from SIMCom's Fig 6** (3 x 100 uF + 1 uF + 100 nF): one 15 mOhm polymer plus 2 x 22 uF ceramic. The reviewer
  may ask for a second polymer.
- **The switch is off whenever GPIO40 isn't driven.** GPIO40 has no pull of its own at reset and isn't an RTC pin, so
  every ESP32 reset (crash, watchdog, update restart) and deep sleep would cut the modem's power without a clean
  shutdown. Firmware calls `gpio_hold_en(40)` after switching it on (the hold survives watchdog, crash and software
  resets), `gpio_deep_sleep_hold_en()` before deep sleep when the modem should stay in PSM, and sends AT+CPOWD=1 before a
  planned restart. If that isn't enough, spin 2 latches the switch in hardware.
- **PWRKEY:** an N-FET pulls it low (GPIO41 high = pressed, as on the LilyGO), 100 nF on the pin.
- **UART, DTR, RI:** TXS0108E between the modem's 1.8 V (VDD_EXT) and 3.3 V. Its OE follows VDD_EXT, so it's off (and
  its outputs float) while the modem is off: 100 k pull-ups to 3.3 V hold the ESP32's RX (GPIO4) and RI (GPIO3) high
  then (R56, R57; weak enough for the TXS0108E and above SIMCom's 47 k minimum).
- **SIM:** nano-SIM, 22 ohm on DATA/CLK/RST, a 16 pF ESD array (U9) and 100 nF on SIM_VDD in the 2.5 mm row between the
  modem and the holder, beside the holder's VDD and ground contacts; the data lines reach U9 on short branches. No
  capacitors on DATA/CLK/RST (SIMCom's Fig 16 shows them not fitted; the LilyGO's 22 pF plus its 80-130 pF SMF05C
  exceed SIMCom's 50 pF limit). **1.8 V SIMs only** (Hologram's Hyper SIM supports 1.62-5 V).
- **Antenna:** pad 32 → 50-ohm CPWG (0.38 mm track over In1, ground pour 0.25-0.4 mm from it, ground vias every 1 mm
  both sides; about 50-52 ohms, my calculation) → a pi network (0 ohm fitted, two shunt pads empty for tuning) → u.FL at
  the board edge. About 7 mm in all.
- **GNSS antenna pin left open:** with no GNSS antenna the beacon physically can't produce coordinates.
- **Service pads:** modem USB (VBUS/DP/DM) for SIMCom firmware updates, BOOT_CFG with **JP1**, a solder jumper to
  VDD_EXT right beside it (bridge it before pressing PWRKEY to force download mode; never bridged in normal use), debug
  UART, NETLIGHT, STATUS, VDD_EXT, PWRKEY.

### 6. LoRa (U10 Wio-SX1262)
- 3.3 V with 10 uF + 100 nF; NSS pulled up; RF_SW on GPIO39. SX1262 TCXO on DIO3 (Meshtastic uses 1.8 V), RF switch on
  DIO2: firmware must enable both. GPIO39 floats in deep sleep and when JTAG is fused off: if the radio should listen
  while the ESP32 sleeps, firmware holds GPIO39 (`gpio_hold_en`, `gpio_deep_sleep_hold_en`); check receive with RF_SW
  high, low and floating on the bench.
- The antenna plugs into the module's own IPEX socket, so the board has no LoRa RF track; the antenna must be the same
  type as, and no higher gain than, the grant's FPC antenna (2.36 dBi).
- **The grant limits the protocol:** only 64 x 125 kHz hopping channels (902.3-914.9 MHz) or 8 x 500 kHz channels
  (903.0-914.2 MHz). A beacon-to-beacon relay must use one of those: 500 kHz channels give less range than today's
  plan, and fixed or 8-channel 125 kHz links are outside the grant. That protocol work is about 10-30 h (estimate).

### 7. Alarm outputs (sheet "12 V boost and alarm outputs")
- The driver board's blocks 3-5 unchanged: U3V40F12 flat on its header, F2 0.5 A PTC to the siren/strip/red light, three
  AO3400A low-side switches with 100 ohm / 100 k gates, SS14 siren clamp, the high-side shaker (Q14 + AON7421, F1
  0.25 A PTC, SMAJ13A, SS14), J4 (JST-XH 6) and J6 (wire pads).
- **New: 12 V present.** +12V_INT → a 6.2 V zener → 47 k / 100 k → an AO3400A that pulls GPIO38 low while 12 V is
  there (gate about 3.9 V at 12 V). The zener matters: the U3V40F12 has no output disconnect, so a boost that stopped
  switching passes the battery through (2.5-4.2 V on +12V_INT), which now reads as "no 12 V" (gate under 0.3 V).
  Firmware can notice a tripped F2 or a stopped boost (the driver board's "spin-1 limit" and its open decision #52).

### 8. Amplifier (U2 MAX98357A)
- VBAT_PROT supply with 10 uF + 100 nF (the 100 nF right at the VDD pins on the hand-placed stub); GAIN 100 k to GND
  (15 dB); SD_MODE 10 k to VBAT_PROT (left channel, the driver board's fix 1); 100 k pull-downs on BCLK/LRC/DIN (fix 2).
  Exposed pad to ground with a via. The speaker outputs run to J9 as a hand-placed 0.5 mm pair.
- **Speaker on J9 (JST-XH 2):** not JST-PH, so the battery's plug can't go in.

### 9. Buttons, LEDs, screen (sheet "Buttons, LEDs, screen")
- J5 and its filters as on the driver board (4.7 k series, 10 nF, 100 ohm LED resistor, the 1 k / 100 nF / 1 M / 10 nF
  silence network to GPIO0).
- **Screen on a Qwiic socket** (J7, JST-SH 4: GND, 3V3, SDA, SCL) with 4.7 k pull-ups: a JST-PH battery plug can't
  enter it, and an Adafruit 4397 cable (Qwiic to female sockets) plugs onto the screen's header.

## Power budget

| Load | Rail | Typical | Peak | Note |
|---|---|---|---|---|
| ESP32-S3 Wi-Fi transmit | 3V3 | 95 mA receive | 355 mA | Espressif datasheet |
| LoRa transmit (22 dBm) | 3V3 | 7.6 mA receive | 125 mA | Seeed datasheet |
| Screen, translator, pull-ups | 3V3 | ~20 mA | ~30 mA | estimate |
| Modem (Cat-M transmit) | VSYS | 113-121 mA average | ~0.5 A typical | SIMCom HD Table 31 |
| 12 V loads (siren + strip + red light) | VBAT_PROT via boost | - | ~1 A from a 3.0 V pack | driver board |
| Shaker (if fitted, ~0.2 A at 12 V) | VBAT_PROT via boost | - | ~1 A more | driver board |
| Amplifier at full volume | VBAT_PROT | 2.4 mA idle | ~0.9 A | estimate |

Everything at once would be about 3.8 A, almost twice the pack leads' 2 A rating. **The driver board's firmware rules
still apply:** never siren + shaker + loud audio + modem transmit together; shed shaker duty first; keep sustained
current at or under 2 A until the bench measures the pack's trip point (TP1-TP2, 10 mV per amp). Idle: the boost module
(1-5 mA), the amplifier in standby (0.34 mA) and the 3.3 V converter (11 uA) are always on; the modem's switch cuts it
completely.

## Firmware the board needs

Everything the bench firmware doesn't already do, in one list (details in the blocks above):
- **Charger (BQ25895, I2C on 15/7, interrupt on 6 as a falling edge):** at every boot clear AUTO_DPDM_EN, set IINLIM
  1 A (again after each USB plug-in), charge current 1.024 A, CHG_TIMER 20 h, SYS_MIN 3.0 V, I2C watchdog off. Treat a
  battery conversion that never finishes as "battery low". If the battery reads at its floor with USB present, stop
  charging and raise "battery reversed or missing: ALARM NOT WORKING".
- **Modem switch (GPIO40):** `gpio_hold_en` after switching on, `gpio_deep_sleep_hold_en` before deep sleep if the modem
  stays in PSM, AT+CPOWD=1 before a planned restart, at least 0.3 s off for a power cycle.
- **Level shifter:** ignore RI and the UART until the modem's STATUS is high.
- **LoRa (Wio-SX1262):** TCXO on DIO3, RF switch on DIO2, RF_SW on GPIO39 (held in deep sleep if receiving); only the
  grant's two channel plans.
- **12 V present (GPIO38, internal pull-up):** low = 12 V there.
- **Certification rules:** LoRa and LTE never transmit at the same time; Wi-Fi for setup only, never while the modem
  transmits; ESP32 transmit power capped; modem band-locked to its certified US bands.

## RF and layout rules

- **Stack-up:** JLCPCB JLC04161H-7628, 1.6 mm, 4 layers: top = parts, signals and RF; In1 = solid ground; In2 = 3.3 V
  plane (most of the board) with two power regions: VSYS (a 2.8-3.2 mm strip from the charger past the 3.3 V converter
  to the modem switch) and VBAT_PROT (along the bottom); bottom = signals and ground pour. Order with impedance control
  on that stack-up. JLCPCB's inner layers are 0.5 oz: the VBAT_PROT region is 73 mm wide (a few milliohms), the VSYS
  strip about 20 mOhm end to end (my calculation; about 10 mV at 0.5 A).
- **LTE line:** 0.38 mm track over In1 with the top ground pour 0.25-0.4 mm from it (about 50-52 ohms, my calculation
  with Wadell's coplanar formula; confirm with JLCPCB's impedance calculator), short (about 7 mm), no bends, fenced with
  ground vias (none in the empty tuning pads), no other tracks under it on the bottom layer (the bottom ground pour
  does run under it, which is harmless over the solid In1), SIMCom's "forbidden area" under the module left bare. Loss
  budget: under 0.5 dB at 700-960 MHz (SIMCom HD Table 24).
- **No RF tracks for the ESP32 or LoRa:** both use their own antenna (PCB antenna, IPEX socket).
- **Under the modem:** no top-layer tracks inside its pad ring; one ground via in each of the nine centre pads and four
  inner ground pads (via-in-pad, as the community SIM7080 board does; JLCPCB's X-ray checks the joints). Solder paste
  follows SIMCom's Fig 36: 2 x 2 windows on the centre and inner pads (about 31 % and 64 % of the pad), two strips beside
  the via on the inner pads that carry one. **These and the amplifier's exposed-pad via are the only vias in pads:**
  `build.py` fails if any other via touches a pasted pad (Freerouting is told not to put vias in pads; it once copied
  the modem's via-in-pad across the whole board). Ordering resin-filled, capped vias would make the modem's safer.
- **Power loops:** the charger, buck-boost and amplifier power pins leave on short hand-placed copper. Not as tight as
  the makers' layouts: the charger's PMID capacitor returns to PGND through In1 (about 6 mm), and the buck-boost's
  capacitors are 2.4-3 mm of track from its pins with L2 3.85 mm away; items for the reviewer.
- **Track widths (as built):** battery path 2 mm; Q11's source stub 1.8 mm; MDM_VBAT 1 mm (0.75 mm for 2.6 mm where it
  passes between the bulk capacitor and the modem's pads); VSYS, +12V and off-plane VBAT_PROT 0.8 mm; switched 12 V
  outputs, USB VBUS, the charger switch node and the speaker pair 0.5 mm; 3V3 0.4 mm; the buck-boost switch nodes
  0.3 mm (hand-placed); signals 0.2 mm. Where a power track enters a 0.5 mm-pitch pin it narrows to 0.25 mm for under
  1 mm. `build.py` checks every router-placed power track against these widths and fails on a neck-down. Clearance
  0.18-0.2 mm (rule minimum 0.15 mm). Vias 0.6/0.3 mm.
- **ESP32 antenna:** no tracks under the module's antenna end or along the top edge beside it (keep-out areas, ground
  pour and stitching vias only); no tracks or vias under any screw head (3 mm around each hole).
- **Edges:** 0.45 mm copper-free border; only the USB-C mouth and the ESP32 antenna overhang (left edge, top-left
  corner).

## Layout

- **Board:** 120 x 60 mm, origin at the top-left corner, parts side up, x right, y down.
- **Top strip:** ESP32 (left, antenna over the top edge), RESET/BOOT buttons, the Wio-SX1262 (middle), the modem's
  switch, PWRKEY and level shifter, the SIM7080G (right) with its 100 uF polymer right above its VBAT pads, the TVS and a
  22 uF to the left, and the u.FL at the right edge.
- **Left:** USB-C on the left edge (next to the ESP32's USB pins), charger, 3.3 V buck-boost.
- **Middle:** button harness J5 and screen socket J7 with their filters, the amplifier and speaker socket J9, the SIM
  holder under the modem with its ESD array and SIM_VDD capacitor in the row between them.
- **Bottom:** battery socket J1 on the bottom edge (shunt and reverse FET beside it), the boost module, the three
  low-side switches above J4 (on the bottom edge), the shaker block and J6 at the bottom right.
- **Mounting:** four M2.5 holes (bottom-left, top-middle 14 mm right of the ESP32 antenna, top-right, bottom-right) for
  posts in a new case; **H2 takes a nylon screw and a plastic post** (metal there would sit about 12 mm from the ESP32
  antenna). Three fiducials for JLCPCB's cameras.
- **Silkscreen:** connector names on top as on the reviewed driver board (BATTERY ONLY with + and -, BUTTONS-NOT BATT,
  SPEAKER, SCREEN, SHAKER with +, PACK NTC, 12V, BOOT at JP1) and the pin legends on the bottom; test pads named where
  there is room (TP10, TP14, TP23 and TP36 are named only on the assembly drawing). References are on the assembly
  drawing, not the silkscreen.

![Board, top](pictures/board-top.png)

## Checks

Last run 2026-11-28, KiCad 10.0.8 and Freerouting 2.6.0 (`build.py`):
- **ERC** (schematic electrical rules, 8 sheets): **0 violations.**
- **DRC** (layout rules, with schematic parity and zones refilled): **0 errors, 0 warnings, 0 unconnected pads, 0
  schematic-parity issues.** Rules: 0.15 mm clearance and track, 0.2 mm minimum drill, 0.4 mm copper to edge, 1 mm
  silkscreen text. Turned off in the project: silkscreen overlap and silkscreen-to-edge (JLCPCB clips silk at pads
  and edges), and library footprint/symbol mismatch (the project's own libraries); the rest are KiCad's defaults.
- **build.py's own checks:** no router-placed power track below its width (except at most 1 mm entering a pin, or at
  most 3 mm at 70 % or more); no via in a pasted pad except the modem's and the amplifier's hand-placed ground vias;
  every IC's LCSC number in the BOM appears in this document's part table. All pass.
- **Drill check:** all 619 plated holes in the drill file land on a top-copper pad or via (slots by their midpoint).
- **Routing:** 176 footprints, 169 nets, 1,178 track segments (901 top, 275 bottom, and 2 short VBAT_PROT pieces on In2 inside the VBAT_PROT region), 568 vias; Freerouting
  left 0 unrouted, with vias in pads and its neck-down fallback turned off. Afterwards `build.py` widens any segment
  under 0.15 mm, trims hand-placed stubs the router didn't use, and drops ground stitching vias closer than 0.2 mm to
  another net. Freerouting's session file is kept (`beacon-full-routed.ses`, with a fingerprint of its input), so
  `build.py` rebuilds the same board without Freerouting until something that affects the copper changes.
- **Case:** `make_case.py` reports "fit checks: OK"; both STLs watertight (every edge shared by exactly two triangles).
- **Not checked by software:** whether the board works. Checks don't judge noise, heat, RF matching or a footprint that
  is consistently wrong; that's the reviewer, the 1:1 footprint print and the bench.

## Certification plan

Sources: R2 and its check (FCC rules on eCFR/Cornell LII, KDB 996369 D04, KDB 447498, PTCRB PPMD V4.2, CTIA INC guide
v2.3, AT&T/T-Mobile/Hologram pages), all read 2026-11-27. This is research, not legal advice: **ask a test lab or TCB
before any home gets a beacon** (open question #23).

**Module grants that set the rules:**

| Module | FCC ID | Grant notes that bind us |
|---|---|---|
| ESP32-S3-WROOM-1 | 2AC7Z-ESPS3WROOM1 | Follow KDB 996369; "separate approval for ... portable configurations" |
| SIM7080G | 2AJYU-8VC0002 | 20 cm from people; no co-location "except in accordance with FCC multi-transmitter product procedures"; power listed as ERP/EIRP, so use an antenna of the same type and no more gain than the maximum gains in its RF-exposure exhibit (B12 6.61 dBi, B13 8.02, B2 9.85, B4 10.85). An unverified test-report snippet lists a 2-3 dBi antenna for the radiated test; the FXUB66 (2.53 / 4.19 dBi) is above that on B5 and B2/B4, so the lab confirms "same type" |
| Wio-SX1262 | Z4T-WIO-SX1262 | 20 cm; "must not be co-located or operating in conjunction with any other antenna or transmitter" (no exception); tested antennas: FPC 2.36 dBi, spring 3.11, dipole 5.85; **only** hopping over 64 x 125 kHz channels at 902.3-914.9 MHz or 8 x 500 kHz channels at 903.0-914.2 MHz |

**What each step costs and when it applies:**

| Step | 5-home pilot (gifted) | Selling | Cost (estimate unless marked) |
|---|---|---|---|
| Certified modules only, inside their grant conditions | **Yes**: today's Waveshare board fails this | Yes | $0 (this board) |
| FCC Part 15B Class B SDoC (test, file, US responsible party, labels) with a composite spot check, all radios on | **Yes** for a clean gift; or lend instead | Yes | $2.5-8k; no FCC fee |
| RF-exposure (MPE) note for the three radios at 20 cm | Yes | Yes | $0-1.5k. Estimated sum about 0.4-0.7 of the limit at 20 cm with maximum tune-up power and filed gains (under 1; the lab decides) |
| SAR testing, only if the lab rules the bedside box "portable" (closer than 20 cm in normal use) | If ruled portable | If ruled portable | $3-30k (unsourced estimate) |
| Co-location OK from Seeed for the Wio-SX1262 (its grant bans co-location outright), or a C2PC | **Yes** (written OK, or a C2PC) | Yes | $0 if Seeed agrees; $3.5-20k if not |
| "Contains FCC ID" x 3, Part 15 statement, manual text | Yes | Yes | ~$0 |
| IoT Network Certified (PTCRB family) | Ask Hologram in writing | Yes | $1,500 fee + $2-10k lab (AT&T publishes INC lab prices of $2,100-4,000 for B2/B4/B12) |
| AT&T / T-Mobile device approval | Hologram's call | Yes | $0 with an approved module |
| Verizon | Avoid the Verizon profile | Only if used | lab costs |
| UL/IEC 62368-1 listing, IEC 62133-2 battery | Not required | Advised | $5-25k; or buy a certified pack |
| UN 38.3 battery summary | If shipped by carrier | Yes | $0 (Adafruit publishes one) |
| DOE battery-charger efficiency standard and reporting (the beacon charges its own pack) | Check | Yes | not estimated |
| FCC Covered List screening (2.903(c) applies to SDoC too): no covered makers' parts | Yes | Yes | $0 (a check) |
| Modem firmware is the certified version (AT+CGMR against PTCRB's listing) | Yes | Yes | $0 |
| **Certify only the final layout:** under INC a changed cellular layout isn't a "variant", so certifying spin 1 and then spinning again pays the fee and lab again | - | Yes | (avoids a second $3.5-11.5k) |

### Pilot routes (open decision #59)

47 CFR 15.23 doesn't fit (7 units, not personal use, Part 15 only). Three routes remain, each estimated:
1. **Gift after an SDoC.** Needs a design built only from certified modules, i.e. this board (the LilyGO's radio
   integration can't be documented), Seeed's written co-location OK, Hologram's written OK on module-level PTCRB, and a
   Part 15B test with a composite radio check: about $2.5-8k and 4-12 weeks of lab queue. **In practice it waits for
   this board's spin 1, which #60 gates to after v1 and the bench units.**
2. **Loan.** The units stay the nonprofit's, are labelled and come back at the end. 2.805(d) covers only devices that
   work solely under Parts 15/18/95, and the beacon has a cell modem, so a loan also needs a **Part 5 experimental
   licence** ($140, Form 442 filed by the founder, about 8-12 weeks, old figure) or the carrier's written permission
   (2.805(e)). Works with the bench design.
3. **Wait** for the certified full board and give units then.

**Design rules that keep certification cheap (already in this board):** certified modules only; LoRa and Wi-Fi with no
host RF track; LTE track per SIMCom's guide; **antennas inside the case** (47 CFR 15.203 forbids a standard removable
jack on the Part 15 radios, #58); the GNSS input left open; test access for the lab (modem UART and USB pads, ESP32 USB,
a LoRa CW command in firmware).

**Firmware rules for certification:** LoRa only in the grant's two modes; **LoRa and LTE never transmit at the same time**
(an interlock; the usual mitigation for co-location, but the TCB decides whether it is enough); Wi-Fi for setup only and
never while the modem transmits (avoids an extra CTIA test and a co-location case); cap ESP32 transmit power; band-lock
the modem to its certified US bands.

**Bedside and 20 cm:** every grant above assumes 20 cm from people. A nightstand box can count as "mobile" only if the
design keeps the antennas 20 cm from where someone normally is: antennas at the back or side, away from the button
face. In the case the LTE flex sits on the back part of the right wall (12 mm behind the front face, 26 mm from the
HELP button) and the 915 MHz flex on the back plate (65 mm behind the front face): a 14 cm box can't keep 20 cm from a
hand on its buttons, so show photos to the lab early; "portable" would mean SAR testing (row above).

**LilyGO vs this board for selling:** the LilyGO makes it harder (CE only, its RF layout and antenna aren't ours to
document, silent revisions break the certification file); the cellular steps are the same either way.

## Cost per beacon

Only the electronics this board replaces. Left out of both columns: parts both routes need (battery, siren, speaker,
buttons, case, the Pololu boost, and the inside antennas of #58, which any beacon in a home needs). Estimates, not
quotes.

**At 5 beacons, line by line:**

| Full board (5 boards from JLCPCB) | Estimate | LilyGO route (per beacon) | Estimate |
|---|---|---|---|
| Standard PCBA fees: setup $25.56, stencil $8.21, 60 part types x $1.53, fixtures $16.42, X-ray about 30 leadless parts x $0.82, SMT joints about $5, through-hole hand soldering $3.58 + about 16 joints per board x $0.0164, placement check and packing about $1 | about $180 | LilyGO T-SIM7080G-S3 (lilygo.cc; $29.04 on Tindie) | $36.41 |
| Parts, per board at 1-10 prices: SIM7080G $16.75-19.05, ESP32 module $4.70, BQ25895 $1.47, MAX98357A $1.09, TPS63802 $0.82, SIM holder $1.40-1.66, the rest about $10, plus the Wio-SX1262 ($4.39 from Seeed, consigned, or $15.04 JLCPCB pre-order) | $40-55 x 5 | Waveshare Pico-LoRa-SX1262-915M | $15.74 |
| PCB, 4 layers, 120 x 60 mm, 5 pieces (larger than JLCPCB's 100 x 100 mm offer size) | $20-40 | Driver PCB, delivered (its DESIGN.md) | about $21.50 |
| Shipping | $20-30 | Adafruit 3006 amplifier | $5.95 |
| US duty, 35 % on the assembled boards (`docs/BEACON_PCB.md`; 92.5 % in its high case) | x 1.35 | Ribbon and connectors | about $3 |
| **Total for 5, per beacon** | **$560-700, about $120** | **Total** | **about $83 before shipping and duty on the LilyGO and Waveshare (about $101 with 35 % on them)** |

**Summary (per beacon):**

| | 5 | 50 | 500 |
|---|---|---|---|
| **Full board** | ~$120 | ~$65 | ~$49 |
| of which JLCPCB set-up, part-type, X-ray and hand-solder fees (before duty) | ~$36 | ~$8 | ~$2 |
| **LilyGO + Waveshare + driver PCB + Adafruit amp + ribbon** | ~$83 (~$101 with duty) | ~$65 | ~$58 |
| **Difference** | **+$19 to +$37** | **roughly $0** | **about -$9** |

- **Sensitivity:** the Wio-SX1262 at $6-15 instead of $4.39 adds $1.6-10.6 per beacon to the full board, enough to tip
  "break-even at 50" either way; duty at 92.5 % instead of 35 % raises both columns. So: more at 5, roughly break-even
  at 50, a little less at 500, depending on duty and the Wio's price.
- A boost chip instead of the Pololu module (TPS61178, $0.89/$0.58) would save about another $7 at 500.
- The LilyGO route can't be given out or sold as is (no FCC ID found for the LoRa board), so its column is a floor.
- **One-time:** spin 1 about **$600-650** for 5 boards delivered with duty (range $560-700), plus about $46 for five
  Pololu modules and $30-75 for five pairs of inside antennas; a likely spin 2 about the same; certification as above.
  Not counted: a bench supply, and shipping the Wio modules to JLCPCB.

## Founder effort and risks

**Effort (estimate, for a first-timer):** checking footprints against real parts and JLCPCB's placement preview 5-10 h;
finding and briefing a reviewer 3-5 h (their time 10-20 h, about $1-4k if paid); BOM, stock, consigning the Wio-SX1262
and ordering 5-8 h; bring-up on a current-limited bench supply 20-40 h; firmware for the new charger, modem switch and
LoRa RF_SW 20-40 h; LoRa protocol changes to fit the module's grant 10-30 h; the new case (printing, test-fitting and
adjusting the `make_case.py` draft) 10-30 h; a second spin 10-30 h; certification paperwork and lab visits 20-60 h.
**About 110-260 h over 3-6 months.**

**Risks, worst first:**
1. **The SIM7080G footprint is drawn by hand.** My measurement of SIMCom's drawing (to scale) and an independent
   community board agree (edge pads 0.6 x 1.6 mm, 0.8 mm beyond the module edge). A research checker read SIMCom's
   16.70 x 18.60 mm dimension as the pad ends (0.3 mm shorter); the drawn pads don't show that, but **print the
   footprint 1:1 and lay a real module on it, and compare with JLCPCB's own footprint for C2943992 in its placement
   preview, before ordering.** A wrong footprint means a dead modem.
2. **Autorouted, unreviewed layout.** Freerouting connected everything and the checks pass (KiCad's, plus `build.py`'s
   power-width and via-in-pad checks), but checks don't judge noise, heat or RF. The charger and buck-boost loops, the
   12 V boost next to the radios, and the LTE line need an engineer's eye.
3. **Wio-SX1262:** 0 at JLCPCB (pre-order only) and "not available now" at LCSC; Seeed sells reels. Its grant allows
   only 64-channel 125 kHz hopping or 8 x 500 kHz channels and bans co-location without Seeed's OK.
4. **Panel rails:** Standard PCBA needs boards at least 70 x 70 mm, so this 120 x 60 mm board needs rails on its long
   sides, and the top rail must clear the ESP32 antenna's 6 mm overhang (a rail about 12 mm wide with a routed slot under
   the antenna, or one joined by mouse bites with a 7-8 mm gap). Draw that panel or ask JLCPCB before ordering; its cost
   isn't estimated.
5. **Via-in-pad under the modem** can wick solder; JLCPCB X-rays it, but resin-filled, capped vias would be safer
   (price not estimated).
6. **New firmware** ([list](#firmware-the-board-needs)). Until it runs, the charger draws at most 500 mA from USB
   (about 0.75 A into the pack) and its other defaults apply; the modem loses power on every ESP32 reset.
7. **ESP32 placement:** the top-left corner isn't one of Espressif's ticked placements for this module (see block 4).
8. **Part substitutions found in the last check:** the charger inductor (FHD4020S) and the SIM ESD array (PESD5V0L5UY)
   replace parts that turned out not to exist or to be too slow; check their land patterns and pinout.
9. **Cost:** more expensive at pilot sizes, as shown above.

## Case (`make_case.py`, `stl/front.stl` and `stl/back.stl`)

`make_case.py` builds a printable two-part case around this board, with the same front-panel parts and sizes as the
bench case (it reuses `hardware/beacon-help-first/make_case.py`'s part sizes; that case is unchanged), and checks the
fit: no part overlaps another or the case, the battery cradle and strap path are clear, antennas keep their distance
from metal, and the antenna leads reach with slack. **Not printed or test-fitted yet.**

![Case](pictures/case-overview.png)

![Case, top-down cuts](pictures/case-sections.png)

- **Size:** **140 x 126 x 65 mm inside** (145 x 131 x 71 mm outside), against 150 x 130 x 75 mm inside for the bench
  case (155 x 135 x 81 outside): about 21% less volume. The 60 mm-deep red button sets the depth, the front-panel parts
  the width, and the board plus the 120 mm LTE flex antenna the height. Both STLs are watertight; the front prints on
  its face (145 x 131 x 68 mm), the back plate on its outside face (6 mm), PETG or PLA, about the same plastic as the
  bench case.
- **Battery: lies flat on the floor**, under the red button's switch, in a cradle with end walls, a front stop and a
  hook-and-loop strap through two floor slots. Not under the board as in the plan before: the board's battery socket J1
  faces down from its bottom edge, and the plug needs about 10 mm below it. The pack's lead leaves its left end and
  needs about 50 mm to reach J1 (**measure** the pack's lead).
- **Board:** on the back plate, parts facing the front, on four 3 mm posts at H1-H4 with M2.5 self-tapping screws
  (**nylon at H2**, 14 mm from the ESP32 antenna), 8 mm in from the left wall so the corner screw bosses clear it, its
  top edge 7 mm under the top wall for the ESP32 antenna's overhang. Harness plugs (J4, J5, J9) have about 20 mm in
  front of the board.
- **USB-C:** through the left wall. The receptacle sits 7.8 mm inside the wall, so the opening is plug-sized (9 x 14 mm)
  and the plug's overmold goes in part of the way; check with the cable you'll use.
- **Antennas (#58):** the Taoglas FXUB66 LTE flex (120.4 x 50.4 mm, 150 mm lead) in a frame on the back part of the right
  wall: 12 mm behind the front face, 26 mm from the HELP button, 11 mm from the board. The Molex 211140-0100 915 MHz flex
  (100 mm lead) in a small frame on the back plate under the board, 65 mm behind the front face, so its lead rides with
  the board when the case opens. No SMA hole in the top any more.
- **Front panel and top:** as the bench case, re-placed for the smaller box: screen, light window, speaker grille,
  green "I'm OK" button (its label recess is now to its right; the box is too short for one under it) and red "I need
  help" button with its label recess above; siren under its grille and the SILENCE button on top; bed-shaker jack on the
  back plate, right of the red button's switch.
- **Checks passed:** no overlaps; LTE and LoRa antennas at least 10 mm from metal (the board counts as metal); ESP32
  antenna at least 15 mm from metal parts, screw heads included; LTE lead 40 mm slack or more to open the case. **Not
  met:** Espressif asks for 15 mm around the ESP32 antenna in all directions, housing included; the case leaves about
  1 mm to the top wall, 14 mm to the left wall and 3 mm to the back plate. Accepted because Wi-Fi is for setup only.
- **Before printing:** measure the parts marked MEASURE in the bench case's `Parts` (siren, screen, buttons) and the
  battery's lead; the case's job here is to show the board fits a smaller box, not to replace the bench case.

## Bring-up and bench tests (before any home)

1. **Before power:** check the SIM7080G and Wio footprints against real parts (see risk 1); measure for shorts between
   VBAT_PROT, VSYS, 3V3, +12V and GND.
2. **Current-limited supply (100 mA) on J1:** reversed first (nothing should conduct), then the right way round;
   3V3 = 3.30 V at TP22; the modem stays off (TP30 = 0 V). Then **reversed on J1 with USB plugged in** (100 mA limit on
   J1): Q11 should get warm, not hot, and firmware should report it.
3. **USB, with a battery (or the supply) on J1:** the ESP32 enumerates; firmware sets the charger (IINLIM 1 A after
   clearing AUTO_DPDM_EN, 1 A charge, 20 h, SYS_MIN 3.0 V, watchdog off) and reads its ADC.
4. **Pack thermistor:** with the 103AT on J12, warm it past 45 C (hair dryer): charging must stop; with J12 empty it
   must not start.
5. **Modem:** switch on (GPIO40) with a current probe on VSYS (expect about 0.7 A for about 1 ms), PWRKEY pulse, AT over
   the UART, SIM (scope SIM_CLK's edges: under 40 ns), registration on AT&T LTE-M with a Hologram SIM; watch 3V3 and
   VSYS during transmit bursts; restart the ESP32 and confirm the modem stays powered (GPIO40 hold).
6. **LoRa:** RF_SW (high, low, floating) and DIO2/DIO3 settings, a link to a bench unit, within the grant's channel plan.
7. **All the driver board's bench tests** (shaker short, sag, outputs off at reset, audio), plus the new 12 V-present
   line: high with the boost unplugged or disabled, low at 12 V.
8. **Thermal:** charging at 1 A in the closed case; log the charger's TS reading (REG10).

## Not verified

- **Footprints drawn here:** SIM7080G (from SIMCom's drawing), Wio-SX1262 (Seeed's Fig 9; a checker found its dimension
  chain off by ~0.04 mm; Seeed publishes a KiCad library to compare), TPS63802 DLA (TI's land pattern), Pololu (copied
  from the driver board). And the FHD4020S inductor on a 4 x 4 mm FNR4020 pattern; the PESD5V0L5UY's pinout (from an
  older datasheet).
- **Every price and stock figure** (read 2026-11-27; LCSC numbers re-checked 2026-11-28); JLCPCB's Standard-PCBA fees
  per tier above 10 boards, edge rails and the panel, consignment handling, duty.
- **JLCPCB's placement rotations:** the placement file passes KiCad's rotations through uncorrected (connector
  positions are moved to their pads' centre). Before paying, check pin 1 and polarity of every IC, transistor, diode,
  C1 and C50, and the connectors, in JLCPCB's preview; record any correction as `jlc_rot` in `circuit.py`.
- **RF:** the CPWG impedance on JLCPCB's real stack-up; antenna performance in the case; the antennas' gains against
  the grants (FXUB66 is within the SIM7080G's limits on the datasheet; Molex 211140 is below the Wio's 2.36 dBi FPC).
- **The SIM7080G's carrier approvals** beyond PTCRB and Verizon's list (maker claims).
- **Behaviour:** nothing on this board has run. All hour and cost figures are estimates.

## Sources (read 2026-11-27)

- SIMCom SIM7080G Hardware Design V1.03 (waveshare.com/w/upload/e/e7/SIM7080G_Hardware_Design_V1.03.pdf) and V1.04
  (LilyGO repo); LilyGO T-SIM7080G-S3 schematic and examples (github.com/Xinyuan-LilyGO/LilyGo-T-SIM7080G)
- Seeed Wio-SX1262 datasheet V1.1 (files.seeedstudio.com/products/SenseCAP/Wio_SX1262/Wio-SX1262_Module_Datasheet.pdf);
  FCC IDs on fccid.io: 2AJYU-8VC0002, Z4T-WIO-SX1262, 2AC7Z-ESPS3WROOM1, XMR2020BG95M1, 2ANPO00NRF9151
- Espressif ESP32-S3-WROOM-1 datasheet v1.8 and hardware design guidelines (PCB layout)
- TI BQ25895 (SLUSC88C), TI TPS63802 (SLVSEU9D), Analog Devices MAX98357A (19-6779 Rev 7), Adafruit 3006 schematic
- JLCPCB part pages (jlcpcb.com/partdetail/C...), PCBA price and capability pages, quote page
- 47 CFR 2.803, 2.805, 2.1091, 2.1093, 15.19, 15.23, 15.101-15.109, 15.203, 15.204, 15.212, 15.247, Part 5, 1.1307;
  KDB 996369 D04; KDB 447498 D01 v06
- PTCRB PPMD V4.2, NAPRD03 V6.26, CTIA IoT Network Certified guide v2.3; iotdevices.att.com (Network Ready, IoT
  Accelerator); t-mobile.com IoT certification; docs.hologram.io device certifications
- Taoglas FXUB66 datasheet; Molex 211140 product page
