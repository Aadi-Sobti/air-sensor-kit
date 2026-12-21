"""Engineering checks for the outdoor housing: hand-calculated strength + geometry. Prints PASS/FAIL tables.

These are CALCULATIONS with stated assumptions, not physical tests. Printed parts vary a lot with the printer,
the filament batch and the settings, so the physical tests in README.md are still needed before kits use it.

Run:  hardware/.venv/bin/python hardware/enclosure/check_strength.py [--material ASA|PETG|both]
Exit code 1 if any check fails for the design material (ASA). PETG is printed as the alternative.

Method, in short
- Material values: the LOWEST of three manufacturers' technical data sheets (TDS) for each property, then
  * across layers (Z): the lowest published layer-adhesion value (Prusament's interlayer test);
  * hot: x0.75 for ASA and x0.5 for PETG at 60 C (a white case in full sun). PETG's heat-deflection temperature
    (62-75 C at 1.8 MPa) is close to 60 C, so it gets the bigger cut. These factors are engineering judgement
    based on the cited HDT and DMA data, not a published curve;
  * a safety factor (SF) on top: 2.0 for loads that last (wind, snow, straps, a hand press), 2.0 on the cable
    plug's minimum hold force, 1.5 on the break strain for a one-off drop.
- Stress direction: anything that pulls printed layers apart is checked against the Z values. Bending that
  stays inside a layer is checked against the X-Y values. Shear allowable = 0.5 x tensile (Tresca, conservative).
"""

from __future__ import annotations

import argparse
import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_enclosure as M  # noqa: E402
from manifold3d import CrossSection, JoinType, Manifold, OpType  # noqa: E402

G = 9.81

# ------------------------------------------------------------------ sources
SRC = {
    "P-ASA": "Prusament ASA TDS v1.1 (2022) https://prusament.com/wp-content/uploads/2022/10/ASA_Prusament_TDS_2022_16_EN.pdf",
    "PM-ASA": "Polymaker ASA (PolyLite ASA) TDS https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ASA_TDS_EN_V5.4.pdf",
    "B-ASA": "Bambu Lab ASA TDS V3.0 https://store.bblcdn.com/ad7b08230c164e72856cffbe06bb7dc9.pdf",
    "P-PETG": "Prusament PETG TDS v1.1 https://storage.googleapis.com/prusa3d-content-prod-14e8-wordpress-prusament-prod/2023/10/c34f5f47-tds_prusament-petg_n_de.pdf",
    "PM-PETG": "Polymaker PolyLite PETG TDS V5.4 https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_PETG_TDS_EN_V5.4.pdf",
    "B-PETG": "Bambu Lab PETG HF TDS V1.0 https://store.bblcdn.com/3a230e260a3a47c2b0db0156e07eef91.pdf",
    "DMA": "Struz et al., Polymers 16:3018 (2024), DMA of printed PETG/ASA https://pmc.ncbi.nlm.nih.gov/articles/PMC11548368/",
    "Bayer": "Bayer MaterialScience, Snap-Fit Joints for Plastics (70% of yield strain; x0.6 for repeated use; ASA 1.9%) https://fab.cba.mit.edu/classes/S62.12/people/vernelle.noel/Plastic_Snap_fit_design.pdf",
    "ASCE": "ASCE 7-22 velocity pressure q = 0.613 V^2 (Kz=Kzt=Ke=1); force coefficient Cf = 1.3 for a square section, h/D~1 (Fig. 29.4-1), used as an upper bound for this round body",
    "USB": "USB-IF Micro-USB Cables and Connectors Spec Rev 1.01 (2007) s6.3: extraction force 8 N min after 10,000 cycles",
    "Capstan": "Capstan equation T_load = T_hold * exp(mu * theta) https://en.wikipedia.org/wiki/Capstan_equation; "
               "mu = 0.2 (low end: PE on steel 0.2, Engineering Toolbox; PVC on steel 0.55-0.60, Bayer guide Table 3)",
    "Roark": "Thin ring, two opposite point loads: M = WR/pi, deflection 0.1488 WR^3/EI (Roark; D. Wright, UWA notes "
             "https://danotes.mech.uwa.edu.au/MST/thin/thin.html); shell width acting with a ring 0.78 sqrt(Rt) each side",
    "Plate": "Roark, circular plate simply supported, uniform load: sigma = 3(3+nu) q a^2 / (8 t^2)",
    "Neuber": "Neuber's rule (local strain after yield: sigma*eps = sigma_elastic^2 / E), Topper/Wetzel/Morrow "
              "https://apps.dtic.mil/sti/pdfs/AD0659550.pdf",
    "Impact": "Rigid-body eccentric impact: energy to absorb = 1/2 m_eff v^2, m_eff = m / (1 + m d^2 / I)",
    "FEMA": "FEMA P-957 Snow Load Safety Guide (2013) s2.2.1: wet heavy snow 21 psf per foot of depth "
            "https://www.govinfo.gov/content/pkg/GOVPUB-HS5_100-PURL-gpo59955/pdf/GOVPUB-HS5_100-PURL-gpo59955.pdf",
    "Parts": "Masses: PMS5003 with cable + adapter 42.2 g (Adafruit 3686); NodeMCU ~10 g (retailer listings)",
}


