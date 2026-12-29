#!/usr/bin/env python3
"""
FreeCAD headless script (freecadcmd) to build true NURBS B-Rep 3D assembled
frames (2" True-X 105 mm and 3.5" True-X 162 mm) from frames_geometry.json,
using exact circular arcs (Part.Arc) derived from DXF bulge values.

Exports per size into /home/milind/Designs/flike/assembled_output/:
  - {name}_frame_assembled.step  (color-coded multi-solid STEP assembly)
  - {name}_frame_assembled.FCStd (native FreeCAD assembly)
  - parts_stl/{name}_*.stl       (crisp high-res meshes per part for Blender)
"""

import json
import math
import os
import sys

import FreeCAD as App
import Mesh
import MeshPart
import Part


def bpts_to_wire(bpts, z_offset=0.0):
    """Convert closed (x, y, bulge) polyline into an exact FreeCAD Part.Wire."""
    edges = []
    n = len(bpts)
    for i in range(n):
        x1, y1, b = bpts[i]
        x2, y2, _ = bpts[(i + 1) % n]
        chord = math.hypot(x2 - x1, y2 - y1)
        if chord < 1e-6:
            continue
        p1 = App.Vector(x1, y1, z_offset)
        p2 = App.Vector(x2, y2, z_offset)
        if abs(b) < 1e-7:
            edges.append(Part.LineSegment(p1, p2).toShape())
        else:
            # Exact midpoint on circular arc from DXF bulge b = tan(theta/4)
            theta = 4.0 * math.atan(b)
            # Signed sagitta from chord midpoint to arc midpoint:
            # sag = (chord / 2) * b (pointing right of chord for b<0, left for b>0? Wait: check!)
            # Standard DXF: for CCW chord (p1->p2), positive bulge bows to the RIGHT of chord
            # (outward on CCW polygon -> center is to the LEFT). Let's verify using exact center!
            r = chord / (2.0 * math.sin(abs(theta) / 2.0))
            mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            ux, uy = (x2 - x1) / chord, (y2 - y1) / chord
            nx, ny = -uy, ux  # left normal
            h = (chord / 2.0) / math.tan(theta / 2.0)
            cx, cy = mx + nx * h, my + ny * h
            # Mid-angle on arc from start angle a1 sweeping by +theta
            a1 = math.atan2(y1 - cy, x1 - cx)
            am = a1 + 0.5 * theta
            pm = App.Vector(cx + r * math.cos(am), cy + r * math.sin(am), z_offset)
            try:
                edges.append(Part.Arc(p1, pm, p2).toShape())
            except Exception:
                edges.append(Part.LineSegment(p1, p2).toShape())
    wire = Part.Wire(Part.__sortEdges__(edges))
    return wire


def extrude_plate(outer_bpts, cutouts_bpts, holes, thickness):
    """Build exact, 100% valid B-Rep solid of a flat carbon plate on XY (Z=0..thickness)."""
    outer_wire = bpts_to_wire(outer_bpts, 0.0)
    inner_wires = [bpts_to_wire(c, 0.0) for c in cutouts_bpts]
    for (cx, cy), r in holes:
        circ = Part.Circle(App.Vector(cx, cy, 0.0), App.Vector(0, 0, 1), r)
        inner_wires.append(Part.Wire([circ.toShape()]))

    # Extrude outer solid and subtract extruded hole solids cleanly (bulletproof OCCT validity!)
    outer_face = Part.Face(outer_wire)
    if outer_face.Area < 0:
        outer_face.reverse()
    solid = outer_face.extrude(App.Vector(0.0, 0.0, thickness))

    cut_tools = []
    for iw in inner_wires:
        iface = Part.Face(iw)
        if iface.Area < 0:
            iface.reverse()
        tool = iface.extrude(App.Vector(0.0, 0.0, thickness + 2.0))
        tool.translate(App.Vector(0.0, 0.0, -1.0))
        cut_tools.append(tool)

    if cut_tools:
        solid = solid.cut(cut_tools)
    solid = solid.removeSplitter()
    return solid


def make_hollow_cylinder(length, od, id_bore):
    outer = Part.makeCylinder(od / 2.0, length)
    inner = Part.makeCylinder(id_bore / 2.0, length + 2.0, App.Vector(0, 0, -1.0))
    return outer.cut(inner)


def make_m2_button_screw(shank_len=4.0, head_d=3.8, head_h=1.3):
    """Realistic ISO 7380-1 M2 hex-socket domed button-head screw w/ thread grooves."""
    # Threaded shaft along -Z (0.4 mm ISO M2 pitch grooves)
    shank = Part.makeCylinder(1.0, shank_len, App.Vector(0, 0, -shank_len))
    # Subtle 45° chamfer tip
    tip_cut = Part.makeCone(1.15, 0.72, 0.35, App.Vector(0, 0, -shank_len - 0.02))
    tip_mask = Part.makeCylinder(1.5, 0.35, App.Vector(0, 0, -shank_len - 0.02)).cut(tip_cut)
    shank = shank.cut(tip_mask)
    pitch = 0.4
    grooves = []
    z_t = -shank_len + 0.55
    while z_t < -0.5:
        g_out = Part.makeCylinder(1.06, 0.14, App.Vector(0, 0, z_t))
        g_in = Part.makeCylinder(0.86, 0.14, App.Vector(0, 0, z_t))
        grooves.append(g_out.cut(g_in))
        z_t += pitch
    if grooves:
        shank = shank.cut(grooves)

    # Smooth domed ISO 7380 button head along +Z (cylindrical skirt + spherical dome cap)
    skirt_h = head_h * 0.30
    head_base = Part.makeCylinder(head_d / 2.0, skirt_h, App.Vector(0, 0, 0))
    # Revolve exact smooth dome profile
    r_head = head_d / 2.0
    dome_pts = [App.Vector(0.0, 0.0, skirt_h)]
    steps = 8
    for i in range(steps + 1):
        ang = (math.pi / 2.0) * (i / steps)
        rx = r_head * math.cos(ang)
        rz = skirt_h + (head_h - skirt_h) * math.sin(ang)
        dome_pts.append(App.Vector(rx, 0.0, rz))
    dome_pts.append(App.Vector(0.0, 0.0, skirt_h))
    dome_wire = Part.makePolygon(dome_pts)
    dome_face = Part.Face(dome_wire)
    dome_cap = dome_face.revolve(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 360.0)
    screw = shank.fuse(head_base).fuse(dome_cap)

    # Crisp ISO 1.3 mm across-flats hex socket recess (circumradius = 1.3 / sqrt(3) = 0.751 mm)
    hex_r = 1.30 / math.sqrt(3.0)
    hex_pts = [App.Vector(hex_r * math.cos(math.radians(60 * k)),
                          hex_r * math.sin(math.radians(60 * k)),
                          head_h * 0.28) for k in range(6)]
    hex_pts.append(hex_pts[0])
    hex_cut = Part.Face(Part.makePolygon(hex_pts)).extrude(App.Vector(0, 0, head_h + 0.5))
    return screw.cut(hex_cut).removeSplitter()


