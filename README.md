# Raspberry Pi 2B KVM

A KVM project built around a Raspberry Pi 2 Model B, a USB video capture device, and a CH9329 board connected to a female USB Type-A connector.

The project includes a browser KVM console and a parameter-driven FreeCAD enclosure with a base and removable lid. The console runs at **http://10.0.0.11:8080** with authenticated HDMI video and CH9329 keyboard/mouse control; see [software/README.md](software/README.md) for operation and installation. The enclosure's stepped front keeps the Ethernet jack directly accessible while a narrow forward pod houses the plugged-in video capture device. Removable sliding snap bridges retain the capture device and CH9329 without device-mounting screws. A flat lid tongue slides horizontally into a through-slot in the pod's front wall; two rear screws secure the lid.

## Confirmed hardware constraints

All dimensions are in millimeters and come from the project brief and follow-up measurements.

| Item | Constraint |
| --- | --- |
| Main board | Raspberry Pi 2 Model B |
| USB video capture connection | Bottom-right Raspberry Pi USB port, viewed directly from the USB and Ethernet connector side |
| Raspberry Pi with video capture plugged in | 147 mm overall length, including the microSD/TF card protrusion |
| MicroSD/TF card protrusion | Approximately 2.5 mm; already included in the 147 mm measurement |
| Extra width with capture plugged in | 6 mm wider than the Pi PCB; direction of the overhang is not yet confirmed |
| Capture body width × thickness | 28 × 13.35 mm; thickness is the user's selected approximate modeling value |
| Capture left shell to Pi Ethernet right edge | 15.5 mm |
| Capture left shell to Pi left PCB edge | Slightly over 33 mm, approximate; model gives 33.505 mm |
| Capture HDMI face to body front edge | Flush, 0 mm offset |
| Pi left PCB edge to side-port faces | Micro-USB 1 mm, HDMI 1.5 mm, audio 2.5 mm of projection |
| Capture HDMI shield bottom | 1 mm above the underside of the Pi PCB |
| Capture HDMI opening | Bottom 5 mm above shield bottom; top 3 mm below shield top; wider at the top than the bottom |
| CH9329 board with female USB Type-A connector | 77 mm overall assembly length |
| CH9329 assembly maximum width | 16 mm |
| CH9329 and connector assembly height | Strictly less than 20 mm |
| CH9329 female USB-A shell bottom | 2 mm above the CH9329 assembly bottom |
| CH9329 connection to Pi | Cable; separately mounted board |
| Pi ports to expose | Ethernet, micro-USB, HDMI, and 3.5 mm audio |

These are assembly measurements, not finished enclosure dimensions. Widths, mounting positions, cable space, and enclosure clearances still need to be established.

## Project layout

- `hardware/measurements.json` — recorded dimensions and explicitly unknown measurements.
- `hardware/connector_references.json` — manufacturer reference dimensions for front and Pi-side socket examples.
- `hardware/pi_mechanical_reference.json` — official B+ connector coordinates and their mapping to the Pi 2B model.
- `docs/enclosure.md` — enclosure concept, nominal references, assumptions, and remaining measurements.
- `docs/capture-hdmi-orientation.svg` — front-view diagram of the capture input and its measured vertical offsets.
- `docs/connector-cutouts.md` — connector drawing sources, smaller front cutouts, and face placement.
- `docs/ch9329-retention.md` — side guides, front/rear stops, removable USB-shell snap bridge, and assembly procedure.
- [docs/ch9329-wiring.md](docs/ch9329-wiring.md) — Raspberry Pi 2B physical pin mapping, pin 1 orientation, power, and UART-level checks for the CH9329.
- `cad/enclosure_parameters.json` — adjustable design dimensions and provisional hardware envelopes.
- `cad/build_enclosure.py` — native CAD generation, geometry validation, manufacturing exports, and preview.
- `cad/interface_audit.py` — independent saved-CAD dimension and actual-window audit, including a Chinese report and overlay plot.
- `cad/README.md` — rebuilding and output conventions.
- [software/README.md](software/README.md) — browser console, confirmed hardware, installation, configuration, and service checks.