@dataclass(frozen=True)
class Material:
    name: str
    xy: float  # tensile strength in the layer plane, MPa (lowest of 3 TDS)
    z: float  # across layers, MPa (lowest published)
    E: float  # tensile modulus, MPa (lowest)
    eps_y: float  # strain at yield, fraction
    eps_b_xy: float  # elongation at break, in-layer, fraction (lowest)
    eps_b_z: float  # elongation at break, across layers (lowest)
    hdt: float  # heat deflection temperature at 1.8 MPa, C (lowest)
    rho: float  # g/cm^3
    hot: float  # strength factor at 60 C (judgement, see module docstring)
    snap_eps: float  # allowable click-arm strain, repeated use
    sources: str


ASA = Material("ASA", xy=37.0, z=11.0, E=1600.0, eps_y=0.034, eps_b_xy=0.067, eps_b_z=0.0165, hdt=86.0, rho=1.07,
               hot=0.75, snap_eps=min(0.7 * 0.034 * 0.6, 0.019 * 0.6),
               sources="xy 37 (B-ASA; P-ASA 42, PM-ASA 43.8); z 11 (P-ASA interlayer; PM 32, B 31); E 1600 (P-ASA); "
                       "yield strain 3.4% (P-ASA); break 6.7% xy / 1.65% z (PM-ASA); HDT 86 C (P-ASA; PM 100, B 92)")
PETG = Material("PETG", xy=34.0, z=18.0, E=1500.0, eps_y=0.051, eps_b_xy=0.084, eps_b_z=0.033, hdt=62.0, rho=1.27,
                hot=0.5, snap_eps=0.7 * 0.051 * 0.6,
                sources="xy 34 (B-PETG HF; P 47, PM 50.8); z 18 (P-PETG interlayer; PM 42.8, B 23); E 1500 (P-PETG); "
                        "yield strain 5.1% (P-PETG); break 8.4% xy / 3.3% z (PM-PETG); HDT 62 C (B-PETG HF; P 68, PM 75)")
NU = 0.35  # Poisson's ratio, typical for these plastics (assumed)
SF = 2.0
SF_DROP = 1.5


# ------------------------------------------------------------------ geometry helpers
def mass_props(m: Manifold, rho_g_cm3: float):
    """Mass (kg), centre (mm) and inertia tensor about the centre (kg mm^2) of a closed mesh, uniform density."""
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3].astype(np.float64)
    t = np.asarray(mesh.tri_verts).astype(np.int64)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    vol6 = np.einsum("ij,ij->i", a, np.cross(b, c))
    vol = vol6.sum() / 6
    cen = ((a + b + c) * vol6[:, None]).sum(0) / 24 / vol
    # second moments of the tetrahedra (origin, a, b, c)
    def sec(i, j):
        return (vol6 * (2 * a[:, i] * a[:, j] + 2 * b[:, i] * b[:, j] + 2 * c[:, i] * c[:, j]
                        + a[:, i] * b[:, j] + a[:, j] * b[:, i] + a[:, i] * c[:, j] + a[:, j] * c[:, i]
                        + b[:, i] * c[:, j] + b[:, j] * c[:, i])).sum() / 120
    S = np.array([[sec(i, j) for j in range(3)] for i in range(3)])
    S -= vol * np.outer(cen, cen)
    kg_per_mm3 = rho_g_cm3 * 1e-6
    I = kg_per_mm3 * (np.trace(S) * np.eye(3) - S)
    return vol * kg_per_mm3, cen, I


