#!/usr/bin/env python3
"""Measure saved CAD interfaces against user dimensions and official references.

The audit reads actual reference solids and openings in the saved FCStd. It
does not import the enclosure generator or its derived-coordinate dictionary.
"""

from __future__ import annotations

import argparse
import hashlib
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
import Part


ROOT = Path(__file__).resolve().parents[1]
TOL = 1e-4
SLICE = 0.02


def rounded(value, digits=6):
    return 0.0 if abs(value) < 0.5 * 10 ** -digits else round(value, digits)


LABELS = {
    "micro_usb": "树莓派 Micro-USB",
    "hdmi": "树莓派 HDMI",
    "audio": "树莓派音频",
    "ethernet": "树莓派网口",
    "capture_input": "采集卡 HDMI",
    "ch9329_usb_a": "CH9329 USB-A",
    "micro_sd": "MicroSD",
}


def bounds(shape):
    bb = shape.BoundBox
    return [(bb.XMin, bb.XMax), (bb.YMin, bb.YMax), (bb.ZMin, bb.ZMax)]


def cuboid(ranges):
    return Part.makeBox(*(hi - lo for lo, hi in ranges), App.Vector(*(lo for lo, _ in ranges)))


def slab(shape, axis, start):
    ranges = bounds(shape)
    ranges[axis] = (start, start + SLICE)
    return shape.common(cuboid(ranges))


def stretch(profile, axis, lo, hi):
    """Extrude a thin solid profile along its normal, preserving its outline."""
    source_lo, source_hi = bounds(profile)[axis]
    factor = (hi - lo) / (source_hi - source_lo)
    matrix = App.Matrix()
    setattr(matrix, f"A{axis + 1}{axis + 1}", factor)
    setattr(matrix, f"A{axis + 1}4", lo - factor * source_lo)
    return profile.transformGeometry(matrix)


def contour(shape, axis, plane):
    normal = App.Vector(*(1 if i == axis else 0 for i in range(3)))
    wires = shape.slice(normal, plane)
    if not wires:
        return []
    wire = max(wires, key=lambda item: item.Length)
    axes = [i for i in range(3) if i != axis]
    return [[round(point[axes[0]], 6), round(point[axes[1]], 6)] for point in wire.discretize(Deflection=0.03)]


