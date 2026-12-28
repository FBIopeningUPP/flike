# Flike

Lightweight, predator-fang True-X acro freestyle FPV frames in **2-inch** and **3.5-inch** sizes — fully parametric in Python, exported to 1:1 mm CNC DXFs, FreeCAD STEP/FCStd assemblies, Blender EEVEE renders, and support-free 3D-printable TPU 95A camera pod gummies.

| Flike 2" (`101.5 mm` True-X) | Flike 3.5" (`166.0 mm` True-X) |
| :---: | :---: |
| ![Flike 2" 3D render](assembled_output/previews/2in_3d_blender_preview.png) | ![Flike 3.5" 3D render](assembled_output/previews/3.5in_3d_blender_preview.png) |

## Highlights

- **Ultra-minimalist skeletonized bottom plate** with slender arms, centered battery strap slots flanking the spine, and triangular side AIO ears with lightening cutouts (no zip-tie slots).
- **Captive interlocking predator-fang camera pod** with tab-and-slot mortise locks into both top and bottom plates, twin forward-jutting brow/chin horns, deep concave visor notch, and dual cross spacers.
- **Mirror-matched, support-free TPU 95A camera pod gummies** (`0.10 mm/side` slip fit, flush inner wall, `0.80 mm` outer flange, `0.35×45°` lead-in chamfer, `≥ 1.25 mm` minimum wall around every M2 slot).
- **Single-sheet simplicity on 2"**: top plate and camera side plates cut from the exact same `2.0 mm` CF sheet (`3.0 mm` bottom).
- **Full-size `19×19 mm` camera support on 3.5"** (`19.2 mm` inner gap) alongside **DJI O4 Lite** (with `2.5 mm` side spacers), **HDZero Race V3**, **TBS Unify Pro32 Nano**, and **ELRS Nano RX**.
- **Single source of truth**: [generate_frames_dxf.py](generate_frames_dxf.py) writes DXFs, previews, and `dxf_output/frames_geometry.json`, which feeds directly into FreeCAD and Blender.

---

## Specifications

| Spec | Flike 2" | Flike 3.5" |
| --- | --- | --- |
| **Geometry** | `101.5 mm` True-X | `166.0 mm` True-X |
| **Carbon plates** (`3K matte`, `1.58 g/cm³`) | `3.0 mm` bot / `2.0 mm` top / `2.0 mm` cam ×2 | `4.0 mm` bot / `2.0 mm` top / `2.0 mm` cam ×2 |
| **Carbon weight (B-Rep = DXF)** | **`16.64 g`** (`10.64` + `2.19` + `3.81`) | **`33.06 g`** (`25.30` + `3.04` + `4.73`) |
| **TPU gummies ×2 (`TPU 95A`, `1.21 g/cm³`)** | **`0.80 g`** (`0.40 g` ea) | **`0.89 g`** (`0.45 g` ea) |
| **Stack height (`h_stack`)** | `16.0 mm` *(slimmest practical: `15 mm`)* | `21.0 mm` *(slimmest practical: `15 mm`)* |
| **Stack mounting** | `25.5×25.5 mm` 45° diamond (`M2`) | `25.5×25.5 mm` (`M2`) + `20×20 mm` (`M3`) |
| **Motor mounting** | `9×9 mm` (`M2`, `Ø4.6 mm` shaft hole) | `12×12 mm` (`M2`, `Ø5.8 mm` shaft hole) |
| **Camera bay inner gap** | `14.2 mm` (`14 mm` O4 Lite / Nano) | `19.2 mm` (`19×19` Micro; O4 Lite w/ `2.5 mm` spacers) |
| **Rear standoffs** | `M2×16 mm` @ `(±6.80, -21.5 mm)` | `M2×21 mm` @ `(±10.60, -24.5 mm)` |
| **Front cross spacers** | `14.2 mm` *(or `14 mm` + `0.1 mm` shims)* | `19.2 mm` *(or `19 mm` + `0.1 mm` shims)* |
| **Rear top-plate antenna hole** | `Ø4.0 mm` | `Ø6.2 mm` |
| **Battery strap slot** | `10 mm` strap (centered spine) | `15 mm` strap (`+1.05 mm` clear of M3 heads) |
| **Prop → prop tip clearance** | `+20.97 mm` | `+28.48 mm` |
| **Prop → cam CF / TPU flange / rear ear** | `+1.39` / `+0.59` / **`+2.95 mm`** | `+2.64` / `+1.84` / **`+10.25 mm`** |
| **Unobstructed lens FOV @ `40°` tilt** | **`±44.6°`** vertical *(brow)* | **`±52.0°`** vertical *(brow)* |
| **O4 Lite tilt clearance (`0° / 20° / 40°`)** | Top `≥ +1.56 mm`, spacers `≥ +1.21 mm` | Top `≥ +3.42 mm`, spacers `≥ +2.76 mm` |
| **Nano / 19×19 clearance (`0° / 20° / 40°`)** | Top `≥ +3.74 mm`, spacers `≥ +3.25 mm` | Top `≥ +1.25 mm`, spacers `≥ +1.00 mm` |
| **CNC endmill compatibility** | `Ø1.5 mm` (`45°` dogbone mortises, `1.6 mm` vent) | `Ø1.5 mm` (`45°` dogbone mortises, `1.6–1.8 mm` slots) |

