# Enclosure design baseline

## Orientation

The front reference view is looking directly at the Raspberry Pi's USB and Ethernet connector side. In this view, the USB video capture device occupies the bottom-right USB socket. Preserve this orientation in measurement notes and CAD drawings.

X runs rightward in that view, Y runs from the capture nose toward the microSD end, and Z runs upward. The enclosure has a stepped front: the narrow capture pod projects forward of the wall containing the Ethernet opening.

## Recorded constraints

`hardware/measurements.json` is the structured measurement record. All dimensions use millimeters. Unknown values are `null`.

### Raspberry Pi and video capture assembly

- The complete measured length is 147 mm with the capture device plugged into the specified USB socket.
- This length already includes approximately 2.5 mm of microSD/TF card protrusion. Do not add that protrusion again.
- The 147 mm measurement describes the physical assembly. Allowances for fitting, walls, card removal, and cables are separate design decisions.
- The capture body is 28 mm wide, with an approximate 13.35 mm thickness selected by the user for modeling. Its left shell edge is 15.5 mm from the right edge of the Pi Ethernet socket. The HDMI socket face is flush with the body's front edge. Its detailed outline and contact surfaces remain unmeasured.
- The capture left edge is also described as slightly over 33 mm from the Pi left PCB edge. The official nominal Ethernet right edge is 18.005 mm from that PCB edge, so the 15.5 mm gap places the capture at 33.505 mm, consistent with that approximate check.
- The earlier assembly-width measurement was 6 mm wider than the Pi PCB. The 33.505 mm placement and 28 mm body width imply a 5.505 mm right overhang, differing by 0.495 mm. The audit reports this unresolved discrepancy rather than treating all user dimensions as exact matches. CAD reserves the full 62 mm bay width corresponding to the reported 6 mm allowance.
- Pi side-port faces project beyond the left PCB edge by 1 mm for Micro-USB, 1.5 mm for HDMI, and 2.5 mm for audio.

### CH9329 and female USB Type-A assembly

- The board and female USB Type-A connector together measure 77 mm in overall length.
- The assembly height is strictly less than 20 mm. This is an upper bound, not a measured 20 mm height.
- The assembly's maximum width is 16 mm. The female USB-A shell bottom is 2 mm above the assembly bottom. Mounting details, the exact socket part, and wiring space remain unmeasured.
- The CH9329 is connected to the Pi by cable. It is mounted separately, with a routing gap and floor tie points between the two boards. The documented connection is Pi physical pin 8 (TXD) to CH9329 RXD, Pi physical pin 10 (RXD) to CH9329 TXD, Pi physical pin 6 to GND, and Pi physical pin 2 or 4 to the CH9329 5V pin; see [CH9329 wiring](ch9329-wiring.md) for power and logic-level conditions.

### Combined layout

The first concept places the CH9329 alongside the Pi in the main body. Their lengths overlap rather than adding to 224 mm. The CH9329 female USB-A opening is in the main body's front-right recess; the capture input is at the projecting nose.

## First enclosure concept

The editable source is `cad/build_enclosure.py`, driven by `cad/enclosure_parameters.json`. It generates a FreeCAD document, STEP assembly, five STL parts, enclosure and retention previews, and a validation report. The native document stores generated shapes; edit the JSON and rebuild to change dimensions.

