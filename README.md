# Flike

Lightweight, slammed **`15 mm` Squished-X** acro freestyle FPV frames in **2-inch** and **3.5-inch** sizes — tapered blade arms, chamfered chevron motor pads, reference-matched predator-fang camera pods (`28°` high-acro bias), and support-free 3D-printable TPU 95A triple-pill camera gummies.

| Flike 2" (`101.8 mm` Squished-X, `16.08 g` CF) | Flike 3.5" (`166.0 mm` Squished-X, `32.44 g` CF) |
| :---: | :---: |
| ![Flike 2" 3D render](assembled_output/previews/2in_3d_blender_preview.png) | ![Flike 3.5" 3D render](assembled_output/previews/3.5in_3d_blender_preview.png) |

## Highlights

- **Slammed `15 mm` Squished-X (`~9%`) acro chassis** with tapered blade arms (muscular root, razor-thin tip) and chamfered chevron motor pads for lower CG, locked-in pitch dives, and minimal rotational inertia.
- **Signature Flike design language**: directional **chevron-arrow exoskeleton spine** on the top plate, twin-fin V-tail spoiler, matching chevron center core windows on the bottom plate, and **dual canopy vents** (lower shark-gill + upper-rear fastback intake) on the camera pod.
- **Captive interlocking predator-fang camera pod (`28°` freestyle bias)** with faceted fighter-jet crown, angular rear intake bay, `45°` CNC dogbone mortise slots into both top and bottom plates, and dual cross spacers.
- **Mirror-matched, support-free TPU 95A triple-pill camera gummies** (`0.10 mm/side` slip fit, flush inner wall, `0.80 mm` outer flange, `0.35×45°` lead-in chamfer, `3.1–3.6` perimeters around every M2 slot).
- **Single-sheet simplicity on 2"**: top plate and camera side plates share the exact same `2.0 mm` CF sheet (`3.0 mm` bottom).
- **Single `12×12 mm` M2 motor pattern & full-size `19×19 mm` camera support on 3.5"** (`19.2 mm` inner gap) alongside **DJI O4 Lite** (with `2.5 mm` side spacers), **HDZero Race V3**, **TBS Unify Pro32 Nano**, and **ELRS Nano RX**.
- **Single source of truth**: [generate_frames_dxf.py](generate_frames_dxf.py) writes DXFs, previews, and `dxf_output/frames_geometry.json`, which feeds directly into FreeCAD and Blender.
- **Complete CAD reference assembly**: includes **ISO 7380-1 M2 hex-socket domed button-head screws** (threaded shafts + `1.3 mm` hex recesses, including camera screws through the gummies), a toggleable `Reference_Electronics` collection (`25.5×25.5` AIO, DJI O4 Lite VTX `30×30×6 mm`, O4 Lite camera at `28°` tilt), and optional Blender `Real_Refer_CAD` imports for local STEP files (`refer-cad/`, gitignored).

### Real Hardware Fit Renders (Local `refer-cad` STEP Models)
| Flike 2" w/ Real O4 Lite + NeutronRC AT32 AIO | Flike 3.5" w/ Real HGLRC 1804 + Caddx Ratel Pro V2 |
| :---: | :---: |
| ![Flike 2" real CAD render](assembled_output/previews/2in_real_cad_preview.png) | ![Flike 3.5" real CAD render](assembled_output/previews/3.5in_real_cad_preview.png) |

**Verified fit findings from real STEP files:**
- **`Hglrc 1804` motor (`Ø23.3 mm` bell):** drops straight onto the `3.5"` chevron pads.
- **`Caddx Ratel Pro V2` (`18.95×18.95 mm` body):** slips cleanly into the `19.2 mm` `3.5"` bay (`+0.125 mm/side`).
- **`NeutronRC AT32 AIO` (`7.51 mm`) + `DJI O4 Lite VTX` (`6.04 mm`):** `13.55 mm` bare — fits inside `h_stack = 15.0 mm` with tight `~0.7 mm` top/bottom margin.
- **`NeutronRC AT32 AIO` (`7.51 mm`) + `HDZero Race V2` (`7.50 mm`):** `15.01 mm` bare — **bump `h_stack` to `18.0 mm`** if stacking Race V2/V3 above a thick AIO.
- **`DJI O4 Lite` camera:** bare body is **`14.00 mm` wide** (fits `14.2 mm` `2"` bay); note the stock DJI mounting shroud/clip in the STEP sits outside the side plates unless stripped/adapted.

---

## Specifications

