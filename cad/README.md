# Enclosure CAD

`build_enclosure.py` creates five printable parts using FreeCAD's native solid-modeling kernel: a base, lid, separate CH9329 snap bridge, and two capture-device snap bridges. The main body holds the Raspberry Pi and the separately mounted CH9329 assembly side by side. A forward pod covers the capture device, leaving the Pi's Ethernet jack accessible in the front-left recess. Open support pedestals carry the bridges; tapered 45-degree posts engage keyhole slots and take lift loads. A press-to-release spring tongue prevents each bridge from sliding back out. The device bridges use no screws, holes, or screw bosses. Pi board mounting and the two rear lid screws are unchanged.

## Sources and parameters

- `../hardware/measurements.json`: user-provided measurements. Unknown values remain `null`.
- `../hardware/connector_references.json`: nominal socket dimensions from manufacturer drawings, separately identified from user measurements.
- `../hardware/pi_mechanical_reference.json`: official B+ DXF connector coordinates, PDF heights, and the transformation into the Pi 2B model's axes.
- `enclosure_parameters.json`: nominal Pi geometry, explicit hardware assumptions, wall dimensions, opening sizes, supports, snap-fit clearances, Pi mounts, and lid fit.
- `../docs/enclosure.md`: design rationale, reference sources, assembly instructions, and unresolved fit details.

All geometry uses millimeters. X runs to the viewer's right when looking at the Pi USB/Ethernet face, Y runs toward the microSD end, and Z runs upward from the enclosure floor. The origin is on the enclosure's outer front plane; the actual stepped footprint does not occupy every point in its bounding rectangle.

## Rebuild

Use a Python installation compatible with the installed FreeCAD Python modules, including `FreeCAD`, `Part`, `Mesh`, and `MeshPart`. Matplotlib and NumPy provide the optional preview.

```sh
python3 cad/build_enclosure.py
```

Run the command from the repository root. The script also looks for FreeCAD modules in common Linux installation paths. A headless environment that lacks an operating-system account entry may need `FREECAD_USER_HOME` set to an existing writable directory. Do not change your normal home directory.

```sh
python3 cad/build_enclosure.py --no-preview
python3 cad/build_enclosure.py --parameters cad/enclosure_parameters.json --output exports
```

The generator writes these ignored build artifacts:

| File | Contents |
| --- | --- |
| `exports/pi-kvm-enclosure.FCStd` | FreeCAD document with named enclosure solids and nominal/provisional hardware reference shapes |
| `exports/enclosure.step` | All five printable parts in assembled positions, without hardware references |
| `exports/base.stl` | Base, floor down at Z=0 |
| `exports/lid.stl` | Lid inverted, exterior down at Z=0, locating lip upward |
| `exports/ch9329-clamp.stl` | CH9329 USB-shell bridge with keyhole slots and a press-to-release spring tongue, flat at Z=0; no fasteners |
| `exports/capture-hold-down-1.stl`, `exports/capture-hold-down-2.stl` | Removable capture-device bridges with keyhole slots and press-to-release spring tongues, flat at Z=0; no fasteners |
| `exports/enclosure-preview.png` | Exploded CAD preview and annotated top layout |
| `exports/ch9329-retention-preview.png` | Cropped CH9329 cradle detail with the snap bridge lifted for visibility |
| `exports/lid-fit-preview.png` | Bare base with straight wall tops, plus the lid underside with its locating lip and tongue |
| `exports/validation.json` | Geometry, interference, port-approach, and written-STL checks |
| `exports/interface-audit.md`, `exports/interface-audit.json` | Chinese dimension audit and structured checks measured from the saved CAD, with unresolved discrepancies |
| `exports/interface-alignment.png` | Actual saved window outlines overlaid with connector profiles; omitted with `--no-preview` |

The FreeCAD file stores generated solids, not a sketch/pad history or live-linked JSON. Edit the JSON and rerun the generator to change dimensions. Measured capture body width and the 15.5 mm gap from its left shell to the Pi Ethernet socket's right edge control capture placement. The Ethernet shell's width and PCB position remain nominal references. Keep the generator and parameters under version control; regenerate exports as needed. Rebuilding replaces generated files in the chosen output directory.

## Checks