| Design choice | Initial value or arrangement |
| --- | --- |
| Maximum external envelope, length × width × height | 153.5 × 107.1 × 34.8 mm, provisional |
| Footprint | Stepped main body with narrow forward capture pod |
| Wall / floor / lid thickness | 2.4 / 2.4 / 2.4 mm |
| Local Pi-side wall | 1 mm from the floor to the top; relieved from inside |
| Local capture-front skin | 0.8 mm, with internal relief behind it |
| Internal height above floor | 30 mm |
| Pi underside clearance / standoff height | 6 mm |
| Lid | Plate inset 0.3 mm from the outer perimeter, resting on straight wall tops; locating lip, front retaining tongue, two rear screws, ventilation slots |
| Lid locating lip | 3 mm deep, 1.2 mm thick, with 0.3 mm clearance to the standard inside wall and relief around the rear screw bosses; base has no inward top ledge |
| CH9329 assembly maximum width | Measured 16 mm |
| CH9329 reserved height | 20 mm design envelope; actual assembly is strictly less than 20 mm |
| Gap from Pi/capture bay to CH9329 bay | 16 mm; increased by 8 mm to clear USB plugs beside the capture pod |
| Capture retention | Raised side guides, bottom saddles, front stop, rear shoulder, open support pedestals, and two keyhole snap bridges with 0.3 mm device clearance; no device screws |
| CH9329 retention | 16.4 mm side-guide channel, front shell-retaining bezel, cable-notched rear stop, open support pedestals, and one keyhole snap bridge over the USB shell with 0.2 mm clearance; no device screws |

The Pi/capture bay reserves 62 mm, covering the earlier 6 mm added-width measurement. The capture itself is placed using the measured 15.5 mm gap and official nominal Ethernet shell. The measured 147 mm length already includes the card protrusion; the case adds clearances and walls once.

The capture body uses a measured 28 mm width and user-selected approximate 13.35 mm thickness, recorded in `hardware/measurements.json`. These dimensions drive its envelope and bridge height. Side guides leave 0.4 mm clearance per side and rise 2.5 mm above the body support plane. Two removable bridges rest on open pedestals. Tapered 45-degree posts engage keyhole slots in the bridges and carry upward load without a roofed rail; a press-to-release spring tongue prevents the short reverse slide that would unlock the keyholes. Slide each bridge rearward 1.4 mm to lock, or press the tongue and slide it forward 1.4 mm to unlock, then lift. The bridges leave a nominal 0.3 mm clearance above the body and have no device screw holes, bosses, or fasteners. A rear shoulder outside the Pi USB housing limits rearward movement. Verify the actual body contour and these support/stop surfaces before printing.

### Capture HDMI input shield and orientation

Looking directly into the capture device's HDMI input, its opening is **wider at the top and narrower at the bottom**. The user's vertical measurements refer to the underside of the Pi PCB and the outside of the shield/casing surrounding the input:

| Feature | Measured vertical relationship |
| --- | --- |
| Shield bottom | 1 mm above the Pi PCB underside |
| HDMI opening bottom | 5 mm above the shield bottom, therefore 6 mm above the Pi PCB underside |
| HDMI opening top | 3 mm below the shield top |

The front casing uses the specified 13.35 mm body thickness. Together with the 5/3 mm opening offsets, this implies a 13.35 − 5 − 3 = 5.35 mm opening height. A separate shield height, aperture widths, and horizontal offset have not been measured. The taper description establishes orientation; it does not establish the exact corner angles or full connector profile.

[Front-view orientation diagram](capture-hdmi-orientation.svg)

The CAD anchors the casing bottom to the measured PCB-relative plane and uses the specified 13.35 mm body thickness. The HDMI marker's 5.35 mm height follows this thickness and the measured vertical offsets. Its upper width uses the 14.8 mm Kycon reference documented in `connector-cutouts.md`; its lower width remains a schematic 11 mm and is centered on the casing. These widths are not user measurements. The separate manufacturer-reference 5.35 mm socket height remains in `hardware/connector_references.json`. The body envelope shares the casing's bottom plane, and the capture saddles rise to that plane. The actual body contour and contact surfaces still need checking.

The case's capture-input opening is 15.7 × 6.2 mm, centered on the socket face. The CH9329 end socket has a 13.3 × 5.9 mm mating window, centered 2 mm above its board-assembly bottom plus half the reference shell height. A 15.5 × 8.1 mm relief pocket behind the front lip clears the USB shell; the lip overlaps its rim to resist forward movement. Details are documented in [Front connector cutouts](connector-cutouts.md) and [CH9329 retention](ch9329-retention.md).

### Port access

