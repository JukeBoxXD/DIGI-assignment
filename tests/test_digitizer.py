import csv
import hashlib
import io
from pathlib import Path
import unittest

from PIL import Image
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from DIGI import (
    build_csv_text,
    build_digitized_rows,
    build_excel_bytes,
    column_name_error,
    graph_to_pixel,
    image_markers,
    line_color,
    pixel_to_graph,
    points_from_editor_rows,
)


class PixelToGraphTests(unittest.TestCase):
    def setUp(self):
        self.calibration = {
            "origin": (0.25, 0.75),
            "origin_x": 2000,
            "origin_y": 10,
            "x_reference": (0.75, 0.75),
            "x_value": 3000,
            "y_reference": (0.25, 0.25),
            "y_value": 20,
        }

    def test_origin_and_axis_reference_points_map_to_absolute_coordinates(self):
        self.assertEqual(
            pixel_to_graph(0.25, 0.75, self.calibration),
            (2000, 10),
        )
        self.assertAlmostEqual(
            pixel_to_graph(0.75, 0.75, self.calibration)[0],
            3000,
        )
        self.assertAlmostEqual(
            pixel_to_graph(0.25, 0.25, self.calibration)[1],
            20,
        )

    def test_non_axis_aligned_references_map_a_general_point(self):
        calibration = {
            "origin": (0.2, 0.7),
            "origin_x": 3,
            "origin_y": -2,
            "x_reference": (0.7, 0.8),
            "x_value": 13,
            "y_reference": (0.3, 0.2),
            "y_value": 18,
        }
        x_fraction = 0.2 + (6 - 3) / 10 * 0.5 + (2 + 2) / 20 * 0.1
        y_fraction = 0.7 + (6 - 3) / 10 * 0.1 + (2 + 2) / 20 * -0.5

        x_value, y_value = pixel_to_graph(
            x_fraction,
            y_fraction,
            calibration,
        )

        self.assertAlmostEqual(x_value, 6)
        self.assertAlmostEqual(y_value, 2)
        pixel = graph_to_pixel(x_value, y_value, calibration)
        self.assertAlmostEqual(pixel[0], x_fraction)
        self.assertAlmostEqual(pixel[1], y_fraction)

    def test_collinear_calibration_points_are_rejected(self):
        with self.assertRaises(ValueError):
            pixel_to_graph(
                0.5,
                0.5,
                {
                    "origin": (0, 0),
                    "origin_x": 0,
                    "origin_y": 0,
                    "x_reference": (0.5, 0.5),
                    "x_value": 10,
                    "y_reference": (1, 1),
                    "y_value": 20,
                },
            )

    def test_reference_coordinate_equal_to_origin_is_rejected(self):
        with self.assertRaises(ValueError):
            pixel_to_graph(
                0.5,
                0.5,
                {
                    **self.calibration,
                    "x_value": self.calibration["origin_x"],
                },
            )

    def test_logarithmic_axes_interpolate_in_log_space_independently(self):
        x_log_calibration = {
            **self.calibration,
            "origin_x": 1,
            "x_value": 100,
            "x_scale": "Logarithmic",
        }
        x_value, _ = pixel_to_graph(0.5, 0.5, x_log_calibration)
        self.assertAlmostEqual(x_value, 10)

        y_log_calibration = {
            **self.calibration,
            "origin_y": 1,
            "y_value": 100,
            "y_scale": "Logarithmic",
        }
        _, y_value = pixel_to_graph(0.5, 0.5, y_log_calibration)
        self.assertAlmostEqual(y_value, 10)
        log_log_calibration = {
            **x_log_calibration,
            "y_scale": "Logarithmic",
            "origin_y": 1,
            "y_value": 100,
        }
        pixel = graph_to_pixel(10, 10, log_log_calibration)
        self.assertAlmostEqual(pixel[0], 0.5)
        self.assertAlmostEqual(pixel[1], 0.5)

    def test_table_values_convert_to_points_and_require_complete_pairs(self):
        lines = [
            {
                "name": "Curve A",
                "x_column": "X",
                "y_column": "Y",
                "points": [],
            }
        ]
        points = points_from_editor_rows(
            [{"Point": 1, "X": 2500, "Y": 15}],
            lines,
            self.calibration,
        )
        x_value, y_value = pixel_to_graph(*points[0][0], self.calibration)
        self.assertAlmostEqual(x_value, 2500)
        self.assertAlmostEqual(y_value, 15)

        with self.assertRaisesRegex(ValueError, "both X and Y"):
            points_from_editor_rows(
                [{"Point": 1, "X": 2500, "Y": None}],
                lines,
                self.calibration,
            )

    def test_logarithmic_calibration_rejects_nonpositive_values(self):
        with self.assertRaisesRegex(ValueError, "positive"):
            pixel_to_graph(
                0.5,
                0.5,
                {**self.calibration, "origin_x": 0, "x_scale": "Logarithmic"},
            )

    def test_csv_uses_dataset_and_axis_header_rows_and_graph_coordinates(self):
        lines = [
            {
                "name": "First dataset",
                "x_column": "Time",
                "y_column": "Temperature",
                "points": [(0.25, 0.75), (0.75, 0.75)],
            },
            {
                "name": "Second dataset",
                "x_column": "Distance",
                "y_column": "Pressure",
                "points": [(0.4, 0.5)],
            },
        ]

        rows = list(csv.reader(io.StringIO(build_csv_text(lines, self.calibration))))

        self.assertEqual(
            rows,
            [
                ["First dataset", "", "Second dataset", ""],
                ["Time", "Temperature", "Distance", "Pressure"],
                ["2000.0", "10.0", "2300.0", "15.0"],
                ["3000.0", "10.0", "", ""],
            ],
        )

    def test_dataset_colors_do_not_repeat_for_initial_datasets(self):
        colors = [line_color(index) for index in range(12)]
        self.assertEqual(len(colors), len(set(colors)))

    def test_digitized_table_keeps_independent_x_values_and_point_counts(self):
        line_series = [
            {
                "name": "Line 1",
                "x_column": "Time",
                "y_column": "Value",
                "points": [(0.25, 0.75), (0.75, 0.75)],
            },
            {
                "name": "Line 2",
                "x_column": "Line 2 X",
                "y_column": "Line 2 Y",
                "points": [(0.4, 0.5)],
            },
        ]

        rows, fieldnames = build_digitized_rows(
            line_series,
            self.calibration,
        )

        self.assertEqual(
            fieldnames,
            ["Point", "Time", "Value", "Line 2 X", "Line 2 Y"],
        )
        self.assertEqual(rows[0]["Time"], 2000)
        self.assertEqual(rows[0]["Line 2 X"], 2300)
        self.assertEqual(rows[0]["Line 2 Y"], 15)
        self.assertEqual(rows[1]["Time"], 3000)
        self.assertIsNone(rows[1]["Line 2 X"])
        self.assertIsNone(rows[1]["Line 2 Y"])

    def test_column_names_must_be_nonempty_unique_and_not_reserved(self):
        line_series = [
            {
                "name": "Line 1",
                "x_column": "Time",
                "y_column": "Value",
                "points": [],
            }
        ]
        self.assertIsNone(column_name_error(line_series))

        line_series[0]["y_column"] = "Time"
        self.assertEqual(column_name_error(line_series), "Column names must be unique.")
        line_series[0]["y_column"] = "Point"
        self.assertEqual(
            column_name_error(line_series),
            "'Point' is reserved for the point number column.",
        )
        line_series[0]["y_column"] = " "
        self.assertEqual(column_name_error(line_series), "Column names cannot be empty.")

    def test_excel_export_includes_renamed_headers_and_values(self):
        line_series = [
            {
                "name": "Line 1",
                "x_column": "Time (s)",
                "y_column": "Signal A",
                "points": [(0.25, 0.75)],
            },
            {
                "name": "Line 2",
                "x_column": "Time B",
                "y_column": "Signal B",
                "points": [(0.4, 0.5)],
            },
        ]
        rows, fieldnames = build_digitized_rows(
            line_series,
            self.calibration,
        )

        workbook = load_workbook(io.BytesIO(build_excel_bytes(rows, fieldnames)))
        worksheet = workbook["Digitized points"]

        self.assertEqual(
            [cell.value for cell in worksheet[1]],
            ["Point", "Time (s)", "Signal A", "Time B", "Signal B"],
        )
        self.assertEqual(
            [cell.value for cell in worksheet[2]],
            [1, 2000, 10, 2300, 15],
        )