def box_props(mass, x0, y0, z0, x1, y1, z1):
    cen = np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    I = mass / 12 * np.diag([dy ** 2 + dz ** 2, dx ** 2 + dz ** 2, dx ** 2 + dy ** 2])
    return mass, cen, I


def combine(items):
    m = sum(i[0] for i in items)
    c = sum(i[0] * i[1] for i in items) / m
    I = np.zeros((3, 3))
    for mi, ci, Ii in items:
        d = ci - c
        I += Ii + mi * (np.dot(d, d) * np.eye(3) - np.outer(d, d))
    return m, c, I


def section_props(cs: CrossSection):
    """Area, centroid radius and I about the centroid (for in-plane ring bending) of an (r, z) cross-section."""
    A = Sx = Sxx = 0.0
    for p in cs.to_polygons():
        p = np.asarray(p)
        x, y = p[:, 0], p[:, 1]
        x1, y1 = np.roll(x, -1), np.roll(y, -1)
        cr = x * y1 - x1 * y
        A += cr.sum() / 2
        Sx += ((x + x1) * cr).sum() / 6
        Sxx += ((x * x + x * x1 + x1 * x1) * cr).sum() / 12
    rc = Sx / A
    I = Sxx - A * rc * rc
    xs = np.concatenate([np.asarray(p)[:, 0] for p in cs.to_polygons()])
    c = max(xs.max() - rc, rc - xs.min())
    return A, rc, I, c


# ------------------------------------------------------------------ results table
class Table:
    """Rows of (name, value, limit, unit, status, basis). status: PASS, FAIL, or WARN (an estimate that hand
    calculations can't settle; the physical test decides)."""

    def __init__(self, title):
        self.title, self.rows = title, []

    def add(self, name, value, limit, unit, ok, basis, warn=False, info=False):
        status = "INFO" if info else "PASS" if ok else ("WARN" if warn else "FAIL")
        self.rows.append((name, value, limit, unit, status, basis))

    def show(self):
        print(f"\n{self.title}")
        print(f"{'check':58s} {'value':>10s} {'limit':>10s}  {'unit':8s} result")
        for name, v, lim, unit, status, basis in self.rows:
            vs = f"{v:10.3g}" if isinstance(v, (int, float)) else f"{str(v):>10s}"
            ls = f"{lim:10.3g}" if isinstance(lim, (int, float)) else f"{str(lim):>10s}"
            print(f"{name:58s} {vs} {ls}  {unit:8s} {status}")
            print(f"{'':6s}- {basis}")
        return all(r[4] != "FAIL" for r in self.rows)

    def count(self, status):
        return sum(r[4] == status for r in self.rows)


# ------------------------------------------------------------------ strength checks
def assembly_props(cover, base, mat):
    items = [mass_props(cover, mat.rho), mass_props(base, mat.rho)]
    p = M.pms_box()
    bb = p.bounding_box()
    items.append(box_props(0.0422, *bb))
    bb = M.mcu_boxes(M.P.mcu_l[1], M.P.mcu_w[1])["WiFi board"].bounding_box()
    items.append(box_props(0.010, *bb))
    return combine(items), items