The user requested direct exposure of Ethernet, micro-USB, HDMI, and 3.5 mm audio. The enclosure also provides openings for the capture input, CH9329 USB-A connector, and microSD.

| Port | Access |
| --- | --- |
| Pi Ethernet | Front-left stepped wall, with a straight unobstructed approach to the actual jack; no internal extension lead is assumed |
| Pi micro-USB | Individual side opening |
| Pi HDMI | Individual side opening |
| Pi 3.5 mm audio | Individual side opening |
| Capture input | Socket-sized front opening, with a locally thin panel and the capture face 1.1 mm behind the exterior |
| CH9329 female USB-A | Mating opening exposed through a retaining bezel; face 0.9 mm behind the exterior; restrained from above by an open-pedestal/keyhole snap bridge |
| MicroSD | Rear slot; finger/tool removal space still needs a physical check |

The side apertures use reference-based clearances for Micro-USB and HDMI. The audio jack uses a 7 mm round opening provisionally; its actual outside diameter remains unverified. A 1 mm minimum setback for the most projecting side socket positions the audio, HDMI, and Micro-USB faces 1, 2, and 2.5 mm behind the exterior. The board remains one rigid assembly, so these three face setbacks differ. The generator checks straight approach volumes through the case; actual plug overmolds, latches, and bends still need a physical fit check. No access guarantee is made for the remaining Pi USB sockets.

The Ethernet window is centered on the nominal jack in both X and Z. Its cut continues to the actual socket face, clearing the rounded inner-wall corner. The MicroSD slot is also centered on the modeled card cross-section. Individual Pi connector shapes are saved under `HardwareReferences/PiConnectors`, making their positions inspectable rather than combining them in one opaque compound.

The independent audit reopens the saved CAD, checks actual interface solids against user dimensions and official coordinates, and extracts the physical window voids. All seven modeled window centers match their connector centers. Capture HDMI has a 15.7 × 6.2 mm window for a 14.8 × 5.35 mm reference profile; CH9329 USB-A has a 13.3 × 5.9 mm window for a 12.5 × 5.12 mm mating mouth. The USB outer shell remains behind the retaining bezel. `exports/interface-audit.md` gives per-edge clearance and face recess, while `exports/interface-alignment.png` overlays the actual contours. Capture HDMI horizontal centering, Pi side-interface vertical placement, and CH9329 socket centering still use assumptions and require physical checks.

### Mounting, cables, and assembly

1. Print the base floor down and the lid exterior down. The exported STL parts already have these orientations and rest on Z=0.
2. Check the Pi mounting pattern against the actual board. The four posts and their 2.1 mm pilot holes for small plastic-fastening screws are unchanged; choose screw diameter and length after a fit sample.
3. Check the capture supports, guides, rear shoulder, and removable top bridges against the device body. Place each bridge's keyhole entries over the tapered posts, lower it onto the open pedestals, then slide it rearward 1.4 mm until the spring tongue catches. The post heads prevent lift while the bridge retains 0.3 mm nominal clearance above the modeled body. To remove a bridge, press its tongue inward, slide it forward 1.4 mm to align the large keyhole openings, then lift it off. Check that the guides do not obstruct insertion or cable access.
4. Seat the CH9329 on the edge ledges inside the side-guide channel, with its USB shell behind the front bezel and its rear edge ahead of the cable-notched stop. Place the bridge's keyhole entries over the tapered posts, lower it onto the open pedestals, then slide it rearward 1.4 mm until the spring tongue catches. The post heads prevent lift while leaving 0.2 mm nominal clearance above the USB shell. Press the tongue inward and slide forward 1.4 mm to unlock, then lift the bridge off. The PCB's provisional 1.6 mm thickness and the clear area around the shell need a physical check; see the retention notes.
5. Route the Pi-to-CH9329 cable through the gap, using the floor tie points as needed. Keep a service loop and verify cable length, connector access, insulation, and lid clearance. Wire the UART and supply according to [CH9329 wiring](ch9329-wiring.md); verify that CH9329 TXD does not exceed the Pi's 3.3V GPIO limit before connecting it to Pi physical pin 10.
6. Engage the lid's flat front tongue in the horizontal through-slot in the pod's front wall, then lower the locating lip inside the case. Seat the plate on the straight wall tops and fasten the two rear screws. These lid fasteners are unchanged.