class CalibrationFlowTests(unittest.TestCase):
    def test_nonzero_origin_survives_three_point_calibration(self):
        image_buffer = io.BytesIO()
        Image.new("RGB", (100, 100), "white").save(image_buffer, format="PNG")
        image_bytes = image_buffer.getvalue()
        component_key = (
            "graph-image-" + hashlib.sha256(image_bytes).hexdigest()
        )
        app = AppTest.from_file(
            str(Path(__file__).resolve().parents[1] / "DIGI.py")
        )
        app.run(timeout=10)
        app.file_uploader[0].set_value(
            ("graph.png", image_bytes, "image/png")
        )
        app.run(timeout=10)

        def press(label):
            next(button for button in app.button if button.label == label).click()
            app.run(timeout=10)

        def click(x, y, timestamp):
            app.session_state[component_key] = {
                "x": x,
                "y": y,
                "width": 100,
                "height": 100,
                "unix_time": timestamp,
            }
            app.run(timeout=10)

        press("Calibrate axes")
        calibration_revision = app.session_state["digitized_editor_version"]
        click(25, 75, 1)
        self.assertGreater(
            app.session_state["digitized_editor_version"],
            calibration_revision,
        )
        self.assertEqual(
            image_markers(
                app.session_state["calibration_points"],
                app.session_state["line_series"],
            )[0]["position"],
            (0.25, 0.75),
        )
        app.number_input(key="origin_x_input").set_value(2000)
        app.run(timeout=10)
        app.number_input(key="origin_y_input").set_value(10)
        app.run(timeout=10)
        press("Set origin coordinates")
        calibration_revision = app.session_state["digitized_editor_version"]
        click(75, 75, 2)
        self.assertGreater(
            app.session_state["digitized_editor_version"],
            calibration_revision,
        )
        app.number_input(key="x_reference_input").set_value(3000)
        app.run(timeout=10)
        press("Set X reference value")
        calibration_revision = app.session_state["digitized_editor_version"]
        click(25, 25, 3)
        self.assertGreater(
            app.session_state["digitized_editor_version"],
            calibration_revision,
        )
        app.number_input(key="y_reference_input").set_value(20)
        app.run(timeout=10)
        press("Set Y reference value")
        click(25, 75, 4)

        calibration = app.session_state["calibration"]
        self.assertEqual((calibration["origin_x"], calibration["origin_y"]), (2000, 10))
        self.assertEqual(
            pixel_to_graph(*app.session_state["points"][0], calibration),
            (2000, 10),
        )
        editor_key = (
            f"digitized_data_editor_{app.session_state['digitized_editor_version']}"
        )
        app.session_state[editor_key] = {
            "edited_rows": {0: {"X": 2500, "Y": 15}},
            "added_rows": [{"Point": None, "X": 3000, "Y": 20}],
            "deleted_rows": [],
        }
        app.run(timeout=10)
        self.assertEqual(len(app.session_state["line_series"][0]["points"]), 2)
        self.assertEqual(
            pixel_to_graph(
                *app.session_state["line_series"][0]["points"][0],
                calibration,
            ),
            (2500, 15),
        )
        self.assertEqual(
            pixel_to_graph(
                *app.session_state["line_series"][0]["points"][1],
                calibration,
            ),
            (3000, 20),
        )

        press("Add dataset")
        self.assertEqual(app.session_state["line_series"][1]["x_column"], "Line 2 X")
        self.assertEqual(app.session_state["line_series"][1]["y_column"], "Line 2 Y")
        app.text_input(key="line_x_column_1").set_value("")
        app.run(timeout=10)
        app.text_input(key="line_y_column_1").set_value("")
        app.run(timeout=10)
        self.assertEqual(app.text_input(key="line_x_column_1").value, "Line 2 X")
        self.assertEqual(app.text_input(key="line_y_column_1").value, "Line 2 Y")
        app.selectbox(key="active_line_index").set_value(0)
        app.run(timeout=10)
        app.selectbox(key="active_line_index").set_value(1)
        app.run(timeout=10)
        self.assertEqual(app.text_input(key="line_x_column_1").value, "Line 2 X")
        self.assertEqual(app.text_input(key="line_y_column_1").value, "Line 2 Y")
        app.text_input(key="line_x_column_1").set_value("Alternate X")
        app.run(timeout=10)
        app.text_input(key="line_y_column_1").set_value("Alternate Y")
        app.run(timeout=10)
        app.text_input(key="line_name_1").set_value("Control group")
        app.run(timeout=10)
        click(40, 50, 5)

        self.assertEqual(app.session_state["line_series"][1]["name"], "Control group")
        self.assertEqual(
            app.session_state["line_series"][1]["x_column"],
            "Alternate X",
        )
        self.assertEqual(
            app.session_state["line_series"][1]["y_column"],
            "Alternate Y",
        )
        self.assertEqual(
            app.session_state["line_series"][1]["points"],
            [(0.4, 0.5)],
        )
        press("Undo last point")
        self.assertEqual(app.session_state["line_series"][1]["points"], [])
        press("Delete dataset")
        self.assertEqual(len(app.session_state["line_series"]), 1)


if __name__ == "__main__":
    unittest.main()