| Spec | Flike 2" | Flike 3.5" |
| --- | --- | --- |
| **Geometry** | `101.8 mm` Squished-X (`75.0 × 68.8 mm`) | `166.0 mm` Squished-X (`122.4 × 112.2 mm`) |
| **Carbon plates** (`3K matte`, `1.58 g/cm³`) | `3.0 mm` bot / `2.0 mm` top / `2.0 mm` cam ×2 | `4.0 mm` bot / `2.0 mm` top / `2.0 mm` cam ×2 |
| **Carbon weight (B-Rep = DXF)** | **`16.09 g`** (`10.49` + `1.97` + `3.64`) | **`32.43 g`** (`25.05` + `2.79` + `4.59`) |
| **TPU gummies ×2 (`TPU 85A–95A`, `1.21 g/cm³`)** | **`0.74 g`** (`0.37 g` ea) | **`0.83 g`** (`0.41 g` ea) |
| **Tapered blade arms** | `6.2 mm` root → `4.2 mm` tip | `9.4 mm` root → `6.4 mm` tip |
| **Stack height (`h_stack`)** | **`15.0 mm`** *(`M2×15` standoffs)* | **`18.0 mm`** *(`M2×18` — real gap above `7.5 mm` AIO/VTX)* |
| **Stack mounting** | `25.5×25.5 mm` 45° diamond (`M2`) | `25.5×25.5 mm` (`M2`) + `20×20 mm` (`M3`) |
| **Motor mounting** | `9×9 mm` (`M2`, `Ø4.6 mm` shaft hole) | **`12×12 mm`** single pattern (`M2`, `Ø5.8 mm`) |
| **Camera bay inner gap** | `14.2 mm` (`14 mm` O4 Lite / Nano) | `19.2 mm` (`19×19` Micro; O4 Lite w/ `2.5 mm` spacers) |
| **Rear standoffs** | `M2×15 mm` @ `(±6.80, -21.5 mm)` | `M2×18 mm` @ `(±10.60, -24.5 mm)` |
| **Front cross spacers (anti-jello)** | **`OD 4.5 mm`** × `14.2 mm` *(`tab clear 0.06 mm`)* | **`OD 4.5 mm`** × `19.2 mm` *(`tab clear 0.06 mm`)* |
| **Rear top-plate antenna hole** | `Ø4.0 mm` | `Ø6.2 mm` |
| **Battery strap slot** | `10 mm` strap (centered spine) | `15 mm` strap (`+1.05 mm` clear of M3 heads) |
| **Prop → prop clearance (`X / Y`)** | `+24.20` / `+18.00 mm` | `+33.50` / `+23.30 mm` |
| **Prop → cam CF / TPU flange / rear ear** | **`+3.00`** / `+2.20` / **`+3.80 mm`** | **`+5.15`** / `+4.35` / **`+10.91 mm`** |
| **Unobstructed lens FOV @ `45°` tilt** | **`±74.2°`** *(up spacer; brow behind lens)* | **Completely clear (`±999°`)** |
| **O4 Lite tilt clearance (`20° / 28° / 45°`)** | Top `≥ +1.84 mm`, `OD 4.5` `≥ +1.41 mm` | Top `≥ +3.47 mm`, `OD 4.5` `≥ +2.81 mm` |
| **Nano / 19×19 clearance (`20° / 28° / 45°`)** | Top `≥ +3.83 mm`, `OD 4.5` `≥ +3.97 mm` | Top `≥ +1.55 mm`, `OD 4.5` `≥ +2.11 mm` |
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

Print-ready STLs sit **outer retention flange flat on `Z = 0`** — zero overhangs, zero bridges, zero supports required. Left and right parts are mirrored to match the `28°` acro zigzag window.

| File | Size (L × W × H) | Min Neck Wall | O4 Lite Tilt Range | Single-Screw Cam Tilt |
| --- | --- | --- | --- | --- |
| [`2in_camera_gummie_pair_print_flat.stl`](assembled_output/parts_stl/print_ready/2in_camera_gummie_pair_print_flat.stl) ([L](assembled_output/parts_stl/print_ready/2in_camera_gummie_L_print_flat.stl) / [R](assembled_output/parts_stl/print_ready/2in_camera_gummie_R_print_flat.stl)) | `16.81 × 20.64 × 2.80 mm` | `1.17 mm` (`2.9` perim) | `27°–39°` (`4.0×2.3 mm` slots) | `0°–45°` (`5.4×2.3 mm` slot) |
| [`3.5in_camera_gummie_pair_print_flat.stl`](assembled_output/parts_stl/print_ready/3.5in_camera_gummie_pair_print_flat.stl) ([L](assembled_output/parts_stl/print_ready/3.5in_camera_gummie_L_print_flat.stl) / [R](assembled_output/parts_stl/print_ready/3.5in_camera_gummie_R_print_flat.stl)) | `17.66 × 21.25 × 2.80 mm` | `1.12 mm` (`2.8` perim) | `26°–42°` (`4.6×2.3 mm` slots) | `0°–45°` (`6.2×2.3 mm` slot) |

- **Anti-jello print settings:** **`TPU 85A–90A`** (or `TPU 95A` for maximum crash toughness), `0.4 mm` nozzle, `0.16 mm` layer height (`0.80 mm` flange = 5 layers), `3` wall loops, `100%` rectilinear infill, outer flange flat on bed (`Z = 0`), **no supports**. Do **not** overtighten camera screws — crushing TPU kills damping.
- **Camera screws:** **`M2×5` or `M2×6` button-head** (+ optional M2 washer) — `2.80 mm` total TPU thickness gives `2.2–3.2 mm` thread engagement.
- **Fit checks:** `0.000 mm³` collision against carbon plates, horizontal plates, spacers, and screws; `0` non-manifold edges on all exported STLs.

---

## Hardware BOM (Per Frame)

- **2×** Rear M2 standoffs: **`15 mm`** (2") / **`18 mm`** (3.5")
- **2×** Front M2 cross spacers (**`OD 4.5 mm`**): `14.2 mm` (2") / `19.2 mm` (3.5") *(or standard `14 mm` / `19 mm` + `0.1 mm` M2 shim per side)*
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
