"""The sensor board's circuit and layout: every part, what each pin connects to, and where it sits.

This is the source of truth. build.py turns it into the KiCad project, routes it, checks it and writes the factory files.
Coordinates: mm from the board's top-left corner, x right, y down, parts side up. USB is at the bottom, the WiFi antenna at
the top, the way the board stands in the outdoor housing. Rotation in degrees counter-clockwise, as KiCad shows it.
"""

NAME = "sensor-board"
TITLE = "Air sensor board r1 (ESP32-C3 + SHT40 + PMS5003 socket)"
W, H = 31.0, 58.0

# Outline: a plain rectangle with one 1 mm wide milled slot that starts at the bottom edge and wraps around the temperature
# sensor, leaving it on a small island. The island only joins the board at its lower right, by a 4 mm neck.
OUTLINE = [(0, 0), (W, 0), (W, H), (20.0, H),
           (20.0, 48.5), (26.5, 48.5), (26.5, 53.5), (27.5, 53.5), (27.5, 47.5), (19.0, 47.5), (19.0, H), (0, H)]

R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
PARTS = []


def add(ref, value, symbol, footprint, pins, x=0, y=0, rot=0, lcsc="", mpn="", why="", side="F"):
    PARTS.append(dict(ref=ref, value=value, symbol=symbol, footprint=footprint, x=x, y=y, rot=rot, lcsc=lcsc, mpn=mpn,
                      why=why, side=side, pins={str(k): v for k, v in pins.items()}, jlcpcb=bool(lcsc)))


def res(ref, value, a, b, x, y, rot, why):
    lcsc, mpn = {"5.1k": ("C25905", "0402WGF5101TCE"), "10k": ("C25744", "0402WGF1002TCE"),
                 "4.7k": ("C25900", "0402WGF4701TCE"), "100R": ("C25076", "0402WGF1000TCE")}[value]
    add(ref, value, "Device:R", R0402, {1: a, 2: b}, x, y, rot, lcsc, mpn, why)


def cap(ref, value, a, x, y, rot, why):
    fp, lcsc, mpn = {"10uF": (C0603, "C96446", "CL10A106MA8NRNC"), "1uF": (C0402, "C52923", "CL05A105KA5NQNC"),
                     "100nF": (C0402, "C307331", "CL05B104KB54PNC")}[value]
    add(ref, value, "Device:C", fp, {1: a, 2: "GND"}, x, y, rot, lcsc, mpn, why)


# ---- USB-C in, protection, 3.3 V ------------------------------------------------------------------------------------
add("J2", "USB-C", "Connector:USB_C_Receptacle_USB2.0_16P", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND", "A4": "VBUS", "A9": "VBUS", "B4": "VBUS",
     "B9": "VBUS", "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN"},
    11.5, 54.85, 0, "C165948", "HRO TYPE-C-31-M-12",
    "Power and setup. 4 mm left of centre, so the plug clears the housing's board seat and leaves room for the temperature island")
res("R1", "5.1k", "CC1", "GND", 8.0, 47.6, 90, "Tells a USB-C charger to switch on its 5 V")
res("R2", "5.1k", "CC2", "GND", 15.4, 47.6, 90, "Same, for the plug the other way up")
add("U4", "USBLC6-2SC6", "Power_Protection:USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
    {1: "USB_DN", 6: "USB_DN", 3: "USB_DP", 4: "USB_DP", 2: "GND", 5: "VBUS"}, 11.5, 46.6, 90, "C7519", "ST USBLC6-2SC6",
    "Static protection on the USB data wires")
add("F1", "0.75A PTC", "Device:Polyfuse", "Fuse:Fuse_1206_3216Metric", {1: "VBUS", 2: "+5V"}, 4.6, 46.6, 90, "C409806",
    "JK-nSMD075-16", "Resettable fuse: a short on the board or the sensor cable can't overheat")
add("D1", "SMF5.0A", "Device:D_Zener", "Diode_SMD:D_SOD-123F", {1: "+5V", 2: "GND"}, 5.4, 42.6, 0, "C19077497", "SMF5.0A",
    "Clamps spikes on the 5 V line")
add("U3", "TLV75733PDBV", "Regulator_Linear:TLV75733PDBV", "Package_TO_SOT_SMD:SOT-23-5",
    {1: "+5V", 2: "GND", 3: "+5V", 5: "+3V3"}, 15.5, 25.6, 0, "C485517", "TI TLV75733PDBVR",
    "5 V to 3.3 V, 1 A. Kept in the upper half, away from the temperature sensor")
cap("C1", "10uF", "+5V", 12.0, 25.6, 90, "Regulator input")
cap("C2", "10uF", "+3V3", 19.0, 25.6, 90, "Regulator output")

