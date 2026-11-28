"""The Help-First beacon FULL board, spin 1: every part, its pins and nets, and where it sits. Writes design.json.

Run:  python3 circuit.py        (any Python 3; no KiCad needed)  ->  design.json, which build.py turns into KiCad files.

Why it is Python and not hand-written JSON: about 200 parts, many of them repeated blocks (a MOSFET with its two
resistors, a button with its filter), and each block keeps its explanation next to it.

Sources: the driver board's verified blocks and values (`hardware/beacon-driver-pcb/DESIGN.md`, `design.json`), the
makers' reference designs and the research notes summarised in DESIGN.md. Pin plan = the bench units' plan (#46 and the
buy list's wiring plan), so one firmware runs on both; the full board's extra lines use the three pins left over.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = "beacon_full"

# ------------------------------------------------------------------------------------------------------------------
# Parts table: value -> (KiCad footprint, LCSC, MPN). JLCPCB "Basic" parts carry no per-type fee.
# ------------------------------------------------------------------------------------------------------------------
R0603 = {  # UNI-ROYAL 0603WAF..., 1 %, 1/10 W (Basic)
    "0R": ("C21189", "0603WAF0000T5E"), "22R": ("C23345", "0603WAF220JT5E"), "100R": ("C22775", "0603WAF1000T5E"),
    "1k": ("C21190", "0603WAF1001T5E"), "2.2k": ("C4190", "0603WAF2201T5E"), "4.7k": ("C23162", "0603WAF4701T5E"),
    "5.1k": ("C23186", "0603WAF5101T5E"), "10k": ("C25804", "0603WAF1002T5E"), "47k": ("C25819", "0603WAF4702T5E"),
    "100k": ("C25803", "0603WAF1003T5E"), "1M": ("C22935", "0603WAF1004T5E"), "330R": ("C23138", "0603WAF3300T5E"),
    "5.23k": ("C23068", "0603WAF5231T5E"), "30.1k": ("C23000", "0603WAF3012T5E"), "511k": ("C23194", "0603WAF5113T5E"),
    "91k": ("C23265", "0603WAF9102T5E"), "470k": ("C23178", "0603WAF4703T5E"),
}
C0603 = {  # (LCSC, MPN, voltage)
    "10nF": ("C57112", "FH 0603B103K500NT", "50V"), "47nF": ("C1622", "Samsung CL10B473KB8NNNC", "50V"),
    "100nF": ("C14663", "YAGEO CC0603KRX7R9BB104", "50V"), "1uF": ("C15849", "Samsung CL10A105KB8NNNC", "50V"),
    "4.7uF": ("C19666", "Samsung CL10A475KO8NNNC", "16V"), "22pF": ("C1653", "FH 0603CG220J500NT", "50V"),
}
C0805 = {
    "1uF": ("C28323", "Samsung CL21B105KBFNNNE", "50V"), "10uF": ("C15850", "Samsung CL21A106KAYNNNE", "25V"),
    "22uF": ("C45783", "Samsung CL21A226MAQNNNE", "25V"),
}
C0402 = {"10pF": ("C32949", "Samsung CL05C100JB5NNNC", "50V"), "33pF": ("C1562", "FH 0402CG330J500NT", "50V")}

FP_R = "Resistor_SMD:R_0603_1608Metric"
FP_C = "Capacitor_SMD:C_0603_1608Metric"
FP_C8 = "Capacitor_SMD:C_0805_2012Metric"
FP_C4 = "Capacitor_SMD:C_0402_1005Metric"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_TP = "TestPoint:TestPoint_Pad_D1.5mm"
FP_TP1 = "TestPoint:TestPoint_Pad_D1.0mm"

COMPONENTS = []
SYMBOLS = {}
NOTES = []


def add(ref, sheet, value, symbol, footprint, pins, lcsc="", mpn="", jlcpcb=True, x=0.0, y=0.0, rot=0, **kw):
    c = {"ref": ref, "sheet": sheet, "value": value, "symbol": symbol, "footprint": footprint, "lcsc": lcsc, "mpn": mpn,
         "jlcpcb": jlcpcb, "x": x, "y": y, "rot": rot, "pins": {str(k): v for k, v in pins.items() if v}}
    c.update(kw)
    COMPONENTS.append(c)
    return c


def R(ref, sheet, val, a, b, note=""):
    lcsc, mpn = R0603[val]
    return add(ref, sheet, val + (" (%s)" % note if note else ""), "Device:R", FP_R, {1: a, 2: b}, lcsc, "UNI-ROYAL " + mpn)


def C(ref, sheet, val, a, b, size="0603", note=""):
    table, fp = {"0603": (C0603, FP_C), "0805": (C0805, FP_C8), "0402": (C0402, FP_C4)}[size]
    lcsc, mpn, v = table[val]
    return add(ref, sheet, "%s %s%s" % (val, v, (" (%s)" % note) if note else ""), "Device:C", fp, {1: a, 2: b}, lcsc, mpn)


def TP(ref, sheet, net, small=False):
    return add(ref, sheet, net, "Connector:TestPoint", FP_TP1 if small else FP_TP, {1: net}, jlcpcb=False,
               mpn="none (bare pad)")


def NFET(ref, sheet, note, g, s, d):     # AOS AO3400A, SOT-23, 1 G 2 S 3 D (Basic)
    return add(ref, sheet, "AO3400A (%s)" % note, "Transistor_FET:AO3400A", FP_SOT23, {1: g, 2: s, 3: d}, "C20917",
               "AOS AO3400A")


def symbol(name, left, right, ref="U", footprint="", value=None, descr="", top=(), bottom=()):
    SYMBOLS[LIB + ":" + name] = {"left": left, "right": right, "ref": ref, "footprint": footprint, "value": value or name,
                                 "descr": descr, "top": list(top), "bottom": list(bottom)}
    return LIB + ":" + name


SHEETS = [
    ("power", "Battery, USB-C, charger, 3.3 V"),
    ("mcu", "ESP32-S3 module"),
    ("modem", "LTE-M modem and SIM"),
    ("lora", "LoRa radio"),
    ("alarm", "12 V boost and alarm outputs"),
    ("audio", "Amplifier"),
    ("panel", "Buttons, LEDs, screen"),
]

# ------------------------------------------------------------------------------------------------------------------
# ESP32-S3 pin plan. Same GPIOs as the bench units (LilyGO pin map + decision #46 + the buy list's LoRa/screen plan),
# so the same firmware runs on both. 38, 39, 40 are the full board's own extra lines.
# ------------------------------------------------------------------------------------------------------------------
GPIO = {
    0: "SIL_IN",        # SILENCE button pulse network (#48); also the BOOT strap (BOOT button SW2)
    1: "SCR_SCL", 2: "SCR_SDA",                       # screen I2C (Qwiic port J7)
    3: "MDM_RI_H",      # modem RI (wake), via the level shifter (LilyGO: GPIO3)
    4: "MDM_TXD_H",     # ESP32 RX <- modem TXD (LilyGO: BOARD_MODEM_RXD_PIN 4)
    5: "MDM_RXD_H",     # ESP32 TX -> modem RXD (LilyGO: BOARD_MODEM_TXD_PIN 5)
    6: "PMU_INT",       # charger interrupt (LilyGO: AXP2101 IRQ on 6)
    7: "PMU_SCL", 15: "PMU_SDA",                      # charger I2C (LilyGO: AXP2101 on 15/7)
    8: "LORA_DIO1", 9: "LORA_RST", 10: "LORA_NSS", 11: "LORA_MOSI", 12: "LORA_SCK", 13: "LORA_MISO", 44: "LORA_BUSY",
    14: "REDLED_IN", 16: "BTN_HELP", 17: "BTN_OK", 18: "SHAKER_IN", 21: "SIREN_IN", 46: "LIGHT_IN",   # #46
    19: "USB_DM", 20: "USB_DP",
    38: "V12_OK_N",     # low = +12V_INT present (F2 not tripped, boost running)
    39: "LORA_RFSW",    # Wio-SX1262 RF_SW (its datasheet wires it to a host GPIO)
    40: "MDM_EN",       # high = modem supply switch on
    41: "MDM_PWRKEY_H",  # high = PWRKEY pressed (LilyGO: GPIO41)
    42: "MDM_DTR_H",    # modem DTR (sleep control), via the level shifter (LilyGO: GPIO42)
    43: "LED_OK",       # green LED (U0TXD)
    45: "I2S_DIN", 47: "I2S_BCLK", 48: "I2S_LRC",     # #46
}

WROOM_PIN = {  # KiCad RF_Module:ESP32-S3-WROOM-1 pin number -> GPIO
    4: 4, 5: 5, 6: 6, 7: 7, 8: 15, 9: 16, 10: 17, 11: 18, 12: 8, 15: 3, 16: 46, 17: 9, 18: 10, 19: 11, 20: 12, 21: 13,
    22: 14, 23: 21, 24: 47, 25: 48, 26: 45, 27: 0, 28: 35, 29: 36, 30: 37, 31: 38, 32: 39, 33: 40, 34: 41, 35: 42,
    36: 44, 37: 43, 38: 2, 39: 1, 13: 19, 14: 20,
}


# ==================================================================================================================
# Sheet: power
# ==================================================================================================================
def power():
    s = "power"
    # ---- battery in, shunt, reverse-battery P-FET (driver board block 1, unchanged)
    add("J1", s, "BATTERY (JST-PH 2p side entry)", "Connector_Generic:Conn_01x02",
        "Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal", {1: "VBAT_IN", 2: "GND"}, "C173752",
        "JST S2B-PH-K-S(LF)(SN)")   # pad 1 = pack + (driver board fix 13)
    add("R1", s, "10mR 1% 3W (pack-current shunt)", "Device:R", "Resistor_SMD:R_2512_6332Metric",
        {1: "VBAT_IN", 2: "VBAT_SH"}, "C5375464", "Milliohm HoYLR2512-3W-10mR-1%")
    add("Q11", s, "AON7421 (reverse-battery P-FET)", "Transistor_FET:DMP3013SFV",
        "Package_SO:Vishay_PowerPAK_1212-8_Single", {1: "VBAT_PROT", 2: "VBAT_PROT", 3: "VBAT_PROT", 4: "Q11_G",
                                                     5: "VBAT_SH"}, "C115842", "AOS AON7421")
    R("R2", s, "10k", "Q11_G", "GND")
    TP("TP1", s, "VBAT_IN")
    TP("TP2", s, "VBAT_SH")
    TP("TP3", s, "VBAT_PROT")
    TP("TP7", s, "GND")
    # ---- USB-C (charging + the ESP32's own USB for flashing and logs)
    add("J8", s, "USB-C receptacle (USB 2.0, 16 pins)", "Connector:USB_C_Receptacle_USB2.0_16P",
        "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
        {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS",
         "A5": "CC1", "B5": "CC2", "A6": "USB_DP_C", "B6": "USB_DP_C", "A7": "USB_DM_C", "B7": "USB_DM_C", "SH": "GND"},
        "C165948", "Korean Hroparts TYPE-C-31-M-12")
    R("R30", s, "5.1k", "CC1", "GND", "CC1 pull-down: asks for 5 V")
    R("R31", s, "5.1k", "CC2", "GND", "CC2 pull-down")
    add("U5", s, "USBLC6-2SC6 (USB ESD)", "Power_Protection:USBLC6-2SC6", FP_SOT23 + "-6",
        {1: "USB_DP_C", 6: "USB_DP", 3: "USB_DM_C", 4: "USB_DM", 2: "GND", 5: "VBUS"}, "C7519", "ST USBLC6-2SC6")
    add("D3", s, "SMAJ5.0A (VBUS TVS)", "Diode:SMAJ5.0A", "Diode_SMD:D_SMA", {1: "VBUS", 2: "GND"}, "C19077523",
        "SMAJ5.0A (JLCPCB Preferred)")
    TP("TP20", s, "VBUS")
    # ---- charger + power path: TI BQ25895 (switching, I2C, ADC for battery voltage/current, 20 h timer)
    add("U4", s, "BQ25895RTWR (charger + power path)", "Battery_Management:BQ25895RTW",
        "Package_DFN_QFN:Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm_ThermalVias",
        {1: "VBUS", 2: None, 3: None, 4: "CHG_STAT", 5: "PMU_SCL", 6: "PMU_SDA", 7: "PMU_INT", 8: "GND", 9: "GND",
         10: "CHG_ILIM", 11: "CHG_TS", 12: None, 13: "VBAT_PROT", 14: "VBAT_PROT", 15: "VSYS", 16: "VSYS", 17: "GND",
         18: "GND", 19: "CHG_SW", 20: "CHG_SW", 21: "CHG_BTST", 22: "CHG_REGN", 23: "CHG_PMID", 24: None, 25: "GND"},
        "C80200", "TI BQ25895RTWR")
    # values: BQ25895 datasheet SLUSC88C Table 6-1 and sections 9.2.2.2-9.2.2.3 (R5 notes). D+/D- are left open: the
    # ESP32 owns USB, so BC1.2 detection ends as "unknown" and IINLIM starts at 500 mA until firmware raises it.
    C("C20", s, "1uF", "VBUS", "GND", "0805", "VBUS")
    C("C21", s, "22uF", "CHG_PMID", "GND", "0805", "PMID (>= 8.2 uF at 5 V bias, no OTG)")
    C("C23", s, "4.7uF", "CHG_REGN", "GND", "0603", "REGN")
    C("C24", s, "47nF", "CHG_BTST", "CHG_SW", "0603", "bootstrap")
    add("L1", s, "1uH 11A sat (charger inductor)", "Device:L", "Inductor_SMD:L_Changjiang_FNR4020S", {1: "CHG_SW", 2: "VSYS"},
        "C602028", "cjiang FHD4020S-1R0MT (4 x 4 mm, 23 mOhm; check its land pattern against FNR4020S)")
    C("C25", s, "22uF", "VSYS", "GND", "0805", "SYS (>= 20 uF)")
    C("C26", s, "22uF", "VSYS", "GND", "0805", "SYS")
    C("C27", s, "10uF", "VBAT_PROT", "GND", "0805", "BAT")
    R("R32", s, "330R", "CHG_ILIM", "GND", "input limit about 1.07 A")
    R("R34", s, "5.23k", "CHG_REGN", "CHG_TS", "TS upper (RT1)")
    R("R35", s, "30.1k", "CHG_TS", "GND", "TS lower (RT2)")
    # charge temperature: the pack's own thermistor by default (a 103AT taped to the pack on J12: the Adafruit pack has
    # none, and the pack sits in a cradle below the board). TH1, an on-board NTC at the bottom edge, is not fitted; fit
    # it only for a bench unit without J12. With neither, TS reads "cold" and the charger won't charge (safe default).
    add("TH1", s, "DNP: 10k NTC B3435 (bench only, instead of J12)", "Device:Thermistor_NTC",
        FP_R, {1: "CHG_TS", 2: "GND"}, "C13564", "Murata NCP18XH103F03RB", jlcpcb=False, dnp=True)
    add("J12", s, "PACK NTC (103AT taped to the pack: the default)", "Connector_Generic:Conn_01x02",
        "Connector_Wire:SolderWire-0.25sqmm_1x02_P4.2mm_D0.65mm_OD1.7mm", {1: "CHG_TS", 2: "GND"}, jlcpcb=False,
        mpn="none (wire pads)")
    add("LED1", s, "Orange LED (charging; blinks on a fault)", "Device:LED", "LED_SMD:LED_0603_1608Metric",
        {1: "CHG_STAT", 2: "LED1_A"}, "C111340", "Hubei KENTO KT-0603O")
    R("R36", s, "2.2k", "VSYS", "LED1_A", "charge LED")
    R("R37", s, "10k", "PMU_INT", "3V3", "INT pull-up")
    R("R38", s, "10k", "PMU_SCL", "3V3", "I2C pull-up")
    R("R39", s, "10k", "PMU_SDA", "3V3", "I2C pull-up")
    TP("TP21", s, "VSYS")
    TP("TP25", s, "CHG_STAT", small=True)
    # ---- 3.3 V: TPS63802 buck-boost (TPS63802 datasheet SLVSEU9D Fig 10-1): 3.3 V holds from a full pack down to cut-off
    symbol("TPS63802", [("10", "VIN", "power_in"), ("1", "EN", "input"), ("2", "MODE", "input"), None,
                        ("3", "AGND", "power_in"), ("8", "GND", "power_in")],
           [("9", "L1", "passive"), ("7", "L2", "passive"), None, ("6", "VOUT", "power_out"), ("4", "FB", "input"),
            ("5", "PG", "open_collector")],
           footprint=LIB + ":TI_DLA0010A_VSON-HR-10", descr="TI TPS63802 2 A buck-boost, VSON-HR 10 pin (DLA0010A)")
    add("U6", s, "TPS63802DLAR (3.3 V buck-boost, 2 A)", LIB + ":TPS63802", LIB + ":TI_DLA0010A_VSON-HR-10",
        {10: "VSYS", 1: "VSYS", 2: "GND", 3: "GND", 8: "GND", 9: "BB_L1", 7: "BB_L2", 6: "3V3", 4: "BB_FB", 5: "BB_PG"},
        "C2845237", "TI TPS63802DLAR")
    C("C28", s, "10uF", "VSYS", "GND", "0805", "buck-boost in")
    add("L2", s, "0.47uH 4A (buck-boost inductor)", "Device:L", "Inductor_SMD:L_1008_2520Metric",
        {1: "BB_L1", 2: "BB_L2"}, "C237552", "Murata DFE252012P-R47M")
    C("C29", s, "22uF", "3V3", "GND", "0805", "3V3 out")
    C("C30", s, "22uF", "3V3", "GND", "0805", "3V3 out")
    R("R40", s, "511k", "3V3", "BB_FB", "FB upper: 3.3 V")
    R("R41", s, "91k", "BB_FB", "GND", "FB lower")
    R("R47", s, "100k", "BB_PG", "3V3", "PG pull-up")
    TP("TP26", s, "BB_PG", small=True)
    TP("TP22", s, "3V3")
    add("#FLG1", s, "PWR_FLAG", "power:PWR_FLAG", "", {1: "GND"}, jlcpcb=False)
    add("#FLG2", s, "PWR_FLAG", "power:PWR_FLAG", "", {1: "VBAT_IN"}, jlcpcb=False)
    add("#FLG3", s, "PWR_FLAG", "power:PWR_FLAG", "", {1: "VBUS"}, jlcpcb=False)
    add("#FLG4", s, "PWR_FLAG", "power:PWR_FLAG", "", {1: "VSYS"}, jlcpcb=False)
    add("#FLG5", s, "PWR_FLAG", "power:PWR_FLAG", "", {1: "VBAT_PROT"}, jlcpcb=False)
    # mounting holes (M2.5, plain holes; the case plan's posts go here) and fiducials for JLCPCB's cameras
    for k in range(1, 5):
        add("H%d" % k, s, "M2.5 mounting hole", "Mechanical:MountingHole", "MountingHole:MountingHole_2.7mm_M2.5", {},
            jlcpcb=False, mpn="none (hole)")
    for k in range(1, 4):
        add("FID%d" % k, s, "Fiducial", "Mechanical:Fiducial", "Fiducial:Fiducial_1mm_Mask2mm", {}, jlcpcb=False,
            mpn="none (copper dot)")


# ==================================================================================================================
# Sheet: mcu
# ==================================================================================================================
def mcu():
    s = "mcu"
    pins = {1: "GND", 40: "GND", 41: "GND", 2: "3V3", 3: "ESP_EN"}
    for pin, gpio in WROOM_PIN.items():
        pins[pin] = GPIO.get(gpio)          # 35-37 are the N16R8's octal-PSRAM lines: left unconnected
    add("U3", s, "ESP32-S3-WROOM-1-N16R8", "RF_Module:ESP32-S3-WROOM-1", "RF_Module:ESP32-S3-WROOM-1", pins,
        "C2913202", "Espressif ESP32-S3-WROOM-1-N16R8")
    C("C40", s, "22uF", "3V3", "GND", "0805", "module bulk")
    C("C41", s, "100nF", "3V3", "GND", "0603", "module")
    R("R42", s, "10k", "3V3", "ESP_EN", "EN pull-up")
    C("C42", s, "1uF", "ESP_EN", "GND", "0603", "EN delay")
    add("SW1", s, "RESET", "Switch:SW_Push", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", {1: "ESP_EN", 2: "GND"},
        "C318884", "XKB TS-1187A-B-A-B")
    add("SW2", s, "BOOT (hold while pressing RESET to flash)", "Switch:SW_Push",
        "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", {1: "SIL_IN", 2: "GND"}, "C318884", "XKB TS-1187A-B-A-B")
    TP("TP23", s, "ESP_EN", small=True)


# ==================================================================================================================
# Sheet: alarm (the driver board's blocks 3-5, unchanged values; the LilyGO ribbon and its SGND link are gone)
# ==================================================================================================================
def alarm():
    s = "alarm"
    add("U1", s, "Pololu U3V40F12 (12 V boost)", "Connector_Generic:Conn_01x06", LIB + ":Pololu_U3V40F12_Flat",
        {1: "+12V", 2: "GND", 3: "GND", 4: "VBAT_PROT", 5: "VBAT_PROT", 6: "BOOST_EN"}, jlcpcb=False,
        mpn="Pololu U3V40F12", hand=True)
    add("C1", s, "100uF 25V electrolytic", "Device:C_Polarized", "Capacitor_SMD:CP_Elec_6.3x7.7",
        {1: "VBAT_PROT", 2: "GND"}, "C72477", "ROQANG RVT1E101M0607")
    C("C2", s, "10uF", "VBAT_PROT", "GND", "0805", "boost in")
    C("C5", s, "10uF", "+12V", "GND", "0805", "boost out")
    add("F2", s, "PTC 0.50A hold / 1.00A trip 30V", "Device:Polyfuse", "Fuse:Fuse_1206_3216Metric",
        {1: "+12V", 2: "+12V_INT"}, "C883126", "BHFUSE BSMD1206-050-30V")
    C("C7", s, "1uF", "+12V_INT", "GND", "0805", "harness")
    add("D2", s, "SS14 (siren clamp)", "Diode:SS14", "Diode_SMD:D_SMA", {1: "+12V_INT", 2: "SIREN_SW"}, "C2480", "MDD SS14")
    for q, rs, rp, net, sw, note in (("Q12", "R3", "R4", "SIREN", "SIREN_SW", "siren"),
                                     ("Q13", "R5", "R6", "LIGHT", "LIGHT_SW", "LED strip"),
                                     ("Q15", "R9", "R10", "REDLED", "REDLED_SW", "red-button light")):
        NFET(q, s, note + " low-side", net + "_G", "GND", sw)
        R(rs, s, "100R", net + "_IN", net + "_G")
        R(rp, s, "100k", net + "_G", "GND")
    NFET("Q14", s, "shaker driver low-side", "SHAKER_G", "GND", "SHK_DRV")
    R("R7", s, "100R", "SHAKER_IN", "SHAKER_G")
    R("R8", s, "100k", "SHAKER_G", "GND")
    add("Q16", s, "AON7421 (shaker high-side P-FET)", "Transistor_FET:DMP3013SFV",
        "Package_SO:Vishay_PowerPAK_1212-8_Single", {1: "+12V", 2: "+12V", 3: "+12V", 4: "SHK_PG", 5: "SHK_OUT"},
        "C115842", "AOS AON7421")
    R("R11", s, "10k", "SHK_PG", "+12V")
    R("R12", s, "4.7k", "SHK_PG", "SHK_DRV")
    add("F1", s, "PTC 0.25A hold / 0.50A trip 33V", "Device:Polyfuse", "Fuse:Fuse_1206_3216Metric",
        {1: "SHK_OUT", 2: "SHK_JACK"}, "C2977524", "BHFUSE BSMD1206-025-33V")
    add("D1", s, "SS14 (shaker flyback)", "Diode:SS14", "Diode_SMD:D_SMA", {1: "SHK_JACK", 2: "GND"}, "C2480", "MDD SS14")
    add("TVS1", s, "SMAJ13A (unidirectional TVS)", "Diode:SMAJ13A", "Diode_SMD:D_SMA", {1: "SHK_JACK", 2: "GND"},
        "C19077533", "SMAJ13A (JLCPCB Preferred)")
    # 12 V present: +12V_INT -> 6.2 V zener -> 47k/100k -> N-FET gate; the FET pulls GPIO38 (internal pull-up) low
    # while 12 V is there. The zener matters: a stopped boost passes the battery through (2.5-4.2 V on +12V_INT), which
    # must read as "no 12 V". Gate: about 3.9 V at 12 V, about 0.3 V or less at 4.2 V (zener leakage x 100k).
    add("D5", s, "BZT52C6V2 (12 V sense threshold)", "Device:D_Zener", "Diode_SMD:D_SOD-123",
        {1: "+12V_INT", 2: "V12_Z"}, "C173405", "MDD BZT52C6V2 (SOD-123, 500 mW)")
    R("R43", s, "47k", "V12_Z", "V12_G", "12 V sense")
    R("R44", s, "100k", "V12_G", "GND", "12 V sense")
    NFET("Q17", s, "12 V present", "V12_G", "GND", "V12_OK_N")
    add("J4", s, "12V_LOADS (JST-XH 6p top entry)", "Connector_Generic:Conn_01x06",
        "Connector_JST:JST_XH_B6B-XH-A_1x06_P2.50mm_Vertical",
        {1: "+12V_INT", 2: "SIREN_SW", 3: "+12V_INT", 4: "LIGHT_SW", 5: "+12V_INT", 6: "REDLED_SW"}, "C144397",
        "JST B6B-XH-A(LF)(SN)")
    add("J6", s, "SHAKER_JACK (wire pads, 24-26 AWG)", "Connector_Generic:Conn_01x02",
        "Connector_Wire:SolderWire-0.25sqmm_1x02_P4.2mm_D0.65mm_OD1.7mm", {1: "SHK_JACK", 2: "GND"}, jlcpcb=False,
        mpn="none (wire)")
    for ref, net in (("TP4", "+12V"), ("TP5", "+12V_INT"), ("TP6", "SHK_JACK")):
        TP(ref, s, net)
    for ref, net in (("TP9", "SIREN_IN"), ("TP10", "LIGHT_IN"), ("TP11", "SHAKER_IN"), ("TP12", "REDLED_IN"),
                     ("TP13", "SHK_PG"), ("TP14", "BOOST_EN")):
        TP(ref, s, net, small=True)


# ==================================================================================================================
# Sheet: audio (MAX98357A chip instead of the Adafruit breakout; same settings as the driver board's fixes 1 and 2)
# ==================================================================================================================
def audio():
    s = "audio"
    add("U2", s, "MAX98357AETE+T (I2S class-D amp)", "Audio:MAX98357A",
        "Package_DFN_QFN:TQFN-16-1EP_3x3mm_P0.5mm_EP1.23x1.23mm",
        {1: "I2S_DIN", 2: "AMP_GAIN", 3: "GND", 4: "AMP_SD", 7: "VBAT_PROT", 8: "VBAT_PROT", 9: "SPK_P", 10: "SPK_N",
         11: "GND", 14: "I2S_LRC", 15: "GND", 16: "I2S_BCLK", 17: "GND"}, "C910544", "Analog Devices MAX98357AETE+T")
    C("C3", s, "10uF", "VBAT_PROT", "GND", "0805", "amp bulk")
    C("C4", s, "100nF", "VBAT_PROT", "GND", "0603", "amp")
    R("R13", s, "100k", "AMP_GAIN", "GND", "gain 15 dB")
    R("R15", s, "10k", "AMP_SD", "VBAT_PROT", "SD high = left channel")
    R("R21", s, "100k", "I2S_DIN", "GND", "quiet during reset")
    R("R22", s, "100k", "I2S_BCLK", "GND", "quiet during reset")
    R("R23", s, "100k", "I2S_LRC", "GND", "quiet during reset")
    add("J9", s, "SPEAKER (JST-XH 2p top entry)", "Connector_Generic:Conn_01x02",
        "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", {1: "SPK_P", 2: "SPK_N"}, "C158012",
        "JST B2B-XH-A(LF)(SN)")


# ==================================================================================================================
# Sheet: panel (driver board block 7 + the screen's Qwiic port)
# ==================================================================================================================
def panel():
    s = "panel"
    add("J5", s, "BUTTONS (JST-PH 6p top entry)", "Connector_Generic:Conn_01x06",
        "Connector_JST:JST_PH_B6B-PH-K_1x06_P2.00mm_Vertical",
        {1: "GND", 2: "LED_OK_J", 3: "BTN_OK_J", 4: "BTN_HELP_J", 5: "SIL_J"}, "C131342", "JST B6B-PH-K-S(LF)(SN)")
    R("R16", s, "4.7k", "BTN_OK_J", "BTN_OK")
    R("R17", s, "4.7k", "BTN_HELP_J", "BTN_HELP")
    C("C8", s, "10nF", "BTN_OK_J", "GND")
    C("C9", s, "10nF", "BTN_HELP_J", "GND")
    R("R18", s, "100R", "LED_OK", "LED_OK_J", "green LED")
    C("C10", s, "100nF", "SIL_J", "SIL_C", "0603", "silence coupling")
    R("R19", s, "1M", "SIL_J", "SIL_C", "silence bleed")
    R("R24", s, "1k", "SIL_C", "SIL_IN", "silence series")
    C("C11", s, "10nF", "SIL_J", "GND", "0603", "silence ESD/filter")
    # screen: a Qwiic / STEMMA QT socket (JST-SH 4p: GND, 3V3, SDA, SCL). A battery's JST-PH plug can't enter it.
    add("J7", s, "SCREEN (Qwiic: GND 3V3 SDA SCL)", "Connector_Generic_MountingPin:Conn_01x04_MountingPin",
        "Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal",
        {1: "GND", 2: "3V3", 3: "SCR_SDA", 4: "SCR_SCL", "MP": "GND"}, "C160404", "JST SM04B-SRSS-TB(LF)(SN)")
    R("R45", s, "4.7k", "SCR_SDA", "3V3", "I2C pull-up")
    R("R46", s, "4.7k", "SCR_SCL", "3V3", "I2C pull-up")
    TP("TP15", s, "SIL_IN")


# ==================================================================================================================
# Sheet: modem (SIMCom SIM7080G, the same modem as the LilyGO bench units, so the same AT firmware works)
# Pins: SIM7080G Hardware Design V1.03 pin table, cross-checked with LilyGO's T-SIM7080G-S3 modem sheet.
# ==================================================================================================================
SIM7080G_GND = [8, 13, 19, 21, 27, 30, 31, 33, 36, 37, 45, 63, 66, 67, 69, 70, 71, 72, 73, 74, 75, 76, 77]
SIM7080G_NC = [28, 29, 46, 47, 52, 53, 54, 55, 56]


def sim7080g_symbol():
    left = [("34", "VBAT", "power_in"), ("35", "VBAT", "passive"), None, ("39", "PWRKEY", "input"),
            ("42", "STATUS", "output"), ("41", "NETLIGHT", "output"), ("40", "VDD_EXT", "power_out"), None,
            ("20", "BOOT_CFG", "input"), ("24", "USB_VBUS", "input"), ("25", "USB_DP", "bidirectional"),
            ("26", "USB_DM", "bidirectional"), None, ("38", "ADC", "input"), ("43", "ANT_CONTROL1", "output"),
            ("44", "ANT_CONTROL0", "output"), ("64", "I2C_SDA", "bidirectional"), ("65", "I2C_SCL", "output"),
            ("57", "GPIO1", "bidirectional"), ("58", "GPIO2", "bidirectional"), ("59", "GPIO3", "bidirectional"),
            ("60", "GPIO4", "bidirectional"), ("14", "GPIO5", "bidirectional")]
    right = [("1", "UART1_TXD", "output"), ("2", "UART1_RXD", "input"), ("3", "UART1_RTS", "input"),
             ("4", "UART1_CTS", "output"), ("5", "UART1_DCD", "output"), ("6", "UART1_DTR", "input"),
             ("7", "UART1_RI", "output"), None, ("22", "UART2_TXD", "output"), ("23", "UART2_RXD", "input"),
             ("61", "UART3_TXD", "output"), ("62", "UART3_RXD", "input"), None, ("15", "SIM_DATA", "bidirectional"),
             ("16", "SIM_CLK", "output"), ("17", "SIM_RST", "output"), ("18", "SIM_VDD", "power_out"), None,
             ("32", "RF_ANT", "passive"), ("68", "GNSS_ANT", "passive"), None,
             ("9", "PCM_DIN", "input"), ("10", "PCM_DOUT", "output"), ("11", "PCM_CLK", "output"),
             ("12", "PCM_SYNC", "output"), ("48", "SPI_CS", "output"), ("49", "SPI_MOSI", "output"),
             ("50", "SPI_CLK", "output"), ("51", "SPI_MISO", "input")]
    bottom = [(str(n), "GND", "passive") for n in SIM7080G_GND] + [(str(n), "NC", "no_connect") for n in SIM7080G_NC]
    return symbol("SIM7080G", left, right, footprint=LIB + ":SIMCom_SIM7080G", bottom=bottom,
                  descr="SIMCom SIM7080G LTE-M/NB-IoT module, LCC+LGA 77 pads, 17.6 x 15.7 mm")


def modem():
    s = "modem"
    sym = sim7080g_symbol()
    pins = {34: "MDM_VBAT", 35: "MDM_VBAT", 39: "MDM_PWRKEY", 42: "MDM_STATUS", 41: "MDM_NETLIGHT", 40: "MDM_VDDEXT",
            20: "MDM_BOOTCFG", 24: "MDM_USB_VBUS", 25: "MDM_USB_DP", 26: "MDM_USB_DM",
            1: "MDM_TXD", 2: "MDM_RXD", 6: "MDM_DTR", 7: "MDM_RI", 22: "MDM_LOGTX",
            15: "SIM_DATA_M", 16: "SIM_CLK_M", 17: "SIM_RST_M", 18: "SIM_VDD", 32: "MDM_ANT"}
    for n in SIM7080G_GND:
        pins[n] = "GND"
    add("U8", s, "SIM7080G (LTE-M / NB-IoT modem)", sym, LIB + ":SIMCom_SIM7080G", pins, "C2943992",
        "SIMCom SIM7080G")
    # ---- supply: VSYS -> P-FET switch (off at reset) -> MDM_VBAT. Soft start by Miller feedback: C66 (gate-drain)
    # sets the output slew to about I(R51)/C66 = 47 uA / 10 nF = about 5 V/ms, so charging the ~145 uF on MDM_VBAT
    # draws about 0.7 A for about 0.8 ms. C56 (gate-source) is 10x C66, so a battery plug-in can't kick the gate on
    # (about -0.34 V). On: Vgs = -0.91 x VSYS. Off: R50 x (C56 + C66) = about 50 ms, so a power cycle needs >= 0.3 s off.
    add("Q20", s, "AO3401A (modem supply switch)", "Transistor_FET:AO3401A", FP_SOT23,
        {1: "MDM_SW_G", 2: "VSYS", 3: "MDM_VBAT"}, "C15127", "AOS AO3401A")
    R("R50", s, "470k", "MDM_SW_G", "VSYS", "switch off by default")
    C("C56", s, "100nF", "MDM_SW_G", "VSYS", "0603", "hot-plug hold-off")
    C("C66", s, "10nF", "MDM_SW_G", "MDM_VBAT", "0603", "soft start (Miller)")
    R("R51", s, "47k", "MDM_SW_G", "MDM_SW_D", "soft start")
    NFET("Q21", s, "modem supply on", "MDM_EN_G", "GND", "MDM_SW_D")
    R("R52", s, "100R", "MDM_EN", "MDM_EN_G")
    R("R53", s, "100k", "MDM_EN_G", "GND", "modem off at reset")
    # SIMCom HD V1.03 Fig 6 shows 100 nF + 1 uF + 3 x 100 uF at the VBAT pads, a TVS, traces > 1 mm. Here: one 15 mOhm
    # polymer 100 uF at the pads + 2 x 22 uF ceramic (a reviewer may ask for a second polymer); 33 pF/10 pF are
    # Quectel's RF decoupling practice.
    add("C50", s, "100uF 10V polymer, 15 mOhm (modem bulk)", "Device:C_Polarized",
        "Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D", {1: "MDM_VBAT", 2: "GND"}, "C135491", "AISHI SA11AM101A19R15XXX")
    C("C51", s, "22uF", "MDM_VBAT", "GND", "0805", "VBAT")
    C("C52", s, "22uF", "MDM_VBAT", "GND", "0805", "VBAT")
    C("C49", s, "1uF", "MDM_VBAT", "GND", "0603", "VBAT")
    C("C53", s, "100nF", "MDM_VBAT", "GND", "0603", "VBAT")
    C("C54", s, "33pF", "MDM_VBAT", "GND", "0402", "RF decoupling")
    C("C55", s, "10pF", "MDM_VBAT", "GND", "0402", "RF decoupling")
    add("D4", s, "SMAJ5.0A (modem VBAT TVS)", "Diode:SMAJ5.0A", "Diode_SMD:D_SMA", {1: "MDM_VBAT", 2: "GND"}, "C19077523",
        "SMAJ5.0A (JLCPCB Preferred)")
    add("#FLG10", s, "PWR_FLAG", "power:PWR_FLAG", "", {1: "MDM_VBAT"}, jlcpcb=False)
    TP("TP30", s, "MDM_VBAT")
    # ---- PWRKEY (pulled up inside the module; an N-FET pulls it low: GPIO41 high = key pressed, as on the LilyGO)
    NFET("Q22", s, "PWRKEY", "MDM_PK_G", "GND", "MDM_PWRKEY")
    R("R54", s, "100R", "MDM_PWRKEY_H", "MDM_PK_G")
    R("R55", s, "100k", "MDM_PK_G", "GND")
    C("C65", s, "100nF", "MDM_PWRKEY", "GND", "0603", "PWRKEY filter (LilyGO C36)")
    # ---- 1.8 V <-> 3.3 V for the UART and DTR/RI: TI TXS0108E (Quectel's reference part; SIMCom shows the TXB0108,
    # which JLCPCB doesn't stock). Unused channels 5-8 are left open (internal pull-ups). Firmware: no strong pull-ups.
    add("U7", s, "TXS0108EPWR (1.8 V <-> 3.3 V)", "Logic_LevelTranslator:TXS0108EPW", "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
        {1: "MDM_RXD", 20: "MDM_RXD_H", 3: "MDM_TXD", 18: "MDM_TXD_H", 4: "MDM_DTR", 17: "MDM_DTR_H", 5: "MDM_RI",
         16: "MDM_RI_H", 2: "MDM_VDDEXT", 10: "MDM_VDDEXT", 11: "GND", 19: "3V3"}, "C17206", "TI TXS0108EPWR")
    R("R56", s, "100k", "MDM_TXD_H", "3V3", "ESP32 RX idle high while the modem is off")
    R("R57", s, "100k", "MDM_RI_H", "3V3", "RI idle high while the modem is off")
    C("C57", s, "100nF", "MDM_VDDEXT", "GND", "0603", "VCCA")
    C("C58", s, "100nF", "3V3", "GND", "0603", "VCCB")
    # ---- SIM card (nano-SIM push-push holder); 22R in series and an ESD array next to the holder
    add("J10", s, "Nano-SIM holder", "Connector:SIM_Card_Shielded", "Connector_Card:nanoSIM_GCT_SIM8060-6-0-14-00",
        {1: "SIM_VDD", 2: "SIM_RST", 3: "SIM_CLK", 5: "GND", 7: "SIM_DATA", "SH": "GND"}, "C6296715",
        "GCT SIM8060-6-0-14-00-A")
    R("R58", s, "22R", "SIM_DATA_M", "SIM_DATA")
    R("R59", s, "22R", "SIM_CLK_M", "SIM_CLK")
    R("R60", s, "22R", "SIM_RST_M", "SIM_RST")
    C("C59", s, "100nF", "SIM_VDD", "GND", "0603", "SIM_VDD")
    # no capacitors on SIM_DATA/CLK/RST: SIMCom HD Fig 16 shows them not fitted (the TVS adds 33-45 pF already)
    symbol("SMF05C", [("1", "IO1", "passive"), ("3", "IO2", "passive"), ("4", "IO3", "passive"),
                      ("6", "IO4", "passive"), ("5", "IO5", "passive")], [("2", "GND", "passive")], ref="D",
           footprint="Package_TO_SOT_SMD:SOT-363_SC-70-6", descr="5-line TVS array, common anode on pin 2")
    # SIMCom asks for < 50 pF per line (SIM_CLK edges < 40 ns); the SMF05C the LilyGO uses is 80-130 pF. PESD5V0L5UY:
    # 5 V, 16 pF typical, same SOT-363 pinout as the SMF05C (pin 2 common; check against Nexperia's current datasheet)
    add("U9", s, "PESD5V0L5UY (SIM ESD, 16 pF)", LIB + ":SMF05C", "Package_TO_SOT_SMD:SOT-363_SC-70-6",
        {1: "SIM_DATA", 3: "SIM_CLK", 4: "SIM_RST", 6: "SIM_VDD", 2: "GND"}, "C179747", "Nexperia PESD5V0L5UY,115")
    # ---- LTE antenna: 50-ohm trace -> pi network (0R fitted, shunts left empty for tuning) -> u.FL
    add("R61", s, "0R (antenna match, series)", "Device:R", "Resistor_SMD:R_0402_1005Metric", {1: "MDM_ANT", 2: "MDM_ANT2"},
        "C17168", "UNI-ROYAL 0402WGF0000TCE")
    add("C63", s, "DNP (antenna match, shunt)", "Device:C", FP_C4, {1: "MDM_ANT", 2: "GND"}, jlcpcb=False, dnp=True)
    add("C64", s, "DNP (antenna match, shunt)", "Device:C", FP_C4, {1: "MDM_ANT2", 2: "GND"}, jlcpcb=False, dnp=True)
    add("J11", s, "LTE antenna (u.FL)", "Connector:Conn_Coaxial", "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical",
        {1: "MDM_ANT2", 2: "GND"}, "C88373", "Hirose U.FL-R-SMT-1(10)")
    # ---- service pads: modem USB (SIMCom firmware updates), boot-config, debug log, network light
    # forced USB download: bridge JP1 (BOOT_CFG to VDD_EXT) with solder before PWRKEY; never bridged in normal use
    add("JP1", s, "MODEM BOOT (open; bridge only to force USB download)", "Jumper:SolderJumper_2_Open",
        "Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", {1: "MDM_BOOTCFG", 2: "MDM_VDDEXT"}, jlcpcb=False,
        mpn="none (copper pads)")
    for ref, net in (("TP31", "MDM_USB_VBUS"), ("TP32", "MDM_USB_DP"), ("TP33", "MDM_USB_DM"), ("TP34", "MDM_BOOTCFG"),
                     ("TP35", "MDM_LOGTX"), ("TP36", "MDM_NETLIGHT"), ("TP37", "MDM_VDDEXT"), ("TP38", "MDM_PWRKEY"),
                     ("TP39", "MDM_STATUS")):
        TP(ref, s, net, small=True)


# ==================================================================================================================
# Sheet: lora (Seeed Wio-SX1262: SX1262 + TCXO + RF switch, FCC modular grant; antenna on its own IPEX socket)
# ==================================================================================================================
def lora():
    s = "lora"
    symbol("Wio-SX1262", [("8", "VCC", "power_in"), ("7", "GND", "power_in"), ("10", "GND", "passive"), None,
                          ("1", "RF_SW", "input"), ("9", "ANT", "no_connect")],
           [("6", "NSS", "input"), ("4", "SCK", "input"), ("3", "MOSI", "input"), ("2", "MISO", "output"),
            ("5", "NRST", "input"), ("11", "BUSY", "output"), ("12", "DIO1", "output")],
           footprint=LIB + ":Seeed_Wio-SX1262", descr="Seeed Wio-SX1262 LoRa module (SX1262, 862-930 MHz, 22 dBm)")
    add("U10", s, "Wio-SX1262 (LoRa 915 MHz)", LIB + ":Wio-SX1262", LIB + ":Seeed_Wio-SX1262",
        {8: "3V3", 7: "GND", 10: "GND", 1: "LORA_RFSW", 6: "LORA_NSS", 4: "LORA_SCK", 3: "LORA_MOSI", 2: "LORA_MISO",
         5: "LORA_RST", 11: "LORA_BUSY", 12: "LORA_DIO1"}, "C55348741", "Seeed Wio-SX1262")
    C("C70", s, "10uF", "3V3", "GND", "0805", "LoRa supply")
    C("C71", s, "100nF", "3V3", "GND", "0603", "LoRa supply")
    R("R70", s, "10k", "LORA_NSS", "3V3", "NSS high at reset")
    TP("TP40", s, "LORA_BUSY", small=True)
    TP("TP41", s, "LORA_DIO1", small=True)


# ==================================================================================================================
# Placement: (x, y, rotation) in mm from the board's top-left corner, parts side, x right, y down.
# Zones: ESP32 top-left (antenna over the top edge), LoRa top-middle, modem + u.FL top-right with the SIM below it,
# charger / USB-C / battery input bottom-right, alarm outputs bottom-left, amplifier and panel connectors in between.
# ==================================================================================================================
W, H = 120.0, 60.0
PLACE = {
    # ---- ESP32 (antenna overhangs the top edge: board edge = module's antenna line, 6.75 mm above its centre)
    "U3": (15.0, 6.75, 0), "C41": (3.0, 2.4, 90), "C40": (3.0, 6.6, 90), "R42": (3.0, 10.4, 90), "C42": (3.0, 14.0, 90),
    "TP23": (2.2, 18.0, 0), "SW1": (31.0, 9.0, 0), "SW2": (31.0, 16.5, 0),
    "R37": (7.0, 22.6, 90), "R38": (9.0, 22.6, 90), "R39": (11.0, 22.6, 90),
    # ---- LoRa
    "U10": (52.0, 9.0, 0), "TP40": (44.2, 7.6, 0), "TP41": (42.6, 5.4, 0), "C71": (60.0, 13.2, 90), "C70": (62.0, 13.2, 90),
    "R70": (55.6, 18.2, 0),
    # ---- modem: SIM7080G, RF to the u.FL at the right edge, VBAT caps along the top edge, switch + PWRKEY to its left
    "U8": (100.0, 15.0, 0), "C63": (109.8, 10.56, 270), "R61": (111.4, 10.05, 0), "C64": (113.0, 10.56, 270),
    "J11": (116.3, 10.05, 0),
    # VBAT: the 100 uF polymer sits right above VBAT pads 34/35, the small and RF capacitors beside it, the TVS and a
    # 22 uF to its left on the way in from the switch
    "C50": (101.0, 2.4, 180), "C55": (106.45, 3.2, 0), "C54": (106.45, 4.3, 0), "C53": (107.0, 1.4, 0),
    "C49": (109.4, 2.6, 90), "C52": (111.3, 2.6, 90), "C51": (94.6, 2.6, 90), "D4": (90.0, 2.4, 180),
    "TP30": (82.0, 24.8, 0),
    "TP37": (84.6, 24.6, 0), "TP38": (86.8, 24.6, 0), "TP39": (89.0, 24.6, 0), "TP36": (89.6, 6.6, 0),
    "Q20": (86.4, 8.4, 0), "R50": (82.8, 9.2, 90), "C56": (84.8, 12.0, 0), "R51": (88.2, 12.0, 0), "Q21": (86.4, 15.6, 0),
    "C66": (82.9, 6.3, 0), "R56": (74.4, 26.0, 90), "R57": (76.2, 26.0, 90),
    "R52": (82.6, 15.0, 90), "R53": (82.6, 18.8, 90),
    "Q22": (78.6, 6.4, 0), "R54": (74.4, 5.8, 90), "R55": (77.6, 10.0, 0), "C65": (80.6, 11.6, 90),
    "U7": (76.0, 18.0, 90), "C57": (80.4, 21.6, 90), "C58": (71.0, 15.0, 90),
    "TP31": (112.5, 15.4, 0), "TP32": (114.8, 17.2, 0), "TP33": (112.5, 19.0, 0), "TP35": (114.8, 21.0, 0),
    "TP34": (112.0, 24.2, 0), "JP1": (115.2, 24.4, 0),
    # ---- SIM under the modem: the ESD array and SIM_VDD capacitor in the 2.5 mm row between the modem and the holder,
    # next to the holder's VDD/GND contacts; the 22R resistors beside them
    "J10": (97.4, 35.6, 0), "R58": (97.6, 26.4, 0), "R59": (100.6, 26.4, 0), "R60": (103.6, 26.4, 0),
    "U9": (91.6, 26.4, 0), "C59": (94.6, 26.4, 0),
    # ---- USB-C, charger, 3.3 V (left, next to the ESP32's USB pins)
    "J8": (3.5, 32.0, 270), "U5": (11.6, 32.0, 0), "R30": (11.0, 28.4, 0), "R31": (11.0, 35.6, 0), "D3": (10.2, 41.2, 270),
    "TP20": (15.0, 26.4, 0),
    "U4": (21.0, 33.0, 0), "L1": (26.0, 29.0, 270), "C25": (26.6, 33.6, 90), "C26": (28.6, 33.6, 90), "C27": (26.6, 37.8, 90),
    "C21": (18.4, 28.6, 90), "C23": (20.6, 27.8, 90), "C24": (22.4, 27.0, 90), "C20": (16.0, 31.6, 90),
    "R32": (20.0, 37.8, 90), "R34": (22.0, 37.8, 90), "R35": (24.0, 37.8, 90), "TP25": (18.2, 38.0, 0),
    "LED1": (15.0, 37.4, 0), "R36": (15.0, 39.4, 0), "TP21": (30.6, 26.6, 0),
    "TH1": (27.4, 58.4, 0), "J12": (18.4, 42.4, 0),
    "U6": (36.0, 33.0, 0), "L2": (40.6, 33.0, 270), "C28": (36.6, 29.6, 180), "C29": (36.6, 36.4, 180), "C30": (40.6, 37.6, 0),
    "R40": (32.2, 34.6, 90), "R41": (32.2, 30.8, 90), "R47": (30.4, 34.6, 90), "TP22": (36.0, 40.0, 0),
    "TP26": (30.4, 38.0, 0),
    # ---- panel connectors and their filters
    "J5": (46.0, 27.0, 0), "R18": (46.0, 33.0, 90), "R16": (48.0, 33.0, 90), "R17": (50.0, 33.0, 90),
    "C8": (52.0, 33.0, 90), "C9": (54.0, 33.0, 90), "C11": (56.0, 33.0, 90), "C10": (58.0, 33.0, 90),
    "R19": (60.0, 33.0, 90), "R24": (62.0, 33.0, 90), "TP15": (64.6, 33.0, 0),
    "J7": (65.0, 27.6, 0), "R45": (70.8, 26.0, 90), "R46": (72.6, 26.0, 90),
    # ---- amplifier and speaker
    "U2": (50.0, 40.0, 0), "C3": (50.6, 44.75, 0), "C4": (51.55, 42.9, 0), "R13": (45.0, 40.0, 90), "R15": (45.0, 43.6, 90),
    "R21": (44.0, 36.6, 90), "R22": (46.0, 36.6, 90), "R23": (48.0, 36.2, 90), "J9": (58.0, 40.0, 0),
    # ---- battery in (bottom edge): J1 -> R1 shunt -> Q11 reverse-battery P-FET -> VBAT_PROT
    "J1": (32.0, 53.0, 0), "R1": (40.6, 57.0, 0), "TP1": (37.8, 52.6, 0), "TP2": (43.4, 52.6, 0),
    "Q11": (48.6, 57.0, 180), "R2": (52.6, 54.6, 0), "TP3": (54.6, 51.4, 0), "TP7": (11.0, 57.6, 0),
    # ---- alarm outputs: boost (its module board lies left of its header), switches above J4 on the bottom edge
    "U1": (70.0, 45.6, 0), "C1": (76.1, 46.6, 0), "C2": (72.6, 52.0, 90), "C5": (72.6, 41.2, 90), "F2": (76.6, 41.2, 0),
    "C7": (81.6, 41.0, 90), "D2": (86.2, 40.8, 0),
    "J4": (78.0, 56.0, 0), "Q12": (83.0, 48.8, 0), "Q13": (88.0, 48.8, 0), "Q15": (93.0, 48.8, 0),
    "R3": (82.2, 45.4, 90), "R4": (84.0, 45.4, 90), "R5": (87.2, 45.4, 90), "R6": (89.0, 45.4, 90), "R9": (92.2, 45.4, 90),
    "R10": (94.0, 45.4, 90),
    "Q14": (105.0, 51.6, 0), "R7": (101.4, 49.6, 90), "R8": (101.4, 53.4, 90), "Q16": (110.0, 51.6, 180),
    "R11": (110.0, 47.4, 0), "R12": (105.6, 47.4, 0), "F1": (114.6, 44.4, 90), "D1": (117.6, 51.4, 90),
    "TVS1": (113.4, 57.6, 0), "J6": (102.4, 57.6, 0),
    "R43": (79.0, 37.6, 90), "R44": (77.2, 37.6, 90), "Q17": (74.0, 37.2, 0), "D5": (80.6, 34.6, 0),
    "TP4": (68.0, 41.6, 0), "TP5": (82.6, 37.4, 0), "TP6": (118.2, 46.4, 0), "TP9": (80.2, 51.6, 0),
    "TP10": (85.6, 51.6, 0), "TP11": (99.2, 50.4, 0), "TP12": (90.6, 51.6, 0), "TP13": (113.6, 48.4, 0),
    "TP14": (73.4, 57.8, 0),
    "H1": (3.2, 56.8, 0), "H2": (38.0, 3.0, 0), "H3": (116.8, 3.2, 0), "H4": (97.4, 57.0, 0),
    "FID1": (60.4, 2.0, 0), "FID2": (2.0, 44.6, 0), "FID3": (118.4, 30.0, 0),
}


def place():
    for c in COMPONENTS:
        if c["ref"] in PLACE:
            c["x"], c["y"], c["rot"] = PLACE[c["ref"]]
        elif c["footprint"]:
            print("not placed:", c["ref"])


# ==================================================================================================================
# Board-level layout data for build.py: planes, keep-outs, RF traces, track widths, silkscreen
# ==================================================================================================================
# 4 layers (JLCPCB JLC04161H-7628, 1.6 mm): F.Cu parts + signals + RF; In1.Cu solid GND; In2.Cu power regions
# (3V3 everywhere else; VSYS from the charger past the 3.3 V converter to the modem switch; VBAT_PROT along the bottom);
# B.Cu signals + GND pour.
IN2_VBAT = (28.0, 44.6, 101.0, H - 0.3)
IN2_VSYS = [(24.0, 26.2), (37.4, 26.2), (37.4, 20.4), (81.0, 20.4), (81.0, 7.4), (89.4, 7.4), (89.4, 23.2),
            (40.6, 23.2), (40.6, 31.6), (24.0, 31.6)]
ZONES = [
    {"net": "GND", "layer": "In1.Cu", "priority": 0},
    {"net": "3V3", "layer": "In2.Cu", "priority": 0, "pts": [(0.3, 0.3), (W - 0.3, 0.3), (W - 0.3, H - 0.3),
                                                              (101.6, H - 0.3), (101.6, 44.0), (27.4, 44.0),
                                                              (27.4, H - 0.3), (0.3, H - 0.3)], "holes": [IN2_VSYS]},
    {"net": "VBAT_PROT", "layer": "In2.Cu", "priority": 2, "box": IN2_VBAT},
    {"net": "VSYS", "layer": "In2.Cu", "priority": 2, "pts": IN2_VSYS},
    {"net": "GND", "layer": "F.Cu", "priority": 0, "solid": "tht_thermal"},
    {"net": "GND", "layer": "B.Cu", "priority": 0, "solid": "tht_thermal"},
]
# RF: 50-ohm grounded coplanar waveguide on F.Cu over In1 GND (JLC04161H-7628: 0.21 mm prepreg, er 4.4):
# 0.38 mm track with 0.20 mm gaps = 49.7 ohm (my calculation, Wadell's CPWG formula); fence of GND vias each side.
RF = [
    {"net": "MDM_ANT", "pts": [(107.85, 10.05), (110.89, 10.05)], "w": 0.38, "gap": 0.2, "fence": 1.0,
     "fence_from": 1.3, "fence_skip": [(109.8, 11.04)]},
    {"net": "MDM_ANT2", "pts": [(111.91, 10.05), (114.78, 10.05)], "w": 0.38, "gap": 0.2, "fence": 1.0,
     "fence_skip": [(113.0, 11.04)]},
]
KEEPOUTS = [
    # SIMCom's "forbidden area" under the modem next to the antenna pad (HD V1.03 fig 5): no copper on the top layer
    {"name": "SIM7080G forbidden area", "pts": [(104.7, 7.3), (106.9, 7.3), (106.9, 12.6), (104.7, 12.6)],
     "layers": ["F.Cu"], "pads": False},
    # no top-layer tracks inside the modem's ring of edge pads (its underside is bare pads + mask)
    {"name": "under SIM7080G", "pts": [(93.0, 8.1), (107.0, 8.1), (107.0, 21.9), (93.0, 21.9)], "layers": ["F.Cu"],
     "pads": False, "vias": False, "fills": False},
    # keep tracks away from the ESP32 antenna's base (Espressif: UART/USB traces far from the antenna, ground copper
    # and stitching next to it): no tracks under the module's antenna end, nor along the top edge right of it
    # (the flags say what is NOT allowed: tracks only here; ground pour and stitching vias stay)
    {"name": "ESP32 antenna end", "pts": [(7.5, 0.0), (22.5, 0.0), (22.5, 4.0), (7.5, 4.0)], "layers": ["F.Cu", "B.Cu"],
     "tracks": True, "vias": False, "pads": False, "fills": False},
    {"name": "top edge by the antenna", "pts": [(26.0, 0.0), (44.0, 0.0), (44.0, 4.0), (26.0, 4.0)],
     "layers": ["F.Cu", "B.Cu"], "tracks": True, "vias": False, "pads": False, "fills": False},
]


def circle(x, y, r, n=16):
    import math
    return [(round(x + r * math.cos(2 * math.pi * k / n), 3), round(y + r * math.sin(2 * math.pi * k / n), 3))
            for k in range(n)]


# no tracks or vias under the mounting screws' heads (an M2.5 head is about 4.5-5 mm across)
KEEPOUTS += [{"name": "screw head %s" % h, "pts": circle(PLACE[h][0], PLACE[h][1], 3.0), "layers": ["F.Cu", "B.Cu"],
              "tracks": True, "vias": True, "pads": False, "fills": False} for h in ("H1", "H2", "H3", "H4")]
ROUTE = {
    "pitch": 0.2, "clearance": 0.2, "edge_clear": 0.5, "signal_w": 0.2, "stub_w": 0.4,
    "escapes": ["U4", "U2", "U6", "U9"], "escape_len": 0.6, "escape_w": 0.25,
    "escape_long": {"U4": ["1", "13", "14", "15", "16", "19", "20", "23", "17", "18"], "U2": ["7", "8", "9", "10"],
                    "U6": ["6", "7", "9", "10"]},
    "escape_long_len": 1.6,
    "plane_nets": {"GND": None, "3V3": {"forbid": [IN2_VBAT]}, "VBAT_PROT": {"inside": IN2_VBAT}},
    "big_pad_vias": {"Q11.1": 2, "Q11.2": 1, "C1.1": 2, "U4.13": 1, "U4.15": 1},
    "wide": [
        ["VBAT_IN", 2.0, None], ["VBAT_SH", 2.0, ["R1.2", "Q11.5"]],
        ["MDM_VBAT", 1.0, None], ["VSYS", 1.0, None], ["+12V", 1.0, None], ["+12V_INT", 0.6, None], ["CHG_SW", 0.6, None],
        ["VBUS", 0.6, None], ["CHG_PMID", 0.6, None], ["BB_L1", 0.5, None], ["BB_L2", 0.5, None],
        ["SHK_OUT", 0.6, None], ["SHK_JACK", 0.6, None], ["SIREN_SW", 0.5, None], ["LIGHT_SW", 0.5, None],
        ["REDLED_SW", 0.5, None], ["SPK_P", 0.5, None], ["SPK_N", 0.5, None],
    ],
    "plane_w": {"3V3": 0.4, "VBAT_PROT": 1.0},
    "stitch": 3.0,
    # Freerouting net classes (track width mm); every other net routes at 0.2 mm with 0.18 mm clearance
    "classes": {
        "w10": {"width": 1.0, "clearance": 0.2, "nets": ["MDM_VBAT"]},
        "w08": {"width": 0.8, "clearance": 0.2, "nets": ["VSYS", "+12V", "VBAT_PROT"]},
        "w05": {"width": 0.5, "clearance": 0.2, "nets": ["CHG_SW", "VBUS", "CHG_PMID", "SHK_OUT", "SHK_JACK", "SIREN_SW",
                                                         "LIGHT_SW", "REDLED_SW", "SPK_P", "SPK_N", "+12V_INT"]},
        "w04": {"width": 0.4, "clearance": 0.18, "nets": ["BB_L1", "BB_L2", "3V3"]},
    },
    "default_clearance": 0.18,
    # the only vias allowed in pasted pads: the hand-placed ground vias under the modem and in the amplifier's EP
    "via_in_pad_ok": [["U8", "*"], ["U2", "*"]],
}
SILK = []  # fixed texts (x, y, size, text, justify); the labels below are placed by build.py
# Silkscreen labels: names on top beside each connector (as on the reviewed driver board: BATTERY ONLY with + and -,
# BUTTONS-NOT BATT, SHAKER), pin legends on the bottom. build.py moves a label to the nearest free spot if needed.
LABELS = [
    {"text": "BATTERY ONLY", "x": 33.0, "y": 48.0},
    {"text": "+", "x": 32.0, "y": 50.1, "search": False},
    {"text": "-", "x": 34.0, "y": 50.1, "search": False},
    {"text": "BUTTONS-NOT BATT", "x": 50.5, "y": 23.9},
    {"text": "SPEAKER", "x": 59.25, "y": 36.0},
    {"text": "SCREEN", "x": 65.0, "y": 23.4},
    {"text": "+", "x": 103.0, "y": 55.2, "search": False},
    {"text": "SHAKER", "x": 105.8, "y": 54.4},
    {"text": "PACK NTC", "x": 19.0, "y": 44.7},
    {"text": "12V", "x": 73.2, "y": 55.2},
    {"text": "BOOT", "x": 115.2, "y": 26.2},
    {"side": "B", "text": "J1 BATTERY: 1 + 2 -", "x": 33.0, "y": 48.6},
    {"side": "B", "text": "J5 BUTTONS: 1 GND 2 GREEN LED+", "x": 51.0, "y": 21.4},
    {"side": "B", "text": "3 OK 4 HELP 5 SILENCE", "x": 51.0, "y": 23.4},
    {"side": "B", "text": "J4 12V LOADS: 1 SIREN+ 2 SIREN-", "x": 88.0, "y": 50.6},
    {"side": "B", "text": "3 LIGHT+ 4 LIGHT- 5 RED+ 6 RED-", "x": 88.0, "y": 52.6},
    {"side": "B", "text": "J9 SPEAKER: 1 + 2 -", "x": 59.0, "y": 35.6},
    {"side": "B", "text": "J6 SHAKER: 1+ 2GND", "x": 110.0, "y": 53.0},
    {"side": "B", "text": "J12 PACK NTC 10k 103AT", "x": 19.0, "y": 45.4},
    {"side": "B", "text": "J7 SCREEN (Qwiic)", "x": 66.0, "y": 32.5},
    {"side": "B", "text": "JP1 MODEM BOOT: bridge only for USB download", "x": 92.0, "y": 31.0},
    {"side": "B", "text": "Help-First beacon full board r1", "x": 40.0, "y": 12.0},
]
TP_FIRST = ["TP1", "TP2", "TP3", "TP22", "TP30", "TP21", "TP20", "TP4", "TP5", "TP7"]   # bring-up pads get room first


# ==================================================================================================================
# Hand-placed copper (locked before the autorouter runs): the battery path, the shunt's Kelvin sense traces, the
# reverse-battery FET's source comb, short power exits from the 0.5 mm-pitch power chips, and ground vias under the
# modem's centre pads. Coordinates come from each part's placement, so moving a part moves its copper.
# ==================================================================================================================
def at(ref, lx, ly):
    x, y, r = PLACE[ref]
    rx, ry = {0: (lx, ly), 90: (ly, -lx), 180: (-lx, -ly), 270: (-ly, lx)}[r % 360]
    return (round(x + rx, 3), round(y + ry, 3))


def hand_copper():
    T, V = [], []

    def t(net, pts, w, layer="F.Cu"):
        T.append({"net": net, "pts": [tuple(p) for p in pts], "w": w, "layer": layer})

    def v(net, xy, d=0.6, drill=0.3):
        V.append({"net": net, "x": xy[0], "y": xy[1], "d": d, "drill": drill})
    # ---- battery: J1 pad 1 -> R1 (2 mm), R1 -> Q11 drain (2 mm); Kelvin sense from R1's inner pad edges to TP1/TP2
    j1, r1a, r1b = at("J1", 0, 0), at("R1", -2.96, 0), at("R1", 2.96, 0)
    t("VBAT_IN", [j1, (j1[0], r1a[1]), r1a], 2.0)
    t("VBAT_SH", [r1b, at("Q11", 0.56, 0)], 2.0)
    tp1, tp2 = at("TP1", 0, 0), at("TP2", 0, 0)
    t("VBAT_IN", [(r1a[0] + 0.52, r1a[1]), (r1a[0] + 1.12, r1a[1]), (r1a[0] + 1.12, tp1[1] + 1.0), tp1], 0.25)
    t("VBAT_SH", [(r1b[0] - 0.52, r1b[1]), (r1b[0] - 1.12, r1b[1]), (r1b[0] - 1.12, tp2[1] + 1.0), tp2], 0.25)
    # ---- Q11 source pins 1-3 joined by a comb outside the package, then a wide stub with vias to the In2 VBAT plane
    s1, s2, s3 = at("Q11", -1.44, -0.99), at("Q11", -1.44, -0.33), at("Q11", -1.44, 0.33)
    bx = s1[0] + 0.96
    ys = sorted(p[1] for p in (s1, s2, s3))
    t("VBAT_PROT", [(bx, ys[0]), (bx, ys[2])], 0.45)
    for p in (s1, s2, s3):
        t("VBAT_PROT", [p, (bx, p[1])], 0.4)
    # a 1.8 mm stub east of the comb carrying six vias to the In2 VBAT_PROT region (all pack current: boost input up to
    # about 3.5 A, amplifier, VSYS loads)
    t("VBAT_PROT", [(bx, ys[1]), (bx + 4.4, ys[1])], 1.8)
    for k in range(3):
        for dy in (-0.45, 0.45):
            v("VBAT_PROT", (round(bx + 1.2 + 1.1 * k, 3), round(ys[1] + dy, 3)))
    # ---- U4 BQ25895 (WQFN-24, 0.5 mm pitch): paired power pins leave as one wider stub
    t("CHG_SW", [at("U4", 0.75, -1.96), at("U4", 1.25, -1.96)], 0.25)      # SW 19 + 20 joined on their pads
    t("CHG_PMID", [at("U4", -0.75, -1.96), at("U4", -0.75, -2.8)], 0.3)    # PMID 23
    t("VSYS", [at("U4", 1.96, 0.0), at("U4", 3.4, 0.0)], 0.5)              # SYS 15 + 16
    t("VBAT_PROT", [at("U4", 1.96, 1.0), at("U4", 3.4, 1.0)], 0.5)         # BAT 13 + 14
    # BAT capacitor C27 -> the In2 VBAT_PROT region: 1.2 mm with three vias (charge current and, on battery, all of VSYS)
    c27 = at("C27", -0.95, 0)
    t("VBAT_PROT", [c27, (c27[0], c27[1] + 0.85), (29.4, c27[1] + 3.65), (29.4, 47.3)], 1.2)
    for y in (45.3, 46.3, 47.3):
        v("VBAT_PROT", (29.4, y))
    t("GND", [at("U4", 1.96, -1.0), at("U4", 2.8, -1.0)], 0.5)             # PGND 17 + 18
    v("GND", at("U4", 3.2, -1.0))
    t("VBUS", [at("U4", -1.96, -1.25), at("U4", -3.4, -1.25)], 0.3)        # VBUS 1
    # ---- U6 TPS63802 (DLA, 0.5 mm pitch): VIN+EN tied above the package, MODE/AGND/GND joined under it, a small
    # via in the inner end of the GND pad, and the two switch pins out to the inductor
    vin, en = at("U6", 0.75, -1.0), at("U6", -0.9, -1.0)
    c28 = at("C28", -0.95, 0)
    t("VSYS", [vin, (vin[0], vin[1] - 0.8)], 0.3)
    t("VSYS", [en, (en[0], en[1] - 0.8)], 0.3)
    t("VSYS", [(en[0], en[1] - 0.8), (c28[0], en[1] - 0.8), c28], 0.4)
    t("GND", [at("U6", -0.9, -0.5), at("U6", -1.55, -0.5), at("U6", -1.55, 0.0), at("U6", -0.9, 0.0)], 0.2)
    t("GND", [at("U6", -0.9, 0.0), at("U6", 0.0, 0.0)], 0.25)
    # ground: pin 8 joins AGND/MODE (above); that corner joins the input capacitor's ground pad, with two vias beside
    # it (no via in the 0.25 mm pad)
    c28g = at("C28", 0.95, 0)
    corner = at("U6", -1.55, -0.5)
    t("GND", [c28g, (corner[0], c28g[1]), corner], 0.3)
    v("GND", (corner[0], round(c28g[1] + 0.8, 3)))
    v("GND", (round(corner[0] - 0.8, 3), c28g[1]))
    l2a, l2b = at("L2", -1.07, 0), at("L2", 1.07, 0)
    t("BB_L1", [at("U6", 0.75, -0.5), at("U6", 2.2, -0.5), (at("U6", 2.8, 0)[0], l2a[1]), l2a], 0.3)
    t("BB_L2", [at("U6", 0.75, 0.5), at("U6", 2.2, 0.5), (at("U6", 2.8, 0)[0], l2b[1]), l2b], 0.3)
    c29 = at("C29", -0.95, 0)
    t("3V3", [at("U6", 0.75, 1.0), at("U6", 1.3, 1.55), (c29[0], at("U6", 0, 1.8)[1]), c29], 0.4)
    # ---- U2 MAX98357A (TQFN-16): VDD 7+8 as one stub, the outputs out to the right, GND pins joined to the EP via
    c4 = at("C4", -0.775, 0)
    t("VBAT_PROT", [at("U2", 0.5, 1.44), (at("U2", 0.5, 0)[0], c4[1]), c4], 0.5)   # VDD -> 100 nF right at the pins
    # speaker: both outputs as a 0.5 mm pair to J9 (pins 9/10 are 0.5 mm apart, so 0.25 mm at the pins)
    o_p, o_n = at("U2", 1.44, 0.75), at("U2", 1.44, 0.25)
    j9a, j9b = at("J9", 0, 0), at("J9", 2.5, 0)
    # 0.25 mm out of the pins and apart (45 degrees), then 0.5 mm
    p1, n1 = (o_p[0] + 1.26, o_p[1] + 0.7), (o_n[0] + 1.26, o_n[1] - 0.7)
    t("SPK_P", [o_p, (o_p[0] + 0.56, o_p[1]), p1], 0.25)
    t("SPK_N", [o_n, (o_n[0] + 0.56, o_n[1]), n1], 0.25)
    t("SPK_P", [p1, (j9a[0] - 0.8, p1[1]), j9a], 0.5)
    t("SPK_N", [n1, (n1[0] + 1.0, j9a[1] - 1.6), (j9b[0] - 0.9, j9a[1] - 1.6), (j9b[0], j9a[1] - 0.7), j9b], 0.5)
    t("GND", [at("U2", -1.44, 0.25), at("U2", -0.4, 0.25)], 0.25)
    t("GND", [at("U2", 1.44, -0.25), at("U2", 0.4, -0.25)], 0.25)
    t("GND", [at("U2", -0.25, -1.44), at("U2", -0.25, -0.4)], 0.25)
    v("GND", at("U2", 0, 0))
    # ---- SIM7080G VBAT: pads 34 + 35 joined and taken straight up into the 100 uF polymer's + pad
    p35, p34, c50 = at("U8", 3.3, -8.8), at("U8", 4.4, -8.8), at("C50", -3.175, 0)
    t("MDM_VBAT", [p35, (p35[0], p35[1] - 1.2), (p34[0], p34[1] - 1.2), p34], 0.6)
    t("MDM_VBAT", [((p35[0] + p34[0]) / 2, p35[1] - 1.2), ((p35[0] + p34[0]) / 2, c50[1])], 1.0)
    # ---- SIM7080G: one ground via in each centre pad and in the inner ground pads (via-in-pad; see DESIGN.md)
    for (lx, ly) in ((-2.9, -3.4), (-2.9, 0), (-2.9, 3.4), (0, 3.4), (2.9, 3.4), (2.9, 0), (2.9, -3.4), (0, -3.4), (0, 0),
                     (-5.35, -2.1), (2.8, -6.3), (-1.4, -6.3), (-2.8, -6.3)):
        v("GND", at("U8", lx, ly))
    return T, V


EDGE_KEEP = 0.45


def main():
    power()
    mcu()
    alarm()
    audio()
    panel()
    modem()
    lora()
    place()
    global TRACKS, VIAS
    TRACKS, VIAS = hand_copper()
    design = {
        "about": "Help-First beacon full board, spin 1 (generated by circuit.py). Coordinates in mm from the board's "
                 "top-left corner (x right, y down, parts side).",
        "title": "Help-First beacon full board r1",
        "board": {"w": W, "h": H, "thickness": 1.6, "layers": 4, "outline": [(0, 0), (W, 0), (W, H), (0, H)]},
        "rules": {"clearance": 0.15, "track": 0.15, "via_d": 0.6, "via_drill": 0.3},
        "zones": ZONES, "rf": RF, "keepouts": KEEPOUTS + [
            {"name": "edge %d" % k, "pts": pts, "pads": False, "fills": False} for k, pts in enumerate((
                [(0, 0), (W, 0), (W, EDGE_KEEP), (0, EDGE_KEEP)], [(0, H - EDGE_KEEP), (W, H - EDGE_KEEP), (W, H), (0, H)],
                [(0, 0), (EDGE_KEEP, 0), (EDGE_KEEP, H), (0, H)], [(W - EDGE_KEEP, 0), (W, 0), (W, H), (W - EDGE_KEEP, H)]))],
        "route": ROUTE, "silk": SILK, "labels": LABELS, "tp_first": TP_FIRST, "tracks": TRACKS, "vias": VIAS,
        "sheets": SHEETS, "symbols": SYMBOLS, "components": COMPONENTS, "notes": NOTES,
    }
    with open(os.path.join(HERE, "design.json"), "w") as f:
        json.dump(design, f, indent=1)
    print("design.json: %d parts" % len(COMPONENTS))


if __name__ == "__main__":
    main()
