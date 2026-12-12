#!/usr/bin/env python3
"""Build the stepped Pi KVM enclosure with FreeCAD's native geometry kernel.

Run with a Python interpreter that can import FreeCAD, Part, and MeshPart.
All units are millimeters. See enclosure_parameters.json for assumptions.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

try:
    import FreeCAD as App
except ImportError:
    for library in ("/usr/lib/freecad/lib", "/usr/lib/freecad-python3/lib"):
        if Path(library).is_dir():
            sys.path.append(library)
    import FreeCAD as App

import Mesh
import MeshPart
import Part

from snap_retention import all_receivers, build_bridge, layouts as snap_layouts, validate_snap_fits


ROOT = Path(__file__).resolve().parents[1]
V = App.Vector
EPS = 0.05


def box(width, length, height, x=0, y=0, z=0):
    if min(width, length, height) <= 0:
        raise ValueError("All box dimensions must be positive")
    return Part.makeBox(width, length, height, V(x, y, z))


def rounded_box(width, length, height, radius, x=0, y=0, z=0):
    radius = min(radius, width / 2 - EPS, length / 2 - EPS)
    pieces = [
        box(width - 2 * radius, length, height, x + radius, y, z),
        box(width, length - 2 * radius, height, x, y + radius, z),
    ]
    pieces.extend(
        Part.makeCylinder(radius, height, V(cx, cy, z))
        for cx in (x + radius, x + width - radius)
        for cy in (y + radius, y + length - radius)
    )
    return pieces[0].multiFuse(pieces[1:]).removeSplitter()


def union(shapes):
    return shapes[0].multiFuse(shapes[1:]).removeSplitter() if len(shapes) > 1 else shapes[0]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def derive(measured, params, connectors):
    p, c, a, m = (params[key] for key in ("pi_nominal", "case", "unmeasured_hardware_assumptions", "mounts"))
    r = params["ch9329_retention"]
    cr = params["capture_retention"]
    assembly = measured["pi_capture_assembly"]
    hdmi = measured["usb_video_capture"]["hdmi_input"]
    hdmi_ref, usb_ref = connectors["hdmi_type_a_receptacle"], connectors["usb_a_receptacle"]
    ch = measured["ch9329_usb_a_assembly"]
    require(measured["units"] == "mm", "Measurements must be in millimeters")
    require(assembly["overall_length_includes_micro_sd_protrusion"], "Length convention changed; revise the placement calculation")
    require(measured["usb_video_capture"]["raspberry_pi_usb_port"] == {"row": "bottom", "column": "right"}, "This concept requires the bottom-right USB socket")
    require(measured["usb_video_capture"]["hdmi_socket_face_to_body_front_edge"] == 0, "This capture envelope requires the HDMI face to be flush with the body front")
    require(a["capture_overhang_side"] == "right", "This concept currently models a right-side capture overhang")
    for group in (p, c, a, m, r, cr, params["snap_fit"]):
        for key, value in group.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool) and key != "capture_hdmi_opening_horizontal_offset":
                require(value > 0, f"{key} must be positive")

    d = {}
    side_offsets = measured["raspberry_pi"]["left_edge_to_side_ports"]
    d["pi_x"] = c["side_port_minimum_setback"] + max(side_offsets.values())
    d["pi_side_port_faces"] = {name: d["pi_x"] - offset for name, offset in side_offsets.items()}
    d["assembly_front"] = c["capture_front_skin"] + c["capture_front_gap"]
    d["pi_y"] = d["assembly_front"] + assembly["overall_length"] - p["pcb_length"] - assembly["micro_sd_protrusion_approx"]
    d["pi_z"] = c["floor"] + m["pi_standoff_height"]
    d["pcb_top"] = d["pi_z"] + p["pcb_thickness"]
    d["bay_width"] = p["pcb_width"] + assembly["additional_width_over_pi_pcb"]
    d["capture_width"] = measured["usb_video_capture"]["body_width"]
    capture_gap_to_ethernet = measured["usb_video_capture"].get("left_shell_to_pi_ethernet_right_edge")
    d["ethernet_right_x"] = d["pi_x"] + p["ethernet_center_from_left"] + p["ethernet_shell_width"] / 2
    if d["capture_width"] is None:
        d["capture_width"] = 2 * (d["bay_width"] - p["capture_socket_center_from_left"])
    if capture_gap_to_ethernet is None:
        d["capture_x"] = d["pi_x"] + d["bay_width"] - d["capture_width"]
    else:
        require(capture_gap_to_ethernet >= 0, "Capture-to-Ethernet gap cannot be negative")
        d["capture_x"] = d["ethernet_right_x"] + capture_gap_to_ethernet
    d["bay_width"] = max(d["bay_width"], d["capture_x"] + d["capture_width"] - d["pi_x"])
    d["capture_gap_to_ethernet"] = d["capture_x"] - d["ethernet_right_x"]
    d["capture_length"] = d["pi_y"] - p["front_connector_projection"] - d["assembly_front"]
    d["capture_z"] = d["pi_z"] + hdmi["shield_bottom_above_pi_pcb_underside"]
    body_height = measured["usb_video_capture"]["body_height"]
    shield_height = hdmi["shield_height"]
    if shield_height is None:
        if body_height is not None:
            # The front casing uses the supplied body thickness. A reference
            # socket must not enlarge the specified hardware envelope.
            shield_height = body_height
        else:
            opening_height = hdmi["opening_height"] if hdmi["opening_height"] is not None else hdmi_ref["shell_face_height"]
            shield_height = opening_height + hdmi["opening_bottom_above_shield_bottom"] + hdmi["opening_top_below_shield_top"]
    d["capture_shield_height"] = shield_height
    d["capture_body_height"] = body_height if body_height is not None else shield_height
    d["capture_body_top_z"] = d["capture_z"] + d["capture_body_height"]
    d["capture_shield_top_z"] = d["capture_z"] + d["capture_shield_height"]
    d["capture_hdmi_height"] = shield_height - hdmi["opening_bottom_above_shield_bottom"] - hdmi["opening_top_below_shield_top"]
    if hdmi["opening_height"] is not None:
        require(abs(d["capture_hdmi_height"] - hdmi["opening_height"]) < 1e-5, "Measured capture height and HDMI opening offsets disagree")
    d["capture_bridge_z"] = d["capture_body_top_z"] + c["capture_hold_down_clearance"]
    d["capture_bridge_ys"] = [d["assembly_front"] + offset + c["capture_hold_down_width"] / 2 for offset in (15, 40)]
    d["capture_rear_stop_y"] = d["assembly_front"] + d["capture_length"] + cr["rear_clearance"]
    d["capture_hdmi_top_width"] = hdmi["opening_top_width"] if hdmi["opening_top_width"] is not None else hdmi_ref["shell_face_width"]
    d["capture_hdmi_bottom_width"] = hdmi["opening_bottom_width"] if hdmi["opening_bottom_width"] is not None else a["capture_hdmi_opening_bottom_width"]
    d["capture_hdmi_bottom_z"] = d["capture_z"] + hdmi["opening_bottom_above_shield_bottom"]
    d["capture_hdmi_top_z"] = d["capture_shield_top_z"] - hdmi["opening_top_below_shield_top"]
    d["capture_hdmi_center_z"] = (d["capture_hdmi_bottom_z"] + d["capture_hdmi_top_z"]) / 2
    d["capture_hdmi_center_x"] = d["capture_x"] + d["capture_width"] / 2 + a["capture_hdmi_opening_horizontal_offset"]
    d["main_front"] = d["pi_y"] - p["front_connector_projection"] - c["connector_setback"] - c["wall"]
    d["ch_x"] = d["pi_x"] + d["bay_width"] + c["bay_gap"]
    d["ch_y"] = d["main_front"] + c["wall"] + c["connector_setback"]
    d["ch_z"] = c["floor"] + a["ch9329_support_height"]
    d["ch_width"] = ch["overall_width"]
    d["ch_usb_front_y"] = d["main_front"] + c["usb_front_skin"] + c["usb_face_gap"]
    d["ch_end_y"] = d["ch_usb_front_y"] + ch["overall_length"]
    d["ch_body_length"] = d["ch_end_y"] - d["ch_y"]
    d["ch_usb_bottom_z"] = d["ch_z"] + ch["usb_connector"]["shell_bottom_above_assembly_bottom"]
    d["ch_usb_width"] = usb_ref["shell_face_width"]
    d["ch_usb_height"] = usb_ref["shell_face_height"]
    d["ch_usb_depth"] = usb_ref["body_depth_reference"]
    d["ch_usb_opening_width"] = usb_ref["mating_opening_width"]
    d["ch_usb_opening_height"] = usb_ref["mating_opening_height"]
    d["ch_usb_pocket_width"] = usb_ref["case_cutout_width"]
    d["ch_usb_pocket_height"] = usb_ref["case_cutout_height"]
    d["ch_pcb_thickness"] = ch["pcb_thickness"] if ch["pcb_thickness"] is not None else r["pcb_thickness_assumed"]
    d["ch_component_start_y"] = d["ch_usb_front_y"] + d["ch_usb_depth"] + r["component_zone_after_socket"]
    d["ch_guide_inner_width"] = d["ch_width"] + 2 * r["side_clearance"]
    d["ch_rear_stop_y"] = d["ch_end_y"] + r["rear_clearance"]
    d["ch_clamp_y"] = d["ch_usb_front_y"] + r["clamp_center_from_socket_face"]
    d["ch_clamp_z"] = d["ch_usb_bottom_z"] + d["ch_usb_height"] + r["clamp_top_clearance"]
    d["case_left_x"] = 0
    d["case_right_x"] = d["ch_x"] + d["ch_width"] + c["right_bay_clearance"] + c["wall"]
    d["width"] = d["case_right_x"]
    d["length"] = d["assembly_front"] + assembly["overall_length"] + c["end_margin"] + c["wall"]
    d["rim_z"] = c["floor"] + c["internal_height"]
    d["height"] = d["rim_z"] + c["lid_thickness"]
    d["pod_side_clearance"] = c["pod_side_clearance"]
    d["pod_x"] = d["capture_x"] - d["pod_side_clearance"] - c["wall"]
    d["pod_right_x"] = d["capture_x"] + d["capture_width"] + d["pod_side_clearance"] + c["wall"]
    d["pod_width"] = d["pod_right_x"] - d["pod_x"]
    edge = c["wall"] + m["lid_boss_edge_offset"]
    d["lid_screws"] = [(x, d["length"] - m["lid_boss_rear_edge_distance"]) for x in (edge, d["width"] - edge)]
    d["front_lid_slot_x"] = d["pod_x"] + c["front_lid_slot_x_margin"]
    d["front_lid_slot_width"] = d["pod_width"] - 2 * c["front_lid_slot_x_margin"]
    d["front_lid_slot_back_y"] = c["front_lid_slot_depth"]
    d["front_lid_slot_bottom_z"] = d["rim_z"] - c["front_lid_slot_bottom_offset"]
    d["lid_plate_inset"] = c["lid_fit_clearance_per_side"]
    d["lid_lip_outer_inset"] = c["wall"] + m["lip_clearance_per_side"]
    d["lid_lip_inner_inset"] = d["lid_lip_outer_inset"] + m["lip_thickness"]
    d["front_lid_tongue_y"] = c["wall"] - c["front_lid_slot_depth"] + m["lip_clearance_per_side"]
    d["pi_holes"] = [(d["pi_x"] + x, d["pi_y"] + y) for x, y in p["mounting_holes_from_left_and_usb_pcb_edge"]]
    d["ch_height_reserved"] = measured["ch9329_usb_a_assembly"]["height_upper_bound_exclusive"]
    require(d["capture_width"] > 0 and d["capture_length"] > 0, "Capture envelope dimensions are invalid")
    require(d["capture_body_height"] >= d["capture_shield_height"] > 0, "Capture body envelope must include the front casing")
    require(d["capture_z"] > c["floor"], "Capture support height must be positive")
    require(d["capture_hdmi_top_z"] > d["capture_hdmi_bottom_z"], "Shield height must exceed the two measured HDMI opening offsets combined")
    require(d["capture_hdmi_top_width"] > d["capture_hdmi_bottom_width"] > 0, "HDMI opening must be wider at the top than the bottom")
    require(abs(a["capture_hdmi_opening_horizontal_offset"]) + d["capture_hdmi_top_width"] / 2 < d["capture_width"] / 2, "HDMI opening extends outside its shield envelope")
    require(d["ch_width"] is not None and d["ch_width"] > 0, "CH9329 width must be measured")
    require(d["ch_end_y"] < d["length"] - c["wall"] and d["ch_body_length"] > 0, "CH9329 assembly exceeds the main body")
    require(c["capture_front_skin"] < c["wall"], "Capture front skin must be thinner than the main wall")
    require(c["usb_front_skin"] < c["wall"], "USB retaining bezel must have back relief")
    require(r["rear_cable_gap"] < d["ch_guide_inner_width"], "Rear stop must retain contact shoulders on both sides of its cable gap")
    require(c["front_lid_slot_depth"] > 0 and c["front_lid_slot_height"] > 0, "Front lid slot dimensions must be positive")
    require(0 < m["lip_depth"] < c["internal_height"], "Lid locating lip must fit within the case")
    require(0 < c["side_wall"] <= c["wall"], "Pi-side wall must not exceed the standard wall thickness")
    require(c["lid_fit_clearance_per_side"] < c["side_wall"], "Lid plate must overlap the thin side-wall top")
    require(c["lid_fit_clearance_per_side"] >= 0, "Lid fit clearance cannot be negative")
    require(d["front_lid_slot_width"] > 0, "Front lid slot must leave positive side margins")
    require(c["front_lid_tongue_height"] > 0 and c["front_lid_tongue_height"] <= c["front_lid_slot_height"], "Lid tongue must fit vertically inside its horizontal slot")
    require(d["front_lid_slot_width"] <= d["pod_width"], "Front lid slot must fit within the forward pod")
    require(c["front_lid_tongue_depth"] > m["lip_clearance_per_side"] and c["front_lid_slot_depth"] < c["wall"], "Front lid tongue and horizontal slot dimensions are invalid")
    require(d["front_lid_slot_bottom_z"] >= d["capture_shield_top_z"] + c["capture_front_gap"], "Front lid slot must clear the capture connector and its wall relief")
    require(d["front_lid_slot_bottom_z"] >= d["rim_z"] - m["lip_depth"], "Front lid slot must align with the lid locating lip")
    require(d["front_lid_tongue_y"] + c["front_lid_tongue_depth"] > d["lid_lip_outer_inset"], "Front tongue must overlap the locating lip")
    require(d["front_lid_slot_bottom_z"] + c["front_lid_slot_height"] < d["rim_z"], "Front lid slot must leave a roof below the lid")
    require(c["capture_hold_down_height"] > 0 and c["capture_hold_down_width"] > 0, "Capture hold-down dimensions must be positive")
    require(d["capture_bridge_z"] + c["capture_hold_down_height"] < d["rim_z"] - m["lip_depth"], "Capture hold-down must clear the lid lip")
    require(c["front_lid_slot_depth"] > m["lip_clearance_per_side"], "Front lid slot needs positive insertion depth")
    require(d["lid_screws"][0][1] - m["lid_boss_diameter"] / 2 > d["pi_y"] + p["pcb_length"], "Rear lid screw bosses must clear the Pi PCB")
    require(d["ch_clamp_y"] - r["clamp_depth"] / 2 < d["ch_usb_front_y"] + d["ch_usb_depth"], "Clamp must overlap the USB metal shell")
    require(d["ch_clamp_y"] + r["clamp_depth"] / 2 < d["ch_component_start_y"], "Clamp must clear the rear component envelope")
    require(max(d["ch_z"] + d["ch_height_reserved"], d["pcb_top"] + 16, d["capture_body_top_z"]) < d["rim_z"] - m["lip_depth"], "Increase internal height for hardware/lid clearance")
    fit = params["snap_fit"]
    require(fit["hook_projection"] > fit["side_clearance"], "Snap hook must overlap its retaining catch")
    require(fit["tongue_width"] > fit["arm_thickness"] + 2 * fit["side_clearance"], "Bridge spine must remain beside the spring-arm exit")
    require(fit["root_radius"] < fit["arm_length"] / 4, "Snap tongue needs a flexible free span")
    require(fit["retainer_head_diameter"] > fit["retainer_neck_diameter"], "Tapered snap post head must be wider than its neck")
    require((fit["retainer_head_diameter"] - fit["retainer_neck_diameter"]) / 2 <= fit["retainer_head_height"] + EPS, "Snap post cap must use a self-supporting 45-degree taper or shallower")
    require(fit["retainer_neck_diameter"] + 2 * fit["keyhole_clearance"] < fit["retainer_head_diameter"], "Keyhole slot must retain the tapered post head")
    for spec in snap_layouts(d, params):
        require(fit["retainer_lock_travel"] + fit["retainer_head_diameter"] / 2 + fit["keyhole_clearance"] < spec["depth"] / 2, f"{spec['name']} keyhole entry must fit within its open bridge")
        require(spec["z"] + spec["thickness"] + fit["retainer_head_gap"] + fit["retainer_head_height"] < d["rim_z"] - m["lip_depth"], "Tapered snap post must clear the lid lip")
    return d


def footprint(d, c, inset, z, height):
    radius = max(0.6, c["corner_radius"] - inset)
    main_width = d["case_right_x"] - 2 * inset
    main = rounded_box(main_width, d["length"] - d["main_front"] - 2 * inset, height, radius, inset, d["main_front"] + inset, z)
    pod = rounded_box(d["pod_width"] - 2 * inset, d["main_front"] + c["pod_joint_overlap"] - 2 * inset, height, radius, d["pod_x"] + inset, inset, z)
    return union([main, pod])


def make_openings(d, params, measured):
    """Return wall cuts plus unobstructed external plug-approach volumes."""
    p, c, a, o = (params[key] for key in ("pi_nominal", "case", "unmeasured_hardware_assumptions", "openings"))
    openings = {}

    def front(name, center_x, wall_y, face_y, bottom):
        width, height = o[name]["width"], o[name]["height"]
        # Continue the cut to the actual face so rounded inner corners cannot
        # leave a wedge in the aperture's plug path.
        cut_depth = max(c["wall"], face_y - wall_y)
        cut = box(width, cut_depth + 2 * EPS, height, center_x - width / 2, wall_y - EPS, bottom)
        # This extends to the actual connector/envelope face, not just the wall.
        approach = box(width, face_y + 15, height, center_x - width / 2, -15, bottom)
        openings[name] = {"cut": cut, "approach": approach, "center": [center_x, wall_y, bottom + height / 2]}

    front("ethernet", d["pi_x"] + p["ethernet_center_from_left"], d["main_front"], d["pi_y"] - p["front_connector_projection"], d["pcb_top"] + (p["ethernet_shell_height"] - o["ethernet"]["height"]) / 2)
    require(o["capture_input"]["width"] > d["capture_hdmi_top_width"], "Capture case opening must provide width clearance around the HDMI opening")
    require(o["capture_input"]["height"] > d["capture_hdmi_top_z"] - d["capture_hdmi_bottom_z"], "Capture case opening must provide height clearance around the HDMI opening")
    front("capture_input", d["capture_hdmi_center_x"], 0, d["assembly_front"], d["capture_hdmi_center_z"] - o["capture_input"]["height"] / 2)

    # CH9329 uses the open right-hand front recess, not the capture pod.
    width, height = o["ch9329_usb_a"]["width"], o["ch9329_usb_a"]["height"]
    require(d["ch_usb_opening_width"] < width < d["ch_usb_width"], "USB bezel must clear the mating opening and retain the shell rim in width")
    require(d["ch_usb_opening_height"] < height < d["ch_usb_height"], "USB bezel must clear the mating opening and retain the shell rim in height")
    x = d["ch_x"] + d["ch_width"] / 2 - width / 2
    z = d["ch_usb_bottom_z"] + d["ch_usb_height"] / 2 - height / 2
    openings["ch9329_usb_a"] = {
        "cut": box(width, c["wall"] + 2 * EPS, height, x, d["main_front"] - EPS, z),
        "approach": box(width, d["ch_usb_front_y"] + 15, height, x, -15, z),
        "center": [x + width / 2, d["main_front"], z + height / 2],
    }

    for name in ("audio", "hdmi", "micro_usb"):
        width, height = o[name]["width"], o[name]["height"]
        cy = d["pi_y"] + p["side_port_centers_from_usb_pcb_edge"][name]
        cz = d["pcb_top"] + (2 if name == "micro_usb" else 3)
        port_face_x = d["pi_side_port_faces"][name]
        if name == "audio":
            cut = Part.makeCylinder(width / 2, c["wall"] + 2 * EPS, V(-EPS, cy, cz), V(1, 0, 0))
            approach = Part.makeCylinder(width / 2, port_face_x + 15, V(-15, cy, cz), V(1, 0, 0))
        else:
            cut = box(c["wall"] + 2 * EPS, width, height, -EPS, cy - width / 2, cz - height / 2)
            approach = box(port_face_x + 15, width, height, -15, cy - width / 2, cz - height / 2)
        openings[name] = {"cut": cut, "approach": approach, "center": [0, cy, cz], "connector_face_x": port_face_x, "edge_clearance_mm": round(port_face_x, 3)}

    slot_width = d["front_lid_slot_width"]
    slot_depth = d["front_lid_slot_back_y"]
    slot_height = c["front_lid_slot_height"]
    slot_approach = box(
        slot_width,
        c["wall"] + 2 * EPS,
        slot_height,
        d["front_lid_slot_x"],
        -EPS,
        d["front_lid_slot_bottom_z"],
    )
    openings["front_lid_slot"] = {
        "width": slot_width,
        "depth": slot_depth,
        "height": slot_height,
        "x": d["front_lid_slot_x"],
        "bottom_z": d["front_lid_slot_bottom_z"],
        "approach": slot_approach,
    }

    width, height = o["micro_sd"]["width"], o["micro_sd"]["height"]
    cx = d["pi_x"] + p["pcb_width"] / 2
    z = d["pi_z"] - 1.25 - height / 2
    card_y = d["pi_y"] + p["pcb_length"]
    openings["micro_sd"] = {
        "cut": box(width, c["wall"] + 2 * EPS, height, cx - width / 2, d["length"] - c["wall"] - EPS, z),
        "approach": box(width, d["length"] + 15 - card_y, height, cx - width / 2, card_y, z),
        "center": [cx, d["length"], z + height / 2],
    }
    return openings


def build_base(d, measured, params, openings):
    c, m, a = (params[key] for key in ("case", "mounts", "unmeasured_hardware_assumptions"))
    r = params["ch9329_retention"]
    cr = params["capture_retention"]
    shell = footprint(d, c, 0, 0, d["rim_z"]).cut(footprint(d, c, c["wall"], c["floor"], c["internal_height"] + EPS))
    # Thin the Pi wall from inside, all the way to its top. There is no
    # perimeter ledge; the lid rests directly on the straight wall ends.
    if c["side_wall"] < c["wall"]:
        shell = shell.cut(box(
            c["wall"] - c["side_wall"] + EPS,
            d["length"] - d["main_front"] - 2 * c["corner_radius"],
            c["internal_height"] + EPS,
            c["side_wall"], d["main_front"] + c["corner_radius"], c["floor"],
        ))
    additions, holes = [shell], []
    # Horizontal tunnel through the front wall receives the lid tongue as it
    # slides rearward into the enclosure. The roof and floor remain intact.
    holes.append(box(
        d["front_lid_slot_width"],
        c["wall"] + 2 * EPS,
        params["case"]["front_lid_slot_height"],
        d["front_lid_slot_x"],
        -EPS,
        d["front_lid_slot_bottom_z"],
    ))

    for x, y in d["lid_screws"]:
        additions.append(Part.makeCylinder(m["lid_boss_diameter"] / 2, c["internal_height"], V(x, y, c["floor"])))
        # Connect each tall screw boss to both neighboring main-body walls.
        rib = c["side_wall"]
        left = x < d["width"] / 2
        near = y < (d["main_front"] + d["length"]) / 2
        additions.append(box(x if left else d["width"] - x, rib, c["internal_height"], 0 if left else x, y - rib / 2, c["floor"]))
        additions.append(box(rib, y - d["main_front"] if near else d["length"] - y, c["internal_height"], x - rib / 2, d["main_front"] if near else y, c["floor"]))
        holes.append(Part.makeCylinder(m["lid_screw_pilot_diameter"] / 2, m["lid_screw_pilot_depth"] + EPS, V(x, y, d["rim_z"] - m["lid_screw_pilot_depth"])))

    for x, y in d["pi_holes"]:
        additions.append(Part.makeCylinder(m["pi_standoff_diameter"] / 2, m["pi_standoff_height"], V(x, y, c["floor"])))
        holes.append(Part.makeCylinder(m["pi_screw_pilot_diameter"] / 2, m["pi_standoff_height"] - 0.6 + EPS, V(x, y, c["floor"] + 0.6)))

    ch_length = d["ch_body_length"]
    ch_width = d["ch_width"]
    # Edge ledges establish Z; side walls and the rear stop provide actual
    # lateral/longitudinal location. The front USB bezel is the opposite stop.
    for x in (d["ch_x"], d["ch_x"] + ch_width - r["edge_support_width"]):
        additions.append(box(r["edge_support_width"], ch_length, a["ch9329_support_height"], x, d["ch_y"], c["floor"]))
    guide_height = a["ch9329_support_height"] + r["guide_height_above_support"]
    guide_length = d["ch_rear_stop_y"] + r["rear_stop_thickness"] - d["ch_y"]
    left = d["ch_x"] - r["side_clearance"] - r["guide_wall_thickness"]
    right = d["ch_x"] + ch_width + r["side_clearance"]
    for x in (left, right):
        additions.append(box(r["guide_wall_thickness"], guide_length, guide_height, x, d["ch_y"], c["floor"]))
    shoulder = (d["ch_guide_inner_width"] - r["rear_cable_gap"]) / 2
    for x in (d["ch_x"] - r["side_clearance"], d["ch_x"] + ch_width / 2 + r["rear_cable_gap"] / 2):
        additions.append(box(shoulder, r["rear_stop_thickness"], guide_height, x, d["ch_rear_stop_y"], c["floor"]))

    for cy in d["capture_bridge_ys"]:
        y = cy - c["capture_hold_down_width"] / 2
        additions.append(box(d["capture_width"] - 6, c["capture_hold_down_width"], d["capture_z"] - c["floor"], d["capture_x"] + 3, y, c["floor"]))
        for x in (d["capture_x"] - cr["side_clearance"] - cr["guide_wall_thickness"], d["capture_x"] + d["capture_width"] + cr["side_clearance"]):
            additions.append(box(cr["guide_wall_thickness"], c["capture_hold_down_width"], d["capture_z"] - c["floor"] + cr["guide_height_above_support"], x, y, c["floor"]))
    # A shoulder outside the rightmost Pi USB housing stops rearward travel.
    additions.append(box(cr["rear_stop_contact_width"], cr["rear_stop_thickness"], d["capture_z"] - c["floor"] + cr["guide_height_above_support"], d["capture_x"] + d["capture_width"] - cr["rear_stop_contact_width"], d["capture_rear_stop_y"], c["floor"]))
    additions.append(all_receivers(d, params))

    # Two pairs of tie slots in the cable corridor between the independent boards.
    for y in (d["pi_y"] + 36, d["pi_y"] + 60):
        for x in (d["pi_x"] + d["bay_width"] + 2, d["ch_x"] - 4):
            holes.append(box(1.5, 4, c["floor"] + 2 * EPS, x, y, -EPS))

    # Back relief lets the capture face approach a thin front skin while the
    # visible socket cutout remains small. It also clears the rounded nose.
    gap = c["capture_front_gap"]
    holes.append(box(
        d["capture_width"] + 2 * gap,
        c["wall"] + c["corner_radius"] - c["capture_front_skin"],
        d["capture_body_height"] + 2 * gap,
        d["capture_x"] - gap, c["capture_front_skin"], d["capture_z"] - gap,
    ))
    # The USB face is behind a shallow retaining lip. The larger back pocket
    # clears its outer shell; only the smaller mating opening is visible.
    holes.append(box(
        d["ch_usb_pocket_width"], c["wall"] + 1 - c["usb_front_skin"], d["ch_usb_pocket_height"],
        d["ch_x"] + (d["ch_width"] - d["ch_usb_pocket_width"]) / 2,
        d["main_front"] + c["usb_front_skin"],
        d["ch_usb_bottom_z"] + (d["ch_usb_height"] - d["ch_usb_pocket_height"]) / 2,
    ))

    cuts = holes + [item["cut"] for item in openings.values() if "cut" in item]
    return union(additions).cut(union(cuts)).removeSplitter()


def build_ch9329_clamp(d, params):
    """Sliding snap bridge above the USB metal shell, clear of PCB chips."""
    spec = next(spec for spec in snap_layouts(d, params) if spec["name"] == "ch9329")
    return build_bridge(spec, params["snap_fit"])


def build_capture_bridges(d, params):
    """Two replaceable capture snap bridges, without screw holes."""
    return [build_bridge(spec, params["snap_fit"]) for spec in snap_layouts(d, params) if spec["name"].startswith("capture_")]


def build_lid(d, params):
    c, m = params["case"], params["mounts"]
    plate = footprint(d, c, d["lid_plate_inset"], d["rim_z"], c["lid_thickness"])
    lip_depth = m["lip_depth"]
    lip = footprint(d, c, d["lid_lip_outer_inset"], d["rim_z"] - lip_depth, lip_depth + EPS)
    lip = lip.cut(footprint(d, c, d["lid_lip_inner_inset"], d["rim_z"] - lip_depth - EPS, lip_depth + 3 * EPS))
    relief = [Part.makeCylinder(m["lid_boss_diameter"] / 2 + m["lip_clearance_per_side"], lip_depth + 2 * EPS, V(x, y, d["rim_z"] - lip_depth - EPS)) for x, y in d["lid_screws"]]
    lip = lip.cut(union(relief))
    front_tongue = box(
        d["front_lid_slot_width"] - 2 * m["lip_clearance_per_side"],
        c["front_lid_tongue_depth"],
        c["front_lid_tongue_height"],
        d["front_lid_slot_x"] + m["lip_clearance_per_side"],
        d["front_lid_tongue_y"],
        d["front_lid_slot_bottom_z"] + (c["front_lid_slot_height"] - c["front_lid_tongue_height"]) / 2,
    )
    cuts = []
    for x, y in d["lid_screws"]:
        cuts.append(Part.makeCylinder(m["lid_screw_clearance_diameter"] / 2, c["lid_thickness"] + 2 * EPS, V(x, y, d["rim_z"] - EPS)))
        cuts.append(Part.makeCone(m["lid_screw_clearance_diameter"] / 2, m["lid_screw_head_diameter"] / 2, m["lid_screw_head_depth"] + EPS, V(x, y, d["height"] - m["lid_screw_head_depth"])))
    for index in range(8):
        cuts.append(rounded_box(3, 40, c["lid_thickness"] + 2 * EPS, 1.5, d["pi_x"] + 5 + index * 6, d["pi_y"] + 28, d["rim_z"] - EPS))
    return union([plate, lip, front_tongue]).cut(union(cuts)).removeSplitter()


def capture_hdmi_marker(d, params):
    """Front-face orientation marker; its widths are explicitly provisional."""
    cx, y = d["capture_hdmi_center_x"], d["assembly_front"] - EPS
    bottom_half = d["capture_hdmi_bottom_width"] / 2
    top_half = d["capture_hdmi_top_width"] / 2
    corners = [
        V(cx - bottom_half, y, d["capture_hdmi_bottom_z"]),
        V(cx + bottom_half, y, d["capture_hdmi_bottom_z"]),
        V(cx + top_half, y, d["capture_hdmi_top_z"]),
        V(cx - top_half, y, d["capture_hdmi_top_z"]),
    ]
    return Part.Face(Part.makePolygon(corners + [corners[0]])).extrude(V(0, EPS, 0))


def hardware_references(d, measured, params):
    p, a = params["pi_nominal"], params["unmeasured_hardware_assumptions"]
    pcb = box(p["pcb_width"], p["pcb_length"], p["pcb_thickness"], d["pi_x"], d["pi_y"], d["pi_z"])
    holes = [Part.makeCylinder(p["mounting_hole_diameter"] / 2, p["pcb_thickness"] + 2 * EPS, V(x, y, d["pi_z"] - EPS)) for x, y in d["pi_holes"]]
    pcb = pcb.cut(union(holes))
    ports = [("PiEthernet", "Pi Ethernet - official B+ nominal envelope", box(p["ethernet_shell_width"], p["ethernet_body_depth"], p["ethernet_shell_height"], d["ethernet_right_x"] - p["ethernet_shell_width"], d["pi_y"] - p["front_connector_projection"], d["pcb_top"]), "#b7c5cc")]
    for name, cx in zip(("PiUSBLeft", "PiUSBRight"), p["usb_stack_centers_from_left"]):
        ports.append((name, "Pi stacked USB-A - official B+ nominal envelope", box(p["usb_stack_width"], p["usb_stack_depth"], p["usb_stack_height"], d["pi_x"] + cx - p["usb_stack_width"] / 2, d["pi_y"] - p["front_connector_projection"], d["pcb_top"]), "#b7c5cc"))
    for name, width, depth, height in (("micro_usb", 7.4, 7, 2.6), ("hdmi", 14.8, 12, 5.35)):
        y = d["pi_y"] + p["side_port_centers_from_usb_pcb_edge"][name]
        cz = d["pcb_top"] + (2 if name == "micro_usb" else 3)
        ports.append(("PiMicroUSB" if name == "micro_usb" else "PiHDMI", "Pi side socket - measured projection, nominal center and face", box(depth, width, height, d["pi_side_port_faces"][name], y - width / 2, cz - height / 2), "#b7c5cc"))
    ports.append(("PiAudio", "Pi audio - measured projection, provisional barrel", Part.makeCylinder(3, 12, V(d["pi_side_port_faces"]["audio"], d["pi_y"] + p["side_port_centers_from_usb_pcb_edge"]["audio"], d["pcb_top"] + 3), V(1, 0, 0)), "#b7c5cc"))
    usb_x = d["ch_x"] + (d["ch_width"] - d["ch_usb_width"]) / 2
    usb_outer = box(d["ch_usb_width"], d["ch_usb_depth"], d["ch_usb_height"], usb_x, d["ch_usb_front_y"], d["ch_usb_bottom_z"])
    mouth_x = d["ch_x"] + (d["ch_width"] - d["ch_usb_opening_width"]) / 2
    mouth_z = d["ch_usb_bottom_z"] + (d["ch_usb_height"] - d["ch_usb_opening_height"]) / 2
    usb_mouth = box(d["ch_usb_opening_width"], d["ch_usb_depth"] + EPS, d["ch_usb_opening_height"], mouth_x, d["ch_usb_front_y"] - EPS, mouth_z)
    usb_shell = usb_outer.cut(usb_mouth)
    ch_pcb = box(d["ch_width"], d["ch_body_length"], d["ch_pcb_thickness"], d["ch_x"], d["ch_y"], d["ch_z"])
    ch_components = box(d["ch_width"], d["ch_end_y"] - d["ch_component_start_y"], d["ch_height_reserved"] - d["ch_pcb_thickness"], d["ch_x"], d["ch_component_start_y"], d["ch_z"] + d["ch_pcb_thickness"])
    ch_envelope = union([ch_pcb, ch_components])
    return [
        ("PiPCB", "Pi PCB - nominal reference", pcb, "#36896b"),
        *ports,
        ("GPIO", "GPIO - nominal cable origin", box(5, 50, 8, d["pi_x"] + 50, d["pi_y"] + 30, d["pcb_top"]), "#393c45"),
        ("CaptureEnvelope", "Capture body - supplied width and thickness; provisional outline", box(d["capture_width"], d["capture_length"], d["capture_body_height"], d["capture_x"], d["assembly_front"], d["capture_z"]), "#608fc2"),
        ("CaptureHDMIAperture", "Capture HDMI opening - wide top, narrow bottom; widths provisional", capture_hdmi_marker(d, params), "#1d2835"),
        ("CH9329Envelope", "CH9329 PCB + rear component envelope - front thickness and layout provisional", ch_envelope, "#d5a558"),
        ("CH9329USBA", "CH9329 end socket - female USB-A, reference shell", usb_shell, "#bac7d0"),
        ("CH9329USBAMouth", "Female USB-A opening - reference dimensions", box(d["ch_usb_opening_width"], EPS, d["ch_usb_opening_height"], mouth_x, d["ch_usb_front_y"] - EPS, mouth_z), "#1d2835"),
        ("MicroSD", "MicroSD - 2.5 mm protrusion reference", box(11, 5 + measured["pi_capture_assembly"]["micro_sd_protrusion_approx"], 1.5, d["pi_x"] + p["pcb_width"] / 2 - 5.5, d["pi_y"] + p["pcb_length"] - 5, d["pi_z"] - 2), "#454a56"),
    ]


def validate(base, lid, clamp, hardware, openings, d, params):
    c, m = params["case"], params["mounts"]
    report = {"solids": {}, "hardware_intersections_mm3": {}, "blocked_port_approaches_mm3": {}}
    for name, shape in (("base", base), ("lid", lid), ("ch9329_clamp", clamp)):
        require(shape.isValid(), f"Invalid {name} solid")
        require(len(shape.Solids) == 1, f"{name} must be one connected printable solid")
        report["solids"][name] = {"valid": True, "count": len(shape.Solids), "volume_mm3": round(shape.Volume, 2)}
    overlap = base.common(lid).Volume
    require(overlap < 1e-5, f"Base/lid interference: {overlap} mm3")
    report["base_lid_overlap_mm3"] = round(overlap, 6)
    slot = openings["front_lid_slot"]
    slot_blockage = base.common(slot["approach"]).Volume
    require(slot_blockage < 1e-5, f"Front lid tongue slot is obstructed: {slot_blockage} mm3")
    slot_shape = Part.makeBox(
        slot["width"],
        slot["depth"],
        slot["height"],
        V(slot["x"], 0, slot["bottom_z"]),
    )
    slot_cavity_volume = slot_shape.cut(base).Volume
    require(abs(slot_cavity_volume - slot_shape.Volume) < 1e-5, "Horizontal slot must be fully clear through the front wall")
    tongue_engagement = lid.common(slot_shape).Volume
    require(tongue_engagement > 1e-5, "Lid tongue must engage the front slot")
    # Compare the top wall band with the band directly below it. A ledge
    # would add material on the inside of the upper band and fail this check.
    depth = m["lip_depth"]
    upper_band = base.common(box(d["width"], d["length"], depth, 0, 0, d["rim_z"] - depth))
    lower_band = base.common(box(d["width"], d["length"], depth, 0, 0, d["rim_z"] - 2 * depth))
    lower_band.translate(V(0, 0, depth))
    added_top_material = upper_band.cut(lower_band).Volume
    require(added_top_material < 1e-5, f"Case top must have straight walls without an inward ledge: {added_top_material} mm3")
    thin_wall_probe = box(c["wall"] + EPS, 1, 1, 0, d["main_front"] + c["corner_radius"] + 1, d["rim_z"] - 1)
    require(abs(base.common(thin_wall_probe).Volume - c["side_wall"]) < 1e-5, "Pi-side wall thickness must extend unchanged to the top")
    report["lid_support"] = {
        "support": "straight wall tops and two rear screw bosses",
        "inward_ledge": False,
        "added_top_material_mm3": round(added_top_material, 6),
        "lid_outer_inset_mm": d["lid_plate_inset"],
        "locating_lip_depth_mm": depth,
        "locating_lip_clearance_mm": m["lip_clearance_per_side"],
        "pi_side_wall_thickness_mm": c["side_wall"],
    }
    report["front_lid_slot"] = {
        "dimensions_mm": {
            "width": round(slot["width"], 3),
            "depth": round(slot["depth"], 3),
            "height": round(slot["height"], 3),
        },
        "blocked_approach_mm3": round(slot_blockage, 6),
        "cavity_volume_mm3": round(slot_cavity_volume, 6),
        "tongue_base_overlap_mm3": round(overlap, 6),
        "tongue_engagement_volume_mm3": round(tongue_engagement, 6),
    }
    require(len(d["lid_screws"]) == 2, "Lid must retain both rear screws")
    for x, y in d["lid_screws"]:
        pilot = Part.makeCylinder(m["lid_screw_pilot_diameter"] / 2 - EPS, m["lid_screw_pilot_depth"], V(x, y, d["rim_z"] - m["lid_screw_pilot_depth"] + EPS))
        clearance = Part.makeCylinder(m["lid_screw_clearance_diameter"] / 2 - EPS, c["lid_thickness"], V(x, y, d["rim_z"]))
        require(base.common(pilot).Volume < 1e-5 and lid.common(clearance).Volume < 1e-5, "Rear lid screw and pilot holes must be unobstructed")
    report["clamp_intersections_mm3"] = {}
    for name, shape in (("base", base), ("lid", lid)):
        overlap = clamp.common(shape).Volume
        report["clamp_intersections_mm3"][name] = round(overlap, 6)
        require(overlap < 1e-5, f"Clamp intersects {name}: {overlap} mm3")
    for name, _, shape, _ in hardware:
        require(shape.isValid(), f"Invalid hardware reference: {name}")
        overlap = base.common(shape).Volume + lid.common(shape).Volume + clamp.common(shape).Volume
        report["hardware_intersections_mm3"][name] = round(overlap, 6)
        require(overlap < 1e-5, f"Case intersects {name}: {overlap} mm3")
    for name, item in openings.items():
        if name == "front_lid_slot":
            continue
        overlap = base.common(item["approach"]).Volume + lid.common(item["approach"]).Volume
        report["blocked_port_approaches_mm3"][name] = round(overlap, 6)
        require(overlap < 1e-5, f"Case obstructs {name} approach: {overlap} mm3")
    refs = {name: shape for name, _, shape, _ in hardware}
    modeled_capture_gap = refs["CaptureEnvelope"].BoundBox.XMin - d["ethernet_right_x"]
    require(abs(modeled_capture_gap - d["capture_gap_to_ethernet"]) < 1e-5, "Capture reference must preserve its Ethernet gap")
    report["capture_placement"] = {
        "left_shell_to_ethernet_right_edge_mm": round(modeled_capture_gap, 6),
        "hdmi_face_to_body_front_edge_mm": round(refs["CaptureEnvelope"].BoundBox.YMin - d["assembly_front"], 6),
        "body_width_mm": round(refs["CaptureEnvelope"].BoundBox.XLength, 6),
        "body_height_mm": round(refs["CaptureEnvelope"].BoundBox.ZLength, 6),
        "ethernet_shell_width_mm_nominal": params["pi_nominal"]["ethernet_shell_width"],
        "bay_width_mm": d["bay_width"],
    }
    report["pi_side_port_setbacks_mm"] = d["pi_side_port_faces"]
    return report


def validate_capture_retention(base, bridges, hardware, d, params):
    """Check guides, end stops, supports, and the latched travel-limit bridges."""
    body = next(shape for name, _, shape, _ in hardware if name == "CaptureEnvelope")
    c, r = params["case"], params["capture_retention"]
    tests = (
        ("left_guides", base, V(-r["side_clearance"] - 0.05, 0, 0)),
        ("right_guides", base, V(r["side_clearance"] + 0.05, 0, 0)),
        ("rear_shoulder", base, V(0, r["rear_clearance"] + 0.05, 0)),
        ("front_skin", base, V(0, -c["capture_front_gap"] - 0.05, 0)),
        ("bottom_saddles", base, V(0, 0, -0.05)),
        ("top_bridges", union(bridges), V(0, 0, c["capture_hold_down_clearance"] + 0.05)),
    )
    blocked = {}
    for name, fixture, displacement in tests:
        moved = body.copy()
        moved.translate(displacement)
        require(moved.common(fixture).Volume > 1e-5, f"Missing capture retention in direction: {name}")
        blocked[name] = {"blocked": True, "test_displacement_mm": [round(displacement.x, 4), round(displacement.y, 4), round(displacement.z, 4)]}
    return {
        "body_width_mm": d["capture_width"],
        "body_height_mm": d["capture_body_height"],
        "side_clearance_per_side_mm": r["side_clearance"],
        "removable_hold_downs": len(bridges),
        "bridge_screws": {"count": 0},
        "retention": "Two open-pedestal bridges captured by tapered keyhole posts and finger-releasable spring tongues",
        "nominal_vertical_clearance_mm": c["capture_hold_down_clearance"],
        "bridge_bottom_z_mm": d["capture_bridge_z"],
        "direction_checks": blocked,
        "contact_surfaces": "Body outline and contact surfaces remain provisional. Bridges rest in rail seats with no nominal preload on the capture shield; verify the actual body and stop surfaces before printing.",
    }


def validate_ch9329_retention(base, clamp, hardware, d, params):
    """Check each intended stop by moving its actual hardware reference."""
    refs = {name: shape for name, _, shape, _ in hardware}
    r = params["ch9329_retention"]
    tests = (
        ("left_guide", refs["CH9329Envelope"], base, V(-r["side_clearance"] - 0.05, 0, 0)),
        ("right_guide", refs["CH9329Envelope"], base, V(r["side_clearance"] + 0.05, 0, 0)),
        ("rear_stop", refs["CH9329Envelope"], base, V(0, r["rear_clearance"] + 0.05, 0)),
        ("front_shell_bezel", refs["CH9329USBA"], base, V(0, -params["case"]["usb_face_gap"] - 0.05, 0)),
        ("bottom_edge_supports", refs["CH9329Envelope"], base, V(0, 0, -0.05)),
        ("top_usb_shell_bridge", refs["CH9329USBA"], clamp, V(0, 0, r["clamp_top_clearance"] + 0.05)),
    )
    blocked = {}
    for name, reference, fixture, displacement in tests:
        moved = reference.copy()
        moved.translate(displacement)
        collision = moved.common(fixture).Volume
        require(collision > 1e-5, f"Missing CH9329 retention in direction: {name}")
        blocked[name] = {"blocked": True, "test_displacement_mm": [round(displacement.x, 4), round(displacement.y, 4), round(displacement.z, 4)]}
    return {
        "guide_inner_width_mm": round(d["ch_guide_inner_width"], 4),
        "side_clearance_per_side_mm": r["side_clearance"],
        "rear_clearance_mm": r["rear_clearance"],
        "board_bottom_z_mm": d["ch_z"],
        "clamp_screws": 0,
        "nominal_top_clearance_mm": r["clamp_top_clearance"],
        "retention": "Open-pedestal bridge captured by tapered keyhole posts and a finger-releasable spring tongue",
        "direction_checks": blocked,
        "scope": "Geometric location checks only. Actual PCB edge clearance, socket dimensions, snap force, printing fit, and structural strength need a physical check.",
    }


def export_stl(shape, path):
    mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.12, AngularDeflection=0.3, Relative=False)
    mesh.write(str(path))
    # Read the written file, rather than validating only the in-memory tessellation.
    written = Mesh.Mesh(str(path))
    _, triangles = written.Topology
    edges = Counter(tuple(sorted((triangle[i], triangle[(i + 1) % 3]))) for triangle in triangles for i in range(3))
    require(written.isSolid() and all(count == 2 for count in edges.values()), f"STL is not closed/manifold: {path.name}")
    return {"facets": written.CountFacets, "closed_manifold": True}


def add_feature(doc, group, name, label, shape):
    obj = doc.addObject("Part::Feature", name)
    obj.Label, obj.Shape = label, shape
    group.addObject(obj)
    return obj


def save_document(base, lid, clamp, hardware, d, params, output):
    doc = App.newDocument("PiKVMEnclosure")
    doc.Label = "Pi 2B KVM - stepped enclosure - preliminary"
    parts = doc.addObject("App::DocumentObjectGroup", "Enclosure")
    parts.Label = "Printable enclosure (assembled positions)"
    references = doc.addObject("App::DocumentObjectGroup", "HardwareReferences")
    references.Label = "Hardware references - provisional fit envelopes"
    base_obj = add_feature(doc, parts, "Base", "Base - floor down for printing", base)
    lid_obj = add_feature(doc, parts, "Lid", "Lid - invert for printing", lid)
    clamp_obj = add_feature(doc, parts, "CH9329Clamp", "CH9329 sliding snap bridge - press tongue to release", clamp)
    printable_objects = [base_obj, lid_obj, clamp_obj]
    for index, bridge in enumerate(build_capture_bridges(d, params), 1):
        printable_objects.append(add_feature(doc, parts, f"CaptureHoldDown{index}", f"Capture snap bridge {index} - press tongue to release", bridge))
    pi_ports = doc.addObject("App::DocumentObjectGroup", "PiConnectors")
    pi_ports.Label = "Pi connectors - individual reference envelopes"
    references.addObject(pi_ports)
    for name, label, shape, _ in hardware:
        group = pi_ports if name in ("PiEthernet", "PiUSBLeft", "PiUSBRight", "PiMicroUSB", "PiHDMI", "PiAudio") else references
        add_feature(doc, group, name, label, shape)
    info = doc.addObject("App::FeaturePython", "DesignInformation")
    info.addProperty("App::PropertyString", "Status").Status = params["design_status"]
    info.addProperty("App::PropertyString", "Rebuild").Rebuild = "Edit cad/enclosure_parameters.json and run cad/build_enclosure.py"
    for name, value in (("OverallLength", d["length"]), ("OverallWidth", d["width"]), ("OverallHeight", d["height"])):
        info.addProperty("App::PropertyLength", name)
        setattr(info, name, value)
    doc.recompute()
    path = output / "pi-kvm-enclosure.FCStd"
    doc.saveAs(str(path))
    Part.export(printable_objects, str(output / "enclosure.step"))
    App.closeDocument(doc.Name)
    reopened = App.openDocument(str(path))
    require(reopened.getObject("Base").Shape.isValid(), "Saved native base failed read-back")
    require(reopened.getObject("Lid").Shape.isValid(), "Saved native lid failed read-back")
    require(reopened.getObject("CH9329Clamp").Shape.isValid(), "Saved native CH9329 clamp failed read-back")
    for index in range(1, len(build_capture_bridges(d, params)) + 1):
        require(reopened.getObject(f"CaptureHoldDown{index}").Shape.isValid(), f"Saved capture hold-down {index} failed read-back")
    App.closeDocument(reopened.Name)
    step = Part.read(str(output / "enclosure.step"))
    require(step.isValid() and len(step.Solids) == len(printable_objects), "STEP read-back must contain all valid printable parts")


def preview(base, lid, clamp, hardware, d, params, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import to_rgb
    from matplotlib.patches import Polygon, Rectangle
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    import numpy as np

    fig = plt.figure(figsize=(14, 8), facecolor="#fafbfc", layout="constrained")
    ax3 = fig.add_subplot(121, projection="3d")
    ax2 = fig.add_subplot(122)
    light = np.array([-0.6, -0.4, 0.8])
    light /= np.linalg.norm(light)

    def show(shape, color, lift=0):
        vertices, faces = shape.tessellate(0.6)
        vertices = np.array([[v.x, v.y, v.z + lift] for v in vertices])
        triangles = vertices[np.array(faces)]
        normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        norm = np.linalg.norm(normal, axis=1)
        normal /= np.maximum(norm[:, None], 1e-12)
        shade = 0.52 + 0.48 * np.clip(normal @ light, 0, 1)
        colors = np.array(to_rgb(color))[None, :] * shade[:, None]
        ax3.add_collection3d(Poly3DCollection(triangles, facecolors=colors, edgecolors="none", linewidths=0, zsort="average"))

    show(base, "#d8e0e8")
    for _, _, shape, color in hardware:
        show(shape, color)
    show(clamp, "#b56873", 7)
    for bridge in build_capture_bridges(d, params):
        show(bridge, "#c28a5b", 11)
    show(lid, "#b5c5d6", 22)
    ax3.set(xlim=(-5, d["width"] + 5), ylim=(-5, d["length"] + 5), zlim=(0, d["height"] + 26))
    ax3.set_box_aspect((d["width"], d["length"], d["height"] + 26))
    ax3.view_init(elev=39, azim=-126)
    ax3.set_axis_off()
    ax3.set_title("Straight case walls and removable retainers", fontsize=12, pad=12)

    wires = sorted(base.slice(V(0, 0, 1), params["case"]["floor"] / 2), key=lambda wire: wire.BoundBox.XLength * wire.BoundBox.YLength, reverse=True)
    for index, wire in enumerate(wires):
        points = wire.discretize(Deflection=0.2)
        ax2.add_patch(Polygon([(point.x, point.y) for point in points], closed=True, facecolor="#e3e9ef" if index == 0 else "white", edgecolor="#506273", linewidth=0.8))
    for name, label, shape, color in hardware:
        if name not in ("PiPCB", "CaptureEnvelope", "CH9329Envelope"):
            continue
        b = shape.BoundBox
        ax2.add_patch(Rectangle((b.XMin, b.YMin), b.XLength, b.YLength, facecolor=color, alpha=0.7, edgecolor=color))
        text = {"PiPCB": "Raspberry Pi 2B\nnominal 56 × 85", "CaptureEnvelope": f"Capture\n{d['capture_width']:g} × {d['capture_body_height']:g} mm\nsection", "CH9329Envelope": "CH9329\n16 mm\nwide"}[name]
        ax2.text((b.XMin + b.XMax) / 2, (b.YMin + b.YMax) / 2, text, ha="center", va="center", fontsize=9)
    for x, y in d["pi_holes"]:
        ax2.add_patch(plt.Circle((x, y), 2.75, facecolor="white", edgecolor="#366c59", linewidth=1))
    for x, y in d["lid_screws"]:
        ax2.add_patch(plt.Circle((x, y), 3.6, facecolor="#b5c5d6", edgecolor="#506273", linewidth=1))
    for bridge in build_capture_bridges(d, params):
        b = bridge.BoundBox
        ax2.add_patch(Rectangle((b.XMin, b.YMin), b.XLength, b.YLength, facecolor="#c28a5b", alpha=0.65))
    p = params["pi_nominal"]
    ethernet_y = d["pi_y"] - p["front_connector_projection"]
    ax2.add_patch(Rectangle((d["ethernet_right_x"] - p["ethernet_shell_width"], ethernet_y), p["ethernet_shell_width"], p["ethernet_body_depth"], facecolor="#b7c5cc", edgecolor="#506273"))
    ax2.text(d["ethernet_right_x"] - p["ethernet_shell_width"] / 2, ethernet_y + 10, "Ethernet", ha="center", va="center", fontsize=7)
    gap_y = d["main_front"] - 9
    ax2.plot([d["ethernet_right_x"], d["ethernet_right_x"]], [gap_y, ethernet_y], "--", color="#506273", linewidth=0.7)
    ax2.annotate("", xy=(d["ethernet_right_x"], gap_y), xytext=(d["capture_x"], gap_y), arrowprops={"arrowstyle": "<->", "color": "#506273", "shrinkA": 0, "shrinkB": 0})
    ax2.text((d["ethernet_right_x"] + d["capture_x"]) / 2, gap_y - 3, f"{d['capture_gap_to_ethernet']:.1f} mm", ha="center", va="top", fontsize=8)
    r = params["ch9329_retention"]
    for x in (d["ch_x"] - r["side_clearance"] - r["guide_wall_thickness"], d["ch_x"] + d["ch_width"] + r["side_clearance"]):
        ax2.add_patch(Rectangle((x, d["ch_y"]), r["guide_wall_thickness"], d["ch_rear_stop_y"] + r["rear_stop_thickness"] - d["ch_y"], facecolor="#61798e"))
    bb = clamp.BoundBox
    ax2.add_patch(Rectangle((bb.XMin, d["ch_clamp_y"] - r["clamp_depth"] / 2), bb.XLength, r["clamp_depth"], facecolor="#b56873", alpha=0.9))
    for name, label in (("audio", "3.5 mm audio"), ("hdmi", "HDMI"), ("micro_usb", "Micro-USB")):
        y = d["pi_y"] + params["pi_nominal"]["side_port_centers_from_usb_pcb_edge"][name]
        ax2.annotate(label, xy=(0, y), xytext=(-8, y), ha="right", va="center", fontsize=8, arrowprops={"arrowstyle": "-", "color": "#506273"})
    ax2.annotate("Ethernet\ndirect access", xy=(d["pi_x"] + p["ethernet_center_from_left"], d["main_front"]), xytext=(10, d["main_front"] - 24), ha="center", fontsize=9, arrowprops={"arrowstyle": "->", "color": "#506273"})
    ax2.text(d["capture_x"] + d["capture_width"] / 2, -8, "Capture input", ha="center", fontsize=9)
    ax2.text(d["ch_x"] + d["ch_width"] / 2, d["main_front"] - 10, "USB-A", ha="center", fontsize=9)
    ax2.text(d["pi_x"] + 28, d["length"] + 5, "MicroSD access", ha="center", fontsize=9)
    route_x = [d["pi_x"] + 52.5, d["ch_x"] - 4, d["ch_x"] - 4, d["ch_x"] + 3]
    route_y = [d["pi_y"] + 60, d["pi_y"] + 60, d["pi_y"] + 45, d["pi_y"] + 45]
    ax2.plot(route_x, route_y, "--", color="#9a4d32", linewidth=1.5)
    ax2.text(d["ch_x"] - 1, d["pi_y"] + 66, "Cable route", ha="center", fontsize=8, color="#9a4d32")
    ax2.set(xlim=(-32, d["width"] + 10), ylim=(-18, d["length"] + 16), aspect="equal")
    ax2.set_axis_off()
    ax2.set_title("Top view · front is at the bottom", fontsize=13, pad=12)
    fig.suptitle(f"Pi KVM enclosure concept — {d['length']:.1f} × {d['width']:.1f} × {d['height']:.1f} mm\n{d['capture_width']:g} × {d['capture_body_height']:g} mm capture section · {d['capture_gap_to_ethernet']:.1f} mm Ethernet gap", fontsize=14)
    fig.savefig(output / "enclosure-preview.png", dpi=170, facecolor=fig.get_facecolor())
    plt.close(fig)

    detail = plt.figure(figsize=(9, 8), facecolor="#fafbfc", layout="constrained")
    ax3 = detail.add_subplot(111, projection="3d")
    x0, y0 = d["ch_x"] - 10, d["main_front"] - 1
    width, length = d["width"] - x0, d["ch_rear_stop_y"] + 5 - y0
    crop = box(width, length, d["height"], x0, y0, 0)
    show(base.common(crop), "#d8e0e8")
    for name, _, shape, color in hardware:
        if name.startswith("CH9329"):
            show(shape, color)
    show(clamp, "#b56873", 7)
    ax3.set(xlim=(x0 - 2, d["width"] + 2), ylim=(y0 - 2, y0 + length + 2), zlim=(0, d["height"]))
    ax3.set_box_aspect((width, length, d["height"]))
    ax3.view_init(elev=47, azim=-130)
    ax3.set_axis_off()
    detail.suptitle("CH9329 retention — snap bridge lifted for visibility\n16.4 mm guide channel · sliding rails · releasable tongue · no screws", fontsize=12)
    detail.savefig(output / "ch9329-retention-preview.png", dpi=170, facecolor=detail.get_facecolor())
    plt.close(detail)

    fit = plt.figure(figsize=(12, 8), facecolor="#fafbfc", layout="constrained")
    ax3 = fit.add_subplot(121, projection="3d")
    show(base, "#d8e0e8")
    ax3.set(xlim=(-5, d["width"] + 5), ylim=(-5, d["length"] + 5), zlim=(0, d["height"] + 5))
    ax3.set_box_aspect((d["width"], d["length"], d["height"] + 5))
    ax3.view_init(elev=52, azim=-126)
    ax3.set_axis_off()
    ax3.set_title("Base: straight walls, no inward top ledge", fontsize=11)
    ax3 = fit.add_subplot(122, projection="3d")
    underside = lid.copy()
    underside.Placement = App.Placement(V(0, d["length"], d["height"]), App.Rotation(V(1, 0, 0), 180))
    show(underside, "#b5c5d6")
    ax3.set(xlim=(-5, d["width"] + 5), ylim=(-5, d["length"] + 5), zlim=(0, d["height"] + 5))
    ax3.set_box_aspect((d["width"], d["length"], d["height"] + 5))
    ax3.view_init(elev=52, azim=-126)
    ax3.set_axis_off()
    ax3.set_title("Lid underside: locating lip, tongue, two rear screws", fontsize=11)
    fit.suptitle("Lid rests on the wall tops\n0.3 mm outer inset · 3 mm locating lip · zero assembled interference", fontsize=14)
    fit.savefig(output / "lid-fit-preview.png", dpi=170, facecolor=fit.get_facecolor())
    plt.close(fit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameters", type=Path, default=ROOT / "cad/enclosure_parameters.json")
    parser.add_argument("--output", type=Path, default=ROOT / "exports")
    parser.add_argument("--no-preview", action="store_true")
    args = parser.parse_args()
    measured = json.loads((ROOT / "hardware/measurements.json").read_text())
    params = json.loads(args.parameters.read_text())
    connectors = json.loads((ROOT / "hardware/connector_references.json").read_text())
    d = derive(measured, params, connectors)
    openings = make_openings(d, params, measured)
    base = build_base(d, measured, params, openings)
    lid = build_lid(d, params)
    clamp = build_ch9329_clamp(d, params)
    capture_bridges = build_capture_bridges(d, params)
    hardware = hardware_references(d, measured, params)
    report = validate(base, lid, clamp, hardware, openings, d, params)
    report["capture_placement"]["body_height_is_approximate"] = measured["usb_video_capture"].get("body_height_is_approximate", False)
    for index, bridge in enumerate(capture_bridges, 1):
        require(bridge.isValid() and len(bridge.Solids) == 1, f"Capture hold-down {index} must be one valid solid")
        report["solids"][f"capture_hold_down_{index}"] = {"valid": True, "count": 1, "volume_mm3": round(bridge.Volume, 2)}
        bridge_overlap = base.common(bridge).Volume + lid.common(bridge).Volume + clamp.common(bridge).Volume
        require(bridge_overlap < 1e-5, f"Capture hold-down {index} interferes with another printed part")
        for name, _, shape, _ in hardware:
            require(bridge.common(shape).Volume < 1e-5, f"Capture hold-down {index} intersects {name}")
    report["capture_retention"] = validate_capture_retention(base, capture_bridges, hardware, d, params)
    report["ch9329_retention"] = validate_ch9329_retention(base, clamp, hardware, d, params)
    clips = {"capture_1": capture_bridges[0], "capture_2": capture_bridges[1], "ch9329": clamp}
    report["snap_retention"] = validate_snap_fits(base, lid, clips, hardware, d, params)
    args.output.mkdir(parents=True, exist_ok=True)
    save_document(base, lid, clamp, hardware, d, params, args.output)
    report["stl"] = {"base": export_stl(base, args.output / "base.stl")}
    report["stl"]["capture_hold_downs"] = {}
    for index, bridge in enumerate(capture_bridges, 1):
        print_bridge = bridge.copy()
        bounds = print_bridge.BoundBox
        print_bridge.translate(V(-bounds.XMin, -bounds.YMin, -bounds.ZMin))
        require(abs(print_bridge.BoundBox.ZMin) < 1e-5, "Capture bridge print orientation must rest on z=0")
        report["stl"]["capture_hold_downs"][str(index)] = export_stl(print_bridge, args.output / f"capture-hold-down-{index}.stl")
    print_lid = lid.copy()
    print_lid.Placement = App.Placement(V(0, d["length"], d["height"]), App.Rotation(V(1, 0, 0), 180))
    require(abs(print_lid.BoundBox.ZMin) < 1e-5, "Lid print orientation must rest on z=0")
    report["stl"]["lid"] = export_stl(print_lid, args.output / "lid.stl")
    print_clamp = clamp.copy()
    bounds = print_clamp.BoundBox
    print_clamp.translate(V(-bounds.XMin, -bounds.YMin, -bounds.ZMin))
    require(abs(print_clamp.BoundBox.ZMin) < 1e-5, "Clamp print orientation must rest on z=0")
    report["stl"]["ch9329_clamp"] = export_stl(print_clamp, args.output / "ch9329-clamp.stl")
    report["overall_dimensions_mm"] = {"length": round(d["length"], 3), "width": round(d["width"], 3), "height": round(d["height"], 3)}
    report["status"] = params["design_status"]
    report["derived_geometry_mm"] = d
    report["lid_fasteners"] = {
        "count": len(d["lid_screws"]),
        "positions_mm": [[round(x, 3), round(y, 3)] for x, y in d["lid_screws"]],
        "location": "rear only",
    }
    report["capture_hdmi"] = {
        "shield_bottom_above_pcb_underside_mm": round(d["capture_z"] - d["pi_z"], 6),
        "opening_bottom_above_shield_bottom_mm": round(d["capture_hdmi_bottom_z"] - d["capture_z"], 6),
        "opening_top_below_shield_top_mm": round(d["capture_shield_top_z"] - d["capture_hdmi_top_z"], 6),
        "opening_bottom_above_pcb_underside_mm": round(d["capture_hdmi_bottom_z"] - d["pi_z"], 6),
        "opening_height_mm_derived": round(d["capture_hdmi_top_z"] - d["capture_hdmi_bottom_z"], 6),
        "opening_top_width_mm_provisional": d["capture_hdmi_top_width"],
        "opening_bottom_width_mm_provisional": d["capture_hdmi_bottom_width"],
        "status": "Height derived from casing thickness and measured vertical offsets; nominal top width from manufacturer reference, lower-width profile schematic",
    }
    report["connector_cutouts_mm"] = {name: params["openings"][name] for name in ("capture_input", "ch9329_usb_a", "micro_usb", "hdmi", "audio")}
    report["ch9329_usb_a"] = {
        "measured_assembly_width_mm": d["ch_width"],
        "shell_bottom_above_assembly_bottom_mm": round(d["ch_usb_bottom_z"] - d["ch_z"], 6),
        "shell_face_recess_mm": round(d["ch_usb_front_y"] - d["main_front"], 6),
        "overall_assembly_length_mm": round(d["ch_end_y"] - d["ch_usb_front_y"], 6),
        "reference_part": connectors["usb_a_receptacle"]["part"],
    }
    report["scope"] = "Checks cover modeled geometry only; hardware fit, plug sizes, cable bends, screw engagement, printing tolerances, and strength remain unverified."
    from interface_audit import audit_document, write_reports
    mechanical_reference = json.loads((ROOT / "hardware/pi_mechanical_reference.json").read_text())
    audit = audit_document(args.output / "pi-kvm-enclosure.FCStd", measured, params, mechanical_reference)
    write_reports(audit, args.output, plot=not args.no_preview)
    report["interface_audit"] = {key: audit[key] for key in ("status", "model_sha256", "window_alignment_passed", "user_dimensions_all_match", "official_reference_checks_passed", "capture_opening_orientation_passed", "discrepancies")}
    report["interface_audit"]["reports"] = ["interface-audit.md", "interface-audit.json"]
    (args.output / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    require(audit["window_alignment_passed"], "Saved interface/window alignment failed; see interface-audit.md")
    require(audit["official_reference_checks_passed"], "Saved Pi connector geometry differs from the official reference; see interface-audit.md")
    require(audit["capture_opening_orientation_passed"], "Saved capture HDMI profile must be wider at the top")
    if not args.no_preview:
        preview(base, lid, clamp, hardware, d, params, args.output)
    print(json.dumps({"output": str(args.output), "dimensions_mm": report["overall_dimensions_mm"], "solid_checks": report["solids"], "stl_checks": report["stl"], "interface_checks": report["interface_audit"]}, indent=2))


if __name__ == "__main__":
    main()