## Current status

The enclosure uses a side-by-side arrangement and a 147 mm Pi/capture length envelope. The capture section uses the measured 28 mm width and user-selected approximate 13.35 mm thickness. Its measured 15.5 mm gap to Ethernet controls lateral placement. The official nominal Ethernet right edge is 18.005 mm from the PCB side, placing the capture left edge at 33.505 mm, consistent with the user's "slightly over 33 mm" check. These dimensions imply a 5.505 mm right overhang, differing from the separately reported 6 mm by 0.495 mm. The bay reserves the full 62 mm width allowance, and the audit flags this discrepancy. The CH9329 occupies a separate retention bay with a cable-routing gap beside the Pi. Its cradle has side guides, a front shell-retaining bezel, a cable-notched rear stop, and a removable snap bridge over the USB socket's metal shell.

The default overall envelope is **153.5 × 107.1 × 34.8 mm** (length × width × height). The base has straight wall tops, with no inward perimeter ledge. The lid rests on those wall tops and uses a locating lip, front tongue, and two rear screws. The local Pi-side wall is 1 mm thick; standard walls, floor, and lid are 2.4 mm. The CH9329's 16 mm maximum width fits a **16.4 mm guide channel**. Its bay has been moved 8 mm farther right to increase USB plug clearance beside the capture pod. The capture input uses a **15.7 × 6.2 mm** cutout. The USB-A retaining bezel exposes a **13.3 × 5.9 mm mating window**, with a larger relief pocket behind it. The Pi-side openings are **8.6 × 3.5 mm Micro-USB**, **15.7 × 6.2 mm HDMI**, and **7 mm round audio**. Socket-reference dimensions and actual plug bodies still need a fit check.

The five printable parts are `exports/base.stl`, `exports/lid.stl`, `exports/ch9329-clamp.stl`, and `exports/capture-hold-down-1.stl` / `exports/capture-hold-down-2.stl`. All are oriented flat at Z=0. The base has open support pedestals and tapered snap posts rather than roofed rails. Each bridge's keyhole slots go over the post heads, then slide 1.4 mm toward the rear to lock; its spring tongue prevents sliding back out and releases when pressed inward. The capture bridges leave 0.3 mm nominal clearance above the specified 13.35 mm body thickness; the CH9329 bridge leaves 0.2 mm above the USB shell. Device-retention bridges have no screw holes or fasteners. The Pi mounting features and two rear lid screws remain. Review `exports/lid-fit-preview.png` and the retention previews before assembly.

The model is a fit concept. The [Pi-to-CH9329 wiring guide](docs/ch9329-wiring.md) records the pin mapping and electrical checks. The KVM software uses the GPIO UART at 9600 baud and passes the capture's MJPEG video through uStreamer. The CAD source is parameter-driven; rebuild after editing its JSON parameters. The saved FreeCAD file contains named generated solids and hardware reference envelopes.

Each rebuild independently reopens the FCStd and measures the actual connector solids and window cross-sections. `exports/interface-audit.md` reports all supplied dimensions, window center offsets, edge clearances, projected-profile coverage, and approach blockage. `exports/interface-alignment.png` overlays the saved window outlines and connector profiles. The current seven modeled windows align, while the separate 0.495 mm width discrepancy remains explicit. Pi side-socket vertical offsets, actual socket parts, capture USB-plug geometry, and CH9329 socket centering remain physical-fit assumptions.

## Next steps

1. Open the generated enclosure and review the stepped layout and port positions.
2. Confirm which side carries the extra 6 mm, measure the capture outline, and check the actual socket dimensions against the manufacturer references.
3. Check mounting points, plug bodies, CH9329 connector retention, and the inter-board cable route.
4. Update the design parameters and check snap travel, bridge clearance, Pi mounting pilots, and lid fit with small samples before a full print.
5. Follow the [CH9329 wiring guide](docs/ch9329-wiring.md) for electrical checks and the [software guide](software/README.md) to operate or reinstall the console.

Update `hardware/measurements.json` when measurements become available. A `null` value means unknown, never zero.