def audit_window(name, shape, axis, rear, face_position, parts, expected):
    """Find the actual wall and aperture, then project the socket through it."""
    base = parts["Base"]
    bb = bounds(shape)
    u, v = [i for i in range(3) if i != axis]
    center = [(lo + hi) / 2 for lo, hi in bb]
    source_lo = bb[axis][0]
    profile = slab(shape, axis, source_lo)
    if profile.Volume < 1e-9:
        raise ValueError(f"Cannot slice connector profile: {name}")
    base_bb = bounds(base)
    outside = base_bb[axis][1] + 5 if rear else base_bb[axis][0] - 5
    # Locate the physical wall using material just above the expected window.
    ray = [(coord - SLICE / 2, coord + SLICE / 2) for coord in center]
    ray[v] = (center[v] + expected["height"] / 2 + 0.5, center[v] + expected["height"] / 2 + 0.5 + SLICE)
    ray[axis] = (face_position - 2, outside) if rear else (outside, face_position + 2)
    material = base.common(cuboid(ray))
    result = {"name": LABELS[name], "axis": "XYZ"[axis], "passed": False}
    if not material.Solids:
        return {**result, "reason": "Cannot find a solid frame above the window"}
    wall = max(material.Solids, key=lambda item: bounds(item)[axis][1]) if rear else min(material.Solids, key=lambda item: bounds(item)[axis][0])
    wall_lo, wall_hi = bounds(wall)[axis]
    plane = (wall_lo + wall_hi) / 2
    exterior = wall_hi if rear else wall_lo
    roi = list(bb)
    roi[axis] = (plane - SLICE / 2, plane + SLICE / 2)
    roi[u] = (center[u] - expected["width"] / 2 - 1, center[u] + expected["width"] / 2 + 1)
    roi[v] = (center[v] - expected["height"] / 2 - 1, center[v] + expected["height"] / 2 + 1)
    void = cuboid(roi).cut(base)
    if not void.Solids:
        return {**result, "reason": "No opening exists in the case wall"}
    window = min(void.Solids, key=lambda item: sum(((bounds(item)[i][0] + bounds(item)[i][1]) / 2 - center[i]) ** 2 for i in (u, v)))
    wb = bounds(window)
    framed = all(wb[i][0] > roi[i][0] + TOL and wb[i][1] < roi[i][1] - TOL for i in (u, v))
    projected = stretch(profile, axis, plane - SLICE / 2, plane + SLICE / 2)
    missing = projected.cut(window).Volume
    approach = stretch(profile, axis, min(outside, face_position), max(outside, face_position))
    blockage = sum(part.common(approach).Volume for part in parts.values())
    delta = [(wb[i][0] + wb[i][1]) / 2 - center[i] for i in (u, v)]
    size = [wb[i][1] - wb[i][0] for i in (u, v)]
    margins = [bb[u][0] - wb[u][0], wb[u][1] - bb[u][1], bb[v][0] - wb[v][0], wb[v][1] - bb[v][1]]
    correct_size = abs(size[0] - expected["width"]) < TOL and abs(size[1] - expected["height"]) < TOL
    result.update({
        "passed": framed and correct_size and max(abs(value) for value in delta) < TOL and missing < 1e-7 and blockage < 1e-5,
        "wall_exterior_coordinate_mm": round(exterior, 6),
        "local_wall_thickness_mm": round(wall_hi - wall_lo, 6),
        "socket_face_coordinate_mm": round(face_position, 6),
        "face_recess_mm": round(exterior - face_position if rear else face_position - exterior, 6),
        "socket_center_in_plane_mm": [round(center[i], 6) for i in (u, v)],
        "window_center_in_plane_mm": [round((wb[i][0] + wb[i][1]) / 2, 6) for i in (u, v)],
        "center_offset_mm": [rounded(value) for value in delta],
        "window_dimensions_mm": [round(value, 6) for value in size],
        "socket_profile_bounds_mm": [round(bb[i][1] - bb[i][0], 6) for i in (u, v)],
        "edge_clearances_mm": dict(zip(("left", "right", "bottom", "top"), (round(value, 6) for value in margins))),
        "enclosed_window_frame": framed,
        "profile_coverage_percent": round(100 * max(0, 1 - missing / projected.Volume), 6),
        "uncovered_profile_mm3": round(missing, 9),
        "blocked_approach_mm3": round(blockage, 9),
        "window_outline_mm": contour(window, axis, plane),
        "socket_outline_mm": contour(projected, axis, plane),
    })
    return result


