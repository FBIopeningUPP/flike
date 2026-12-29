#!/usr/bin/env python3
"""
Parametric 1:1 mm DXF generator for Flike True-X FPV frames:
  - 2-inch  (101.5 mm True-X, 3.0 mm bottom, 2.0 mm top, 2.0 mm camera side plates)
  - 3.5-inch (166.0 mm True-X, 4.0 mm bottom, 2.0 mm top, 2.0 mm camera side plates)

Outputs clean closed LWPOLYLINE loops (with true arc fillets/bulges) in mm,
ready for CNC carbon cutting and direct 1:1 import into Blender.
Also renders high-res verification PNGs including prop clearance and
DJI O4 Lite / Analog Nano side-view tilt & tab-slot alignment checks.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass
from typing import Iterable, List, Tuple

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np

Pt = Tuple[float, float]
# LWPOLYLINE vertex with optional bulge: (x, y, bulge)
BPt = Tuple[float, float, float]


# ---------------------------------------------------------------------------
# Pure 2D geometry helpers (closed LWPOLYLINE with true circular arc fillets)
# ---------------------------------------------------------------------------

def unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        return np.array([0.0, 0.0])
    return v / n


def polygon_area(pts: List[Pt]) -> float:
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return 0.5 * a


def dedup_pts(pts: List[Pt], tol: float = 1e-5) -> List[Pt]:
    out: List[Pt] = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > tol:
            out.append(p)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= tol:
        out.pop()
    return out


def fillet_polygon(pts: List[Pt], radii: float | List[float]) -> List[BPt]:
    """
    Round corners of a closed polygon using exact circular arcs encoded as
    DXF LWPOLYLINE bulge values. Safely clamps radius to 45% of adjacent edges.
    """
    if isinstance(radii, (int, float)):
        r_list = [float(radii)] * len(pts)
    else:
        assert len(radii) == len(pts), f"Expected {len(pts)} radii, got {len(radii)}"
        r_list = [float(r) for r in radii]
    clean_pts: List[Pt] = []
    clean_r: List[float] = []
    for p, r in zip(pts, r_list):
        if not clean_pts or math.hypot(p[0] - clean_pts[-1][0], p[1] - clean_pts[-1][1]) > 1e-5:
            clean_pts.append(p)
            clean_r.append(r)
    if len(clean_pts) > 1 and math.hypot(clean_pts[0][0] - clean_pts[-1][0], clean_pts[0][1] - clean_pts[-1][1]) <= 1e-5:
        clean_pts.pop()
        clean_r.pop()
    pts, r_list = clean_pts, clean_r
    n = len(pts)

    # Ensure CCW winding for predictable signed bulge
    if polygon_area(pts) < 0:
        pts = list(reversed(pts))
        r_list = list(reversed(r_list))

    # First pass: clamp each radius so adjacent fillets do not overlap
    tangents = [0.0] * n
    eff_r = [0.0] * n
    for i in range(n):
        r = r_list[i]
        if r <= 1e-6:
            continue
        p_prev = np.array(pts[(i - 1) % n], dtype=float)
        p_curr = np.array(pts[i], dtype=float)
        p_next = np.array(pts[(i + 1) % n], dtype=float)
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        l1 = float(np.linalg.norm(v1))
        l2 = float(np.linalg.norm(v2))
        if l1 < 1e-6 or l2 < 1e-6:
            continue
        u1 = v1 / l1
        u2 = v2 / l2
        cos_a = float(np.clip(np.dot(u1, u2), -1.0, 1.0))
        ang = math.acos(cos_a)
        if ang < 1e-4 or abs(math.pi - ang) < 1e-4:
            continue
        t = r / math.tan(ang / 2.0)
        max_t = 0.45 * min(l1, l2)
        if t > max_t:
            t = max_t
            r = t * math.tan(ang / 2.0)
        tangents[i] = t
        eff_r[i] = r

    # Second pass: verify pairwise edge lengths
    for i in range(n):
        j = (i + 1) % n
        edge_len = math.hypot(pts[j][0] - pts[i][0], pts[j][1] - pts[i][1])
        total_t = tangents[i] + tangents[j]
        if total_t > 0.96 * edge_len and total_t > 1e-6:
            s = 0.96 * edge_len / total_t
            tangents[i] *= s
            tangents[j] *= s
            eff_r[i] *= s
            eff_r[j] *= s

    out: List[BPt] = []
    for i in range(n):
        p_prev = np.array(pts[(i - 1) % n], dtype=float)
        p_curr = np.array(pts[i], dtype=float)
        p_next = np.array(pts[(i + 1) % n], dtype=float)
        t = tangents[i]
        if t <= 1e-6:
            out.append((float(p_curr[0]), float(p_curr[1]), 0.0))
            continue
        u1 = unit(p_prev - p_curr)
        u2 = unit(p_next - p_curr)
        a = p_curr + u1 * t
        b = p_curr + u2 * t
        cos_a = float(np.clip(np.dot(u1, u2), -1.0, 1.0))
        ang = math.acos(cos_a)
        sweep = math.pi - ang  # turn angle in (0, pi)
        # Cross product of incoming direction (-u1) and outgoing (u2)
        cross = (-u1[0]) * u2[1] - (-u1[1]) * u2[0]
        bulge = math.tan(sweep / 4.0) * (1.0 if cross >= 0 else -1.0)
        out.append((float(a[0]), float(a[1]), bulge))
        out.append((float(b[0]), float(b[1]), 0.0))
    return out


def capsule_bpts(p1: Pt, p2: Pt, width: float) -> List[BPt]:
    """Closed stadium / rounded-end slot between p1 and p2 with given width."""
    r = width / 2.0
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return circle_bpts(p1, r)
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    # CCW around capsule:
    a = (p1[0] - nx * r, p1[1] - ny * r)
    b = (p2[0] - nx * r, p2[1] - ny * r)
    c = (p2[0] + nx * r, p2[1] + ny * r)
    d = (p1[0] + nx * r, p1[1] + ny * r)
    return [
        (a[0], a[1], 0.0),
        (b[0], b[1], 1.0),   # semicircle around p2 (CCW)
        (c[0], c[1], 0.0),
        (d[0], d[1], 1.0),   # semicircle around p1 (CCW)
    ]


def circle_bpts(center: Pt, radius: float) -> List[BPt]:
    cx, cy = center
    return [
        (cx - radius, cy, 1.0),
        (cx + radius, cy, 1.0),
    ]


def sample_bpts(bpts: List[BPt], arc_steps: int = 16) -> List[Pt]:
    """Flatten bulge polyline to dense (x, y) points for matplotlib plotting."""
    res: List[Pt] = []
    n = len(bpts)
    for i in range(n):
        x1, y1, b = bpts[i]
        x2, y2, _ = bpts[(i + 1) % n]
        if abs(b) < 1e-7:
            res.append((x1, y1))
            continue
        chord = math.hypot(x2 - x1, y2 - y1)
        if chord < 1e-9:
            continue
        theta = 4.0 * math.atan(b)  # signed sweep angle
        r = chord / (2.0 * math.sin(abs(theta) / 2.0))
        mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        ux, uy = (x2 - x1) / chord, (y2 - y1) / chord
        nx, ny = -uy, ux
        h = (chord / 2.0) / math.tan(theta / 2.0)
        cx, cy = mx + nx * h, my + ny * h
        a1 = math.atan2(y1 - cy, x1 - cx)
        for s in range(arc_steps):
            a = a1 + theta * (s / arc_steps)
            res.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return res


def rotate_pt(p: Pt, deg: float, origin: Pt = (0.0, 0.0)) -> Pt:
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    dx, dy = p[0] - origin[0], p[1] - origin[1]
    return (origin[0] + dx * ca - dy * sa, origin[1] + dx * sa + dy * ca)


def mirror_x_bpts(bpts: List[BPt]) -> List[BPt]:
    """Mirror a closed bulge polyline across X=0 preserving CCW winding."""
    pts = [(-x, y, -b) for (x, y, b) in bpts]
    n = len(pts)
    rev: List[BPt] = []
    for i in range(n - 1, -1, -1):
        x, y, _ = pts[i]
        prev_b = pts[(i - 1) % n][2]
        rev.append((x, y, -prev_b))
    # Ensure exact sign via sampled area
    sampled = sample_bpts(rev, 8)
    if polygon_area(sampled) < 0:
        rev2: List[BPt] = []
        for i in range(n - 1, -1, -1):
            x, y, _ = bpts[i]
            prev_b = bpts[(i - 1) % n][2]
            rev2.append((-x, y, prev_b))
        return rev2
    return rev


def translate_bpts(bpts: List[BPt], dx: float, dy: float) -> List[BPt]:
    return [(x + dx, y + dy, b) for (x, y, b) in bpts]


def union_arm_motor_outline_quadrant(
    motor_c: Pt,
    arm_w: float,
    waist_x: float,
    waist_y: float,
    pad_side_w: float,
    pad_len_in: float,
    pad_len_out: float,
    tip_half_w: float,
    root_x: float,
    root_y: float,
    side_tab_x: float | None = None,
) -> List[Pt]:
    """Return vertices for the +X/+Y corner of the symmetric X-frame body & arm."""
    mx, my = motor_c
    u = unit(np.array([mx, my]))
    n = np.array([-u[1], u[0]])  # CCW perpendicular (toward +Y/left of arm)
    hw = arm_w / 2.0

    # Motor pad shaped like Kaku 2.5" rounded pentagon / diamond shield:
    p_inner_r = np.array(motor_c) - u * pad_len_in - n * hw
    p_side_r  = np.array(motor_c) - n * pad_side_w
    p_tip_r   = np.array(motor_c) + u * pad_len_out - n * tip_half_w
    p_tip_l   = np.array(motor_c) + u * pad_len_out + n * tip_half_w
    p_side_l  = np.array(motor_c) + n * pad_side_w
    p_inner_l = np.array(motor_c) - u * pad_len_in + n * hw

    return [
        tuple(p_inner_r),
        tuple(p_side_r),
        tuple(p_tip_r),
        tuple(p_tip_l),
        tuple(p_side_l),
        tuple(p_inner_l),
    ]


# ---------------------------------------------------------------------------
# Frame configuration dataclasses
# ---------------------------------------------------------------------------

@dataclass
class FrameConfig:
    name: str
    prop_in: float
    wheelbase: float               # True-X diagonal motor-to-motor (mm)
    t_bot: float                   # bottom plate thickness (mm)
    t_top: float                   # top plate thickness (mm)
    t_cam: float                   # camera side plate thickness (mm)
    h_stack: float                 # rear standoff height (mm)
    cam_inner_gap: float           # gap between inner faces of side plates (mm)

    # Motor pattern (Squished-X via motor_x / motor_y + tapered blade arms!)
    motor_bc: float                # bolt circle diameter (mm)
    motor_hole_d: float            # M2 clearance (mm)
    motor_shaft_d: float           # center shaft hole (mm)
    arm_w: float                   # nominal arm width (mm)
    pad_side_w: float              # motor pad half-width at bolt circle (mm)
    pad_len_in: float              # motor center to arm-pad taper start (mm)
    pad_len_out: float             # motor center to flat/rounded tip (mm)
    tip_half_w: float              # tip bevel half-width (mm)
    bumper_slot_offset: float      # radial offset from motor center (mm)
    bumper_slot_in_hw: float       # inner edge half-width of D/trapezoid slot
    bumper_slot_out_hw: float      # outer edge half-width
    bumper_slot_depth: float       # radial depth of slot
    motor_x: float                 # Squished-X half-width motor X (mm)
    motor_y: float                 # Squished-X half-length motor Y (mm)
    arm_root_w: float              # Tapered blade arm root width (mm)
    arm_tip_w: float               # Tapered blade arm tip width (mm)

    # Stack patterns
    has_20x20: bool
    stack_hole_d: float            # 25.5x25.5 M2 clearance (mm)
    stack_20_hole_d: float         # 20x20 hole clearance (mm) — M3 for HDZero Race V3 / stacks
    center_hole_d: float           # central bottom plate hole (mm)

    # Battery strap slots (flanking bottom plate center spine)
    strap_len: float               # slot length along Y (mm)
    strap_w: float                 # slot width along X (mm)
    strap_x: float                 # center X distance from 0 (mm)

    # Rear standoffs
    rear_so_x: float               # half center-to-center spacing (mm)
    rear_so_y: float               # Y coordinate (negative) (mm)
    so_hole_d: float               # M2.2 clearance (mm)
    so_ear_r: float                # rounded ear outer radius (mm)
    rear_hole_y: float             # rear circular cutout center Y (mm)
    rear_hole_d: float             # rear circular cutout diameter (mm)

    # Forward camera pod & interlocking tabs (shared across all 3 plates!)
    cam_y_rear_bot: float          # bottom plate tab start Y (mm)
    cam_tab_bot_len: float         # bottom plate tab length along Y (mm)
    cam_y_rear_top: float          # top plate tab start Y (mm)
    cam_tab_top_len: float         # top plate tab length along Y (mm)
    cam_pod_y_rear: float          # side plate rear-most Y at bottom (mm)
    cam_pod_y_front: float         # side plate front-most Y (mm)
    cam_pivot_y: float             # center of middle camera slot (mm)
    cam_pivot_z: float             # Z height of middle camera slot (mm)
    cam_slot_tilt_deg: float       # zigzag lean back angle (degrees from vertical)
    tab_fit_clear: float           # slip-fit clearance per side in side plate slot (mm)

    # Camera side plate profile heights (Z=0 is bottom face of bottom plate)
    cam_z_bottom: float            # bottom edge of camera plate (negative = below bot plate)
    cam_z_top: float               # peak crest above top plate
    spacer_up_yz: Pt               # upper cross spacer center (Y, Z)
    spacer_lo_yz: Pt               # lower cross spacer center (Y, Z)
    spacer_hole_d: float           # M2.2 clearance (mm)

    # Buzzer pocket (circular front hole matching reference photos)
    buzzer_y: float                # buzzer hole center Y (mm)
    buzzer_d: float                # buzzer hole diameter (mm)

    # Top plate waist, cutouts & rear antenna mount (editable!)
    top_waist_hw: float            # top plate half-width at middle (mm)
    top_front_notch_w: float       # small front coax relief notch width
    top_front_notch_d: float       # small front coax relief notch depth
    antenna_y: float               # rear antenna mount center Y (mm)
    antenna_hole_d: float          # editable rear antenna mount diameter (mm)
    antenna_is_hex: bool           # False = round hole, True = hex socket for tube mount

    # Body fillets
    arm_root_r: float
    corner_r: float
    cutout_r: float


def make_2in_config() -> FrameConfig:
    return FrameConfig(
        name="2in",
        prop_in=2.0,
        wheelbase=101.8,               # ~9% Squished-X (75 x 68.8 mm -> prop->cam CF = +3.00 mm!)
        t_bot=3.0,                     # 3.0 mm bottom plate (tank acro strength!)
        t_top=2.0,                     # 2.0 mm top plate (SAME sheet as camera plates!)
        t_cam=2.0,                     # 2.0 mm camera plates (SAME sheet as top plate!)
        h_stack=15.0,                  # slammed 15 mm stack (M2x15 standoffs, lower CG, meaner pod stance!)
        cam_inner_gap=14.2,

        # 1204 / 1203 motor, 9 mm M2 pattern, tapered blade arms + skeletal chevron pads!
        motor_bc=9.0,
        motor_hole_d=2.2,
        motor_shaft_d=4.6,
        arm_w=5.0,
        motor_x=37.5,
        motor_y=34.4,
        arm_root_w=6.2,
        arm_tip_w=4.2,
        pad_side_w=7.7,
        pad_len_in=7.2,
        pad_len_out=11.0,
        tip_half_w=2.7,
        bumper_slot_offset=7.1,
        bumper_slot_in_hw=2.5,
        bumper_slot_out_hw=1.1,
        bumper_slot_depth=1.8,

        has_20x20=False,
        stack_hole_d=2.2,
        stack_20_hole_d=2.2,
        center_hole_d=4.4,

        # Centered spine strap slots (10 mm strap)
        strap_len=10.4,
        strap_w=2.4,
        strap_x=5.6,

        # Rear standoffs tucked tight (hole->edge >= 1.70 mm, prop->ear = +3.80 mm!)
        rear_so_x=6.80,
        rear_so_y=-21.5,
        so_hole_d=2.2,
        so_ear_r=4.1,
        rear_hole_y=-22.2,
        rear_hole_d=4.4,

        # Forward camera pod: 28° acro freestyle tilt bias (clears O4 & Nano 20-45°!)
        cam_y_rear_bot=21.8,
        cam_tab_bot_len=5.2,
        cam_y_rear_top=20.6,
        cam_tab_top_len=4.8,
        cam_pod_y_rear=19.2,
        cam_pod_y_front=53.4,
        cam_pivot_y=39.2,
        cam_pivot_z=16.0,
        cam_slot_tilt_deg=28.0,
        tab_fit_clear=0.06,

        cam_z_bottom=-1.92,
        cam_z_top=35.2,
        spacer_up_yz=(35.8, 30.8),
        spacer_lo_yz=(49.4, 5.2),
        spacer_hole_d=2.2,

        buzzer_y=26.0,
        buzzer_d=9.5,

        # Stealth faceted wasp-waist top plate w/ crisp V-tail spoiler
        top_waist_hw=7.2,
        top_front_notch_w=4.4,
        top_front_notch_d=2.0,
        antenna_y=-16.5,
        antenna_hole_d=4.0,            # exact 4.0 mm for 3-4 mm antenna tube (editable!)
        antenna_is_hex=False,

        arm_root_r=3.2,
        corner_r=1.1,
        cutout_r=0.8,
    )


def make_35in_config() -> FrameConfig:
    return FrameConfig(
        name="3.5in",
        prop_in=3.5,
        wheelbase=166.0,               # ~9% Squished-X (122.4 x 112.2 mm -> prop->cam CF = +5.15 mm!)
        t_bot=4.0,
        t_top=2.0,
        t_cam=2.0,
        h_stack=18.0,                  # 18 mm stack (M2x18) -> real isolation gap above 7.5mm AIO + Race V2/O4 VTX!
        cam_inner_gap=19.2,            # full-size 19.0 mm micro camera + 0.2 mm slip fit (14 mm O4 Lite via spacer)

        # Single 12x12 mm M2 pattern (GEPRC SPEEDX2 1804 / T-Motor P1804) + tapered blade arms!
        motor_bc=12.0,
        motor_hole_d=2.2,
        motor_shaft_d=5.8,
        arm_w=7.6,
        motor_x=61.2,
        motor_y=56.1,
        arm_root_w=9.4,
        arm_tip_w=6.4,
        pad_side_w=9.1,
        pad_len_in=9.2,
        pad_len_out=12.8,
        tip_half_w=3.2,
        bumper_slot_offset=8.6,
        bumper_slot_in_hw=3.3,
        bumper_slot_out_hw=1.4,
        bumper_slot_depth=2.4,

        has_20x20=True,
        stack_hole_d=2.2,              # 25.5x25.5 M2 (45° diamond)
        stack_20_hole_d=3.2,           # 20x20 M3 (native HDZero Race V3 grommet / stack fit)
        center_hole_d=3.2,             # slimmed to keep >= 2.0 mm wall beside shifted strap slots

        # Centered spine strap slots shifted inboard -> +1.05 mm clear of M3(10,10) button heads!
        strap_len=15.0,
        strap_w=2.4,
        strap_x=4.9,

        # Rear standoffs aligned w/ cam plate centerline (9.6 + 2.0/2 = 10.60 mm!) + thicker ears
        rear_so_x=10.60,
        rear_so_y=-24.5,
        so_hole_d=2.2,
        so_ear_r=4.3,
        rear_hole_y=-23.6,
        rear_hole_d=4.4,

        # Forward camera pod: 28° acro freestyle tilt bias (clears 19x19 & O4 Lite 20-45°!)
        cam_y_rear_bot=22.4,
        cam_tab_bot_len=5.8,
        cam_y_rear_top=21.2,
        cam_tab_top_len=5.6,
        cam_pod_y_rear=19.8,
        cam_pod_y_front=58.2,
        cam_pivot_y=42.4,
        cam_pivot_z=18.4,
        cam_slot_tilt_deg=28.0,
        tab_fit_clear=0.06,

        cam_z_bottom=-1.92,
        cam_z_top=39.0,
        spacer_up_yz=(38.8, 34.4),
        spacer_lo_yz=(53.8, 6.2),
        spacer_hole_d=2.2,

        buzzer_y=26.0,
        buzzer_d=9.5,

        # Stealth faceted wasp-waist top plate matching 19.2 mm nose w/ clear rear antenna exit
        top_waist_hw=9.8,
        top_front_notch_w=5.2,
        top_front_notch_d=2.2,
        antenna_y=-19.0,
        antenna_hole_d=6.2,            # editable: clear exit for SMA / lollipop / tube mount (mm)
        antenna_is_hex=False,

        arm_root_r=3.9,
        corner_r=1.3,
        cutout_r=0.9,
    )


# ---------------------------------------------------------------------------
# Plate builders (each returns outer_bpts, list of cutout_bpts, list of circles)
# ---------------------------------------------------------------------------

def build_bottom_plate(cfg: FrameConfig):
    """
    Build ultra-minimalist, lightweight bottom plate in XY plane:
      - Narrow skeletonized center spine (battery strap slots flanking center)
      - Straight slender arms meeting the spine with generous flowing fillets
      - Signature slim triangular side mounting ears (with triangular lightening
        hole inside each ear) holding the 45°-rotated 25.5x25.5 AIO holes
      - 3.5" adds 20x20 mm M3 holes directly along the arm root centerlines
        for native HDZero Race V3 / 20x20 stack mounting with ~zero extra weight!
      - Large rear circular lightening/cap hole & front 9.5 mm circular buzzer hole
    """
    s = cfg.wheelbase / (2.0 * math.sqrt(2.0))
    mx = cfg.motor_x if cfg.motor_x > 0 else s
    my = cfg.motor_y if cfg.motor_y > 0 else s
    hw_root = (cfg.arm_root_w if cfg.arm_root_w > 0 else cfg.arm_w) / 2.0
    hw_tip = (cfg.arm_tip_w if cfg.arm_tip_w > 0 else cfg.arm_w) / 2.0
    rail_in_x = cfg.cam_inner_gap / 2.0
    rail_out_x = rail_in_x + cfg.t_cam
    is_35 = cfg.name == "3.5in"
    r_255 = 25.5 / math.sqrt(2.0)              # 18.0312 mm

    front_shoulder_y = cfg.cam_pod_y_rear - 0.1
    front_nose_y = cfg.cam_y_rear_bot + cfg.cam_tab_bot_len + (5.8 if not is_35 else 5.2)
    rear_neck_x = cfg.rear_so_x + cfg.so_ear_r
    rear_y = cfg.rear_so_y - cfg.so_ear_r

    def arm_pts_ccw(sx: float, sy: float) -> List[Tuple[Pt, float]]:
        mc = np.array([sx * mx, sy * my])
        u = unit(mc)
        n = np.array([-u[1], u[0]])  # CCW perpendicular
        # Tapered blade arm flares razor-thin into sharp faceted skeletal chevron motor pad!
        p_in_r  = mc - u * cfg.pad_len_in  - n * hw_tip
        p_sd_r  = mc - n * cfg.pad_side_w
        p_tp_r  = mc + u * cfg.pad_len_out - n * cfg.tip_half_w
        p_tp_l  = mc + u * cfg.pad_len_out + n * cfg.tip_half_w
        p_sd_l  = mc + n * cfg.pad_side_w
        p_in_l  = mc - u * cfg.pad_len_in  + n * hw_tip
        return [
            (tuple(p_in_r), cfg.arm_root_r * 0.95),
            (tuple(p_sd_r), cfg.corner_r * 1.15),
            (tuple(p_tp_r), cfg.corner_r * 1.05),
            (tuple(p_tp_l), cfg.corner_r * 1.05),
            (tuple(p_sd_l), cfg.corner_r * 1.15),
            (tuple(p_in_l), cfg.arm_root_r * 0.95),
        ]

    def diag_pt(sx: float, sy: float, dist: float, side_sign: float) -> Pt:
        u = unit(np.array([sx * mx, sy * my]))
        n = np.array([-u[1], u[0]])
        return tuple(u * dist + n * (side_sign * hw_root))

    # Minimalist triangular side ear holding (±18.0312, 0) AIO hole:
    # Inner arm-root crotch sits close to the spine so NO bulky side plate exists!
    crotch_dist = 14.4 if not is_35 else 15.8   # radial distance along arm edge where ear meets arm
    ear_tip_x = r_255 + (2.9 if not is_35 else 3.2)   # ~20.9 / 21.2 mm outer tip (min ~1.8-2.1 mm M2 wall)
    ear_tip_hw = 2.6 if not is_35 else 2.9            # compact rounded finger around the M2 hole
    ear_neck_x = 12.2 if not is_35 else 12.8          # inward pinch where ear struts fan cleanly to arms
    ear_neck_y = 4.6 if not is_35 else 5.0
    root_rear_dist = 14.0 if not is_35 else 16.0
    root_frnt_dist = 14.0 if not is_35 else 16.0

    right_half: List[Tuple[Pt, float]] = []

    # 1. Rear center edge framing the rear circular lightening hole (solid >= 2 mm lip!)
    right_half.append(((0.0, rear_y), 3.0))
    right_half.append(((cfg.rear_so_x - 1.0, rear_y), 2.4))
    right_half.append(((rear_neck_x, cfg.rear_so_y - 0.6), cfg.so_ear_r))
    # Pinch sharply inward directly to the rear arm root (keeps 3.5" clear of rear arm edge!)
    rear_pinch_x = 10.6 if is_35 else (rear_neck_x - 0.6)
    right_half.append(((rear_pinch_x, cfg.rear_so_y + cfg.so_ear_r + 1.6), 2.4))
    right_half.append((diag_pt(1, -1, root_rear_dist, -1), 3.6))

    # 2. Rear-right straight slender arm
    right_half.extend(arm_pts_ccw(1, -1))
    right_half.append((diag_pt(1, -1, crotch_dist, +1), 3.2))

    # 3. SIGNATURE MINIMALIST TRIANGULAR AIO EAR (circled reference detail!)
    right_half.append(((ear_neck_x, -ear_neck_y), 2.4))
    right_half.append(((ear_tip_x, -ear_tip_hw), ear_tip_hw * 0.95))
    right_half.append(((ear_tip_x, +ear_tip_hw), ear_tip_hw * 0.95))
    right_half.append(((ear_neck_x, +ear_neck_y), 2.4))

    # 4. Front-right straight slender arm
    right_half.append((diag_pt(1, 1, crotch_dist, -1), 3.2))
    right_half.extend(arm_pts_ccw(1, 1))
    right_half.append((diag_pt(1, 1, root_frnt_dist, +1), 3.6))

    # 5. Front shoulder stepping straight into camera pod rails (zero overlap!)
    right_half.append(((rail_in_x + 1.6, front_shoulder_y - 1.6), 1.8))
    right_half.append(((rail_in_x, front_shoulder_y - 0.4), 0.25))
    right_half.append(((rail_in_x, cfg.cam_y_rear_bot), 0.2))
    right_half.append(((rail_out_x, cfg.cam_y_rear_bot), 0.25))
    right_half.append(((rail_out_x, cfg.cam_y_rear_bot + cfg.cam_tab_bot_len), 0.25))
    right_half.append(((rail_in_x, cfg.cam_y_rear_bot + cfg.cam_tab_bot_len), 0.2))
    right_half.append(((rail_in_x, front_nose_y - 0.8), 1.8))
    right_half.append(((0.0, front_nose_y), 2.6))

    # Mirror right half to build full CCW closed polygon
    full_pts: List[Pt] = []
    full_r: List[float] = []
    for p, r in right_half:
        full_pts.append(p)
        full_r.append(r)
    for p, r in reversed(right_half[1:-1]):
        full_pts.append((-p[0], p[1]))
        full_r.append(r)

    outer_bpts = fillet_polygon(full_pts, full_r)

    # --- Cutouts & Holes ---
    cutouts: List[List[BPt]] = []
    holes: List[Tuple[Pt, float]] = []

    # 4x motor pads: 4x M2 holes (aligned with arm axis & perpendicular)
    # + center shaft hole + outboard D-trapezoid bumper/weight-relief cutout
    for sx in (1, -1):
        for sy in (1, -1):
            mc = np.array([sx * mx, sy * my])
            u = unit(mc)
            n = np.array([-u[1], u[0]])
            holes.append((tuple(mc), cfg.motor_shaft_d / 2.0))
            bc_r = cfg.motor_bc / 2.0
            for d in (u, -u, n, -n):
                hp = mc + d * bc_r
                holes.append((tuple(hp), cfg.motor_hole_d / 2.0))
            p1 = mc + u * cfg.bumper_slot_offset - n * cfg.bumper_slot_in_hw
            p2 = mc + u * (cfg.bumper_slot_offset + cfg.bumper_slot_depth) - n * cfg.bumper_slot_out_hw
            p3 = mc + u * (cfg.bumper_slot_offset + cfg.bumper_slot_depth) + n * cfg.bumper_slot_out_hw
            p4 = mc + u * cfg.bumper_slot_offset + n * cfg.bumper_slot_in_hw
            cutouts.append(fillet_polygon([tuple(p1), tuple(p2), tuple(p3), tuple(p4)], cfg.cutout_r * 0.7))

    # Central hole
    holes.append(((0.0, 0.0), cfg.center_hole_d / 2.0))

    # 25.5x25.5 mm 45°-rotated AIO diamond mounting holes (exact 18.0312 mm radius)
    for hp in ((0.0, r_255), (0.0, -r_255), (r_255, 0.0), (-r_255, 0.0)):
        holes.append((hp, cfg.stack_hole_d / 2.0))

    # 20x20 mm square mounting holes (3.5" — M3 Ø3.2 mm inline with arms!)
    if cfg.has_20x20:
        for hx in (-10.0, 10.0):
            for hy in (-10.0, 10.0):
                holes.append(((hx, hy), cfg.stack_20_hole_d / 2.0))

    # Rear standoff holes
    holes.append(((cfg.rear_so_x, cfg.rear_so_y), cfg.so_hole_d / 2.0))
    holes.append(((-cfg.rear_so_x, cfg.rear_so_y), cfg.so_hole_d / 2.0))

    # 2x Centered battery strap slots flanking center spine (zero outer waist bulk!)
    sl2 = cfg.strap_len / 2.0
    for sx in (-1, 1):
        cutouts.append(capsule_bpts((sx * cfg.strap_x, -sl2), (sx * cfg.strap_x, sl2), cfg.strap_w))

    # SIGNATURE TRIANGULAR LIGHTENING HOLE inside each minimalist AIO mounting ear!
    tri_r = 0.65 if not is_35 else 0.75
    ear_tri = [
        (10.2 if not is_35 else 10.6, -2.5 if not is_35 else -2.9),
        (14.5 if not is_35 else 14.3,  0.0),
        (10.2 if not is_35 else 10.6, +2.5 if not is_35 else +2.9),
    ]
    for sx in (1, -1):
        cutouts.append(fillet_polygon([(sx * x, y) for (x, y) in ear_tri], tri_r))

    # Signature forward-pointing chevron-arrow center windows echoing the top-plate exoskeleton!
    for sy in (1, -1):
        if not is_35:
            win = [
                (0.0, sy * 7.6),
                (3.8, sy * 9.0),
                (2.3, sy * 13.7),
                (0.0, sy * 14.9 if sy > 0 else sy * 14.5),
                (-2.3, sy * 13.7),
                (-3.8, sy * 9.0),
            ]
        else:
            win = [
                (0.0, sy * 8.6),
                (3.3, sy * 10.2),
                (2.3, sy * 13.8),
                (0.0, sy * 15.0),
                (-2.3, sy * 13.8),
                (-3.3, sy * 10.2),
            ]
        cutouts.append(fillet_polygon(win, 0.72))

    # Rear lightening hole (skip on 2" if too tight behind aligned forward standoffs)
    if is_35:
        cutouts.append(circle_bpts((0.0, cfg.rear_hole_y), cfg.rear_hole_d / 2.0))

    # Front circular 9.5 mm buzzer hole between camera side plates (matches reference photos!)
    cutouts.append(circle_bpts((0.0, cfg.buzzer_y), cfg.buzzer_d / 2.0))

    return outer_bpts, cutouts, holes


def build_top_plate(cfg: FrameConfig):
    """
    Build top plate in XY plane (same coordinate origin as bottom plate!).
    Front lateral tabs interlock directly with the camera side plates' upper slots.
    """
    rail_in_x = cfg.cam_inner_gap / 2.0
    rail_out_x = rail_in_x + cfg.t_cam
    rear_hw = cfg.rear_so_x + cfg.so_ear_r
    rear_y = cfg.rear_so_y - cfg.so_ear_r
    front_y = cfg.cam_y_rear_top + cfg.cam_tab_top_len + (1.0 if cfg.name == "2in" else 1.2)
    w_hw = cfg.top_waist_hw
    is_35 = cfg.name == "3.5in"

    # Right half (+X >= 0) CCW from rear center to front center
    right_half: List[Tuple[Pt, float]] = [
        # Signature Flike twin-fin V-tail rear spoiler framing the antenna exit!
        ((0.0, rear_y + 2.4), 1.1),
        ((cfg.rear_so_x - 1.4, rear_y - 0.3), 1.2),
        ((rear_hw, cfg.rear_so_y - 0.8), cfg.so_ear_r * 0.82),
        ((rear_hw, cfg.rear_so_y + cfg.so_ear_r + 1.0), 1.6),
        # Faceted stealth angular waist pinch (sharp fighter-jet line, zero soft bloat!)
        ((w_hw - 1.6, -10.5 if not is_35 else -12.8), 1.5),
        ((w_hw - 0.3, -2.5 if not is_35 else -3.0), 1.6),
        ((w_hw + 0.1,  5.5 if not is_35 else  6.5), 1.6),
        # Step cleanly inside rail_in_x well BEFORE camera side plate starts (0.000 mm^3 overlap!)
        ((w_hw + 0.2, 15.0 if not is_35 else 15.6), 1.5),
        ((rail_in_x - 0.1, cfg.cam_pod_y_rear - 1.2), 0.3),
        ((rail_in_x, cfg.cam_pod_y_rear - 0.2), 0.2),
        ((rail_in_x, cfg.cam_y_rear_top), 0.2),
        ((rail_out_x, cfg.cam_y_rear_top), 0.25),
        ((rail_out_x, cfg.cam_y_rear_top + cfg.cam_tab_top_len), 0.25),
        ((rail_in_x, cfg.cam_y_rear_top + cfg.cam_tab_top_len), 0.2),
        ((rail_in_x, front_y), 0.7),
        # Sharp faceted center V-notch for camera/O4 coax routing
        ((cfg.top_front_notch_w / 2.0, front_y), 0.5),
        ((0.0, front_y - cfg.top_front_notch_d - 0.4), 0.7),
    ]

    full_pts: List[Pt] = []
    full_r: List[float] = []
    for p, r in right_half:
        full_pts.append(p)
        full_r.append(r)
    for p, r in reversed(right_half[1:-1]):
        full_pts.append((-p[0], p[1]))
        full_r.append(r)

    outer_bpts = fillet_polygon(full_pts, full_r)

    cutouts: List[List[BPt]] = []
    holes: List[Tuple[Pt, float]] = []

    # Rear standoff holes
    holes.append(((cfg.rear_so_x, cfg.rear_so_y), cfg.so_hole_d / 2.0))
    holes.append(((-cfg.rear_so_x, cfg.rear_so_y), cfg.so_hole_d / 2.0))

    # Rear antenna exit hole/mount on top plate (editable diameter & Y in config!)
    if cfg.antenna_is_hex:
        r_hex = cfg.antenna_hole_d / 2.0
        hex_pts = [
            (r_hex * math.cos(math.radians(30.0 + 60.0 * k)),
             cfg.antenna_y + r_hex * math.sin(math.radians(30.0 + 60.0 * k)))
            for k in range(6)
        ]
        cutouts.append(fillet_polygon(hex_pts, 0.7))
    else:
        holes.append(((0.0, cfg.antenna_y), cfg.antenna_hole_d / 2.0))

    # Signature Flike directional chevron-arrow spine truss pointing straight into the pod!
    if not is_35:
        chevrons = [
            # (y_center_rear, y_center_front, y_wing_back, x_wing)
            (-10.4, -5.8, 3.0, 4.0),
            ( -2.8,  2.2, 3.2, 4.7),
            (  5.2, 10.6, 3.4, 5.0),
        ]
        nose_arrow = [(0.0, 12.8), (3.6, 15.8), (3.6, 18.2), (0.0, 16.0), (-3.6, 18.2), (-3.6, 15.8)]
    else:
        chevrons = [
            (-12.6, -7.2, 3.6, 5.6),
            ( -3.8,  2.2, 4.0, 6.8),
            (  5.6, 11.8, 4.2, 7.2),
        ]
        nose_arrow = [(0.0, 14.0), (4.6, 17.2), (4.6, 19.6), (0.0, 17.0), (-4.6, 19.6), (-4.6, 17.2)]

    for (yr, yf, drop, xw) in chevrons:
        cpts = [
            (0.0, yf),
            (xw,  yf - drop),
            (xw,  yr - drop),
            (0.0, yr),
            (-xw, yr - drop),
            (-xw, yf - drop),
        ]
        cutouts.append(fillet_polygon(cpts, 0.78))
    cutouts.append(fillet_polygon(nose_arrow, 0.78))

    # CNC-ready relief slots next to 3.5" lateral tabs (>= 1.6 mm wide for 1.5 mm endmill, solid >= 2.2 mm walls!).
    # Omitted on narrow 2" nose so front locking tab root stays 100% solid 2.0 mm CF!
    if is_35:
        relief_y1 = cfg.cam_y_rear_top + 1.0
        relief_y2 = cfg.cam_y_rear_top + cfg.cam_tab_top_len - 1.0
        relief_x = 6.2
        for sx in (1, -1):
            cutouts.append(capsule_bpts((sx * relief_x, relief_y1), (sx * relief_x, relief_y2), 1.6))

    return outer_bpts, cutouts, holes


def build_camera_side_plate(cfg: FrameConfig):
    """
    Build camera side plate in 2D YZ coordinates mapped to DXF (X = Y_frame, Y = Z_frame).
    Horizontal origin matches frame Y=0 (forward = +X in DXF), vertical origin matches frame Z=0.
    Mirrored left/right side plates use the exact same cut profile (cut 2x).
    """
    is_35 = cfg.name == "3.5in"
    c = cfg.tab_fit_clear

    # Exact slot bounds from bottom & top plate tabs + slip clearance
    bot_slot_y1 = cfg.cam_y_rear_bot - c
    bot_slot_y2 = cfg.cam_y_rear_bot + cfg.cam_tab_bot_len + c
    bot_slot_z1 = 0.0 - c
    bot_slot_z2 = cfg.t_bot + c

    top_slot_y1 = cfg.cam_y_rear_top - c
    top_slot_y2 = cfg.cam_y_rear_top + cfg.cam_tab_top_len + c
    top_slot_z1 = cfg.t_bot + cfg.h_stack - c
    top_slot_z2 = cfg.t_bot + cfg.h_stack + cfg.t_top + c

    up_y, up_z = cfg.spacer_up_yz
    lo_y, lo_z = cfg.spacer_lo_yz

    # Outer silhouette (inspired directly by 1798430594758, 1798430739232 & camera_mount_side.png)
    # Follows CCW loop in (Y_frame, Z_frame)
    y_rear_bot = cfg.cam_pod_y_rear
    y_front = cfg.cam_pod_y_front
    z_bot = cfg.cam_z_bottom
    z_top = cfg.cam_z_top
    z_top_plate_mid = cfg.t_bot + cfg.h_stack + cfg.t_top / 2.0

    # --- REFERENCE-MATCHED COMPACT CAMERA SIDE PLATE (1798430594758 & 1798430441242!) ---
    # - Tight knuckled crown peak right over upper cross spacer (ZERO boxy rear slab!)
    # - Short, crisp, angular upper brow beak -> exact ref look + wide-open 40° FOV!
    # - Straight fastback roof sloping directly down into the captive top tab
    # - Clean angled front visor wall framing the triple-pill gummie window
    # - Compact beveled chin lip + tight lower heel wrapping captive dogbone bottom slot
    # - CNC-ready 1.5 mm endmill dogbone mortise slots + >= 1.6 mm slanted aero speed-vent
    prong_h = 2.05 if not is_35 else 2.25
    bot_prong_h = 2.0 if not is_35 else 2.15
    rear_spine = 2.25 if not is_35 else 2.35   # keeps >= 1.9 mm solid CF behind 45° CNC dogbones!
    rear_x_top = top_slot_y1 - rear_spine
    rear_x_bot = bot_slot_y1 - rear_spine

    # Tight rounded spacer crowns
    up_dome_r = 3.35 if not is_35 else 3.55
    lo_dome_r = 3.35 if not is_35 else 3.55
    flat_bot_z = bot_slot_z1 - bot_prong_h
    skid_kink_y = bot_slot_y2 + (1.4 if not is_35 else 1.6)

    # Compact angular upper brow beak (matches 1798430594758 proportion & wide 40° FOV!)
    brow_horn_y = up_y + (5.0 if not is_35 else 5.5)
    brow_horn_z = up_z - (0.9 if not is_35 else 1.0)
    # Compact crisp chin lip ahead of lower spacer (zero goofy surfboard overhang!)
    chin_horn_y = lo_y + (4.3 if not is_35 else 4.7)
    chin_horn_z = lo_z + (1.8 if not is_35 else 2.0)

    # Crisp angular visor V-step hugging the front of the triple-pill window
    ang_rad = math.radians(cfg.cam_slot_tilt_deg)
    axis = (-math.sin(ang_rad), math.cos(ang_rad))
    perp = (math.cos(ang_rad), math.sin(ang_rad))
    py, pz = cfg.cam_pivot_y, cfg.cam_pivot_z
    visor_top_y = py + axis[0] * (5.2 if not is_35 else 5.6) + perp[0] * (5.3 if not is_35 else 5.8)
    visor_top_z = pz + axis[1] * (5.2 if not is_35 else 5.6) + perp[1] * (5.3 if not is_35 else 5.8)
    visor_bot_y = py + axis[0] * (-5.2 if not is_35 else -5.6) + perp[0] * (6.2 if not is_35 else 6.7)
    visor_bot_z = pz + axis[1] * (-5.2 if not is_35 else -5.6) + perp[1] * (6.2 if not is_35 else 6.7)

    # Tight sculpted rear C-bay curving directly behind the window
    bay_mid_y = top_slot_y2 + (1.9 if not is_35 else 2.1)
    bay_mid_z = 0.5 * (top_slot_z1 + bot_slot_z2) + (1.0 if not is_35 else 1.2)

    outline: List[Tuple[Pt, float]] = [
        # 1. Compact captive bottom heel -> razor skid -> stealth upward tuck!
        ((rear_x_bot,               flat_bot_z),                  0.65),
        ((skid_kink_y,              flat_bot_z),                  1.3),
        # 2. Crisp faceted lower spacer wrap -> sharp angular CHIN LIP
        ((lo_y + 0.5,               lo_z - lo_dome_r),            1.4),
        ((chin_horn_y,              chin_horn_z - 1.5),           0.75),
        ((chin_horn_y - 0.3,        chin_horn_z + 0.9),           0.75),
        # 3. Clean inward sweep -> razor straight visor wall flanking triple-pill window!
        ((visor_bot_y,              visor_bot_z),                 1.25),
        ((visor_top_y,              visor_top_z),                 1.5),
        # 4. Crisp short angular UPPER BROW BEAK
        ((brow_horn_y,              brow_horn_z - 0.65),          0.70),
        ((brow_horn_y - 0.7,        brow_horn_z + 2.0),           0.90),
        # 5. Faceted fighter-jet crown knuckle over the upper cross spacer!
        ((up_y + 1.4,               up_z + up_dome_r),            1.35),
        ((up_y - 2.0,               up_z + up_dome_r + 0.1),      1.55),
        # 6. Clean steep fastback roof straight down to captive top tab
        ((rear_x_top + 1.4,         top_slot_z2 + prong_h + 1.6), 1.35),
        ((rear_x_top,               top_slot_z2 + prong_h),       0.70),
        ((rear_x_top,               top_slot_z1 - prong_h),       0.70),
        # 7. Crisp angular fighter-intake rear C-bay!
        ((bay_mid_y + 0.2,          top_slot_z1 - prong_h),       0.95),
        ((bay_mid_y + 1.7,          bay_mid_z + 1.2),             1.4),
        ((bot_slot_y2 + 1.0,        bot_slot_z2 + prong_h),       1.1),
        # 8. Horizontal bottom leg top face back to straight rear bar
        ((rear_x_bot,               bot_slot_z2 + prong_h),       0.70),
    ]

    pts = [p for p, _ in outline]
    rads = [r for _, r in outline]
    outer_bpts = fillet_polygon(pts, rads)

    cutouts: List[List[BPt]] = []
    holes: List[Tuple[Pt, float]] = []

    # 2x cross spacer mounting holes (upper & lower M2.2)
    holes.append(((up_y, up_z), cfg.spacer_hole_d / 2.0))
    holes.append(((lo_y, lo_z), cfg.spacer_hole_d / 2.0))

    # CNC-ready captive mortise slots with 45° dogbone corner reliefs (clears Ø1.5 mm endmill!)
    def dogbone_slot_bpts(x1: float, y1: float, x2: float, y2: float, ext: float = 0.34, span: float = 0.62) -> List[BPt]:
        pts_d = [
            (x1 + span, y1),
            (x2 - span, y1),
            (x2 + ext,  y1 + 0.08),
            (x2 + ext,  y1 + 0.56),
            (x2,        y1 + 0.90),
            (x2,        y2 - 0.90),
            (x2 + ext,  y2 - 0.56),
            (x2 + ext,  y2 - 0.08),
            (x2 - span, y2),
            (x1 + span, y2),
            (x1 - ext,  y2 - 0.08),
            (x1 - ext,  y2 - 0.56),
            (x1,        y2 - 0.90),
            (x1,        y1 + 0.90),
            (x1 - ext,  y1 + 0.56),
            (x1 - ext,  y1 + 0.08),
        ]
        return fillet_polygon(pts_d, 0.24)

    cutouts.append(dogbone_slot_bpts(bot_slot_y1, bot_slot_z1, bot_slot_y2, bot_slot_z2))
    cutouts.append(dogbone_slot_bpts(top_slot_y1, top_slot_z1, top_slot_y2, top_slot_z2))

    # Signature triple-pill zigzag window w/ slimmer athletic flex-necks (1798430594758!)
    lobe_hw = 4.25 if not is_35 else 4.65
    neck_hw = 1.40 if not is_35 else 1.55
    cap_ext = 2.55 if not is_35 else 2.85
    zig_off = 0.70 if not is_35 else 0.80

    def loc(s_along: float, s_perp: float) -> Pt:
        return (py + axis[0] * s_along + perp[0] * s_perp,
                pz + axis[1] * s_along + perp[1] * s_perp)

    window_poly: List[Tuple[Pt, float]] = [
        (loc(-8.0 - cap_ext, -lobe_hw * 0.50 + zig_off), 2.1),
        (loc(-8.0 - cap_ext, +lobe_hw * 0.50 + zig_off), 2.1),
        (loc(-8.0, +lobe_hw + zig_off), 2.1),
        (loc(-4.4, +neck_hw), 1.15),
        (loc(-2.0, +lobe_hw - zig_off * 0.45), 1.85),
        (loc(+2.0, +lobe_hw - zig_off * 0.45), 1.85),
        (loc(+4.4, +neck_hw), 1.15),
        (loc(+8.0, +lobe_hw - zig_off), 2.1),
        (loc(+8.0 + cap_ext, +lobe_hw * 0.50 - zig_off), 2.1),
        (loc(+8.0 + cap_ext, -lobe_hw * 0.50 - zig_off), 2.1),
        (loc(+8.0, -lobe_hw - zig_off), 2.1),
        (loc(+4.4, -neck_hw), 1.15),
        (loc(+2.0, -lobe_hw - zig_off * 0.45), 1.85),
        (loc(-2.0, -lobe_hw - zig_off * 0.45), 1.85),
        (loc(-4.4, -neck_hw), 1.15),
        (loc(-8.0, -lobe_hw + zig_off), 2.1),
    ]
    w_pts = [p for p, _ in window_poly]
    w_rads = [r for _, r in window_poly]
    cutouts.append(fillet_polygon(w_pts, w_rads))

    # Signature Flike dual canopy vents: lower shark-gill + upper-rear fastback intake!
    if not is_35:
        v1 = (bot_slot_y2 + 3.6, bot_slot_z2 + 2.7)
        v2 = (bot_slot_y2 + 5.1, bot_slot_z2 + 7.2)
        cutouts.append(capsule_bpts(v1, v2, 1.6))
        # Upper-rear stealth canopy intake tucked cleanly in the dead CF fin above the top tab
        u_in = [
            (top_slot_y1 + 3.8, top_slot_z2 + 2.5),
            (top_slot_y2 + 1.8, top_slot_z2 + 2.5),
            (top_slot_y2 + 2.9, top_slot_z2 + 6.4),
            (top_slot_y1 + 6.6, top_slot_z2 + 5.6),
        ]
        cutouts.append(fillet_polygon(u_in, 0.78))
    else:
        v1 = (bot_slot_y2 + 4.0, bot_slot_z2 + 2.9)
        v2 = (bot_slot_y2 + 5.8, bot_slot_z2 + 8.4)
        cutouts.append(capsule_bpts(v1, v2, 1.8))
        u_in = [
            (top_slot_y1 + 4.0, top_slot_z2 + 2.7),
            (top_slot_y2 + 2.0, top_slot_z2 + 2.7),
            (top_slot_y2 + 3.6, top_slot_z2 + 7.6),
            (top_slot_y1 + 7.4, top_slot_z2 + 6.6),
        ]
        cutouts.append(fillet_polygon(u_in, 0.85))

    return outer_bpts, cutouts, holes


# ---------------------------------------------------------------------------
# DXF writer (strict 1:1 mm, closed LWPOLYLINE loops w/ true bulge arcs)
# ---------------------------------------------------------------------------

def add_plate_to_msp(msp, outer_bpts, cutouts, holes, offset=(0.0, 0.0), cut_layer="CUT", hole_layer="CUT"):
    ox, oy = offset
    # Outer loop
    pts = [(x + ox, y + oy, 0.0, 0.0, b) for (x, y, b) in outer_bpts]
    msp.add_lwpolyline(pts, format="xyseb", close=True, dxfattribs={"layer": cut_layer})
    # Inner cutouts
    for loop in cutouts:
        cpts = [(x + ox, y + oy, 0.0, 0.0, b) for (x, y, b) in loop]
        msp.add_lwpolyline(cpts, format="xyseb", close=True, dxfattribs={"layer": cut_layer})
    # True CAD circles for drilled holes (cleanest for CAM + Blender!)
    for (cx, cy), r in holes:
        msp.add_circle((cx + ox, cy + oy), r, dxfattribs={"layer": hole_layer})


def new_mm_dxf() -> ezdxf.document.Drawing:
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    doc.header["$INSUNITS"] = 4  # millimeters
    doc.layers.add("CUT", color=7)
    doc.layers.add("LABELS", color=3)
    return doc


def compute_plate_area_mm2(outer_bpts, cutouts, holes) -> float:
    a = abs(polygon_area(sample_bpts(outer_bpts, 16)))
    for c in cutouts:
        a -= abs(polygon_area(sample_bpts(c, 16)))
    for _, r in holes:
        a -= math.pi * r * r
    return a


def bbox_bpts(bpts) -> Tuple[float, float, float, float]:
    pts = sample_bpts(bpts, 12)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def write_frame_dxfs(cfg: FrameConfig, out_dir: str):
    bot = build_bottom_plate(cfg)
    top = build_top_plate(cfg)
    cam = build_camera_side_plate(cfg)

    prefix = cfg.name
    files = [
        (f"{prefix}_bottom_plate_{cfg.t_bot:.1f}mm.dxf", bot, cfg.t_bot, 1),
        (f"{prefix}_top_plate_{cfg.t_top:.1f}mm.dxf", top, cfg.t_top, 1),
        (f"{prefix}_camera_side_plate_{cfg.t_cam:.1f}mm.dxf", cam, cfg.t_cam, 2),
    ]

    total_carbon_g = 0.0
    density_g_cm3 = 1.58  # 3K matte carbon fiber typical density
    stats = {}
    for fname, (outer, cutouts, holes), thick, qty in files:
        doc = new_mm_dxf()
        add_plate_to_msp(doc.modelspace(), outer, cutouts, holes)
        fpath = os.path.join(out_dir, fname)
        doc.saveas(fpath)

        area_mm2 = compute_plate_area_mm2(outer, cutouts, holes)
        vol_cm3 = (area_mm2 * thick) / 1000.0
        mass_g = vol_cm3 * density_g_cm3 * qty
        total_carbon_g += mass_g
        bb = bbox_bpts(outer)
        stats[fname] = {
            "bbox_w": bb[2] - bb[0],
            "bbox_h": bb[3] - bb[1],
            "area_mm2": area_mm2,
            "mass_g": mass_g,
            "qty": qty,
            "thick": thick,
        }

    # Also write a combined sheet DXF with LABELS on a separate non-cut layer
    sheet = new_mm_dxf()
    msp = sheet.modelspace()
    bb_b = bbox_bpts(bot[0])
    bb_t = bbox_bpts(top[0])
    bb_c = bbox_bpts(cam[0])
    gap = 12.0

    ox_b, oy_b = -bb_b[0], -bb_b[1]
    add_plate_to_msp(msp, *bot, offset=(ox_b, oy_b))
    msp.add_text(f"{cfg.name} BOTTOM ({cfg.t_bot}mm) x1", dxfattribs={"layer": "LABELS", "height": 3.5}).set_placement((ox_b, -7.0))

    ox_t = (bb_b[2] - bb_b[0]) + gap - bb_t[0]
    oy_t = (bb_b[3] - bb_b[1]) / 2.0 - (bb_t[3] + bb_t[1]) / 2.0
    add_plate_to_msp(msp, *top, offset=(ox_t, oy_t))
    msp.add_text(f"{cfg.name} TOP ({cfg.t_top}mm) x1", dxfattribs={"layer": "LABELS", "height": 3.5}).set_placement((ox_t + bb_t[0], oy_t + bb_t[1] - 7.0))

    ox_c = (bb_b[2] - bb_b[0]) + gap + (bb_t[2] - bb_t[0]) + gap - bb_c[0]
    oy_c1 = 0.0 - bb_c[1]
    add_plate_to_msp(msp, *cam, offset=(ox_c, oy_c1))
    oy_c2 = (bb_c[3] - bb_c[1]) + gap - bb_c[1]
    add_plate_to_msp(msp, *cam, offset=(ox_c, oy_c2))
    msp.add_text(f"{cfg.name} CAM SIDE ({cfg.t_cam}mm) x2", dxfattribs={"layer": "LABELS", "height": 3.5}).set_placement((ox_c + bb_c[0], -7.0))

    sheet.saveas(os.path.join(out_dir, f"{prefix}_ALL_PLATES_sheet.dxf"))
    return bot, top, cam, stats, total_carbon_g


# ---------------------------------------------------------------------------
# Verification previews (matplotlib)
# ---------------------------------------------------------------------------

def draw_plate_ax(ax, outer, cutouts, holes, color="#1f2937", edge="#111827", title="", show_props=None, cam_overlay=None):
    outer_xy = sample_bpts(outer, 20)
    poly = mpatches.Polygon(outer_xy, closed=True, facecolor=color, edgecolor=edge, linewidth=1.2, alpha=0.92, zorder=2)
    ax.add_patch(poly)
    for c in cutouts:
        cxy = sample_bpts(c, 16)
        ax.add_patch(mpatches.Polygon(cxy, closed=True, facecolor="white", edgecolor=edge, linewidth=0.9, zorder=3))
    for (hx, hy), r in holes:
        ax.add_patch(mpatches.Circle((hx, hy), r, facecolor="white", edgecolor="#dc2626", linewidth=0.8, zorder=4))

    if show_props:
        prop_r, sx_m, sy_m = show_props
        for sx in (1, -1):
            for sy in (1, -1):
                ax.add_patch(mpatches.Circle((sx * sx_m, sy * sy_m), prop_r, facecolor="#38bdf8", edgecolor="#0284c7",
                                             linewidth=1.0, linestyle="--", alpha=0.14, zorder=1))
    if cam_overlay:
        inner_x, outer_x, y1, y2 = cam_overlay
        for sx in (1, -1):
            x_lo = min(sx * inner_x, sx * outer_x)
            ax.add_patch(mpatches.Rectangle((x_lo, y1), abs(outer_x - inner_x), y2 - y1,
                                            facecolor="#f59e0b", edgecolor="#b45309", linewidth=0.9, alpha=0.45, zorder=5))

    xs = [p[0] for p in outer_xy]
    ys = [p[1] for p in outer_xy]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    if show_props:
        prop_r, sx_m, sy_m = show_props
        min_x = min(min_x, -sx_m - prop_r)
        max_x = max(max_x, sx_m + prop_r)
        min_y = min(min_y, -sy_m - prop_r)
        max_y = max(max_y, sy_m + prop_r)
    if cam_overlay:
        _, _, y1, y2 = cam_overlay
        min_y = min(min_y, y1)
        max_y = max(max_y, y2)
    pad = max(max_x - min_x, max_y - min_y) * 0.08
    ax.set_xlim(min_x - pad, max_x + pad)
    ax.set_ylim(min_y - pad, max_y + pad)
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True, linestyle=":", alpha=0.35)
    ax.set_title(title, fontsize=10, fontweight="bold")
    ax.set_xlabel("mm")
    ax.set_ylabel("mm")


def cam_gummie_spec(cfg: FrameConfig) -> dict:
    """Single source of truth for realistic, support-free FDM TPU 95A camera pod gummies."""
    is_35 = cfg.name == "3.5in"
    lobe_hw = 4.25 if not is_35 else 4.65
    neck_hw = 1.40 if not is_35 else 1.55
    cap_ext = 2.55 if not is_35 else 2.85
    zig_off = 0.70 if not is_35 else 0.80
    fit_clear = 0.10          # per-side radial slip gap inside 2.0 mm CF window (0.20 mm total)
    flange_thick = 0.80       # outer retention flange proud of CF outer face (4x 0.2mm / 5x 0.16mm)
    flange_overhang = 0.55    # crisp tight radial lip showing woven CF border (ref 1798430594758!)
    lead_in_chamfer = 0.35    # 45° insertion chamfer at inner face (flush w/ CF inner wall!)
    slot_w = 2.30             # M2 shaft (2.0 mm) + 0.30 mm FDM TPU bore tolerance
    wall_min = 1.25           # >= 3 perimeters on 0.4 mm nozzle
    # Per-slot lengths verified >= 1.25 mm (>= 3.1 perimeters @ 0.4 mm nozzle) in the CF-fit neck!
    slot_len_mid = 5.40 if not is_35 else 6.20
    slot_len_outer = 4.00 if not is_35 else 4.60
    return {
        "lobe_hw": lobe_hw,
        "neck_hw": neck_hw,
        "cap_ext": cap_ext,
        "zig_off": zig_off,
        "fit_clear": fit_clear,
        "flange_thick": flange_thick,
        "flange_overhang": flange_overhang,
        "neck_height": cfg.t_cam,       # flush at CF inner plane -> zero intrusion on 14/19 mm cam!
        "total_height": round(flange_thick + cfg.t_cam, 3),
        "lead_in_chamfer": lead_in_chamfer,
        "slot_w": slot_w,
        "slot_len": slot_len_mid,
        "slot_len_outer": slot_len_outer,
        "wall_min_target": wall_min,
        "material": "TPU 95A (0.4 mm nozzle, 0.16 mm layers, 3 walls, 100% rectilinear infill, NO supports)",
        "screw_spec": "M2x5 or M2x6 button-head (+ optional M2 washer) — 2.2-3.2 mm thread engagement",
        # Slot centers in (s_along, s_perp) frame tilted at cam_slot_tilt_deg
        "slots": [
            {"name": "top_O4",  "s_along": +8.0, "s_perp": -zig_off,        "slot_len": slot_len_outer},
            {"name": "mid_cam", "s_along":  0.0, "s_perp": -zig_off * 0.45, "slot_len": slot_len_mid},
            {"name": "bot_O4",  "s_along": -8.0, "s_perp": +zig_off,        "slot_len": slot_len_outer},
        ],
    }


def draw_gummie_2d_overlay(ax, cfg: FrameConfig, gspec: dict, draw_legend=True):
    """Draw realistic TPU camera gummie slots aligned to exact zigzag lobe centers."""
    py, pz = cfg.cam_pivot_y, cfg.cam_pivot_z
    ang = math.radians(cfg.cam_slot_tilt_deg)
    axis = (-math.sin(ang), math.cos(ang))
    perp = (math.cos(ang), math.sin(ang))
    for idx, sl in enumerate(gspec["slots"]):
        sa, sp = sl["s_along"], sl["s_perp"]
        span = sl["slot_len"] - gspec["slot_w"]
        p1 = (py + axis[0] * sa + perp[0] * (sp - span * 0.5),
              pz + axis[1] * sa + perp[1] * (sp - span * 0.5))
        p2 = (py + axis[0] * sa + perp[0] * (sp + span * 0.5),
              pz + axis[1] * sa + perp[1] * (sp + span * 0.5))
        cap = sample_bpts(capsule_bpts(p1, p2, gspec["slot_w"]), 14)
        lbl = "TPU M2 slot (2.3 mm)" if (draw_legend and idx == 0) else None
        ax.add_patch(mpatches.Polygon(cap, closed=True, facecolor="#f59e0b", alpha=0.45,
                                      edgecolor="#b45309", linewidth=1.0, zorder=5.5, label=lbl))


def render_gummies_spec_sheet(frames_data: list, out_path: str):
    """Render clean 2x2 engineering spec sheet for 2in & 3.5in TPU camera pod gummies."""
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.2), dpi=160)
    for row, (cfg, cam, gspec) in enumerate(frames_data):
        outer, cuts, holes = cam
        win_xy = sample_bpts(cuts[2], 18)
        ax = axes[row, 0]
        # Draw zoomed carbon side plate window + TPU neck fit + outer flange
        ax.add_patch(mpatches.Polygon(sample_bpts(outer, 16), closed=True, facecolor="#334155",
                                      edgecolor="#0f172a", linewidth=1.0, alpha=0.35, zorder=1, label="CF side plate"))
        ax.add_patch(mpatches.Polygon(win_xy, closed=True, facecolor="white",
                                      edgecolor="#0f172a", linewidth=1.3, zorder=2, label="CF 3-lobe window"))
        # Approximate visual neck (-0.10 mm) & outer flange (+0.85 mm) normals
        def offset_closed(pts, delta):
            n = len(pts)
            out = []
            # Ensure CCW orientation for outward normal
            area = sum(pts[i][0]*pts[(i+1)%n][1] - pts[(i+1)%n][0]*pts[i][1] for i in range(n))
            sgn = 1.0 if area > 0 else -1.0
            for i in range(n):
                p_prev, p_cur, p_next = pts[(i-1)%n], pts[i], pts[(i+1)%n]
                e1 = (p_cur[0]-p_prev[0], p_cur[1]-p_prev[1])
                e2 = (p_next[0]-p_cur[0], p_next[1]-p_cur[1])
                l1, l2 = math.hypot(*e1) or 1.0, math.hypot(*e2) or 1.0
                n1 = (sgn*e1[1]/l1, -sgn*e1[0]/l1)
                n2 = (sgn*e2[1]/l2, -sgn*e2[0]/l2)
                nx, ny = n1[0]+n2[0], n1[1]+n2[1]
                ln = math.hypot(nx, ny) or 1.0
                nx, ny = nx/ln, ny/ln
                dot = max(0.5, nx*n1[0] + ny*n1[1])
                out.append((p_cur[0] + nx*delta/dot, p_cur[1] + ny*delta/dot))
            return out

        flange_xy = offset_closed(win_xy, gspec["flange_overhang"])
        neck_xy = offset_closed(win_xy, -gspec["fit_clear"])
        ax.add_patch(mpatches.Polygon(flange_xy, closed=True, facecolor="#f59e0b", alpha=0.22,
                                      edgecolor="#d97706", linewidth=1.2, linestyle="--", zorder=1.8,
                                      label=f"Outer flange (+{gspec['flange_overhang']:.2f} mm)"))
        ax.add_patch(mpatches.Polygon(neck_xy, closed=True, facecolor="#fbbf24", alpha=0.72,
                                      edgecolor="#92400e", linewidth=1.1, zorder=3,
                                      label=f"TPU neck (-{gspec['fit_clear']:.2f} mm fit gap)"))
        # Cut slots white on top
        py, pz = cfg.cam_pivot_y, cfg.cam_pivot_z
        ang = math.radians(cfg.cam_slot_tilt_deg)
        axis = (-math.sin(ang), math.cos(ang))
        perp = (math.cos(ang), math.sin(ang))
        for sl in gspec["slots"]:
            sa, sp = sl["s_along"], sl["s_perp"]
            span = sl["slot_len"] - gspec["slot_w"]
            p1 = (py + axis[0]*sa + perp[0]*(sp-span*0.5), pz + axis[1]*sa + perp[1]*(sp-span*0.5))
            p2 = (py + axis[0]*sa + perp[0]*(sp+span*0.5), pz + axis[1]*sa + perp[1]*(sp+span*0.5))
            ax.add_patch(mpatches.Polygon(sample_bpts(capsule_bpts(p1, p2, gspec["slot_w"]), 14),
                                          closed=True, facecolor="white", edgecolor="#92400e", linewidth=1.1, zorder=4))
        for sp_pt in (cfg.spacer_up_yz, cfg.spacer_lo_yz):
            ax.add_patch(mpatches.Circle(sp_pt, 2.25, facecolor="#dc2626", edgecolor="#7f1d1d", alpha=0.75, zorder=5))
        xs = [p[0] for p in flange_xy]; ys = [p[1] for p in flange_xy]
        pad = 6.5
        ax.set_xlim(min(xs)-pad, max(xs)+pad)
        ax.set_ylim(min(ys)-pad, max(ys)+pad)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(True, linestyle=":", alpha=0.35)
        ax.set_title(f"{cfg.name} TPU Gummie Fit Plan — 20° Zigzag (L/R mirrored)\n"
                     f"O4 slots: {gspec['slot_len_outer']:.1f}x{gspec['slot_w']:.1f} | Mid: {gspec['slot_len']:.1f}x{gspec['slot_w']:.1f} mm | Min neck wall: {gspec['wall_min_target']:.2f} mm",
                     fontsize=9.2, fontweight="bold")
        ax.set_xlabel("Frame Y (mm)")
        ax.set_ylabel("Frame Z (mm)")
        ax.legend(loc="lower left", fontsize=6.5, framealpha=0.92)

        # Right column: true cross-section through lobe + CF wall + camera body!
        ax2 = axes[row, 1]
        ft = gspec["flange_thick"]
        ov = gspec["flange_overhang"]
        fc = gspec["fit_clear"]
        ch = gspec["lead_in_chamfer"]
        tcf = cfg.t_cam
        hw = gspec["lobe_hw"]
        sr = gspec["slot_w"] / 2.0
        cam_w = 14.0 if cfg.name == "2in" else 19.0
        cam_gap = (cfg.cam_inner_gap - cam_w) / 2.0

        # Draw Z_print coordinates: X_axis = lobe radial mm, Y_axis = depth through plate (0 = print bed outer face)
        # Carbon fiber walls (spanning y = ft .. ft+tcf, outside x = ±hw)
        for sgn in (-1, 1):
            ax2.add_patch(mpatches.Rectangle((sgn*hw if sgn>0 else -hw-3.8, ft), 3.8, tcf,
                                             facecolor="#334155", edgecolor="#0f172a", hatch="///", alpha=0.85,
                                             label="2.0 mm CF plate" if sgn==1 else None))
            # Half cross-section of TPU gummie (positive and negative side of slot!)
            if sgn == 1:
                prof = [
                    (sr, 0.0), (hw + ov, 0.0), (hw + ov, ft),
                    (hw - fc, ft), (hw - fc, ft + tcf - ch),
                    (hw - fc - ch, ft + tcf), (sr, ft + tcf),
                ]
            else:
                prof = [
                    (-sr, 0.0), (-(hw + ov), 0.0), (-(hw + ov), ft),
                    (-(hw - fc), ft), (-(hw - fc), ft + tcf - ch),
                    (-(hw - fc - ch), ft + tcf), (-sr, ft + tcf),
                ]
            ax2.add_patch(mpatches.Polygon(prof, closed=True, facecolor="#fbbf24", edgecolor="#92400e",
                                           linewidth=1.3, alpha=0.9, label="TPU 95A gummie" if sgn==1 else None))
        # Camera body edge (at y = ft + tcf + cam_gap)
        ax2.add_patch(mpatches.Rectangle((-hw - 2.0, ft + tcf + cam_gap), 2*(hw+2.0), 1.6,
                                         facecolor="#60a5fa", edgecolor="#1d4ed8", alpha=0.45,
                                         label=f"{cam_w:.0f} mm cam edge (+{cam_gap:.2f} mm gap)"))
        # Bed reference line
        ax2.axhline(0.0, color="#16a34a", linestyle="-", linewidth=2.0, label="Print bed Z=0 (NO supports)")
        # Dimension annotations
        ax2.annotate(f"Flange {ft:.2f} mm\n(+{ov:.2f} lip)", xy=(hw+ov/2, ft/2), xytext=(hw+0.6, -1.05),
                     fontsize=7.2, ha="center", arrowprops=dict(arrowstyle="->", lw=0.8))
        ax2.annotate(f"Fit gap\n{fc:.2f} mm/side", xy=(hw-fc/2, ft+tcf*0.5), xytext=(hw+0.6, ft+tcf+1.4),
                     fontsize=7.0, ha="center", color="#b91c1c", fontweight="bold",
                     bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#dc2626", lw=0.7, alpha=0.95),
                     arrowprops=dict(arrowstyle="->", lw=0.9, color="#dc2626"))
        ax2.annotate(f"M2 slot\n{gspec['slot_w']:.2f} mm", xy=(0, ft*0.5), xytext=(0, ft+tcf+2.3),
                     fontsize=7.2, ha="center", arrowprops=dict(arrowstyle="->", lw=0.8))
        ax2.annotate(f"0.35x45°\nlead-in", xy=(hw-fc-ch/2, ft+tcf-ch/2), xytext=(hw-1.3, ft+tcf+2.1),
                     fontsize=6.8, ha="center", arrowprops=dict(arrowstyle="->", lw=0.7))
        ax2.set_xlim(-hw-4.2, hw+4.6)
        ax2.set_ylim(-1.6, ft + tcf + 3.4)
        ax2.set_aspect("equal", adjustable="box")
        ax2.grid(True, linestyle=":", alpha=0.35)
        ax2.set_title(f"{cfg.name} Cross-Section Through Slot (total height {gspec['total_height']:.2f} mm)\n"
                      f"Flush inner face -> zero intrusion on {cam_w:.0f} mm cam | Use M2x5/M2x6",
                      fontsize=9.5, fontweight="bold")
        ax2.set_xlabel("Radial across lobe (mm)")
        ax2.set_ylabel("Print Z / depth (mm)")
        ax2.legend(loc="lower left", fontsize=6.5, framealpha=0.92)

    plt.tight_layout()
    plt.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def render_frame_preview(cfg: FrameConfig, bot, top, cam, total_carbon_g: float, out_path: str):
    fig, axes = plt.subplots(1, 3, figsize=(17, 6.2), dpi=160)
    s = cfg.wheelbase / (2.0 * math.sqrt(2.0))
    mx = cfg.motor_x if cfg.motor_x > 0 else s
    my = cfg.motor_y if cfg.motor_y > 0 else s
    prop_r = cfg.prop_in * 25.4 / 2.0
    rail_in = cfg.cam_inner_gap / 2.0
    rail_out = rail_in + cfg.t_cam

    draw_plate_ax(
        axes[0], *bot,
        color="#263140",
        title=f"{cfg.name} Bottom Plate ({cfg.t_bot} mm)\n{cfg.wheelbase:.1f} mm Squished-X | Est. Total CF: {total_carbon_g:.1f} g",
        show_props=(prop_r, mx, my),
        cam_overlay=(rail_in, rail_out, cfg.cam_pod_y_rear, cfg.cam_pod_y_front),
    )
    # Mark exact clearances on bottom plate view
    cam_gap = mx - rail_out - prop_r
    axes[0].text(0, -my - prop_r * 0.12, f"Prop->Cam gap: +{cam_gap:.2f} mm", ha="center", va="top",
                 fontsize=8, color="#0369a1", fontweight="bold")

    draw_plate_ax(
        axes[1], *top,
        color="#3f2f3d",
        title=f"{cfg.name} Top Plate ({cfg.t_top} mm)\n15 mm slam + Ø{cfg.antenna_hole_d:.1f} mm rear antenna",
        show_props=(prop_r, mx, my),
        cam_overlay=(rail_in, rail_out, cfg.cam_pod_y_rear, cfg.cam_pod_y_front),
    )
    rear_gap = math.hypot(mx - cfg.rear_so_x, (-my) - cfg.rear_so_y) - cfg.so_ear_r - prop_r
    axes[1].text(0, cfg.rear_so_y - 10, f"Rear top ear->Prop: {rear_gap:+.2f} mm", ha="center", fontsize=8,
                 color="#0369a1", fontweight="bold")

    draw_plate_ax(
        axes[2], *cam,
        color="#1f3b3a",
        title=f"{cfg.name} Camera Side Plate ({cfg.t_cam} mm, x2)\n{cfg.cam_slot_tilt_deg:.0f}° acro pod + triple-pill TPU",
    )
    # Overlay O4 Lite camera adapter (11 mm deep x 20 mm tall + lens stub) at 20, 28, and 45 deg!
    cx, cy = cfg.cam_pivot_y, cfg.cam_pivot_z
    for tilt_deg, color, ls, lbl in (
        (20.0, "#2563eb", "-",  "O4 Lite @ 20°"),
        (28.0, "#f59e0b", "--", "O4 Lite @ 28°"),
        (45.0, "#ef4444", ":",  "O4 Lite @ 45°"),
    ):
        ang = math.radians(tilt_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        body_c = [(-5.5, -10.0), (5.5, -10.0), (5.5, 10.0), (-5.5, 10.0)]
        b_rot = [(cx + u * ca - v * sa, cy + u * sa + v * ca) for u, v in body_c]
        axes[2].add_patch(mpatches.Polygon(b_rot, closed=True, facecolor="none", edgecolor=color,
                                           linewidth=1.35, linestyle=ls, zorder=6, label=lbl))
        lens_c = [(5.5, -4.2), (7.5, -4.2), (7.5, 4.2), (5.5, 4.2)]
        l_rot = [(cx + u * ca - v * sa, cy + u * sa + v * ca) for u, v in lens_c]
        axes[2].add_patch(mpatches.Polygon(l_rot, closed=True, facecolor=color, alpha=0.14,
                                           edgecolor=color, linewidth=0.9, zorder=6))
        for d in (-8.0, 8.0):
            axes[2].add_patch(mpatches.Circle((cx - d * sa, cy + d * ca), 0.72,
                                              facecolor=color, edgecolor="white", linewidth=0.5, zorder=7))

    # Full-size 19x19 mm Micro camera overlay on 3.5" (@ 28°)
    if cfg.name == "3.5in":
        m_corners = [(-9.5, -9.5), (9.5, -9.5), (9.5, 9.5), (-9.5, 9.5)]
        m_rot = [(cx + rotate_pt(p, cfg.cam_slot_tilt_deg)[0], cy + rotate_pt(p, cfg.cam_slot_tilt_deg)[1]) for p in m_corners]
        axes[2].add_patch(mpatches.Polygon(m_rot, closed=True, facecolor="none", edgecolor="#9333ea",
                                           linewidth=1.35, linestyle=(0, (5, 2, 1, 2)), zorder=6,
                                           label=f"Micro 19x19 @ {cfg.cam_slot_tilt_deg:.0f}°"))

    # Analog nano camera proxy (14x14 mm centered on pivot @ tilt)
    a_corners = [(-6.0, -7.0), (6.0, -7.0), (6.0, 7.0), (-6.0, 7.0)]
    a_rot = [(cx + rotate_pt(p, cfg.cam_slot_tilt_deg)[0], cy + rotate_pt(p, cfg.cam_slot_tilt_deg)[1]) for p in a_corners]
    axes[2].add_patch(mpatches.Polygon(a_rot, closed=True, facecolor="none", edgecolor="#22c55e",
                                       linewidth=1.2, linestyle="-.", zorder=6, label="Analog Nano 14mm"))
    # Show top & bottom plate edges intersecting the side plate tabs!
    axes[2].add_patch(mpatches.Rectangle((cfg.cam_y_rear_bot - 14, 0.0), 14 + cfg.cam_tab_bot_len, cfg.t_bot,
                                         facecolor="#3b82f6", alpha=0.35, edgecolor="#1d4ed8", zorder=5, label="Bottom plate"))
    axes[2].add_patch(mpatches.Rectangle((cfg.cam_y_rear_top - 14, cfg.t_bot + cfg.h_stack), 14 + cfg.cam_tab_top_len, cfg.t_top,
                                         facecolor="#ef4444", alpha=0.35, edgecolor="#b91c1c", zorder=5, label="Top plate"))
    # Draw realistic TPU gummie 3-slot overlay
    draw_gummie_2d_overlay(axes[2], cfg, cam_gummie_spec(cfg), draw_legend=True)
    # Show spacer cross-sections (OD 4.5 mm stiffer anti-jello cross spacers)
    for sy_p, lbl in [(cfg.spacer_up_yz, "Cross spacer (OD 4.5)"), (cfg.spacer_lo_yz, None)]:
        axes[2].add_patch(mpatches.Circle(sy_p, 2.25, facecolor="#94a3b8", edgecolor="#0f172a", linewidth=0.9, zorder=7, label=lbl))
    axes[2].legend(loc="lower left", fontsize=6.5, framealpha=0.9)
    axes[2].set_xlabel("Frame Y (forward →, mm)")
    axes[2].set_ylabel("Frame Z (up ↑, mm)")

    plt.tight_layout()
    plt.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def main():
    base_dir = "/home/milind/Designs/flike/dxf_output"
    prev_dir = os.path.join(base_dir, "previews")
    os.makedirs(prev_dir, exist_ok=True)

    geom_export = {}
    gummie_frames = []
    for cfg in (make_2in_config(), make_35in_config()):
        bot, top, cam, stats, total_g = write_frame_dxfs(cfg, base_dir)
        gspec = cam_gummie_spec(cfg)
        gummie_frames.append((cfg, cam, gspec))
        render_frame_preview(cfg, bot, top, cam, total_g, os.path.join(prev_dir, f"{cfg.name}_plates_preview.png"))
        geom_export[cfg.name] = {
            "cfg": asdict(cfg),
            "gummie": gspec,
            "bot": {"outer": bot[0], "cutouts": bot[1], "holes": bot[2]},
            "top": {"outer": top[0], "cutouts": top[1], "holes": top[2]},
            "cam": {"outer": cam[0], "cutouts": cam[1], "holes": cam[2]},
        }
        print(f"\n=== {cfg.name.upper()} FRAME (Est. Carbon Only @ 1.58 g/cm^3: {total_g:.2f} g) ===")
        for k, v in stats.items():
            print(f"  {k:38s} | {v['bbox_w']:6.1f} x {v['bbox_h']:5.1f} mm | {v['thick']} mm x{v['qty']} | {v['mass_g']:5.2f} g")

    json_path = os.path.join(base_dir, "frames_geometry.json")
    with open(json_path, "w") as f:
        json.dump(geom_export, f, indent=2)
    render_gummies_spec_sheet(gummie_frames, os.path.join(prev_dir, "camera_gummies_spec.png"))

    print("\nAll DXF files, frames_geometry.json & previews written to:", base_dir)


if __name__ == "__main__":
    main()
