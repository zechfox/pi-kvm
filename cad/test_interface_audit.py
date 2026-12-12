"""Fault-injection tests for saved-CAD interface validation.

Run after building: python3 -m unittest discover -s cad -p 'test_*.py'
"""

import json
import unittest

from interface_audit import App, Part, ROOT, audit_document, audit_geometry, audit_window


class InterfaceAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.measured = json.loads((ROOT / "hardware/measurements.json").read_text())
        cls.params = json.loads((ROOT / "cad/enclosure_parameters.json").read_text())
        cls.reference = json.loads((ROOT / "hardware/pi_mechanical_reference.json").read_text())
        cls.model = ROOT / "exports/pi-kvm-enclosure.FCStd"
        doc = App.openDocument(str(cls.model))
        try:
            names = ("Base", "Lid", "CH9329Clamp", "CaptureHoldDown1", "CaptureHoldDown2")
            cls.parts = {name: doc.getObject(name).Shape.copy() for name in names}
            cls.refs = {obj.Name: obj.Shape.copy() for obj in doc.Objects if hasattr(obj, "Shape") and obj.Name not in names}
        finally:
            App.closeDocument(doc.Name)

    def test_saved_model_aligns_but_reports_width_discrepancy(self):
        report = audit_document(self.model, self.measured, self.params, self.reference)
        self.assertTrue(report["window_alignment_passed"])
        self.assertTrue(report["official_reference_checks_passed"])
        self.assertTrue(report["capture_opening_orientation_passed"])
        self.assertFalse(report["user_dimensions_all_match"])
        self.assertEqual([item["name"] for item in report["discrepancies"]], ["采集卡增加的总宽度"])
        self.assertEqual(report["discrepancies"][0]["difference_mm"], -0.495)

    def test_shifted_socket_is_detected_for_each_main_window(self):
        for name, obj, axis in (("micro_usb", "PiMicroUSB", 0), ("hdmi", "PiHDMI", 0), ("audio", "PiAudio", 0), ("ethernet", "PiEthernet", 1), ("capture_input", "CaptureHDMIAperture", 1), ("ch9329_usb_a", "CH9329USBAMouth", 1)):
            with self.subTest(name=name):
                shape = self.refs[obj].copy()
                face = shape.BoundBox.XMin if axis == 0 else shape.BoundBox.YMin
                if name == "capture_input":
                    face = self.refs["CaptureEnvelope"].BoundBox.YMin
                elif name == "ch9329_usb_a":
                    face = self.refs["CH9329USBA"].BoundBox.YMin
                # Keep the connector inside its opening, but shift its center.
                # An intersection-only check would incorrectly accept this.
                shape.translate(App.Vector(0, 0, 0.2))
                result = audit_window(name, shape, axis, False, face, self.parts, self.params["openings"][name])
                self.assertFalse(result["passed"])
                self.assertEqual(result["center_offset_mm"][1], -0.2)

    def test_material_in_inner_plug_path_is_detected(self):
        shape = self.refs["PiHDMI"]
        bb = shape.BoundBox
        # Add an obstacle behind the window, leaving its exterior outline clear.
        obstruction = Part.makeBox(0.25, 0.5, 0.5, App.Vector(1.3, (bb.YMin + bb.YMax) / 2, (bb.ZMin + bb.ZMax) / 2))
        parts = dict(self.parts)
        parts["Base"] = self.parts["Base"].fuse(obstruction)
        result = audit_window("hdmi", shape, 0, False, bb.XMin, parts, self.params["openings"]["hdmi"])
        self.assertFalse(result["passed"])
        self.assertGreater(result["blocked_approach_mm3"], 0)
        self.assertEqual(result["center_offset_mm"], [0, 0])

    def test_inverted_hdmi_trapezoid_is_detected(self):
        refs = dict(self.refs)
        shape = refs["CaptureHDMIAperture"].copy()
        bb = shape.BoundBox
        center = App.Vector((bb.XMin + bb.XMax) / 2, (bb.YMin + bb.YMax) / 2, (bb.ZMin + bb.ZMax) / 2)
        shape.rotate(center, App.Vector(0, 1, 0), 180)
        refs["CaptureHDMIAperture"] = shape
        report = audit_geometry(refs, self.parts, self.measured, self.params, self.reference)
        self.assertFalse(report["capture_opening_orientation_passed"])
        self.assertTrue(report["windows"]["capture_input"]["passed"])


if __name__ == "__main__":
    unittest.main()