---

## 2D CNC Plates & Clearances

![Flike 2" plate preview](dxf_output/previews/2in_plates_preview.png)
![Flike 3.5" plate preview](dxf_output/previews/3.5in_plates_preview.png)

### CNC Cut Files (`dxf_output/`)
All DXFs are strict 1:1 mm closed `LWPOLYLINE` loops with true arc fillets on layer `CUT` (sheet labels on `LABELS`).

- **2-inch:** `2in_bottom_plate_3.0mm.dxf` (×1), `2in_top_plate_2.0mm.dxf` (×1), `2in_camera_side_plate_2.0mm.dxf` (×2), `2in_ALL_PLATES_sheet.dxf`
- **3.5-inch:** `3.5in_bottom_plate_4.0mm.dxf` (×1), `3.5in_top_plate_2.0mm.dxf` (×1), `3.5in_camera_side_plate_2.0mm.dxf` (×2), `3.5in_ALL_PLATES_sheet.dxf`

---

## Camera Pod TPU Gummies (3D Printable, Support-Free)

![TPU camera gummies engineering spec](dxf_output/previews/camera_gummies_spec.png)

Print-ready STLs sit **outer retention flange flat on `Z = 0`** — zero overhangs, zero bridges, zero supports required. Left and right parts are mirrored to match the `20°` zigzag window.

| File | Size (L × W × H) | Min Neck Wall | O4 Lite Tilt Range | Single-Screw Cam Tilt |
| --- | --- | --- | --- | --- |
| [`2in_camera_gummie_pair_print_flat.stl`](assembled_output/parts_stl/print_ready/2in_camera_gummie_pair_print_flat.stl) ([L](assembled_output/parts_stl/print_ready/2in_camera_gummie_L_print_flat.stl) / [R](assembled_output/parts_stl/print_ready/2in_camera_gummie_R_print_flat.stl)) | `15.35 × 21.96 × 2.80 mm` | `1.25 mm` (`3.1` perim) | `19°–30°` (`4.0×2.3 mm` slots) | `0°–45°` (`5.4×2.3 mm` slot) |
| [`3.5in_camera_gummie_pair_print_flat.stl`](assembled_output/parts_stl/print_ready/3.5in_camera_gummie_pair_print_flat.stl) ([L](assembled_output/parts_stl/print_ready/3.5in_camera_gummie_L_print_flat.stl) / [R](assembled_output/parts_stl/print_ready/3.5in_camera_gummie_R_print_flat.stl)) | `16.21 × 22.59 × 2.80 mm` | `1.29 mm` (`3.2` perim) | `17°–34°` (`4.8×2.3 mm` slots) | `0°–45°` (`6.2×2.3 mm` slot) |

- **Print settings:** `TPU 95A`, `0.4 mm` nozzle, `0.16 mm` layer height (`0.80 mm` flange = 5 layers), `3` wall loops, `100%` rectilinear infill, **no supports**.
- **Camera screws:** **`M2×5` or `M2×6` button-head** (+ optional M2 washer) — `2.80 mm` total TPU thickness gives `2.2–3.2 mm` thread engagement.
- **Fit checks:** `0.000 mm³` collision against carbon plates, horizontal plates, spacers, and screws; `0` non-manifold edges on all exported STLs.

---

## Hardware BOM (Per Frame)

- **2×** Rear M2 standoffs: `16 mm` (2") / `21 mm` (3.5")
- **2×** Front M2 cross spacers (`OD 4.0 mm`): `14.2 mm` (2") / `19.2 mm` (3.5") *(or standard `14 mm` / `19 mm` + `0.1 mm` M2 shim per side)*
- **2×** Rear **bottom** M2 screws: **`M2×6`** (2", `3 mm` CF) / **`M2×8`** (3.5", `4 mm` CF)
- **6×** `M2×5` button-head screws (2× rear top + 4× front cross spacers)
- **16×** Motor M2 screws: **`M2×5`** (2") / **`M2×6`** (3.5") *(confirm screws don't touch motor windings)*
- **2–4×** `M2×5` or `M2×6` camera mounting screws (+ optional M2 washers)
- **2×** Printed TPU 95A camera pod gummies (1× L, 1× R)
- *(3.5" w/ O4 Lite only)* **2–4×** `2.5 mm` M2 side spacers

*Note: Before cutting carbon, print all 4 flat plates in PLA/PETG at actual thickness to dry-fit your exact stack, USB-C plug, battery strap, and camera driver access.*

---

## Recommended High-Power 3S/4S Acro Builds

### Flike 2" (`9×9 mm` M2 motors, `4S` max punch or light `3S`)
- **Motors:** T-Motor F1204 5000KV (`6.9 g`, 3S/4S) — or Flywoo Nin V2 1203 Pro 4850–5500KV (`4.7 g`)
- **AIO (`25.5×25.5`):** HDZero Gamma 45A AIO (AM32, built-in ELRS, 8V/3A BEC) or SpeedyBee F405 40A Bluejay AIO
- **VTX / Camera:** DJI O4 Lite, HDZero Race V3, or TBS Unify Pro32 Nano 5G8 + `14×14 mm` Analog Nano
- **Props:** Gemfan Hurricane 2023-3 or HQProp T2×2×3 (`1.5 mm` T-mount)
- **Battery (XT30):** `4S` 450–550 mAh (Dogcom 150C / Tattu R-Line 95C) or `3S` 550 mAh LiHV

### Flike 3.5" (`12×12 mm` M2 motors, `4S` powerhouse)
- **Motors:** GEPRC SPEEDX2 1804 3450KV (`13.2 g`, exact `12×12` drop-in) or T-Motor P1804 3400KV  
  *(Note: T-Motor P1604 3800KV uses a `9×9 mm` pattern — update `motor_bc` in `generate_frames_dxf.py` before cutting if using P1604.)*
- **AIO (`25.5×25.5`):** NeutronRC F722/H743 45A AIO, HDZero Gamma 45A AIO, or SpeedyBee F405 40A Bluejay AIO
- **VTX / Camera:** Full-size `19×19 mm` Micro camera + HDZero Race V3 (`20×20` M3 grommets) / TBS Pro32 Nano, or DJI O4 Lite (`2.5 mm` side spacers)
- **Props:** Gemfan Hurricane 3525-3 or HQProp 3.5×2.5×3 (`1.5 mm` T-mount)
- **Battery (XT30):** `4S` 650–750 mAh (Dogcom 150C / Tattu R-Line 95C) or `4S` 850 mAh (CNHL MiniStar / GNB)

---

## Repository Structure

```text
flike/
├── generate_frames_dxf.py         # Parametric 2D DXF + frames_geometry.json + 2D previews
├── build_step_freecad.py          # FreeCAD B-Rep STEP/FCStd/STL + TPU gummies generator
├── build_blend.py                 # Blender EEVEE assembly & studio hero render pipeline
├── dxf_output/                    # 1:1 mm CNC DXFs, frames_geometry.json, & 2D previews
│   └── previews/
└── assembled_output/              # STEP, FCStd, .blend, component STLs, & 3D renders
    ├── parts_stl/
    │   └── print_ready/           # Drop-in Z=0 flat TPU 95A camera pod gummies (L, R, pair)
    └── previews/
```

---

## Regenerating Outputs

All dimensions live in `make_2in_config()` and `make_35in_config()` inside [generate_frames_dxf.py](generate_frames_dxf.py).

```bash
# 1. DXFs, frames_geometry.json, and 2D verification + gummie spec previews
python3 generate_frames_dxf.py

# 2. FreeCAD B-Rep STEP, FCStd, assembled STLs, and print-flat TPU gummies
freecadcmd build_step_freecad.py

# 3. Blender 5.x assembly (.blend) and EEVEE studio renders
blender --background --python build_blend.py
```

*Requires:* Python 3 (`ezdxf`, `matplotlib`, `numpy`), FreeCAD 26+ (`freecadcmd`), and Blender 4+/5+.