def make_fpv_aio_25p5(z_base):
    """
    Reference 25.5x25.5 mm 45°-rotated AIO FC/ESC board (inspired by open-source OpenAIO / whoop AIOs).
    Returns dict of named sub-solids for multi-material Blender & colored STEP display.
    """
    r_255 = 25.5 / math.sqrt(2.0)  # 18.0312 mm
    pcb_z = z_base + 1.6
    # Rounded square rotated 45° (30.5 x 30.5 x 1.6 mm PCB)
    hw = 15.25
    pcb = Part.makeBox(2 * hw, 2 * hw, 1.6, App.Vector(-hw, -hw, pcb_z))
    pcb.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 45.0)
    # 4 corner mounting ears at (±18.0312, 0), (0, ±18.0312)
    gummies = []
    for (hx, hy) in ((r_255, 0), (-r_255, 0), (0, r_255), (0, -r_255)):
        ear = Part.makeCylinder(3.2, 1.6, App.Vector(hx, hy, pcb_z))
        pcb = pcb.fuse(ear)
        bore = Part.makeCylinder(1.2, 4.0, App.Vector(hx, hy, pcb_z - 1.2))
        pcb = pcb.cut(bore)
        g_bot = Part.makeCylinder(2.5, 1.6, App.Vector(hx, hy, z_base))
        g_top = Part.makeCylinder(2.5, 0.9, App.Vector(hx, hy, pcb_z + 1.6))
        g_h = Part.makeCylinder(1.1, 5.0, App.Vector(hx, hy, z_base - 0.5))
        gummies.append(g_bot.fuse(g_top).cut(g_h))
    gummy_comp = gummies[0].fuse(gummies[1:])

    # Chips: center STM32 MCU, gyro IC, 4x inductors, 8x MOSFETs
    chips = []
    mcu = Part.makeBox(7.0, 7.0, 1.1, App.Vector(-3.5, -3.5, pcb_z + 1.6))
    chips.append(mcu)
    gyro = Part.makeBox(3.0, 3.0, 0.9, App.Vector(5.2, -1.5, pcb_z + 1.6))
    chips.append(gyro)
    for sx in (-1, 1):
        for sy in (-1, 1):
            chips.append(Part.makeBox(3.6, 3.6, 1.2, App.Vector(sx * 7.8 - 1.8, sy * 7.8 - 1.8, pcb_z + 1.6)))
            chips.append(Part.makeBox(2.4, 2.4, 0.85, App.Vector(sx * 10.6 - 1.2, sy * 3.8 - 1.2, pcb_z + 1.6)))
    chip_comp = chips[0].fuse(chips[1:])

    # Metal USB-C port facing right-rear (-X side) for realistic cable-check reference
    usb = Part.makeBox(7.2, 8.9, 3.1, App.Vector(-15.5, -4.45, pcb_z + 1.6))
    usb.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 135.0)
    # Gold XT30 + motor solder pads
    pads = []
    for k in range(3):
        for sx in (-1, 1):
            for sy in (-1, 1):
                p = Part.makeBox(2.2, 1.6, 0.25, App.Vector(sx * 12.2 - 1.1, sy * (6.0 + k * 2.2) - 0.8, pcb_z + 1.6))
                pads.append(p)
    pad_comp = pads[0].fuse(pads[1:])
    pad_comp.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 45.0)
    return {
        "ref_aio_pcb": (pcb.removeSplitter(), (0.06, 0.08, 0.09)),
        "ref_aio_gummies": (gummy_comp.removeSplitter(), (0.72, 0.06, 0.06)),
        "ref_aio_chips": (chip_comp.removeSplitter(), (0.14, 0.15, 0.17)),
        "ref_aio_usbc": (usb.removeSplitter(), (0.76, 0.78, 0.82)),
        "ref_aio_pads": (pad_comp.removeSplitter(), (0.88, 0.70, 0.16)),
    }


def make_dji_o4_lite_vtx(z_base):
    """Exact DJI O4 Air Unit Lite VTX module (30.0 x 30.0 x 6.0 mm, 25.5x25.5 mount)."""
    # Bottom carrier PCB (30.0 x 30.0 x 1.2 mm)
    pcb = Part.makeBox(30.0, 30.0, 1.2, App.Vector(-15.0, -15.0, z_base))
    # Aluminum EMI shield / heatsink body (27.6 x 27.6 x 4.4 mm w/ machined cooling grooves)
    shield = Part.makeBox(27.6, 27.6, 4.4, App.Vector(-13.8, -13.8, z_base + 1.2))
    grooves = [Part.makeBox(28.0, 1.2, 0.8, App.Vector(-14.0, -9.0 + i * 4.5, z_base + 5.0)) for i in range(5)]
    shield = shield.cut(grooves)
    # 4x M2 standoffs/holes at 25.5x25.5 square
    holes = [Part.makeCylinder(1.1, 8.0, App.Vector(sx * 12.75, sy * 12.75, z_base - 1.0))
             for sx in (-1, 1) for sy in (-1, 1)]
    pcb = pcb.cut(holes)
    shield = shield.cut(holes)
    # U.FL antenna port (rear-left) + microSD/USB-C accent (side) + front MIPI coax socket
    ufl = Part.makeCylinder(1.4, 1.4, App.Vector(-9.5, -12.0, z_base + 5.6))
    coax_sock = Part.makeBox(5.2, 2.8, 1.4, App.Vector(-2.6, 12.4, z_base + 5.4))
    usbc = Part.makeBox(4.0, 8.4, 2.8, App.Vector(11.8, -4.2, z_base + 1.8))
    return {
        "ref_o4_vtx_pcb": (pcb.removeSplitter(), (0.07, 0.22, 0.14)),
        "ref_o4_vtx_heatsink": (shield.removeSplitter(), (0.34, 0.36, 0.39)),
        "ref_o4_vtx_connectors": (ufl.fuse(coax_sock).fuse(usbc).removeSplitter(), (0.80, 0.72, 0.28)),
    }