def audit_geometry(refs, parts, measured, params, reference):
    """Audit supplied shape copies; useful for both read-back and defect checks."""
    pcb = refs["PiPCB"].BoundBox
    capture = refs["CaptureEnvelope"].BoundBox
    hdmi = refs["CaptureHDMIAperture"].BoundBox
    ch = refs["CH9329Envelope"].BoundBox
    usb = refs["CH9329USBA"].BoundBox
    sd = refs["MicroSD"].BoundBox
    ethernet = refs["PiEthernet"].BoundBox
    constraints = []

    def check(name, actual, expected, basis="user", note="", comparison="equal"):
        passed = actual > expected if comparison == "slightly_greater_than_approximate" else abs(actual - expected) < TOL
        constraints.append({"name": name, "actual_mm": rounded(actual), "expected_mm": expected, "difference_mm": rounded(actual - expected), "basis": basis, "passed": passed, "comparison": comparison, "note": note})

    assembly = measured["pi_capture_assembly"]
    record = measured["usb_video_capture"]
    opening = record["hdmi_input"]
    check("采集卡宽度", capture.XLength, record["body_width"])
    check("采集卡厚度", capture.ZLength, record["body_height"], "user_selected", "按用户指定的 13.35 mm 建模")
    check("采集卡左壳至网口右缘", capture.XMin - ethernet.XMax, record["left_shell_to_pi_ethernet_right_edge"])
    if record.get("left_shell_to_pi_left_pcb_edge_approx") is not None:
        check("采集卡左壳至 Pi 左 PCB 边缘", capture.XMin - pcb.XMin, record["left_shell_to_pi_left_pcb_edge_approx"], "user_approximate", "用户描述为“33 mm 多一些”；仅作近似描述一致性核对，未指定上下测量公差", "slightly_greater_than_approximate")
    check("HDMI 端面与采集卡前缘齐平", capture.YMin - hdmi.YMax, record["hdmi_socket_face_to_body_front_edge"])
    check("采集卡底面高于 Pi PCB 下表面", capture.ZMin - pcb.ZMin, opening["shield_bottom_above_pi_pcb_underside"])
    check("HDMI 开口下缘高于采集卡底面", hdmi.ZMin - capture.ZMin, opening["opening_bottom_above_shield_bottom"])
    check("HDMI 开口上缘低于采集卡顶面", capture.ZMax - hdmi.ZMax, opening["opening_top_below_shield_top"])
    check("Pi 与采集卡总长（含卡）", sd.YMax - capture.YMin, assembly["overall_length"])
    check("MicroSD 超出 PCB 长度", sd.YMax - pcb.YMax, assembly["micro_sd_protrusion_approx"])
    overhang = max(pcb.XMax, capture.XMax) - min(pcb.XMin, capture.XMin) - pcb.XLength
    check("采集卡增加的总宽度", overhang, assembly["additional_width_over_pi_pcb"], note="与官方名义网口边缘、28 mm 采集卡宽度及 15.5 mm 间距联立后存在差异；未给出测量公差，不能视为完全一致")
    for name, obj in (("micro_usb", "PiMicroUSB"), ("hdmi", "PiHDMI"), ("audio", "PiAudio")):
        bb = refs[obj].BoundBox
        check(f"{LABELS[name]} 伸出 PCB 侧边", pcb.XMin - bb.XMin, measured["raspberry_pi"]["left_edge_to_side_ports"][name])
        check(f"{LABELS[name]} 中心距 USB 侧 PCB 边", (bb.YMin + bb.YMax) / 2 - pcb.YMin, reference["side_port_centers_from_usb_pcb_edge"][name], "official_reference")
    check("Pi PCB 长度", pcb.YLength, reference["pcb"]["length"], "official_reference")
    check("Pi PCB 宽度", pcb.XLength, reference["pcb"]["width"], "official_reference")
    check("Pi 网口中心距侧边", (ethernet.XMin + ethernet.XMax) / 2 - pcb.XMin, reference["ethernet"]["center_from_side_port_pcb_edge"], "official_reference")
    check("Pi 网口外壳宽度", ethernet.XLength, reference["ethernet"]["shell_width"], "official_reference")
    check("Pi 网口外壳高度", ethernet.ZLength, reference["ethernet"]["height_above_pcb_top"], "official_reference")
    check("Pi 网口外壳深度", ethernet.YLength, reference["ethernet"]["body_depth"], "official_reference")
    check("Pi 网口前伸量", pcb.YMin - ethernet.YMin, reference["ethernet"]["front_projection"], "official_reference")
    for obj, expected in zip(("PiUSBLeft", "PiUSBRight"), reference["usb_stacks"]["centers_from_side_port_pcb_edge"]):
        bb = refs[obj].BoundBox
        check(f"{obj} 中心距侧边", (bb.XMin + bb.XMax) / 2 - pcb.XMin, expected, "official_reference")
        check(f"{obj} 外壳宽度", bb.XLength, reference["usb_stacks"]["shell_width"], "official_reference")
        check(f"{obj} 外壳高度", bb.ZLength, reference["usb_stacks"]["height_above_pcb_top"], "official_reference")
        check(f"{obj} 外壳深度", bb.YLength, reference["usb_stacks"]["body_depth"], "official_reference")
    ch_record = measured["ch9329_usb_a_assembly"]
    check("CH9329 含 USB-A 总长", max(ch.YMax, usb.YMax) - min(ch.YMin, usb.YMin), ch_record["overall_length"])
    check("CH9329 最大宽度", max(ch.XMax, usb.XMax) - min(ch.XMin, usb.XMin), ch_record["overall_width"])
    check("CH9329 USB-A 壳底高于组件底面", usb.ZMin - ch.ZMin, ch_record["usb_connector"]["shell_bottom_above_assembly_bottom"])
    # These are intentionally envelope/design checks, not a measured 20 mm height.
    check("CH9329 预留高度", ch.ZLength, ch_record["height_upper_bound_exclusive"], "reserved_upper_bound", "实际组件高度仍只知道小于 20 mm；模型保留完整的 20 mm 空间")
    marker = refs["CaptureHDMIAperture"]
    top = [vertex.Point.x for vertex in marker.Vertexes if abs(vertex.Point.z - hdmi.ZMax) < TOL]
    bottom = [vertex.Point.x for vertex in marker.Vertexes if abs(vertex.Point.z - hdmi.ZMin) < TOL]
    orientation = {"wider_at_top": max(top) - min(top) > max(bottom) - min(bottom), "top_width_mm_provisional": round(max(top) - min(top), 6), "bottom_width_mm_provisional": round(max(bottom) - min(bottom), 6)}
    windows = {}
    for name, obj in (("micro_usb", "PiMicroUSB"), ("hdmi", "PiHDMI"), ("audio", "PiAudio")):
        windows[name] = audit_window(name, refs[obj], 0, False, refs[obj].BoundBox.XMin, parts, params["openings"][name])
    for name, obj, face in (("ethernet", "PiEthernet", ethernet.YMin), ("capture_input", "CaptureHDMIAperture", capture.YMin), ("ch9329_usb_a", "CH9329USBAMouth", usb.YMin)):
        windows[name] = audit_window(name, refs[obj], 1, False, face, parts, params["openings"][name])
    windows["micro_sd"] = audit_window("micro_sd", refs["MicroSD"], 1, True, sd.YMax, parts, params["openings"]["micro_sd"])
    usb_window = windows["ch9329_usb_a"]
    if "window_center_in_plane_mm" in usb_window:
        wx, wz = usb_window["window_center_in_plane_mm"]
        ww, wh = usb_window["window_dimensions_mm"]
        usb_window["outer_shell_dimensions_mm_reference"] = [rounded(usb.XLength), rounded(usb.ZLength)]
        overlap = [wx - ww / 2 - usb.XMin, usb.XMax - wx - ww / 2, wz - wh / 2 - usb.ZMin, usb.ZMax - wz - wh / 2]
        usb_window["retaining_bezel_shell_overlap_mm"] = dict(zip(("left", "right", "bottom", "top"), (rounded(value) for value in overlap)))
        usb_window["passed"] = usb_window["passed"] and all(value > TOL for value in overlap)
    user_checks = [item for item in constraints if item["basis"] in ("user", "user_selected", "user_approximate")]
    reference_checks = [item for item in constraints if item["basis"] == "official_reference"]
    conflicts = [item for item in constraints if not item["passed"]]
    return {
        "numeric_comparison_tolerance_mm": TOL,
        "window_alignment_passed": all(item["passed"] for item in windows.values()),
        "user_dimensions_all_match": all(item["passed"] for item in user_checks),
        "official_reference_checks_passed": all(item["passed"] for item in reference_checks),
        "capture_opening_orientation_passed": orientation["wider_at_top"],
        "capture_opening_orientation": orientation,
        "constraints": constraints,
        "discrepancies": conflicts,
        "windows": windows,
        "unverified_physical_dimensions": [
            "Pi 2B 实际板卡版本、侧接口离板高度和插头包胶尺寸；纵向位置采用官方 B+ 共同外形参考。",
            "采集卡 HDMI 开口的水平居中、上下宽度、USB 插头相对壳体的位置及插入深度尚未实测。",
            "采集卡所在 Pi USB 插座按用户指定为下排右侧；未建模的公插头不能用于证明实际插接配合。",
            "CH9329 USB-A 外壳及内口使用 GCT 参考尺寸，水平居中、支承高度和 PCB 厚度尚非实测。",
            "CH9329 实际高度只知道小于 20 mm；20 mm 是预留上界。",
            "0.0001 mm 是数值比较阈值，不代表打印精度或测量公差。",
        ],
        "source": reference["sources"],
    }