def strength(mat: Material, cover: Manifold, base: Manifold) -> Table:
    T = Table(f"STRENGTH ({mat.name}; {mat.sources})")
    hot_xy, hot_z = mat.xy * mat.hot / SF, mat.z * mat.hot / SF
    shear_z = 0.5 * mat.z * mat.hot / SF
    (m_all, c_all, I_all), items = assembly_props(cover, base, mat)
    m_cover = items[0][0]
    m_base_assy = m_all - m_cover
    z_c = M.layout()
    unit = cover + base

    # ---- wind
    V = 45.0
    q = 0.613 * V ** 2  # Pa
    Cf = 1.3
    A = max(unit.rotate([90, 0, 0]).project().area(), unit.rotate([0, 90, 0]).project().area()) * 1e-6
    Fw = q * Cf * A
    T.add(f"Wind 45 m/s (100 mph): force on {A*1e4:.0f} cm^2 (Cf {Cf})", Fw, "-", "N", True,
          f"q = 0.613 V^2 = {q:.0f} Pa, no gust reduction [ASCE]; used in the rows below", info=True)
    # mount geometry
    wall_y, axis_to_wall = 54.0, 54.0
    rail_x = M.PLATE_X
    z0 = M.BAND_Z0
    zs = [zk + 8.0 - z0 for zk in M.KEYHOLES]  # screw shank sits at the top of each slot
    bbz = unit.bounding_box()
    z_cp = ((bbz[2] + bbz[5]) / 2) - z0  # centre of the projected area, above the plate's bottom edge
    t_lat = Fw * axis_to_wall / rail_x / 2  # side wind twists the plate about one rail; 2 screws share
    t_suck = Fw * z_cp * max(zs) / sum(z * z for z in zs)  # wind pulling it off the wall, tips about the bottom edge
    P_hand = 100.0
    t_press = P_hand * axis_to_wall * max(zs) / sum(z * z for z in zs)  # 100 N pressed on the roof
    t_scr = max(t_lat, t_suck, t_press)
    d_head, t_plate, w_slot = 7.0, M.PLATE_T, 4.6
    tau = t_scr / (math.pi * d_head * t_plate)
    T.add("Keyhole: screw head pulling through the plate", tau, shear_z, "MPa", tau <= shear_z,
          f"worst screw load {t_scr:.0f} N (side wind {t_lat:.0f}, suction {t_suck:.0f}, 100 N press on the roof "
          f"{t_press:.0f}); punching shear on a {d_head} mm head x {t_plate} mm plate vs layer shear")
    c = (d_head - w_slot) / 2
    sig = 6 * (t_scr / 2 * c / 2) / (d_head * t_plate ** 2)
    T.add("Keyhole: lips beside the slot bending", sig, hot_xy, "MPa", sig <= hot_xy,
          "each lip carries half the head load at c/2; bends inside the layers")
    Ts = 100.0 + Fw  # hand-cinched zip tie + all the wind on one strap
    L_br, b_br = 10.0, 16.0
    t_br = M.PLATE_T + M.STRAP_PAD  # the bridges have a pad on the back
    sig = 6 * (Ts * L_br / 6) / (b_br * t_br ** 2)
    T.add("Strap slots: plate bridge between the slots", sig, hot_z, "MPa", sig <= hot_z,
          f"strap tension {Ts:.0f} N (100 N hand-tightened + wind); bridge {b_br:.0f} x {t_br:.0f} mm spans "
          f"{L_br:.0f} mm between the plate above and below (fixed ends, M = T L/6); span is vertical -> across layers")
    web_t, web_h = 3.0, z_c - 10.0 - z0
    tau = max(Fw, P_hand) / (2 * web_t * web_h)
    T.add("Webs joining the body to the plate (shear)", tau, shear_z, "MPa", tau <= shear_z,
          f"max(wind, 100 N press) shared by 2 webs, {web_t:.0f} x {web_h:.0f} mm")

    # ---- twist lock
    w_lug, h_lug, e = 11.0, M.LUG_H - 0.2, (M.RB + M.R_CLEAR + M.LUG_OUT) / 2 - M.R_CLEAR
    F_tug = 50.0
    for label, F in (("cable tug 50 N + weight", F_tug + m_base_assy * G),
                     ("all of the 45 m/s wind through the lock", Fw + m_base_assy * G)):
        Fl = F / 2  # 2 of the 3 lugs share it (allowing for misfit)
        sig = 6 * Fl * e / (w_lug * h_lug ** 2)
        tau = 1.5 * Fl / (w_lug * h_lug)
        T.add(f"Twist-lock lug root, {label}", max(sig / hot_xy, tau / shear_z), 1.0, "ratio",
              sig <= hot_xy and tau <= shear_z,
              f"{Fl:.0f} N per lug: bending {sig:.2f} MPa (in-layer, limit {hot_xy:.1f}), layer shear {tau:.2f} MPa "
              f"(limit {shear_z:.2f}); lug {w_lug:.0f} x {h_lug:.1f} mm, lever {e:.2f} mm")
        hl = M.LUG_Z0 - M.BAND_Z0  # ledge under the groove in the cover
        sig = 6 * Fl * (M.GROOVE_R - (M.RB + M.R_CLEAR + M.LUG_OUT) / 2) / (w_lug * hl ** 2)
        sz = Fl / ((M.RO - M.GROOVE_R) * w_lug)
        T.add(f"Cover groove ledge + wall beside it, {label}", max(sig / hot_xy, sz / hot_z), 1.0, "ratio",
              sig <= hot_xy and sz <= hot_z,
              f"ledge bending {sig:.2f} MPa (in-layer); wall {M.RO - M.GROOVE_R:.1f} mm thick in tension across "
              f"layers {sz:.2f} MPa (limit {hot_z:.1f})")
    # click arm strain
    t_arm = M.R_CLEAR - M.NECK_IN
    delta = M.BUMP_OUT - M.F.gap
    eps = 1.5 * t_arm * delta / M.FLEX_L ** 2
    T.add("Click arm strain while turning (flexes 0.6 mm)", eps * 100, mat.snap_eps * 100, "%", eps <= mat.snap_eps,
          f"eps = 1.5 t d / L^2, t {t_arm:.1f}, L {M.FLEX_L:.0f} mm (tapered arm: this is the upper bound); bends "
          f"inside the layers; limit = repeated-use snap-fit strain [Bayer]")
    k_arm = 3 * mat.E * ((M.BUMP_Z[1] - M.BUMP_Z[0] + 2) * t_arm ** 3 / 12) / M.FLEX_L ** 3
    T.add("Click arm: spring force of the 2 arms at full flex", k_arm * delta * 2, "-", "N", True,
          "for the feel: a light, clear click (the 45 deg bump sides turn the twist into this push)", info=True)

    # ---- roof
    t = M.ROOF_T
    sig = 3 * (3 + NU) * P_hand / (8 * math.pi * t ** 2)
    T.add("Roof: 100 N hand press (in-layer bending)", sig, hot_xy, "MPa", sig <= hot_xy,
          f"palm-sized patch as a flat simply supported plate, t = {t} mm (ignores the roof's curvature, which "
          f"only helps) [Plate]")
    T.add("Roof: 100 N hand press (across layers, roof at 45 deg)", sig * 0.5, hot_z, "MPa", sig * 0.5 <= hot_z,
          "layers are horizontal, the roof surface is at >= 45 deg: normal stress on a layer = sigma sin^2(45)")
    snow_depth = 0.5
    p_snow = 21 * 47.88 / 0.3048 * snow_depth  # Pa
    A_roof = math.pi * (M.R_RIM * 1e-3) ** 2
    F_snow = p_snow * A_roof
    r_eave = M.RIN
    sig = F_snow / (2 * math.pi * r_eave * t * math.cos(math.radians(45)))
    T.add(f"Roof: {snow_depth} m of wet snow ({F_snow:.0f} N)", sig, hot_z, "MPa", sig <= hot_z and F_snow < P_hand,
          f"{p_snow:.0f} Pa [FEMA]; meridional membrane stress at the wall; total is below the 100 N press, "
          f"which is checked above")

    # ---- cable strain relief
    mu, theta = 0.2, M.CABLE_TURNS * 2 * math.pi
    t_plug = F_tug * math.exp(-mu * theta)
    T.add(f"Cable: 50 N tug -> force left at the USB plug ({M.CABLE_TURNS} turns)", t_plug, 8.0 / SF, "N",
          t_plug <= 8.0 / SF, f"capstan, mu {mu}, {M.CABLE_TURNS} turns round the post [Capstan]; limit = 8 N minimum "
          f"plug hold [USB] / SF {SF}")
    d_post = 2 * M.POST_R
    lever = M.CABLE_TURNS * M.P.cable_d[1] / 2 + M.SLAT_TOP
    sig = 32 * (F_tug * 1.05 * lever) / (math.pi * d_post ** 3)
    T.add("Cable post bending (across layers)", sig, hot_z, "MPa", sig <= hot_z,
          f"post {d_post:.0f} mm, cable pull at {lever:.1f} mm above the bed; the post stands up, so bending pulls "
          f"its layers apart")

    # ---- drop 2 m
    h = 2.0
    I_t = (I_all[0, 0] + I_all[1, 1]) / 2  # kg mm^2, about a horizontal axis through the centre of mass
    z_rim, _ = M.cover_levels(z_c)
    d = abs(z_rim - c_all[2])
    m_eff = m_all / (1 + m_all * d ** 2 / I_t)
    E_c = m_eff * G * h * 1000  # N mm
    # drip-edge ring: the outline between the wall and the rim plus 0.78 sqrt(R t) of shell above and below
    be = 0.78 * math.sqrt(M.RO * M.F.wall)
    prof = M.poly(M.cover_outline(z_c))
    win = M.poly([(M.RIN - 0.01, z_rim - M.F.overhang - be), (M.R_RIM + 1, z_rim - M.F.overhang - be),
                  (M.R_RIM + 1, z_rim + M.RIM_H + be), (M.RIN - 0.01, z_rim + M.RIM_H + be)])
    A_s, R_c, I_s, c_s = section_props(prof ^ win)
    k = mat.E * I_s / (0.1488 * R_c ** 3)
    F = math.sqrt(2 * k * E_c)
    sig_e = F * R_c / math.pi * c_s / I_s
    eps = sig_e / mat.E if sig_e <= mat.xy else sig_e ** 2 / (mat.E * mat.xy)
    lim = mat.eps_b_xy / SF_DROP
    sig_ok = lim * mat.E if lim * mat.E <= mat.xy else math.sqrt(lim * mat.E * mat.xy)
    h_ok = h * (sig_ok / sig_e) ** 2  # elastic energy, and so sigma^2, scale with the drop height
    T.add("Drop side-on onto the drip edge: crack-free height", h_ok, h, "m", h_ok >= h,
          f"CONSERVATIVE ESTIMATE: free ring squeezed across a diameter [Roark], ignoring the bracing from the "
          f"curved roof. At {h:.0f} m: unit {m_all*1000:.0f} g hits {d:.0f} mm from its centre of mass -> m_eff "
          f"{m_eff*1000:.0f} g, {E_c/1000:.2f} J to absorb [Impact]; ring {A_s:.0f} mm^2, R {R_c:.1f} mm, "
          f"I {I_s:.0f} mm^4 -> {F:.0f} N, elastic stress {sig_e:.0f} MPa -> local strain {eps*100:.1f}% [Neuber] "
          f"vs break strain {mat.eps_b_xy*100:.1f}% / {SF_DROP}. A crack here would be cosmetic (the lock and parts "
          f"stay put, next row); the 2 m physical drop test decides", warn=True)
    # the lock: axial drops land on the ring shoulder; side drops press the neck into the band (radial bearing)
    shoulder_gap = M.BAND_Z0 - (M.SHOULDER_Z - 0.2 * (M.RB + 0.8 - M.R_CLEAR) / (M.SHOULDER_R - M.R_CLEAR))
    lug_gap = M.LUG_TOP_GAP
    E_ax = m_all * G * h * 1000
    delta = (3 * E_ax / (mat.xy * math.pi)) ** (1 / 3)  # crush of the roof tip (treated as a 45 deg cone)
    F_ax = mat.xy * math.pi * delta ** 2
    A_sh = math.pi * ((M.SHOULDER_R) ** 2 - (M.RB + 0.8) ** 2)
    sb = F_ax * (m_base_assy / m_all) / A_sh
    a_side = F / m_eff
    A_nb = (M.NECK_TOP - M.BAND_Z0) * 20.0
    sr = m_base_assy * a_side / A_nb
    T.add("Drop 2 m: the base stays locked (lugs not loaded)", max(sb, sr), mat.xy * 0.75, "MPa",
          shoulder_gap < lug_gap and max(sb, sr) <= mat.xy * 0.75,
          f"roof- or base-first: the cover's edge meets the base's shoulder after {shoulder_gap:.2f} mm, before the "
          f"lugs touch ({lug_gap:.1f} mm); bearing {sb:.1f} MPa from the base's {m_base_assy*1000:.0f} g at "
          f"{F_ax:.0f} N (roof tip crushes ~{delta:.1f} mm: expect a dent). Side-on: the neck presses on the band, "
          f"{sr:.1f} MPa over {A_nb:.0f} mm^2 at {a_side/G:.0f} g. One-off load, compared with 0.75 x strength")

    # ---- heat
    T.add("Heat: sun on a white case ~60 C, HDT (1.8 MPa) margin", mat.hdt - 60.0, 15.0, "C", mat.hdt - 60 >= 15,
          "HDT at 1.8 MPa should be >= 15 C above the hottest case temperature")
    return T