def make_dji_o4_lite_camera(pivot_yz, tilt_deg):
    """Exact DJI O4 Air Unit Lite camera (13.44 W x 12.36 D x 16.50 H mm) w/ lens barrel & glass."""
    py, pz = pivot_yz
    w, d, h = 13.44, 12.36, 16.50
    body = Part.makeBox(w, d, h, App.Vector(-w / 2.0, -d / 2.0, -h / 2.0))
    # Subtle rear chamfer step
    rear_cap = Part.makeBox(w - 1.6, 1.8, h - 2.0, App.Vector(-(w - 1.6) / 2.0, -d / 2.0 - 1.4, -(h - 2.0) / 2.0))
    body = body.fuse(rear_cap)
    # Stepped anodized lens barrel pointing +Y forward
    barrel_base = Part.makeCylinder(5.2, 2.4, App.Vector(0, d / 2.0 - 0.1, 0), App.Vector(0, 1, 0))
    barrel_mid = Part.makeCylinder(4.6, 3.0, App.Vector(0, d / 2.0 + 2.2, 0), App.Vector(0, 1, 0))
    hood = Part.makeCylinder(5.0, 1.1, App.Vector(0, d / 2.0 + 4.4, 0), App.Vector(0, 1, 0))
    lens_bore = Part.makeCylinder(3.9, 2.0, App.Vector(0, d / 2.0 + 4.0, 0), App.Vector(0, 1, 0))
    barrel = barrel_base.fuse(barrel_mid).fuse(hood).cut(lens_bore)
    # Sapphire glass lens element
    glass = Part.makeSphere(4.4, App.Vector(0, d / 2.0 + 1.8, 0))
    glass_clip = Part.makeCylinder(3.85, 3.0, App.Vector(0, d / 2.0 + 3.6, 0), App.Vector(0, 1, 0))
    glass = glass.common(glass_clip)

    # Rotate around X (+tilt_deg tilts lens UP toward +Z) and move to camera pivot!
    parts = {}
    for k, (sh, col) in (
        ("ref_o4_cam_body", (body, (0.14, 0.15, 0.17))),
        ("ref_o4_cam_barrel", (barrel, (0.24, 0.26, 0.29))),
        ("ref_o4_cam_glass", (glass, (0.06, 0.18, 0.42))),
    ):
        s = sh.copy()
        s.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), tilt_deg)
        s.translate(App.Vector(0.0, py, pz))
        parts[k] = (s.removeSplitter(), col)
    return parts


def make_prop_disc(radius, height=0.8):
    return Part.makeCylinder(radius, height, App.Vector(0, 0, -height / 2.0))


def make_arm_bumper(cfg, sx, sy):
    """Kayoumini-style angular faceted TPU arm-end bumper (built in local XY, then rotated)."""
    is_35 = cfg["name"] == "3.5in"
    t_bot = cfg["t_bot"]
    s = cfg["wheelbase"] / (2.0 * math.sqrt(2.0))
    mc = App.Vector(sx * s, sy * s, 0.0)
    arm_deg = math.degrees(math.atan2(sy, sx))

    tip_out = cfg["pad_len_out"]
    tip_hw = cfg["tip_half_w"]
    side_w = cfg["pad_side_w"]
    wrap_r = 2.6 if not is_35 else 3.2
    back_in = 3.2 if not is_35 else 4.2
    lip_z_bot = 1.4 if not is_35 else 1.8
    lip_z_top = 1.6 if not is_35 else 2.2
    total_h = lip_z_bot + t_bot + lip_z_top

    outer_pts = [
        App.Vector(back_in - 1.0, -(side_w * 0.72 + wrap_r * 0.55), 0.0),
        App.Vector(tip_out - 0.5, -(tip_hw + wrap_r * 0.75), 0.0),
        App.Vector(tip_out + wrap_r, -tip_hw * 0.62, 0.0),
        App.Vector(tip_out + wrap_r, +tip_hw * 0.62, 0.0),
        App.Vector(tip_out - 0.5, +(tip_hw + wrap_r * 0.75), 0.0),
        App.Vector(back_in - 1.0, +(side_w * 0.72 + wrap_r * 0.55), 0.0),
        App.Vector(back_in + 0.5, +(side_w * 0.58), 0.0),
        App.Vector(tip_out - 2.6, +(tip_hw + 0.8), 0.0),
        App.Vector(tip_out - 2.6, -(tip_hw + 0.8), 0.0),
        App.Vector(back_in + 0.5, -(side_w * 0.58), 0.0),
    ]
    outer_pts.append(outer_pts[0])
    f_outer = Part.Face(Part.makePolygon(outer_pts))
    if f_outer.Area < 0:
        f_outer.reverse()
    bumper = f_outer.extrude(App.Vector(0, 0, total_h))
    bumper.translate(App.Vector(0, 0, -lip_z_bot))

    slot_pts = [
        App.Vector(back_in - 2.0, -(side_w + 0.4), -0.05),
        App.Vector(tip_out + 0.15, -(tip_hw + 0.25), -0.05),
        App.Vector(tip_out + 0.15, +(tip_hw + 0.25), -0.05),
        App.Vector(back_in - 2.0, +(side_w + 0.4), -0.05),
    ]
    slot_pts.append(slot_pts[0])
    f_slot = Part.Face(Part.makePolygon(slot_pts))
    if f_slot.Area < 0:
        f_slot.reverse()
    bumper = bumper.cut(f_slot.extrude(App.Vector(0, 0, t_bot + 0.10)))

    # Symmetric front top chamfer cut in local coordinates BEFORE rotating!
    cut_box = Part.makeBox(14.0, 26.0, 6.0, App.Vector(0.0, -13.0, 0.0))
    cut_box.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 32.0)
    cut_box.translate(App.Vector(tip_out + 0.2, 0.0, t_bot + lip_z_top + 0.1))
    bumper = bumper.cut(cut_box).removeSplitter()

    # Rotate into exact quadrant & seat on motor center (100% identical on all 4 arms!)
    bumper.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), arm_deg)
    bumper.translate(mc)
    return bumper


