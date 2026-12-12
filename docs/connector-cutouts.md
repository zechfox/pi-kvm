# Front connector cutouts

The capture HDMI and CH9329 USB-A windows have been reduced from whole-assembly service openings to socket-sized windows. All dimensions below use millimeters.

## Dimensions and provenance

| Feature | Previous window, width × height | Current window, width × height |
| --- | --- | --- |
| Capture HDMI input | 26 × 16 | 15.7 × 6.2 |
| CH9329 female USB-A | 26 × 24 | 13.3 × 5.9 mating window; 15.5 × 8.1 back relief |

These are enclosure cutouts, not claims that every female socket has identical outer dimensions. `hardware/connector_references.json` records the reference parts and dimensions; `hardware/measurements.json` continues to distinguish the user's actual measurements.

### USB Type-A female reference

Source: [GCT USB1046 manufacturer drawing, revision B5](https://gct.co/files/drawings/usb1046.pdf).

This is a single, horizontal, surface-mount Type-A receptacle. Its drawing gives a nominal front shell of **14.50 ± 0.38 wide × 7.12 ± 0.38 high**, and a mating opening of **12.50 × 5.12**. The enclosure clears the outer shell, rather than using the smaller mating opening as its panel cutout.

The back relief pocket accounts for the stated maximum shell dimensions, then adds 0.3 mm on each side:

- Width: 14.50 + 0.38 + 2 × 0.30 = 15.48, rounded up to **15.5**.
- Height: 7.12 + 0.38 + 2 × 0.30 = **8.1**.

The visible opening is now **13.3 × 5.9**, clearing the 12.5 × 5.12 mating opening while overlapping the 14.5 × 7.12 outer shell. The resulting front lip provides positive retention during unplugging. The shell is loaded from inside the enclosure and held behind this lip, rather than passing through it. A removable sliding snap bridge, side guides, and rear stop complete the mounting scheme; see [CH9329 retention](ch9329-retention.md).

The user's CH9329 assembly is **77 long**, at most **16 wide**, and strictly less than **20 high**. The USB-A shell bottom is **2 above the assembly bottom**. The model uses those supplied relationships and shows a separate female socket at the exposed end. The socket's exact part number, shell depth, and horizontal offset are still unconfirmed; the GCT part supplies a nominal reference, not a new physical measurement.

### Full-size HDMI Type-A female reference

Source: [Kycon KDMIX-SL1-NS-WS-B15 manufacturer drawing](https://www.kycon.com/Pub_Eng_Draw/KDMIX-SL1-NS-WS-B15.pdf).

The drawing shows a **14.8 × 5.35** socket face and a **15.7 × 6.2** bounding envelope for its reference panel cutout, interpreted in the user's wide-horizontal socket orientation. The reference part mounts upright on its PCB; the face dimensions are rotated for this enclosure. This design uses the reference cutout's rectangular bounding envelope. The socket marker retains the user's wider-top/narrower-bottom orientation, with the 11 mm lower width remaining schematic.

For the supplied vertical offsets, the model treats "HDMI port bottom/top" as the metal socket face. Its bottom remains **5 above the capture casing bottom**, while its top remains **3 below the casing top**. The user-selected approximate **13.35 mm body thickness** defines the casing height and implies an opening height of **13.35 − 5 − 3 = 5.35 mm**, matching the separate Kycon socket-height reference. Aperture widths and the exact profile remain provisional, and the case opening stays at 15.7 × 6.2 mm with clearance around the derived marker.

If the user's measurements were to the inner mating opening rather than the metal socket face, or the actual socket differs from the reference, update those dimensions before printing.

## Face placement and plug access

Small cutouts need the mating faces near the panel so cable overmolds can remain outside:

- The capture shield face is 1.1 behind the exterior. An internal relief pocket leaves a local **0.8 mm front skin** and **0.3 mm clearance** to the shield. The rest of the wall remains 2.4 mm thick. The pocket also clears the rounded nose around the shield body.
- The CH9329 female USB-A shell sits **0.9 mm behind** the main-body exterior: a **0.8 mm front lip** and **0.1 mm face gap**. Its outer rim is retained behind the lip while its mating opening remains accessible. The smaller window and shallow recess must be checked with the actual cable plug.
- The assembly's measured 77 mm length runs from the exposed USB-A end to the opposite end of the CH9329 assembly. Its modeled board/component envelope is shorter than 77 mm because the separately modeled socket supplies the forward end.

## Raspberry Pi side connector openings

These openings were reduced after comparing the Pi's previous generous service apertures against reference socket drawings. The exact receptacle part numbers on the Pi 2B board have not been identified, so reference-based dimensions are starting clearances, not verified Pi-board measurements.

### Micro-USB Micro-B

Source: [GCT USB3075 manufacturer drawing](https://gct.co/files/drawings/usb3075.pdf).

The reference drawing gives a **7.4 mm wide × 2.6 mm high** outer shell face. The case uses an **8.0 × 3.2 mm** opening, 0.3 mm per side beyond that nominal face. The enclosure parameter is **8.6 × 3.5 mm** to add allowance for print and part tolerances. The Pi socket sits inward from the case wall, so plug-overmold depth and the straight approach path remain to be tested.

### Full-size HDMI Type-A

The Pi-side HDMI aperture now uses the Kycon drawing's **15.7 × 6.2 mm** reference panel-cutout bounding dimensions documented above, instead of the former **22 × 14 mm** opening. This reference socket is not confirmed as the exact Pi 2B connector; cable head clearance and the jack's recessed position still require a physical plug check.

### 3.5 mm audio jack

The **3.5 mm** value is the mating plug diameter, not the outside diameter of the Pi's PCB-mounted jack. A Same Sky **SJ1-43502PM** panel-mount jack drawing specifies a **6.35 mm bushing hole**, but this is not the Pi's connector style and must not be treated as its measured outside diameter. The case keeps a **7 mm round provisional opening** to reduce excess material removal while retaining clearance around a typical jack barrel. Measure the actual Pi jack's outside bezel and its setback before a final fit print.

All three access openings intersect reference plug approach volumes in the CAD checks. That verifies unobstructed space in the model only; actual cable overmolds, latches, and the recessed socket faces need a fit check.