# ---- WiFi module ------------------------------------------------------------------------------------------------------
add("U1", "ESP32-C3-WROOM-02-N4", "RF_Module:ESP32-C3-WROOM-02", "RF_Module:ESP32-C3-WROOM-02",
    {1: "+3V3", 2: "EN", 3: "SDA", 4: "SCL", 5: "LED", 7: "IO8", 8: "SETUP", 9: "GND", 19: "GND", 10: "PMS_TXD",
     11: "RXD0", 12: "TXD0", 13: "USB_DN", 14: "USB_DP", 15: "PMS_RXD", 16: "IO2", 17: "PMS_SET", 18: "PMS_RST"},
    15.5, 13.15, 0, "C2934560", "Espressif ESP32-C3-WROOM-02-N4",
    "WiFi + processor + USB in one FCC-approved module (2AC7Z-ESPC3WROOM). Antenna flush with the top edge")
cap("C3", "10uF", "+3V3", 3.0, 8.4, 270, "Module supply")
cap("C4", "100nF", "+3V3", 4.6, 8.4, 270, "Module supply")
res("R3", "10k", "+3V3", "EN", 3.0, 11.2, 0, "Holds the module on")
cap("C5", "1uF", "EN", 3.0, 12.8, 0, "Clean start: holds reset until 3.3 V is steady")
res("R4", "10k", "+3V3", "IO8", 3.0, 16.1, 0, "Start-up setting pin, must be high")
res("R6", "10k", "+3V3", "SETUP", 3.0, 18.4, 0, "Button pull-up (and start-up setting pin)")
res("R5", "10k", "+3V3", "IO2", 28.0, 10.1, 180, "Start-up setting pin, must be high")

# ---- Button and light -------------------------------------------------------------------------------------------------
add("SW1", "SETUP", "Switch:SW_Push", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", {1: "SETUP", 2: "GND"}, 6.0, 28.6, 0,
    "C318884", "XKB TS-1187A-B-A-B", "Hold 5 s while running = set up again. Held while plugging in = USB recovery mode")
add("D2", "BLUE", "Device:LED", "LED_SMD:LED_0603_1608Metric", {1: "LED", 2: "LED_A"}, 5.2, 36.0, 0, "C2288", "KT-0603B",
    "Status light, on when the pin is low (same as today's board)")
res("R9", "100R", "+3V3", "LED_A", 8.6, 36.0, 180, "Light current, about 2-4 mA")

# ---- Dust sensor socket -----------------------------------------------------------------------------------------------
# PIN ORDER: Plantower's pin 1 (5 V) is Molex circuit EIGHT. Looking into the sensor's own socket, Plantower's drawing puts
# pin 1 on the right; Molex numbers circuit 1 on the left, and the supplied cable is wired straight through (1:1).
add("J1", "PMS5003 / PMS5003T", "Connector_Generic_MountingPin:Conn_01x08_MountingPin",
    "Connector_Molex:Molex_PicoBlade_53261-0871_1x08-1MP_P1.25mm_Horizontal",
    {8: "+5V", 7: "GND", 6: "SET_J", 5: "RXD_J", 4: "TXD_J", 3: "RST_J", "MP": "GND"}, 28.2, 30.0, 90, "C293349",
    "Molex 53261-0871", "Takes the cable that comes with the dust sensor. Opening on the right edge. Circuits 1 and 2 stay empty")
cap("C6", "10uF", "+5V", 23.0, 23.0, 0, "Dust sensor fan supply")
cap("C7", "100nF", "+5V", 23.0, 24.7, 0, "Dust sensor supply")
res("R10", "100R", "PMS_SET", "SET_J", 22.4, 28.1, 0, "Protects the pin on the sensor cable")
res("R11", "100R", "PMS_RXD", "RXD_J", 22.4, 29.4, 0, "Same")
res("R12", "100R", "PMS_TXD", "TXD_J", 22.4, 30.7, 0, "Same")
res("R13", "100R", "PMS_RST", "RST_J", 22.4, 32.0, 0, "Same")
res("R14", "10k", "+3V3", "SET_J", 22.4, 26.6, 0, "Plantower's circuit: SET high = running")
res("R15", "10k", "+3V3", "RST_J", 22.4, 33.5, 0, "Plantower's circuit: RESET high = running")

# ---- Temperature and humidity sensor, on its island ---------------------------------------------------------------------
add("U2", "SHT40-AD1B", "Sensor_Humidity:SHT4x",
    "Sensor_Humidity:Sensirion_DFN-4_1.5x1.5mm_P0.8mm_SHT4x_NoCentralPad", {1: "SDA", 2: "SCL", 3: "+3V3", 4: "GND"},
    23.0, 52.0, 0, "C2848306", "Sensirion SHT40-AD1B-R3",
    "Lowest and coolest spot, 35 mm below the WiFi module, behind the slot. Centre pad left unsoldered, as Sensirion asks")