# ------------------------------------------------------------------ geometry checks
def stl_edges_ok(path: Path):
    data = path.read_bytes()
    n = struct.unpack("<I", data[80:84])[0]
    rec = np.frombuffer(data[84:84 + 50 * n], dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    v = rec["v"].reshape(-1, 3)
    _, idx = np.unique(v, axis=0, return_inverse=True)
    tri = idx.reshape(-1, 3)
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    und = np.sort(e, axis=1)
    _, cnt = np.unique(und, axis=0, return_counts=True)
    _, dcnt = np.unique(e, axis=0, return_counts=True)
    degenerate = int((tri[:, 0] == tri[:, 1]).sum() + (tri[:, 1] == tri[:, 2]).sum() + (tri[:, 0] == tri[:, 2]).sum())
    return int((cnt != 2).sum()), int((dcnt != 1).sum()), degenerate, n


def thin_features(m: Manifold, t_min: float, step: float = 0.5):
    """Places thinner than t_min. Each slice (in 3 directions) is 'opened' by a t_min disc; what disappears is
    thinner than t_min. To skip the knife-edge at the top of a 45 deg chamfer (thin in one slice, thicker 2 mm
    further in), a place only counts if it is also thin in a slice 2 mm away. Returns (axis, slice, area,
    bounds of the place in the part's own x/y/z)."""
    found = []
    h = t_min / 2 - 0.05
    for axis, rot in (("z", None), ("y", [90, 0, 0]), ("x", [0, 90, 0])):
        mm = m if rot is None else m.rotate(rot)
        bb = mm.bounding_box()
        levels = np.arange(bb[2] + 0.25, bb[5] - 0.1, step)
        thin = {}
        for zc in levels:
            cs = mm.slice(zc)
            thin[round(zc, 3)] = (cs - cs.offset(-h, JoinType.Round).offset(h, JoinType.Round)) if not cs.is_empty() \
                else CrossSection()
        for zc in levels:
            core = thin[round(zc, 3)].offset(-0.3, JoinType.Round)
            if core.area() <= 0.5:
                continue
            near = [thin.get(round(zc + d, 3)) for d in (-t_min, t_min)]
            near = [n for n in near if n is not None and not n.is_empty()]
            keep = CrossSection.batch_boolean([core ^ n for n in near], OpType.Add) if near else CrossSection()
            for piece in keep.decompose():
                if piece.area() <= 0.5:
                    continue
                b = piece.bounds()
                if axis == "z":
                    box3 = (b[0], b[1], zc, b[2], b[3], zc)
                elif axis == "y":  # rotated coords (x, -z), slice at y
                    box3 = (b[0], zc, -b[3], b[2], zc, -b[1])
                else:  # rotated coords (z, y), slice at -x
                    box3 = (-zc, b[1], b[0], -zc, b[3], b[2])
                found.append((axis, float(zc), piece.area(), box3))
    return found


def overhangs(m: Manifold, layer: float = 0.2, max_ledge: float = 2.0):
    """Per printed layer, the area not resting on the layer below (allowing 45 deg). Returns the widest ledge."""
    bb = m.bounding_box()
    prev = None
    worst = (0.0, None)
    for z in np.arange(bb[2] + layer / 2, bb[5], layer):
        cs = m.slice(z)
        if prev is not None and not cs.is_empty():
            free = cs - prev.offset(layer + 0.02, JoinType.Round)
            if free.area() > 0.05:
                w = 0.0
                for trial in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0, 10.0):
                    if free.offset(-trial / 2, JoinType.Round).area() > 0.05:
                        w = trial
                if w > worst[0]:
                    worst = (w, (float(z), free.bounds()))
        prev = cs
    return worst


