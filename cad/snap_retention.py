"""Open-seat, keyhole-retained snap bridges for the capture device and CH9329.

Tapered posts carry lift loads through keyhole slots. One horizontal
cantilever on each bridge prevents unlocking; pressing it inward clears the
catch. Bridges print flat, with bending in the layer plane and no fasteners.
"""

from __future__ import annotations

import FreeCAD as App
import Part


V = App.Vector
EPS = 0.05


def box(w, length, h, x, y, z):
    return Part.makeBox(w, length, h, V(x, y, z))


def union(shapes):
    return shapes[0].multiFuse(shapes[1:]).removeSplitter() if len(shapes) > 1 else shapes[0]


def xy_prism(points, z, height):
    vertices = [V(x, y, z) for x, y in points]
    return Part.Face(Part.makePolygon(vertices + [vertices[0]])).extrude(V(0, 0, height))


def layouts(d, params):
    """Serializable locations; hardware coordinates stay fixed during redesign."""
    c, cr, r = (params[key] for key in ("case", "capture_retention", "ch9329_retention"))
    capture = [
        {
            "name": f"capture_{index}", "object": f"CaptureHoldDown{index}",
            "left": d["capture_x"] - cr["clip_side_offset"],
            "right": d["capture_x"] + d["capture_width"] + cr["clip_side_offset"],
            "cy": cy, "z": d["capture_bridge_z"],
            "depth": c["capture_hold_down_width"], "thickness": c["capture_hold_down_height"],
            "hardware": "CaptureEnvelope",
        }
        for index, cy in enumerate(d["capture_bridge_ys"], 1)
    ]
    return capture + [{
        "name": "ch9329", "object": "CH9329Clamp",
        "left": d["ch_x"] - r["clip_side_offset"],
        "right": d["ch_x"] + d["ch_width"] + r["clip_side_offset"],
        "cy": d["ch_clamp_y"], "z": d["ch_clamp_z"],
        "depth": r["clamp_depth"], "thickness": r["clamp_thickness"],
        "hardware": "CH9329USBA",
    }]


def motion(spec, fit):
    root_y = spec["cy"] + spec["depth"] / 2
    hook_end_y = root_y + fit["arm_length"]
    return {
        "root_y": root_y,
        "hook_end_y": hook_end_y,
        "release_deflection": fit["hook_projection"] - fit["side_clearance"] + fit["release_overtravel"],
        # The spring tongue must clear its base catch before the keyhole slide.
        "withdrawal": spec["depth"] + fit["side_clearance"] + 0.3,
    }


def keyhole_cutouts(spec, fit):
    """Open, support-free keyholes that capture the base's tapered snap posts."""
    neck = fit["retainer_neck_diameter"]
    entry_radius = fit["retainer_head_diameter"] / 2 + fit["keyhole_clearance"]
    slot_width = neck + 2 * fit["keyhole_clearance"]
    travel = fit["retainer_lock_travel"]
    cutters = []
    for x in (spec["left"], spec["right"]):
        entry_y = spec["cy"] + travel
        cutters.append(Part.makeCylinder(
            entry_radius,
            spec["thickness"] + 2 * EPS,
            V(x, entry_y, spec["z"] - EPS),
        ))
        cutters.append(box(
            slot_width,
            travel + slot_width / 2 + 2 * EPS,
            spec["thickness"] + 2 * EPS,
            x - slot_width / 2,
            spec["cy"] - slot_width / 2 - EPS,
            spec["z"] - EPS,
        ))
    return cutters