The base has no continuous inward top ledge. Its wall ends and rear screw bosses support the lid plate directly. The plate is 0.3 mm smaller per side than the outside perimeter; its locating lip fits inside the standard wall with 0.3 mm nominal clearance. The front tongue engages the pod-wall slot, while the two rear screws retain the opposite end. Their bosses sit farther back to clear the Pi PCB after moving the board closer to the side wall. The generator verifies that the upper wall band adds no inward material, both screw paths are clear, and the assembled lid has zero interference. Rigidity and printer/material fit need physical checks.

### Nominal Raspberry Pi references

Raspberry Pi's official classic-SBC documentation lists Pi 2B as 85 × 56 mm and describes it as retaining the B+ form factor and connectivity. The B+ mechanical drawing is the nominal layout reference for this concept; the actual Pi 2B revision still needs to be checked.

- [Official classic-SBC documentation source](https://github.com/raspberrypi/documentation/blob/master/documentation/asciidoc/computers/sbcs/sbc-models.adoc)
- [Official Raspberry Pi B+ mechanical drawing](https://pip.raspberrypi.com/documents/RP-008351-DS)
- [Official Raspberry Pi B+ mechanical DXF](https://pip.raspberrypi.com/documents/RP-008352-DS)

Nominal hole centers used here are X = 3.5 and 52.5 mm from the left PCB edge, and Y = 23.5 and 81.5 mm from the USB-side PCB edge. These references and the provisional PCB thickness and connector envelopes are kept in the CAD parameters; they do not overwrite unknown measured values in `hardware/measurements.json`.

The official DXF uses an 85 × 56 mm PCB, with length along DXF X. Model board-relative coordinates are X = DXF Y and Y = 85 − DXF X. Extracted TOP_COMPONENTS bounds put Ethernet at X = 2.495…18.005 mm (center 10.25 mm, width 15.51 mm) and the two USB stacks at centers 28.61 and 46.61 mm (width 13.92 mm each). Side-port centers are 74.4 mm for Micro-USB, 53 mm for HDMI, and 31.5 mm for audio from the USB-side PCB edge. The verified nominal values and original bounds are recorded separately in `hardware/pi_mechanical_reference.json`. Side-port height and socket-face dimensions still use provisional/reference envelopes because the actual Pi 2B receptacle parts and their Z offsets have not been measured.

## Measurements needed before a fit-ready print

| Measurement | Purpose |
| --- | --- |
| Pi/capture assembly overall width and height | Establish the occupied volume |
| Capture-device outline and position relative to the Pi | Check neighboring ports and enclosure fit |
| Raspberry Pi mounting-hole locations and required underside space | Position supports without interference |
| CH9329 actual height and component layout | Check supports and the reserved height envelope; maximum width is already measured at 16 mm |
| CH9329 mounting-hole locations or suitable retention surfaces | Choose a mounting method |
| Female USB-A connector opening and retention dimensions | Design its enclosure interface |
| Positions and dimensions of connectors that must remain accessible | Locate enclosure openings |
| Cable exit directions, plug lengths, and bend space | Provide usable routing and access |
| MicroSD insertion/removal space | Decide whether the card is externally accessible |

## Design decisions still to confirm

- Fabrication method, material, wall thickness, and fitting allowance.
- Acceptance of the proposed side-by-side arrangement and stepped footprint.
- Lid fit, fastening details, and compatibility of supports with the actual component layout.
- Any required access to the remaining USB sockets or other headers.
- Internal wiring route and any ventilation openings.

These are open decisions. Nominal board dimensions and inferred capture geometry must not replace a fit check of the actual assembled hardware. Numerical geometry checks do not establish mechanical strength, print quality, connector retention, or thermal performance.