def make_cam_tpu_gummie_flat(cam_window_bpts, pivot_yz, tilt_deg, gspec, mirror_y=False):
    """
    Build a realistic, 100% support-free FDM TPU 95A camera pod gummie lying FLAT
    on Z = 0 (outer retention flange DOWN on the print bed!):
      - Z = 0.00 -> flange_thick (0.80 mm): outer flange, +flange_overhang (+0.85 mm)
      - Z = flange_thick -> total_height - lead_in (2.45 mm): exact CF-fit neck (-0.10 mm/side)
      - Z = 2.45 -> total_height (2.80 mm): 45° insertion lead-in chamfer (-0.10 -> -0.45 mm)
        (inner face is FLUSH with CF inner wall -> ZERO intrusion into 14.2 / 19.2 mm cam bay!)
      - 3 rounded-capsule M2 screw slots (2.30 mm wide) aligned to exact zigzag lobe centers!
    If mirror_y=True, mirrors across local X axis (for exact L/R mirrored frame placement).
    """
    ft = gspec["flange_thick"]
    ov = gspec["flange_overhang"]
    fc = gspec["fit_clear"]
    tcf = gspec["neck_height"]
    ch = gspec["lead_in_chamfer"]
    slot_w = gspec["slot_w"]
    slot_len = gspec["slot_len"]
    sr = slot_w / 2.0
    span = slot_len - slot_w

    w_base = bpts_to_wire(cam_window_bpts, 0.0)
    f_base = Part.Face(w_base)
    if f_base.Area < 0:
        f_base.reverse()

    # Exact normal 2D offsets (join=0 = circular arc corners -> smooth, uniform walls!)
    def safe_offset_wire(wire, dist):
        try:
            ow = wire.makeOffset2D(dist, join=0, openResult=False)
            return ow
        except Exception:
            return wire.makeOffset2D(dist, join=2, openResult=False)

    w_flange = safe_offset_wire(w_base, +ov)
    w_neck = safe_offset_wire(w_base, -fc)
    w_tip = safe_offset_wire(w_base, -(fc + ch))

    f_flange = Part.Face(w_flange)
    if f_flange.Area < 0:
        f_flange.reverse()
    flange_solid = f_flange.extrude(App.Vector(0, 0, ft))

    f_neck = Part.Face(w_neck)
    if f_neck.Area < 0:
        f_neck.reverse()
    neck_solid = f_neck.extrude(App.Vector(0, 0, tcf - ch))
    neck_solid.translate(App.Vector(0, 0, ft))

    # 45° inner lead-in chamfer loft (2.45 -> 2.80 mm)
    w_tip_lo = w_neck.copy()
    w_tip_lo.translate(App.Vector(0, 0, ft + tcf - ch))
    w_tip_hi = w_tip.copy()
    w_tip_hi.translate(App.Vector(0, 0, ft + tcf))
    lead_in_solid = Part.makeLoft([w_tip_lo, w_tip_hi], solid=True, ruled=True)

    gummie = flange_solid.fuse(neck_solid).fuse(lead_in_solid).removeSplitter()

    # Cut 3 rounded-capsule M2 screw slots aligned to exact zigzag lobe centers
    py, pz = pivot_yz
    ang = math.radians(tilt_deg)
    ax_u = (-math.sin(ang), math.cos(ang))
    perp = (math.cos(ang), math.sin(ang))
    total_h = ft + tcf
    cut_tools = []
    for sl in gspec["slots"]:
        sa, sp = sl["s_along"], sl["s_perp"]
        sl_len = sl.get("slot_len", slot_len)
        sl_span = sl_len - slot_w
        cx = py + ax_u[0] * sa + perp[0] * sp
        cy = pz + ax_u[1] * sa + perp[1] * sp
        dx, dy = perp[0] * sl_span * 0.5, perp[1] * sl_span * 0.5
        c1 = Part.makeCylinder(sr, total_h + 4.0, App.Vector(cx - dx, cy - dy, -2.0))
        c2 = Part.makeCylinder(sr, total_h + 4.0, App.Vector(cx + dx, cy + dy, -2.0))
        box = Part.makeBox(max(sl_span, 0.1), slot_w, total_h + 4.0,
                           App.Vector(-max(sl_span, 0.1) / 2.0, -sr, -2.0))
        box.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), tilt_deg)
        box.translate(App.Vector(cx, cy, 0.0))
        cut_tools.append(c1.fuse(c2).fuse(box))

    gummie = gummie.cut(cut_tools).removeSplitter()

    # Mirror in local X so left/right prints both sit flat on Z=0 with outer flange DOWN
    if mirror_y:
        m = App.Matrix()
        m.scale(-1.0, 1.0, 1.0)
        gummie = gummie.transformGeometry(m).removeSplitter()

    return gummie


def place_gummie_in_frame(gummie_flat, half_gap, gspec, side):
    """
    Place a flat gummie (outer flange at Z=0, inner tip at Z=ft+tcf) onto the exact
    left (-X) or right (+X) carbon camera side plate:
      - Right (+X): inner face at +half_gap, outer face at +half_gap + t_cam + ft
      - Left  (-X): inner face at -half_gap, outer face at -half_gap - t_cam - ft
    """
    total_h = gspec["flange_thick"] + gspec["neck_height"]
    s = gummie_flat.copy()
    if side == "R":
        # Flip so local Z=0 (outer flange) sits at +Z=total_h (outer face), Z=total_h sits at 0 (inner face)
        s.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), 90.0)
        s.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 90.0)
        # Now local Z_flat (0..total_h) maps to +X (0..total_h), so mirror X around half_gap?
        # Better: build RIGHT with flat Z -> -X so flange faces +X!
        s = gummie_flat.copy()
        s.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 180.0)
        # After rotY(180): local (x, y, z) -> (-x, y, -z); undo X flip? Wait:
        # We want local_X (Frame Y) unchanged, local_Y (Frame Z) unchanged, local_Z (0=outer) -> -X!
        # Since make_cam_tpu_gummie_flat(..., mirror_y=True) already flipped local_X,
        # rotY(180) un-flips local_X back to exact Frame Y, keeps local_Y = Frame Z, and maps local_Z -> -X!
        # Let's map explicitly via basis vectors:
        #   rotX(+90): (x, y, z) -> (x, -z, y)
        #   rotZ(+90): (x, -z, y) -> (z, x, y)   [so local_X->Y, local_Y->Z, local_Z->+X]
        # So for LEFT (-X outer face), rotX(+90) then rotZ(+90) places flange (z=0) at x_start = -half_gap-t_cam-ft!
        # For RIGHT (+X outer face), build with mirror_y=True and rotY(180) BEFORE rotX(90)+rotZ(90)!
        s = gummie_flat.copy()
        s.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 180.0)
        s.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), 90.0)
        s.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 90.0)
        # Verify basis: (x,y,z) -> (-x,y,-z) -> (-x,z,y) -> (-z,-x,y)!!
        # local_X (Frame Y) got negated! So mirror_y=True cancels it -> (+x, +y, -z) -> (-z, +x, +y)!
        # After translation by (+half_gap + total_h, 0, 0):
        #   z=0 (outer flange) -> X = half_gap + total_h  (OUTSIDE! ✓)
        #   z=ft (CF outer face) -> X = half_gap + t_cam  (EXACT CF OUTER FACE! ✓)
        #   z=total_h (inner tip) -> X = half_gap         (EXACT FLUSH CF INNER FACE! ✓)
        s.translate(App.Vector(half_gap + total_h, 0.0, 0.0))
        return s
    else:
        # LEFT (-X): (x,y,z) -> (z, x, y)
        # After translation by (-half_gap - total_h, 0, 0):
        #   z=0 (outer flange) -> X = -half_gap - total_h  (OUTSIDE! ✓)
        #   z=ft (CF outer face) -> X = -half_gap - t_cam  (EXACT CF OUTER FACE! ✓)
        #   z=total_h (inner tip) -> X = -half_gap         (EXACT FLUSH CF INNER FACE! ✓)
        s.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), 90.0)
        s.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 90.0)
        s.translate(App.Vector(-half_gap - total_h, 0.0, 0.0))
        return s