Generation requires one valid connected solid per printable part, no interference between assembled printable parts, no enclosure interference with the modeled hardware envelopes, and unobstructed modeled plug approaches for all seven openings. It compares the upper wall band with the band below to reject an inward top ledge, verifies the 1 mm Pi wall reaches the top, checks both rear lid-screw paths, and checks that the front tongue engages its unobstructed slot. It reopens the FCStd, STEP, and STL exports and checks the STL meshes for closed manifold edges. Capture and CH9329 retention checks deliberately move their hardware references to test the open supports, tapered post/keyhole retention, rear stops, latch overlap, and press/slide/lift removal path. These checks cover the modeled assumptions; they cannot establish printed fit, spring force, fatigue, strength, or fit to unmeasured hardware and cables. Check the first-layer orientation and post-cap finish in the intended slicer before a full print.

`interface_audit.py` runs after saving and does not import the generator. It measures the saved individual Pi connector solids, capture body/socket, and CH9329 envelope/socket. It locates the physical wall from material above each opening, extracts the actual window void at that wall, checks its center and size, projects the socket profile into it, and tests the entire route against all printed parts. CH9329 is checked against the USB mating mouth; the outer shell must overlap the retaining bezel on all four sides. The audit distinguishes user dimensions, user-selected thickness, approximate descriptions, official references, and reserved upper bounds. Numerical comparison tolerance is not a printing or measurement tolerance.

The official nominal Ethernet geometry and the 15.5 mm gap place the capture left edge 33.505 mm from the Pi PCB edge. This agrees with the user's "slightly over 33 mm" check. With a 28 mm body, the resulting right overhang is 5.505 mm, which differs from the earlier 6 mm additional-width measurement by 0.495 mm. A 62 mm bay reserves the full reported allowance. The audit keeps `user_dimensions_all_match: false` and reports `requires_dimension_review` until the discrepancy is resolved; successful export means the geometry and alignment checks pass. To make a standalone audit fail on any discrepancy, use `--strict`:

```sh
python3 cad/interface_audit.py --strict
python3 -m unittest discover -s cad -p 'test_*.py'
```

Fault-injection tests shift connector solids inside their otherwise clear windows, add an obstruction behind a window, and invert the HDMI trapezoid. These defects must be detected even when reference bounding boxes still overlap the openings.

The default envelope is **153.5 × 107.1 × 34.8 mm**. The CH9329 bay is shifted 8 mm right relative to the previous layout, increasing the clearance between its USB-A shell and the capture pod. The base ends in straight walls, without a continuous inward ledge. The lid plate is inset 0.3 mm from the outer perimeter and rests on the wall tops. Its locating lip projects downward 3 mm, with 0.3 mm clearance to the standard inside wall and relief around the rear screw bosses. A flat front tongue engages the horizontal through-slot in the pod wall, and two rear screws secure the opposite end. The rear bosses clear the Pi PCB after moving the board closer to its side openings.

The capture body uses a measured 28 mm width and user-selected approximate 13.35 mm thickness, with its HDMI face flush to its front edge. That face sits 1.1 mm behind the exterior: a local internal pocket leaves 0.8 mm of panel and 0.3 mm of clearance. Raised side guides, bottom saddles, a rear shoulder, and two removable bridges locate the body. Each bridge rests on open pedestals; two 45-degree tapered posts pass through its keyhole slots and retain it against lift. Slide the bridge rearward 1.4 mm to lock; press the spring tongue and slide it forward 1.4 mm to unlock, then lift it off the posts. The bridge has 0.3 mm nominal clearance above the body. Contact surfaces and printed snap behavior still need checking on the actual device. The front casing shares the specified body thickness, so the supplied 5/3 mm offsets imply a 5.35 mm HDMI opening height; reference widths remain provisional.

The CH9329 USB-A face sits 0.9 mm behind the exterior: a 0.8 mm retaining lip and 0.1 mm nominal gap. Its small window clears the mating opening while overlapping the outer shell rim as a front stop. Side guides, a cable-notched rear stop, bottom edge supports, and a removable snap bridge retain the assembly. The bridge rests on open pedestals; two tapered posts pass through keyhole slots and carry lift load, with 0.2 mm nominal clearance above the USB shell. Slide the bridge rearward 1.4 mm to lock; press its spring tongue and slide forward 1.4 mm to unlock, then lift it off. Pi-side openings use the 8.6 × 3.5 mm Micro-B reference-derived window, a 15.7 × 6.2 mm HDMI window, and a 7 mm circular provisional audio window. A 1 mm minimum face setback places Micro-USB, HDMI, and audio at 2.5, 2, and 1 mm from the exterior respectively. The local Pi-side wall is 1 mm thick from the floor to the top. Actual plug overmolds still need checking. See `../docs/connector-cutouts.md` and `../docs/ch9329-retention.md` for the reference dimensions and cutout details.