def geometry(cover: Manifold, base: Manifold, stl_dir: Path) -> Table:
    T = Table("GEOMETRY")
    for name, m in (("cover", cover), ("base", base)):
        open_e, bad_dir, degen, n = stl_edges_ok(stl_dir / f"{name}.stl")
        ok = str(m.status()).endswith("NoError") and open_e == 0 and bad_dir == 0 and m.volume() > 0
        T.add(f"{name}.stl watertight (every edge on exactly 2 faces)", open_e + bad_dir, 0, "edges", ok,
              f"{n} triangles, manifold3d status {m.status()}, genus {m.genus()}, {degen} degenerate triangles")
    for name, m, t_min in (("cover", cover, M.F.wall - 0.05), ("base", base, min(M.W, M.F.slat) - 0.05)):
        th = thin_features(m, t_min)
        unexplained = []
        for axis, zc, area, b in th:
            unexplained.append(f"{axis}-slice {zc:.1f}: {area:.1f} mm^2 at x {b[0]:.0f}..{b[3]:.0f}, "
                               f"y {b[1]:.0f}..{b[4]:.0f}, z {b[2]:.0f}..{b[5]:.0f}")
        T.add(f"{name}: walls >= {t_min + 0.05:.1f} mm", len(unexplained), 0, "places", not unexplained,
              (f"neck and click arms {M.R_CLEAR - M.NECK_IN:.1f}, ring {M.RING_OUT - M.RING_IN:.1f}; inside "
               f"holders, rails and grille bars {M.W} mm (4 lines of a 0.4 mm nozzle, out of the weather)"
               if name == "base" else
               f"body {M.F.wall}, band {M.RO - M.RB:.1f}, roof {M.ROOF_T}, plate {M.PLATE_T} mm "
               f"({M.PLATE_T + M.STRAP_PAD:.0f} at the strap bridges): 4 or more lines of a 0.4 mm nozzle")
              + ("; thin: " + "; ".join(unexplained[:6]) if unexplained else ""))
        w, where = overhangs(m)
        T.add(f"{name}: overhangs in print orientation (open side down)", w, 2.0, "mm ledge", w <= 2.0,
              "every downward face is >= 45 deg from horizontal (checked layer by layer at 0.2 mm), except short "
              "flat ledges up to 2 mm wide; no supports needed"
              + (f"; widest flat ledge {w:.1f} mm at z={where[0]:.1f} (the twist-lock lugs' 1.5 mm underside)"
                 if where else ""))
    for name, m in (("cover", cover), ("base", base)):
        bb = m.bounding_box()
        dims = sorted([bb[3] - bb[0], bb[4] - bb[1]])
        h = bb[5] - bb[2]
        ok = dims[1] <= 220 and h <= 250
        T.add(f"{name} fits a 220 x 220 x 250 mm printer", f"{dims[1]:.0f}x{dims[0]:.0f}x{h:.0f}", "220x220x250", "mm",
              ok, "printed as used: open side down")
    for name, ok, detail in M.fit_checks(cover, base):
        T.add(f"fit: {name}", "ok" if ok else "clash", "-", "", ok, detail)
    # inlet area: grille openings under the sensor's inlet chamber vs the sensor's own inlet
    sl = base.slice(M.SLAT_TOP / 2)
    for label, x0, x1, need, what in (("inlet", M.DIV, M.SX - M.LEDGE, M.P.pms_inlet_area, "4 inlet holes"),
                                       ("outlet", -(M.SX - M.LEDGE), -M.DIV, M.P.pms_fan_area, "fan outlet")):
        rect = M.poly([(x0, M.SY0), (x1, M.SY0), (x1, M.SY1), (x0, M.SY1)])
        open_a = rect.area() - (rect ^ sl).area()
        T.add(f"Air: grille opening under the {label} chamber (each side)", open_a, need, "mm^2", open_a >= need,
              f"vs the sensor's {what} ({need:.0f} mm^2) [Plantower: the opening must not be smaller than the inlet]; "
              f"the sensor can face either way, so both chambers are checked against both")
    ring = M.poly([(M.RING_IN * math.cos(a), M.RING_IN * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 120)[:-1]])
    open_tot = ring.area() - (ring ^ sl).area()
    T.add("Air: total open area of the bottom", open_tot, M.P.pms_fan_area * 3, "mm^2", open_tot >= 3 * M.P.pms_fan_area,
          "keeps the electronics ventilated; 2 mm slots keep out wasps, beetles and most spiders")
    return T


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--material", choices=["ASA", "PETG", "both"], default="both")
    ap.add_argument("--stl", type=Path, default=HERE / "stl")
    args = ap.parse_args()
    parts = M.build()
    cover, base = parts["cover"], parts["base"]
    tables = [geometry(cover, base, args.stl)]
    ok = tables[0].show()
    for mat in (ASA, PETG):
        if args.material in (mat.name, "both"):
            t = strength(mat, cover, base)
            tables.append(t)
            t_ok = t.show()
            if mat is ASA:
                ok = ok and t_ok
            elif not t_ok:
                print("  (PETG is the fallback material: only in shade; see README)")
    print("\nSources:")
    for k, v in SRC.items():
        print(f"  [{k}] {v}")
    n_pass = sum(t.count("PASS") for t in tables[:2])
    n_warn = sum(t.count("WARN") for t in tables[:2])
    n_fail = sum(t.count("FAIL") for t in tables[:2])
    print(f"\nGeometry + ASA: {n_pass} PASS, {n_warn} WARN (estimate only; physical test decides), {n_fail} FAIL")
    print("RESULT: OK" if ok else "RESULT: SOME CHECKS FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