def bridge_components(spec, fit, released=False):
    """Return rigid spine plus a curved, idealized arm for release clearance.

    The release profile approximates cantilever bending for kinematic checks;
    it is not a stress analysis or a prediction of operating force.
    """
    left, right, cy, z = (spec[key] for key in ("left", "right", "cy", "z"))
    t, height = fit["arm_thickness"], spec["thickness"]
    tongue = fit["tongue_width"]
    m = motion(spec, fit)
    root_y, end_y = m["root_y"], m["hook_end_y"]
    length = fit["arm_length"]
    displacement = m["release_deflection"] if released else 0

    def offset(y):
        fraction = min(1.0, max(0.0, (y - root_y) / length))
        return -displacement * fraction ** 2 * (3 - fraction) / 2

    spine = box(right - left + tongue, spec["depth"], height, left - tongue / 2, cy - spec["depth"] / 2, z)
    samples = [root_y - EPS] + [root_y + length * index / 20 for index in range(21)]
    arm_points = [(right - t / 2 + offset(y), y) for y in samples]
    arm_points += [(right + t / 2 + offset(y), y) for y in reversed(samples)]
    arm = xy_prism(arm_points, z, height)
    # A small radius at the inside root reduces the sharp re-entrant corner.
    radius = fit["root_radius"]
    root_relief = box(radius, radius, height, right - t / 2 - radius, root_y - EPS, z)
    round_cut = Part.makeCylinder(radius, height + 2 * EPS, V(right - t / 2 - radius, root_y + radius - EPS, z - EPS))
    root_relief = root_relief.cut(round_cut)
    hook_y = end_y - fit["hook_length"]
    outer = right + t / 2
    hook_points = [
        (outer - EPS + offset(hook_y), hook_y),
        (outer + fit["hook_projection"] + offset(hook_y), hook_y),
        (outer + fit["hook_projection"] + offset(hook_y + 0.4), hook_y + 0.4),
        (outer + offset(end_y), end_y),
        (outer - EPS + offset(end_y), end_y),
    ]
    hook = xy_prism(hook_points, z, height)
    # Wider inner tip is an accessible push surface, outside the body outline.
    pad_y = end_y - fit["hook_length"]
    pad = xy_prism([
        (right - t / 2 - fit["release_pad_width"] + offset(pad_y), pad_y),
        (right - t / 2 + EPS + offset(pad_y), pad_y),
        (right - t / 2 + EPS + offset(end_y), end_y),
        (right - t / 2 - fit["release_pad_width"] + offset(end_y), end_y),
    ], z, height)
    return {"spine": spine, "arm": arm, "root": root_relief, "hook": hook, "release_pad": pad}


def build_bridge(spec, fit, released=False):
    bridge = union(list(bridge_components(spec, fit, released).values()))
    return bridge.cut(union(keyhole_cutouts(spec, fit))).removeSplitter()


def receiver_parts(spec, params):
    """Open support pedestals and tapered keyhole posts, integrated in the base."""
    fit, floor = params["snap_fit"], params["case"]["floor"]
    post_width = fit["retainer_post_width"]
    neck = fit["retainer_neck_diameter"]
    head = fit["retainer_head_diameter"]
    head_gap = fit["retainer_head_gap"]
    head_height = fit["retainer_head_height"]
    y_stop = spec["cy"] + spec["depth"] / 2 + fit["end_clearance"]
    pieces = []

    for x in (spec["left"], spec["right"]):
        # Broad, open-top pedestals support the bridge ends. The narrow neck
        # passes through its keyhole; the 45-degree cap retains it against lift.
        pieces.append(box(
            post_width, post_width, spec["z"] - floor,
            x - post_width / 2, spec["cy"] - post_width / 2, floor,
        ))
        pieces.append(Part.makeCylinder(
            neck / 2,
            spec["thickness"] + head_gap + EPS,
            V(x, spec["cy"], spec["z"] - EPS),
        ))
        pieces.append(Part.makeCone(
            neck / 2, head / 2, head_height,
            V(x, spec["cy"], spec["z"] + spec["thickness"] + head_gap),
        ))

        # A small rear stop sets the bridge's locked position without forming
        # a roof or a trapped, support-filled rail.
        if x == spec["left"]:
            # Keep the rear stop on the latch-free end; the opposite end has
            # the spring arm extending beyond the bridge body.
            pieces.append(box(
                post_width, fit["end_stop_depth"],
                spec["z"] + spec["thickness"] + head_gap - floor,
                x - post_width / 2, y_stop, floor,
            ))

    m = motion(spec, fit)
    hook_y = m["hook_end_y"] - fit["hook_length"]
    catch_back = hook_y - fit["end_clearance"]
    catch_x = spec["right"] + fit["arm_thickness"] / 2 + fit["side_clearance"]
    pieces.append(box(fit["end_stop_depth"], fit["catch_length"], spec["z"] + spec["thickness"] + fit["retainer_head_gap"] - floor, catch_x, catch_back - fit["catch_length"], floor))
    return pieces


def all_receivers(d, params):
    return union([piece for spec in layouts(d, params) for piece in receiver_parts(spec, params)])