def audit_document(model, measured, params, reference):
    doc = App.openDocument(str(Path(model).resolve()))
    try:
        part_names = ("Base", "Lid", "CH9329Clamp", "CaptureHoldDown1", "CaptureHoldDown2")
        parts = {name: doc.getObject(name).Shape.copy() for name in part_names}
        refs = {obj.Name: obj.Shape.copy() for obj in doc.Objects if hasattr(obj, "Shape") and obj.Name not in part_names}
        report = audit_geometry(refs, parts, measured, params, reference)
    finally:
        App.closeDocument(doc.Name)
    report["model_file"] = str(Path(model).resolve())
    report["model_sha256"] = hashlib.sha256(Path(model).read_bytes()).hexdigest()
    report["status"] = "passed" if report["window_alignment_passed"] and report["capture_opening_orientation_passed"] and not report["discrepancies"] else "requires_dimension_review"
    return report


def write_reports(report, output, plot=True):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    (output / "interface-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    lines = [
        "# 接口与用户尺寸校验", "",
        f"模型：`{Path(report['model_file']).name}`；SHA-256：`{report['model_sha256']}`。", "",
        "本报告重新打开导出的 FreeCAD 文件，从硬件实体量尺寸，并用窗口周围材料定位实际壳壁，再提取开口截面。未调用生成器的坐标推导函数。", "",
        f"窗口与端面对齐：{'通过' if report['window_alignment_passed'] else '未通过'}。用户尺寸全部一致：{'是' if report['user_dimensions_all_match'] else '否，见尺寸差异'}。", "",
        "## 窗口与接口端面", "",
        "单位为 mm。中心偏差为两个面内方向，余量依次为左、右、下、上。音频接口按真实圆形截面检查包含关系。", "",
        "| 接口 | 窗口尺寸 | 参考端面尺寸 | 中心偏差 | 边缘余量 | 端面内缩 | 覆盖率 | 通道遮挡 mm³ | 结果 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in report["windows"].values():
        if "window_dimensions_mm" not in item:
            lines.append(f"| {item['name']} | — | — | — | — | — | — | — | {item['reason']} |")
            continue
        fmt = lambda values: " / ".join(f"{value:g}" for value in values)
        lines.append(f"| {item['name']} | {fmt(item['window_dimensions_mm'])} | {fmt(item['socket_profile_bounds_mm'])} | {fmt(item['center_offset_mm'])} | {fmt(item['edge_clearances_mm'].values())} | {item['face_recess_mm']:g} | {item['profile_coverage_percent']:g}% | {item['blocked_approach_mm3']:g} | {'通过' if item['passed'] else '未通过'} |")
    lines += ["", "## 尺寸核对", "", "| 项目 | 用户值或参考值 | 保存模型实测 | 差值 | 依据 | 结果 |", "| --- | --- | --- | --- | --- | --- |"]
    basis = {"user": "用户尺寸", "user_selected": "用户指定建模值", "user_approximate": "用户近似描述", "official_reference": "官方名义参考", "reserved_upper_bound": "预留上界"}
    for item in report["constraints"]:
        expected = f"略大于 {item['expected_mm']:g}" if item["comparison"] == "slightly_greater_than_approximate" else f"{item['expected_mm']:g}"
        lines.append(f"| {item['name']} | {expected} | {item['actual_mm']:g} | {item['difference_mm']:g} | {basis[item['basis']]} | {'通过' if item['passed'] else '待核实'} |")
    lines += ["", "## 尺寸差异", ""]
    for item in report["discrepancies"]:
        lines.append(f"- {item['name']}：记录 {item['expected_mm']:g}，模型 {item['actual_mm']:g}，差 {item['difference_mm']:g}。{item['note']}")
    if not report["discrepancies"]:
        lines.append("未发现数值差异。")
    lines += ["", "## 实物配合的验证范围", ""]
    lines += [f"- {note}" for note in report["unverified_physical_dimensions"]]
    lines += ["", "参考：[官方机械 DXF](" + report["source"]["dxf"] + ")、[官方机械 PDF](" + report["source"]["pdf"] + ")。", ""]
    (output / "interface-audit.md").write_text("\n".join(lines))
    if plot:
        plot_report(report, output)


def plot_report(report, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon

    fig, axes = plt.subplots(2, 2, figsize=(13, 9), layout="constrained", facecolor="#fafbfc")
    groups = (("Pi side ports", ("audio", "hdmi", "micro_usb")), ("Pi Ethernet", ("ethernet",)), ("Capture HDMI", ("capture_input",)), ("CH9329 USB-A", ("ch9329_usb_a",)))
    for ax, (title, names) in zip(axes.flat, groups):
        for name in names:
            item = report["windows"][name]
            if "window_outline_mm" not in item:
                continue
            for key, color, label in (("window_outline_mm", "#e8a766", "Case window"), ("socket_outline_mm", "#326d9f", "Socket profile")):
                points = item[key]
                ax.add_patch(Polygon(points, closed=True, facecolor=color, edgecolor=color, alpha=0.45, label=label if name == names[0] else None))
                ax.update_datalim(points)
            center = item["socket_center_in_plane_mm"]
            ax.plot(*center, "+", color="#253d52", markersize=8)
            if len(names) > 1:
                ax.annotate(name.replace("_", "-"), center, xytext=(0, 20), textcoords="offset points", ha="center", fontsize=8)
        ax.autoscale_view()
        ax.margins(0.12)
        ax.set_aspect("equal", adjustable="datalim")
        ax.set_title(title)
        ax.set_xlabel("Y (mm)" if len(names) > 1 else "X (mm)")
        ax.set_ylabel("Z (mm)")
        ax.grid(alpha=0.2)
        ax.legend(loc="best", fontsize=8)
    fig.suptitle("Saved CAD: actual case windows overlaid with connector profiles\nCapture thickness 13.35 mm; geometry audit only", fontsize=14)
    fig.savefig(output / "interface-alignment.png", dpi=170)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=ROOT / "exports/pi-kvm-enclosure.FCStd")
    parser.add_argument("--parameters", type=Path, default=ROOT / "cad/enclosure_parameters.json")
    parser.add_argument("--output", type=Path, default=ROOT / "exports")
    parser.add_argument("--no-plot", action="store_true")
    parser.add_argument("--strict", action="store_true", help="Exit nonzero for an alignment failure or dimensional discrepancy")
    args = parser.parse_args()
    measured = json.loads((ROOT / "hardware/measurements.json").read_text())
    params = json.loads(args.parameters.read_text())
    reference = json.loads((ROOT / "hardware/pi_mechanical_reference.json").read_text())
    report = audit_document(args.model, measured, params, reference)
    write_reports(report, args.output, not args.no_plot)
    print(json.dumps({key: report[key] for key in ("status", "window_alignment_passed", "user_dimensions_all_match", "discrepancies")}, ensure_ascii=False, indent=2))
    if args.strict and report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