cap("C8", "100nF", "+3V3", 25.4, 52.0, 90, "SHT40 supply")
res("R7", "4.7k", "+3V3", "SDA", 28.7, 43.4, 270, "I2C pull-up")
res("R8", "4.7k", "+3V3", "SCL", 27.4, 43.4, 270, "I2C pull-up")

# ---- Test pads on the back (no parts) -----------------------------------------------------------------------------------
for i, (net, x, y) in enumerate((("+5V", 6, 33), ("+3V3", 10, 33), ("GND", 14, 33), ("TXD0", 18, 33), ("RXD0", 6, 38),
                                 ("EN", 10, 38), ("SETUP", 14, 38)), 1):
    add("TP%d" % i, net, "Connector:TestPoint", "TestPoint:TestPoint_Pad_D1.5mm", {1: net}, x, y, 0, side="B")
for i, net in enumerate(("VBUS", "+5V", "GND"), 1):
    add("#FLG%d" % i, "PWR_FLAG", "power:PWR_FLAG", "", {1: net})

# ---- Hand-drawn copper: the only four tracks allowed onto the island, thin (0.15 mm) so they carry little heat ------------
ISLAND_TOP = 45.0        # they fan out above the neck, so the router has room to pick each one up
ISLAND_TRACKS = {
    "+3V3": [[(23.7, 52.4), (25.4, 52.48)], [(25.4, 52.48), (25.4, 55.2), (28.4, 55.2), (28.4, 47.6), (26.0, 45.2), (26.0, ISLAND_TOP)]],
    "SCL": [[(22.3, 52.4), (22.1, 52.4), (22.1, 55.7), (28.9, 55.7), (28.9, 47.6), (27.4, 46.1), (27.4, ISLAND_TOP)]],
    "SDA": [[(22.3, 51.6), (21.7, 51.6), (21.7, 56.2), (29.4, 56.2), (29.4, 47.6), (28.7, 46.9), (28.7, ISLAND_TOP)]],
    "GND": [[(23.7, 51.6), (25.4, 51.52)], [(25.4, 51.52), (25.4, 50.4), (21.25, 50.4), (21.25, 56.7), (29.9, 56.7),
                                          (29.9, ISLAND_TOP)]],
}
ISLAND_W = 0.15
# ground pour: everything except the antenna end, the island and the strip beside it
POUR = [(0.3, 7.0), (30.7, 7.0), (30.7, 46.9), (18.5, 46.9), (18.5, 57.7), (0.3, 57.7)]
ANTENNA = (0.0, 0.0, W, 6.3)            # no copper here, full board width
ISLAND_ZONE = (19.0, 47.2, W, H)        # nothing but the four hand-drawn tracks

# JLCPCB's own footprints for these parts have a different zero angle or centre than KiCad's: (x, y in the footprint, turn).
# From the pad positions in EasyEDA's footprints for C485517, C7519, C293349 and C165948 (read 2026-12-23).
JLC_PLACEMENT = {"U3": (0, 0, -90), "U4": (0, 0, -90), "J1": (0, -0.95, 0), "J2": (0, -1.42, 0)}

TOOLING_HOLES = [(29.6, 7.4), (1.7, 56.3)]      # far apart, clear of tracks and the antenna; choose "Added by Customer" at JLCPCB

CLASSES = {"power": (["+5V", "VBUS"], 0.6, 0.2), "rail": (["+3V3"], 0.4, 0.2)}
SIGNAL_W, CLEAR = 0.2, 0.2

LABELS = [  # (text, x, y, size, side, angle)
    ("DUST SENSOR", 20.6, 39.6, 1.0, "F", 0), ("SETUP", 6.0, 24.0, 1.0, "F", 0), ("USB-C", 14.6, 43.2, 1.0, "F", 0),
    ("AIR SENSOR r1", 15.5, 27.5, 1.5, "B", 0), ("Not a smoke alarm", 15.5, 44.0, 1.0, "B", 0),
    ("Contains FCC ID:", 15.5, 22.4, 1.0, "B", 0), ("2AC7Z-ESPC3WROOM", 15.5, 24.2, 1.0, "B", 0),
    ("5V", 6, 35.0, 1.0, "B", 0), ("3V3", 10, 35.0, 1.0, "B", 0), ("GND", 14, 35.0, 1.0, "B", 0), ("TX", 18, 35.0, 1.0, "B", 0),
    ("RX", 6, 40.0, 1.0, "B", 0), ("EN", 10, 40.0, 1.0, "B", 0), ("BOOT", 14, 40.0, 1.0, "B", 0),
]