def validate_snap_fits(base, lid, clips, hardware, d, params):
    fit = params["snap_fit"]
    references = {name: shape for name, _, shape, _ in hardware}
    results = {}
    for spec in layouts(d, params):
        name = spec["name"]
        shape = clips[name]
        other_clips = [clip for key, clip in clips.items() if key != name]
        fixtures = [base, lid, *other_clips, *references.values()]
        m = motion(spec, fit)

        def require(condition, message):
            if not condition:
                raise ValueError(f"Snap bridge {name}: {message}")

        def collision(candidate):
            return sum(candidate.common(fixture).Volume for fixture in fixtures)

        require(shape.isValid() and len(shape.Solids) == 1, "must be a single valid solid")
        require(collision(shape) < 1e-5, "assembled interference")
        retained = shape.copy()
        vertical_play = fit["retainer_head_gap"] + fit["keyhole_clearance"]
        retained.translate(V(0, 0, vertical_play + 0.05))
        lift_blockage = retained.common(base).Volume
        require(lift_blockage > 1e-5, "tapered keyhole posts do not stop lift")
        latched = bridge_components(spec, fit)["hook"]
        latched.translate(V(0, -fit["end_clearance"] - 0.05, 0))
        hook_blockage = latched.common(base).Volume
        require(hook_blockage > 1e-5, "hook does not positively stop withdrawal")
        rearward = shape.copy()
        rearward.translate(V(0, fit["end_clearance"] + 0.05, 0))
        require(rearward.common(base).Volume > 1e-5, "missing open-seat rear stops")
        down = shape.copy()
        down.translate(V(0, 0, -0.05))
        require(down.common(base).Volume > 1e-5, "missing tongue seats")

        released = build_bridge(spec, fit, released=True)
        require(released.isValid() and len(released.Solids) == 1, "idealized release shape is disconnected")
        lock_travel = fit["retainer_lock_travel"]
        assembly_max_collision = 0.0
        # Assembly is the reverse slide: start with the post heads in the
        # enlarged entries, then slide rearward while the tongue is depressed.
        for index in range(25):
            moved = released.copy()
            moved.translate(V(0, -lock_travel + lock_travel * index / 24, 0))
            assembly_max_collision = max(assembly_max_collision, collision(moved))
        require(assembly_max_collision < 1e-5, f"assembly slide path interference {assembly_max_collision:.6f} mm3")

        max_collision = 0.0
        # Press the tongue, slide forward until both keyholes align with the
        # tapered posts, lift clear of their heads, then remove the bridge.
        for index in range(25):
            moved = released.copy()
            moved.translate(V(0, -lock_travel * index / 24, 0))
            max_collision = max(max_collision, collision(moved))
        lift_clearance = spec["thickness"] + fit["retainer_head_gap"] + fit["retainer_head_height"] + 0.1
        for index in range(25):
            moved = released.copy()
            moved.translate(V(0, -lock_travel, lift_clearance * index / 24))
            max_collision = max(max_collision, sum(moved.common(fixture).Volume for fixture in [base, *other_clips, *references.values()]))
        require(max_collision < 1e-5, f"release/slide/lift path interference {max_collision:.6f} mm3")
        # Simple beam estimate is disclosed as an estimate, not material proof.
        free_length = fit["arm_length"] - fit["root_radius"]
        strain = 1.5 * fit["arm_thickness"] * m["release_deflection"] / free_length ** 2
        results[name] = {
            "screws": 0,
            "lift_blocked_by_tapered_posts": True,
            "forward_withdrawal_blocked_by_hook": True,
            "rearward_motion_blocked_by_open_stops": True,
            "downward_motion_blocked_by_pedestals": True,
            "release_tip_deflection_mm": round(m["release_deflection"], 4),
            "forward_slide_to_unlock_mm": round(lock_travel, 4),
            "lift_before_removal_mm": round(lift_clearance, 4),
            "assembly_path_max_overlap_mm3": round(assembly_max_collision, 6),
            "release_path_max_overlap_mm3": round(max_collision, 6),
            "sampled_assembly_path_positions": 25,
            "sampled_release_path_positions": 50,
            "nominal_hook_overlap_mm": round(fit["hook_projection"] - fit["side_clearance"], 4),
            "vertical_play_mm": round(vertical_play, 4),
            "estimated_peak_bending_strain_percent": round(100 * strain, 3),
        }
    return {
        "mechanism": "Open support pedestals with tapered 45-degree keyhole posts. Press the spring tongue, slide forward 1.4 mm to align the keyholes, then lift the bridge off.",
        "support_style": "Open-top pedestals and self-supporting tapered posts; no enclosed rail roofs",
        "post_head_clearance_mm": fit["keyhole_clearance"],
        "device_retention_screws": 0,
        "material_and_printing": fit["material_assumption"],
        "bridges": results,
        "scope": "Modeled stops and sampled idealized release travel only; beam strain is an elementary estimate. Printed force, creep, fatigue, root stress and hardware contact require a fit sample.",
    }