def make_rear_antenna_mount(cfg):
    """Kayoumini-style twin-collar rear TPU VTX antenna mount bridging rear standoffs."""
    is_35 = cfg["name"] == "3.5in"
    t_bot = cfg["t_bot"]
    h_stack = cfg["h_stack"]
    sx = cfg["rear_so_x"]
    sy = cfg["rear_so_y"]
    so_od = 3.8 if not is_35 else 4.0
    col_od = so_od + 2.8
    mount_h = 5.4 if not is_35 else 6.4
    z0 = t_bot + h_stack - mount_h - 0.1

    # Twin collars wrapping both rear standoffs + bridge bar
    c_l = Part.makeCylinder(col_od / 2.0, mount_h, App.Vector(-sx, sy, z0))
    c_r = Part.makeCylinder(col_od / 2.0, mount_h, App.Vector(+sx, sy, z0))
    bar = Part.makeBox(2 * sx, col_od * 0.78, mount_h, App.Vector(-sx, sy - col_od * 0.39, z0))
    body = c_l.fuse(c_r).fuse(bar)

    # Angled 42° rear antenna tube holder (fits standard 4 mm VTX antenna tube!)
    tube_len = 11.5 if not is_35 else 14.0
    tube_od = 6.2 if not is_35 else 6.8
    tube_id = 4.1
    tube_out = Part.makeCylinder(tube_od / 2.0, tube_len, App.Vector(0, 0, 0))
    tube_out.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), 42.0)
    tube_out.translate(App.Vector(0, sy - 1.2, z0 + mount_h * 0.45))
    body = body.fuse(tube_out)

    # Cut standoff bores + tube inner bore
    b_l = Part.makeCylinder(so_od / 2.0 + 0.08, mount_h + 2.0, App.Vector(-sx, sy, z0 - 1.0))
    b_r = Part.makeCylinder(so_od / 2.0 + 0.08, mount_h + 2.0, App.Vector(+sx, sy, z0 - 1.0))
    t_bore = Part.makeCylinder(tube_id / 2.0, tube_len + 6.0, App.Vector(0, 0, -2.0))
    t_bore.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), 42.0)
    t_bore.translate(App.Vector(0, sy - 1.2, z0 + mount_h * 0.45))
    return body.cut([b_l, b_r, t_bore]).removeSplitter()


def make_aio_grommet(x, y, z_base, od=5.2, id_bore=2.1, h=3.4):
    """Flanged red TPU soft-mount grommet on the 45° diamond AIO ears."""
    bot_f = Part.makeCylinder(od / 2.0, 1.0, App.Vector(x, y, z_base))
    waist = Part.makeCylinder(od * 0.40, h - 1.8, App.Vector(x, y, z_base + 1.0))
    top_f = Part.makeCylinder(od / 2.0, 0.8, App.Vector(x, y, z_base + h - 0.8))
    bore = Part.makeCylinder(id_bore / 2.0, h + 2.0, App.Vector(x, y, z_base - 1.0))
    return bot_f.fuse(waist).fuse(top_f).cut(bore).removeSplitter()


def make_kayou_nose_bezel(cfg):
    """Sleek angular red TPU front lens bumper bezel snapping between front cross spacers."""
    is_35 = cfg["name"] == "3.5in"
    gap = cfg["cam_inner_gap"]
    up_y, up_z = cfg["spacer_up_yz"]
    lo_y, lo_z = cfg["spacer_lo_yz"]
    # Slanted front face running just inside the leading edge of the two carbon side plates
    dy = lo_y - up_y
    dz = lo_z - up_z
    span = math.hypot(dy, dz)
    tilt_rad = math.atan2(dy, -dz)  # lean back angle
    cy = 0.5 * (up_y + lo_y) + 1.6
    cz = 0.5 * (up_z + lo_z) - 0.5

    # Octagonal chamfered visor ring (outer X width = gap - 0.2 so it drops right in!)
    w = gap - 0.25
    h = 16.5 if not is_35 else 18.5
    depth = 3.2 if not is_35 else 3.6
    c = 3.6 if not is_35 else 4.0
    hw, hh = w / 2.0, h / 2.0
    oct_pts = [
        App.Vector(-hw + c, 0, -hh),
        App.Vector(+hw - c, 0, -hh),
        App.Vector(+hw, 0, -hh + c),
        App.Vector(+hw, 0, +hh - c),
        App.Vector(+hw - c, 0, +hh),
        App.Vector(-hw + c, 0, +hh),
        App.Vector(-hw, 0, +hh - c),
        App.Vector(-hw, 0, -hh + c),
    ]
    oct_pts.append(oct_pts[0])
    f_oct = Part.Face(Part.makePolygon(oct_pts))
    if f_oct.Area < 0:
        f_oct.reverse()
    bezel = f_oct.extrude(App.Vector(0, depth, 0))
    bezel.translate(App.Vector(0, -depth * 0.5, 0))

    # Wide circular lens FOV opening (zero clipping for DJI O4 Lite & Analog Nano!)
    lens_r = 5.4 if not is_35 else 5.8
    bore = Part.makeCylinder(lens_r, depth + 6.0, App.Vector(0, -depth - 2.0, 0), App.Vector(0, 1, 0))
    # Subtle outer front chamfer cone for sleek faceted look
    chamfer = Part.makeCone(lens_r + 1.8, lens_r, 1.4, App.Vector(0, depth * 0.5 - 1.2, 0), App.Vector(0, 1, 0))
    bezel = f_oct.extrude(App.Vector(0, depth, 0))
    bezel.translate(App.Vector(0, -depth * 0.5, 0))
    bezel = bezel.cut(bore).cut(chamfer)
    pitch_deg = math.degrees(math.atan2(lo_y - up_y, up_z - lo_z))
    bezel.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), pitch_deg)
    bezel.translate(App.Vector(0.0, cy, cz))
    return bezel.removeSplitter()


def add_part(doc, name, shape, color_rgb=(0.12, 0.13, 0.15)):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    if App.GuiUp:
        obj.ViewObject.ShapeColor = color_rgb
    return obj, (obj, color_rgb)


