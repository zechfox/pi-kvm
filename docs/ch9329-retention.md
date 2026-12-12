# CH9329 retaining cradle

The CH9329 assembly is held by a removable sliding snap bridge rather than screws through or around the board. Its bay has been moved 8 mm to the right, giving the USB-A shell 8.345 mm nominal clearance from the capture pod's outer wall. Its board-bottom plane is 7.4 mm above the exterior floor, or 5 mm above the inside floor. The enclosure's two rear lid screws remain unchanged.

## What restrains each direction

| Direction | Retaining feature | Nominal fit |
| --- | --- | --- |
| Left and right | Two continuous guide walls beside the PCB | 16.4 mm internal channel for the measured 16 mm maximum width; 0.2 mm per side |
| Forward, during unplugging | Front bezel overlaps the USB socket's metal rim | 0.1 mm nominal face gap behind the 0.8 mm lip |
| Backward, during insertion | Two rear-stop shoulders | 0.2 mm nominal gap to the measured 77 mm assembly's rear end |
| Down | Two narrow board-edge support ledges | Same support plane as the previous model |
| Up | Tapered heads on two open support posts capture the bridge's keyhole slots | 0.2 mm nominal clearance above the USB metal shell; post shoulders take lift load |
| Bridge withdrawal | Spring tongue catches in the base | Press tongue inward, slide bridge 1.4 mm toward the front, then lift clear of the posts |

The side guides are clearance guides, not an interference press fit. The bridge is a travel limit, not a clamp: it leaves 0.2 mm nominal clearance above the USB shell and applies no screw preload. The front and rear stops keep USB insertion/removal loads from relying on friction alone.

## Geometry

- Guide walls: 1.8 mm thick, extending 2.5 mm above the board support plane.
- Edge-support ledges: 1.2 mm wide; their contact areas must be component-free on the actual board.
- Rear stop: two shoulders, 2 mm deep, with an 8 mm central cable gap and open space above it.
- Front opening: 13.3 × 5.9 mm, clearing the referenced USB mating opening while retaining the outer metal rim. A 15.5 × 8.1 mm pocket behind it clears the shell.
- Open supports: two 3.2 mm pedestals carry the bridge ends. Two 1.2 mm post necks pass through keyhole slots; 2.4 mm heads with 0.6 mm, 45-degree tapers retain the bridge against lift.
- Keyhole entry clearance is 0.1 mm radially around each post head; the narrow slot has 0.1 mm clearance around the neck. Slide the bridge rearward 1.4 mm to lock; press the tongue and slide forward 1.4 mm to unlock.
- The bridge has 0.2 mm nominal clearance above the USB shell. The keyhole retainer provides 0.2 mm nominal vertical play before the tapered head bears the lift load.
- The snap-fit dimensions assume PETG and a flat bridge print orientation so the spring arm bends in the layer plane. The idealized CAD release path is a kinematic check, not a prediction of force, stress, fatigue life, or print tolerance. The 45-degree post caps are designed to print without support, but check their first-layer finish in the intended slicer.

The bridge lies above the socket's metalwork near its rear, approximately 11 mm behind the socket face. It does not press on the PCB chips or use the enclosure lid as a pressure surface. Device-fastener holes and bosses are absent; separate inter-board cable-routing tie points remain.

## Printing and assembly

1. Print `exports/base.stl`, `exports/lid.stl`, and `exports/ch9329-clamp.stl`. All STL files already have their intended flat print orientation at Z=0.
2. Leave the bridge off. Lower the assembly into the guide channel with the USB shell behind the front bezel and the rear edge inside the rear stop. Route the Pi connection cable through the available gap.
3. Check that the underside rests on the ledges and that the front lip contacts the USB metal rim rather than its plastic tongue or contacts.
4. Place the bridge's larger keyhole entries over the tapered post heads and lower it onto the open pedestals. Slide it rearward 1.4 mm until the spring tongue catches. Check that it sits above the metal shell with clearance and does not press on chips or solder joints.
5. Confirm that a USB plug can fully seat through the front window and that insertion/removal does not move the board against the stops. Fit the main lid afterward.
6. For removal, open the lid, press the spring tongue inward, slide the bridge forward 1.4 mm to align the large keyhole entries with the post heads, then lift the bridge off and remove the assembly.

## Assumptions still requiring a physical check

The user supplied the 77 mm total length, 16 mm maximum width, less-than-20 mm height, and 2 mm shell-bottom offset. The PCB thickness is still unknown and is provisionally 1.6 mm. The socket body uses the GCT reference dimensions from `hardware/connector_references.json`. The model reserves the full component-height envelope behind the socket and assumes a clear area above the metal shell. Verify the actual edge ledges, shell-top clearance, printed snap fit, and tongue travel; adjust `ch9329_retention` or `snap_fit` parameters if needed.

## Validation

The generator checks all five assembled printed parts for interference and reopens the exported CAD and meshes. It deliberately translates the CH9329 references in all six directions: beyond each side/rear clearance, beyond the front face gap, slightly downward into the ledges, and slightly upward into the bridge. It also checks that the tapered posts resist lift, the tongue positively catches, and the idealized press-slide-lift removal path is clear. These checks establish geometric retention of the modeled references; they do not establish snap force, printed fit, material strength, fatigue life, or physical fit to the unmeasured PCB layout.