def build_one_frame(data, out_dir):
    cfg = data["cfg"]
    name = cfg["name"]
    t_bot = cfg["t_bot"]
    t_top = cfg["t_top"]
    t_cam = cfg["t_cam"]
    h_stack = cfg["h_stack"]
    gap = cfg["cam_inner_gap"]
    half_gap = gap / 2.0

    doc = App.newDocument(f"{name}_assembled")
    stl_dir = os.path.join(out_dir, "parts_stl")
    os.makedirs(stl_dir, exist_ok=True)

    # Proper organized FreeCAD document groups!
    grp_cf = doc.addObject("App::DocumentObjectGroup", "Carbon_Plates")
    grp_tpu = doc.addObject("App::DocumentObjectGroup", "TPU_Gummies")
    grp_hw = doc.addObject("App::DocumentObjectGroup", "Hardware_ISO7380")
    grp_ref = doc.addObject("App::DocumentObjectGroup", "Reference_Electronics")
    grp_real = doc.addObject("App::DocumentObjectGroup", "Real_Refer_CAD")
    group_map = {
        "Carbon_Plates": grp_cf,
        "TPU_Parts": grp_tpu,
        "Hardware": grp_hw,
        "Reference_Electronics": grp_ref,
    }

    # Colors
    cf_color = (0.14, 0.15, 0.17)
    cf_top_color = (0.19, 0.20, 0.23)
    cf_cam_color = (0.12, 0.19, 0.19)
    hw_crimson = (0.62, 0.05, 0.05)
    screw_silver = (0.80, 0.82, 0.86)

    export_objs = []
    manifest = {
        "name": name,
        "cfg": cfg,
        "parts": [],
    }

    def register(part_name, shape, group, color_rgb, export_step=True):
        obj = doc.addObject("Part::Feature", part_name)
        obj.Shape = shape
        if group in group_map:
            group_map[group].addObject(obj)
        if App.GuiUp:
            obj.ViewObject.ShapeColor = color_rgb
            if group == "Reference_Electronics":
                obj.ViewObject.Visibility = False
        if export_step:
            export_objs.append(obj)
        # High-quality mesh STL for Blender import (0.04 mm linear, 0.15 rad angular)
        stl_path = os.path.join(stl_dir, f"{name}_{part_name}.stl")
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.04, AngularDeflection=0.15, Relative=False)
        mesh.write(stl_path)
        manifest["parts"].append({
            "name": part_name,
            "group": group,
            "stl": stl_path,
            "color": list(color_rgb),
            "volume_mm3": float(shape.Volume),
        })
        return obj

    # 1. Bottom plate (Z = 0 -> t_bot)
    bot_shape = extrude_plate(data["bot"]["outer"], data["bot"]["cutouts"], data["bot"]["holes"], t_bot)
    register("bottom_plate", bot_shape, "Carbon_Plates", cf_color)

    # 2. Top plate (Z = t_bot + h_stack -> t_bot + h_stack + t_top)
    top_shape = extrude_plate(data["top"]["outer"], data["top"]["cutouts"], data["top"]["holes"], t_top)
    top_shape.translate(App.Vector(0.0, 0.0, t_bot + h_stack))
    register("top_plate", top_shape, "Carbon_Plates", cf_top_color)

    # 3. Camera side plates (DXF X = Frame Y, DXF Y = Frame Z, extruded along Frame X!)
    def place_cam_plate(x_start):
        s_cam = extrude_plate(data["cam"]["outer"], data["cam"]["cutouts"], data["cam"]["holes"], t_cam)
        # Local plate is on XY extruded along +Z (0..t_cam).
        # Map: local X -> Frame Y, local Y -> Frame Z, local Z -> Frame X!
        # Step A: rotate +90 deg around X -> local X stays X, local Y -> +Z, local Z -> -Y
        # Step B: rotate +90 deg around Z -> (X, -Y, Z) -> (Y, X, Z)!!
        # Let's verify basis vectors explicitly:
        #   local (1,0,0) -> +X -> rotZ(+90) -> (0, 1, 0) = +Y_frame  ✓
        #   local (0,1,0) -> +Z -> rotZ(+90) -> (0, 0, 1) = +Z_frame  ✓
        #   local (0,0,1) -> -Y -> rotZ(+90) -> (1, 0, 0) = +X_frame  ✓
        s_cam.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), 90.0)
        s_cam.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 90.0)
        s_cam.translate(App.Vector(x_start, 0.0, 0.0))
        return s_cam

    cam_l = place_cam_plate(-half_gap - t_cam)
    cam_r = place_cam_plate(+half_gap)
    register("camera_side_plate_L", cam_l, "Carbon_Plates", cf_cam_color)
    register("camera_side_plate_R", cam_r, "Carbon_Plates", cf_cam_color)

    # 4. Rear Standoffs (2x vertical M2 crimson-anodized standoffs)
    so_od = 3.8 if name == "2in" else 4.0
    for side, sx in (("L", -cfg["rear_so_x"]), ("R", +cfg["rear_so_x"])):
        so = make_hollow_cylinder(h_stack, so_od, 1.6)
        so.translate(App.Vector(sx, cfg["rear_so_y"], t_bot))
        register(f"rear_standoff_{side}", so, "Hardware", hw_crimson)

        # Top M2 screw (head on top of top plate, shank pointing -Z)
        sc_top = make_m2_button_screw(shank_len=4.5)
        sc_top.translate(App.Vector(sx, cfg["rear_so_y"], t_bot + h_stack + t_top))
        register(f"screw_rear_top_{side}", sc_top, "Hardware", screw_silver)

        # Bottom M2 screw (head under bottom plate, shank pointing +Z: M2x6 for 3mm CF, M2x8 for 4mm CF)
        sc_bot = make_m2_button_screw(shank_len=(6.0 if name == "2in" else 8.0))
        sc_bot.rotate(App.Vector(0, 0, 0), App.Vector(1, 0, 0), 180.0)
        sc_bot.translate(App.Vector(sx, cfg["rear_so_y"], 0.0))
        register(f"screw_rear_bot_{side}", sc_bot, "Hardware", screw_silver)

    # 5. Front Cross Spacers (2x stiffer OD 4.5 mm anti-jello M2 spacers spanning -half_gap -> +half_gap)
    for label, (sy, sz) in (("upper", cfg["spacer_up_yz"]), ("lower", cfg["spacer_lo_yz"])):
        sp = make_hollow_cylinder(gap, 4.5, 1.6)
        sp.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 90.0)
        sp.translate(App.Vector(-half_gap, sy, sz))
        register(f"cross_spacer_{label}", sp, "Hardware", hw_crimson)

        # Right screw (head at +half_gap + t_cam, shank pointing -X)
        sc_r = make_m2_button_screw(shank_len=4.5)
        sc_r.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 90.0)
        sc_r.translate(App.Vector(half_gap + t_cam, sy, sz))
        register(f"screw_spacer_{label}_R", sc_r, "Hardware", screw_silver)

        # Left screw (head at -half_gap - t_cam, shank pointing +X)
        sc_l = make_m2_button_screw(shank_len=4.5)
        sc_l.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), -90.0)
        sc_l.translate(App.Vector(-half_gap - t_cam, sy, sz))
        register(f"screw_spacer_{label}_L", sc_l, "Hardware", screw_silver)

    # 6. Realistic, support-free FDM TPU 95A Camera Pod Gummies (exact mirrored L & R!)
    gspec = data["gummie"]
    tpu_color = (0.86, 0.56, 0.06)
    win_bpts = data["cam"]["cutouts"][2]
    gum_flat_l = make_cam_tpu_gummie_flat(win_bpts, (cfg["cam_pivot_y"], cfg["cam_pivot_z"]),
                                          cfg["cam_slot_tilt_deg"], gspec, mirror_y=False)
    gum_flat_r = make_cam_tpu_gummie_flat(win_bpts, (cfg["cam_pivot_y"], cfg["cam_pivot_z"]),
                                          cfg["cam_slot_tilt_deg"], gspec, mirror_y=True)

    gum_l = place_gummie_in_frame(gum_flat_l, half_gap, gspec, "L")
    gum_r = place_gummie_in_frame(gum_flat_r, half_gap, gspec, "R")
    register("camera_gummie_L", gum_l, "TPU_Parts", tpu_color)
    register("camera_gummie_R", gum_r, "TPU_Parts", tpu_color)

    # 7. Real ISO 7380 M2x5/M2x6 camera mounting screws through gummies into O4 Lite camera!
    tilt_deg = cfg["cam_slot_tilt_deg"]
    ang_r = math.radians(tilt_deg)
    ax_u = (-math.sin(ang_r), math.cos(ang_r))
    gum_outer_x = half_gap + t_cam + gspec["flange_thick"]
    cam_screw_len = 5.0 if name == "2in" else 7.5
    for idx, s_off in enumerate((-8.0, +8.0)):
        sy = cfg["cam_pivot_y"] + ax_u[0] * s_off
        sz = cfg["cam_pivot_z"] + ax_u[1] * s_off
        # Right camera screw (head outside right gummie, shank pointing -X)
        cs_r = make_m2_button_screw(shank_len=cam_screw_len)
        cs_r.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 90.0)
        cs_r.translate(App.Vector(gum_outer_x, sy, sz))
        register(f"screw_cam_{idx+1}_R", cs_r, "Hardware", screw_silver)
        # Left camera screw (head outside left gummie, shank pointing +X)
        cs_l = make_m2_button_screw(shank_len=cam_screw_len)
        cs_l.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), -90.0)
        cs_l.translate(App.Vector(-gum_outer_x, sy, sz))
        register(f"screw_cam_{idx+1}_L", cs_l, "Hardware", screw_silver)
        # On 3.5" (19.2 mm bay), add realistic 2.5 mm M2 adapter spacers for 13.44 mm O4 Lite camera!
        if name == "3.5in":
            for side, x0 in (("L", -half_gap), ("R", half_gap - 2.6)):
                sp_c = make_hollow_cylinder(2.6, 3.8, 2.1)
                sp_c.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 90.0)
                sp_c.translate(App.Vector(x0, sy, sz))
                register(f"ref_o4_spacer_{idx+1}_{side}", sp_c, "Reference_Electronics", (0.28, 0.30, 0.34))

    # 8. Detailed Reference Electronics (AIO 25.5x25.5 + DJI O4 Air Unit Lite VTX + Camera)
    aio_parts = make_fpv_aio_25p5(t_bot)
    for pname, (sh, col) in aio_parts.items():
        register(pname, sh, "Reference_Electronics", col)

    vtx_parts = make_dji_o4_lite_vtx(t_bot + 6.6)
    for pname, (sh, col) in vtx_parts.items():
        register(pname, sh, "Reference_Electronics", col)

    cam_ref_parts = make_dji_o4_lite_camera((cfg["cam_pivot_y"], cfg["cam_pivot_z"]), tilt_deg)
    for pname, (sh, col) in cam_ref_parts.items():
        register(pname, sh, "Reference_Electronics", col)

    # Export print-ready flat STLs (outer flange flat on Z=0, ZERO supports!)
    print_dir = os.path.join(stl_dir, "print_ready")
    os.makedirs(print_dir, exist_ok=True)
    for label, gflat in (("L", gum_flat_l), ("R", gum_flat_r)):
        bb = gflat.BoundBox
        gc = gflat.copy()
        gc.translate(App.Vector(-0.5 * (bb.XMin + bb.XMax), -0.5 * (bb.YMin + bb.YMax), -bb.ZMin))
        out_stl = os.path.join(print_dir, f"{name}_camera_gummie_{label}_print_flat.stl")
        MeshPart.meshFromShape(Shape=gc, LinearDeflection=0.03, AngularDeflection=0.12, Relative=False).write(out_stl)
    # Combined side-by-side pair plate for one-click slicing!
    bb_l = gum_flat_l.BoundBox
    gl_c = gum_flat_l.copy()
    gl_c.translate(App.Vector(-bb_l.XMax - 3.0, -0.5 * (bb_l.YMin + bb_l.YMax), -bb_l.ZMin))
    bb_r = gum_flat_r.BoundBox
    gr_c = gum_flat_r.copy()
    gr_c.translate(App.Vector(-bb_r.XMin + 3.0, -0.5 * (bb_r.YMin + bb_r.YMax), -bb_r.ZMin))
    pair_shape = gl_c.fuse(gr_c) if False else Part.makeCompound([gl_c, gr_c])
    pair_stl = os.path.join(print_dir, f"{name}_camera_gummie_pair_print_flat.stl")
    MeshPart.meshFromShape(Shape=pair_shape, LinearDeflection=0.03, AngularDeflection=0.12, Relative=False).write(pair_stl)

    # 9. Embed REAL refer-cad hardware meshes into organized FreeCAD group (fast, zero B-Rep bloat!)
    cache_dir = "/home/milind/Designs/flike/refer-cad/cache_stl"
    if os.path.isdir(cache_dir):
        def add_real_mesh(fname, obj_name, loc, rot_axis_deg=None, origin_shift=None, color=(0.3, 0.32, 0.35), visible=True):
            fpath = os.path.join(cache_dir, fname)
            if not os.path.isfile(fpath):
                return
            m = Mesh.Mesh(fpath)
            if origin_shift is not None:
                m.translate(-origin_shift[0], -origin_shift[1], -origin_shift[2])
            if rot_axis_deg is not None:
                # Apply list of (axis_vec, deg) in order
                for ax, dg in rot_axis_deg:
                    m.rotate(0.0, 0.0, 0.0, ax[0], ax[1], ax[2], math.radians(dg)) if False else None
                pl = App.Placement()
                for ax, dg in rot_axis_deg:
                    pl = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(*ax), dg)).multiply(pl)
                pl = App.Placement(App.Vector(*loc), pl.Rotation)
                m.transform(pl.toMatrix())
            else:
                m.translate(*loc)
            fobj = doc.addObject("Mesh::Feature", obj_name)
            fobj.Mesh = m
            grp_real.addObject(fobj)
            if App.GuiUp:
                fobj.ViewObject.ShapeColor = color
                fobj.ViewObject.Visibility = visible

        mx = cfg.get("motor_x") or (cfg["wheelbase"] / (2.0 * math.sqrt(2.0)))
        my = cfg.get("motor_y") or mx
        add_real_mesh("neutronrc_at32_aio.stl", "REAL_NeutronRC_AT32_AIO", (0, 0, t_bot + 1.0 + 3.05),
                      [((0, 0, 1), 45.0)], color=(0.08, 0.09, 0.10))
        add_real_mesh("dji_o4_lite_vtx.stl", "REAL_DJI_O4_Lite_VTX", (0, 0, t_bot + h_stack - 3.24 - 1.0),
                      color=(0.35, 0.37, 0.40))
        add_real_mesh("hdzero_race2.stl", "REAL_HDZero_RaceV2_VTX", (0, 0, t_bot + h_stack - 3.5),
                      [((1, 0, 0), 90.0)], color=(0.08, 0.25, 0.14), visible=False)
        add_real_mesh("nano_rx_pro.stl", "REAL_Nano_RX_Pro", (0, cfg["rear_so_y"] + 7.5, t_bot + 2.8),
                      [((1, 0, 0), 90.0)], color=(0.08, 0.25, 0.14))
        if name == "2in":
            add_real_mesh("dji_o4_lite_cam.stl", "REAL_DJI_O4_Lite_Cam",
                          (0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]),
                          [((0, 0, 1), 90.0), ((1, 0, 0), tilt_deg)],
                          origin_shift=(71.0, -15.96, -5.0), color=(0.14, 0.15, 0.17))
        else:
            add_real_mesh("caddx_ratel_pro_v2.stl", "REAL_Caddx_Ratel_Pro_V2_19mm",
                          (0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]),
                          [((1, 0, 0), -90.0 + tilt_deg)],
                          origin_shift=(0.0, 0.0, -4.0), color=(0.14, 0.15, 0.17))
            add_real_mesh("dji_o4_lite_cam.stl", "REAL_DJI_O4_Lite_Cam",
                          (0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]),
                          [((0, 0, 1), 90.0), ((1, 0, 0), tilt_deg)],
                          origin_shift=(71.0, -15.96, -5.0), color=(0.14, 0.15, 0.17), visible=False)
            for idx, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
                add_real_mesh("hglrc_1804_motor.stl", f"REAL_HGLRC_1804_Motor_{idx+1}",
                              (sx * mx, sy * my, t_bot + 10.00), color=(0.24, 0.26, 0.29))

    doc.recompute()

    # Export multi-solid STEP (AP214 preserves object names & colors cleanly)
    step_path = os.path.join(out_dir, f"{name}_frame_assembled.step")
    Part.export(export_objs, step_path)

    # Save native FreeCAD document
    fc_path = os.path.join(out_dir, f"{name}_frame_assembled.FCStd")
    doc.saveAs(fc_path)

    # Print exact B-Rep carbon weight check
    cf_vol_mm3 = bot_shape.Volume + top_shape.Volume + cam_l.Volume + cam_r.Volume
    cf_mass_g = (cf_vol_mm3 / 1000.0) * 1.58
    tpu_vol_mm3 = gum_l.Volume + gum_r.Volume
    tpu_mass_g = (tpu_vol_mm3 / 1000.0) * 1.21
    print(f"[{name}] STEP saved: {step_path}")
    print(f"[{name}]   Carbon B-Rep solids volume: {cf_vol_mm3:.1f} mm^3 -> {cf_mass_g:.2f} g (@ 1.58 g/cm^3)")
    print(f"[{name}]   TPU gummies volume (x2):    {tpu_vol_mm3:.1f} mm^3 -> {tpu_mass_g:.2f} g (@ 1.21 g/cm^3, {tpu_mass_g/2:.2f} g ea)")
    print(f"[{name}]   Valid solids: bot={bot_shape.isValid()}, top={top_shape.isValid()}, camL={cam_l.isValid()}, camR={cam_r.isValid()}, gumL={gum_l.isValid()}, gumR={gum_r.isValid()}")

    # Quick mathematical intersection audit between camera plates, plates & gummies!
    for p_name, p_solid in (("bottom_plate", bot_shape), ("top_plate", top_shape)):
        ov_l = p_solid.common(cam_l).Volume
        ov_r = p_solid.common(cam_r).Volume
        print(f"[{name}]   Tab-slot collision check {p_name} <-> camL/R: {ov_l:.3f} / {ov_r:.3f} mm^3")
    g_cf_l = gum_l.common(cam_l).Volume
    g_cf_r = gum_r.common(cam_r).Volume
    g_bot_l = gum_l.common(bot_shape).Volume
    g_top_l = gum_l.common(top_shape).Volume
    print(f"[{name}]   Gummie collision vs camL/camR: {g_cf_l:.3f} / {g_cf_r:.3f} mm^3 | vs bot/top: {g_bot_l:.3f} / {g_top_l:.3f} mm^3")
    # Check exact inner-face X coordinates vs half_gap!
    print(f"[{name}]   Gummie X spans: L=[{gum_l.BoundBox.XMin:.2f}, {gum_l.BoundBox.XMax:.2f}] R=[{gum_r.BoundBox.XMin:.2f}, {gum_r.BoundBox.XMax:.2f}] (CF inner=±{half_gap:.2f}, outer=±{half_gap+t_cam:.2f})")
    # Check clearance vs cross spacers (OD 4.0) & screw heads (OD 3.6, proud 1.1 mm)
    for obj in export_objs:
        if obj.Name.startswith(("cross_spacer_", "screw_spacer_")):
            ovl = gum_l.common(obj.Shape).Volume
            ovr = gum_r.common(obj.Shape).Volume
            if ovl > 0.001 or ovr > 0.001:
                print(f"[{name}]   WARNING COLLISION {obj.Name} <-> gumL/R: {ovl:.3f} / {ovr:.3f} mm^3")
    # Print flat bbox info
    bb_f = gum_flat_l.BoundBox
    print(f"[{name}]   Print-flat STL: {bb_f.XLength:.2f} x {bb_f.YLength:.2f} x {bb_f.ZLength:.2f} mm (Z_min={bb_f.ZMin:.3f})")

    # Save manifest JSON for Blender import script
    man_path = os.path.join(stl_dir, f"{name}_manifest.json")
    with open(man_path, "w") as f:
        json.dump(manifest, f, indent=2)

    App.closeDocument(doc.Name)


def main():
    json_path = "/home/milind/Designs/flike/dxf_output/frames_geometry.json"
    out_dir = "/home/milind/Designs/flike/assembled_output"
    os.makedirs(out_dir, exist_ok=True)
    with open(json_path, "r") as f:
        all_data = json.load(f)
    for key in ("2in", "3.5in"):
        build_one_frame(all_data[key], out_dir)
    print("ALL STEP + FCStd + STL exports complete!")


main()
