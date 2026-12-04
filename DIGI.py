import base64
import csv
import colorsys
import hashlib
import io
from math import isclose, isfinite, log10
from pathlib import Path
from typing import Literal, TypedDict

from openpyxl import Workbook
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageOps


_interactive_image = components.declare_component(
    "digitizer_image",
    path=str(Path(__file__).parent / "components" / "digitizer_image" / "frontend"),
)


class Calibration(TypedDict):
    origin: tuple[float, float]
    origin_x: float
    origin_y: float
    x_scale: str
    x_reference: tuple[float, float]
    x_value: float
    y_scale: str
    y_reference: tuple[float, float]
    y_value: float


class DigitizedLine(TypedDict):
    name: str
    x_column: str
    y_column: str
    points: list[tuple[float, float]]


def line_color(line_index: int) -> str:
    hue = (line_index * 0.618033988749895) % 1
    red, green, blue = colorsys.hsv_to_rgb(hue, 0.78, 0.86)
    return f"#{round(red * 255):02x}{round(green * 255):02x}{round(blue * 255):02x}"


def transform_axis_value(value: float, scale: str) -> float:
    if scale == "Logarithmic":
        if value <= 0:
            raise ValueError("Logarithmic axes require positive coordinates.")
        return log10(value)
    return value


def inverse_axis_value(value: float, scale: str) -> float:
    return 10**value if scale == "Logarithmic" else value


def display_image(
    image_source: str,
    key: str,
    calibration: Calibration | None,
    markers: list[dict[str, object]],
    overlay_revision: int,
    active_marker: dict[str, object] | None,
) -> dict | None:
    return _interactive_image(
        src=image_source,
        key=key,
        calibration=calibration,
        markers=markers,
        overlay_revision=overlay_revision,
        active_marker=active_marker,
        default=None,
    )


def image_data_url(image_bytes: bytes) -> str:
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert(
        "RGB"
    )
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return (
        "data:image/png;base64,"
        + base64.b64encode(buffer.getvalue()).decode("ascii")
    )


def image_markers(
    calibration_points: dict[str, tuple[float, float]],
    line_series: list[DigitizedLine],
) -> list[dict[str, object]]:
    markers = [
        {
            "position": calibration_points[key],
            "color": color,
            "label": label,
        }
        for key, label, color in (
            ("origin", "Origin", "red"),
            ("x_reference", "X ref", "green"),
            ("y_reference", "Y ref", "orange"),
        )
        if key in calibration_points
    ]
    for line_index, line in enumerate(line_series):
        color = line_color(line_index)
        markers.extend(
            {
                "position": point,
                "color": color,
                "label": str(point_index),
            }
            for point_index, point in enumerate(line["points"], start=1)
        )
    return markers


def pixel_to_graph(
    x_fraction: float,
    y_fraction: float,
    calibration: Calibration,
) -> tuple[float, float]:
    x_scale = calibration.get("x_scale", "Linear")
    y_scale = calibration.get("y_scale", "Linear")
    origin_x_value = transform_axis_value(calibration["origin_x"], x_scale)
    origin_y_value = transform_axis_value(calibration["origin_y"], y_scale)
    x_reference_value = transform_axis_value(calibration["x_value"], x_scale)
    y_reference_value = transform_axis_value(calibration["y_value"], y_scale)
    x_span = x_reference_value - origin_x_value
    y_span = y_reference_value - origin_y_value
    if x_span == 0 or y_span == 0:
        raise ValueError("Reference coordinates must differ from the origin.")

    origin_x, origin_y = calibration["origin"]
    x_reference_x, x_reference_y = calibration["x_reference"]
    y_reference_x, y_reference_y = calibration["y_reference"]
    pixel_determinant = (
        (x_reference_x - origin_x) * (y_reference_y - origin_y)
        - (y_reference_x - origin_x) * (x_reference_y - origin_y)
    )
    if isclose(pixel_determinant, 0.0, abs_tol=1e-12):
        raise ValueError("Calibration points must not be collinear.")

    x_axis = (
        (x_reference_x - origin_x) / x_span,
        (x_reference_y - origin_y) / x_span,
    )
    y_axis = (
        (y_reference_x - origin_x) / y_span,
        (y_reference_y - origin_y) / y_span,
    )
    determinant = x_axis[0] * y_axis[1] - y_axis[0] * x_axis[1]
    if determinant == 0 or not isfinite(determinant):
        raise ValueError("Calibration points cannot be mapped reliably.")

    x_delta = x_fraction - origin_x
    y_delta = y_fraction - origin_y
    x_value = origin_x_value + (
        x_delta * y_axis[1] - y_delta * y_axis[0]
    ) / determinant
    y_value = origin_y_value + (
        x_axis[0] * y_delta - x_axis[1] * x_delta
    ) / determinant
    return (
        inverse_axis_value(x_value, x_scale),
        inverse_axis_value(y_value, y_scale),
    )


def graph_to_pixel(
    x_value: float,
    y_value: float,
    calibration: Calibration,
) -> tuple[float, float]:
    if not isfinite(x_value) or not isfinite(y_value):
        raise ValueError("Coordinates must be finite numbers.")

    x_scale = calibration.get("x_scale", "Linear")
    y_scale = calibration.get("y_scale", "Linear")
    origin_x_value = transform_axis_value(calibration["origin_x"], x_scale)
    origin_y_value = transform_axis_value(calibration["origin_y"], y_scale)
    x_value = transform_axis_value(x_value, x_scale)
    y_value = transform_axis_value(y_value, y_scale)
    x_span = (
        transform_axis_value(calibration["x_value"], x_scale) - origin_x_value
    )
    y_span = (
        transform_axis_value(calibration["y_value"], y_scale) - origin_y_value
    )
    if x_span == 0 or y_span == 0:
        raise ValueError("Reference coordinates must differ from the origin.")

    origin_x, origin_y = calibration["origin"]
    x_reference_x, x_reference_y = calibration["x_reference"]
    y_reference_x, y_reference_y = calibration["y_reference"]
    x_fraction = (
        origin_x
        + (x_value - origin_x_value)
        * (x_reference_x - origin_x)
        / x_span
        + (y_value - origin_y_value)
        * (y_reference_x - origin_x)
        / y_span
    )
    y_fraction = (
        origin_y
        + (x_value - origin_x_value)
        * (x_reference_y - origin_y)
        / x_span
        + (y_value - origin_y_value)
        * (y_reference_y - origin_y)
        / y_span
    )
    if not 0 <= x_fraction <= 1 or not 0 <= y_fraction <= 1:
        raise ValueError("These coordinates map outside the uploaded image.")
    return x_fraction, y_fraction


def points_from_editor_rows(
    rows: list[dict[str, object]],
    line_series: list[DigitizedLine],
    calibration: Calibration,
) -> list[list[tuple[float, float]]]:
    points_by_line: list[list[tuple[float, float]]] = [
        [] for _ in line_series
    ]
    for row in rows:
        for line_index, line in enumerate(line_series):
            x_value = row.get(line["x_column"])
            y_value = row.get(line["y_column"])
            x_empty = x_value is None or x_value == ""
            y_empty = y_value is None or y_value == ""
            if x_empty and y_empty:
                continue
            if x_empty or y_empty:
                raise ValueError(
                    f"{line['name']}: enter both X and Y values for each point."
                )
            try:
                x_number = float(x_value)
                y_number = float(y_value)
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"{line['name']}: X and Y values must be numbers."
                ) from error
            points_by_line[line_index].append(
                graph_to_pixel(x_number, y_number, calibration)
            )
    return points_by_line


def build_digitized_rows(
    line_series: list[DigitizedLine],
    calibration: Calibration,
) -> tuple[list[dict[str, float | int | None]], list[str]]:
    if not line_series or not any(line["points"] for line in line_series):
        return [], []

    fieldnames = ["Point"]
    for line in line_series:
        fieldnames.extend((line["x_column"], line["y_column"]))

    rows: list[dict[str, float | int | None]] = []
    point_count = max(len(line["points"]) for line in line_series)
    for index in range(point_count):
        row: dict[str, float | int | None] = {"Point": index + 1}
        for line in line_series:
            if index < len(line["points"]):
                x_value, y_value = pixel_to_graph(
                    *line["points"][index],
                    calibration,
                )
                row[line["x_column"]] = x_value
                row[line["y_column"]] = y_value
            else:
                row[line["x_column"]] = None
                row[line["y_column"]] = None
        rows.append(row)

    return rows, fieldnames


def column_name_error(line_series: list[DigitizedLine]) -> str | None:
    column_names = ["Point"] + [
        column_name.strip()
        for line in line_series
        for column_name in (line["x_column"], line["y_column"])
    ]
    if any(not name for name in column_names[1:]):
        return "Column names cannot be empty."
    if "Point" in column_names[1:]:
        return "'Point' is reserved for the point number column."
    if len(column_names) != len(set(column_names)):
        return "Column names must be unique."
    return None


def build_excel_bytes(
    rows: list[dict[str, float | int | None]],
    fieldnames: list[str],
) -> bytes:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Digitized points"
    worksheet.append(fieldnames)
    for row in rows:
        worksheet.append([row[fieldname] for fieldname in fieldnames])

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def build_csv_text(
    line_series: list[DigitizedLine],
    calibration: Calibration,
) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(
        [column for line in line_series for column in (line["name"], "")]
    )
    writer.writerow(
        [column for line in line_series for column in (line["x_column"], line["y_column"])]
    )
    point_count = max((len(line["points"]) for line in line_series), default=0)
    for point_index in range(point_count):
        row: list[float | str] = []
        for line in line_series:
            if point_index < len(line["points"]):
                row.extend(
                    pixel_to_graph(*line["points"][point_index], calibration)
                )
            else:
                row.extend(("", ""))
        writer.writerow(row)
    return buffer.getvalue()


def reset_digitized_lines() -> None:
    for key in list(st.session_state.keys()):
        if key.startswith(
            ("line_name_", "line_x_column_", "line_y_column_")
        ):
            del st.session_state[key]
    st.session_state.line_series = [
        {
            "name": "Line 1",
            "x_column": "X",
            "y_column": "Y",
            "points": [],
        }
    ]
    st.session_state["line_name_0"] = "Line 1"
    st.session_state["line_x_column_0"] = "X"
    st.session_state["line_y_column_0"] = "Y"
    st.session_state.points = st.session_state.line_series[0]["points"]
    st.session_state.active_line_index = 0
    st.session_state.digitized_editor_version = (
        st.session_state.get("digitized_editor_version", 0) + 1
    )


def update_column_name(
    line_index: int,
    column: Literal["x_column", "y_column"],
) -> None:
    line = st.session_state.line_series[line_index]
    key = f"line_{column}_{line_index}"
    column_name = st.session_state[key].strip()
    if column_name:
        if line[column] != column_name:
            line[column] = column_name
            st.session_state.digitized_editor_version += 1
        st.session_state[key] = column_name
    else:
        st.session_state[key] = line[column]


def update_line_name(line_index: int) -> None:
    line = st.session_state.line_series[line_index]
    key = f"line_name_{line_index}"
    name = st.session_state[key].strip()
    if name:
        line["name"] = name
        st.session_state[key] = name
    else:
        st.session_state[key] = line["name"]


def delete_active_line() -> None:
    line_series = st.session_state.line_series
    active_line_index = st.session_state.active_line_index
    line_series.pop(active_line_index)
    for key in list(st.session_state.keys()):
        if key.startswith(("line_name_", "line_x_column_", "line_y_column_")):
            del st.session_state[key]
    st.session_state.points = line_series[0]["points"]
    st.session_state.active_line_index = min(
        active_line_index, len(line_series) - 1
    )
    st.session_state.digitized_editor_version += 1


def main() -> None:
    st.set_page_config(page_title="Graph Digitizer", layout="wide")
    st.title("Graph Digitizer")

    st.markdown(
        """
        <style>
        [data-testid="stFileUploaderDropzone"] {
            min-height: 220px;
            flex-direction: column;
            align-items: center;
            justify-content: center;
        }
        [data-testid="stFileUploaderDropzoneInstructions"] {
            flex: 0 1 auto;
            justify-content: center;
            text-align: center;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    uploaded_image = st.file_uploader(
        "Upload your graph image",
        type=["png", "jpg", "jpeg", "gif", "bmp", "tif", "tiff", "webp"],
    )
    if uploaded_image is None:
        st.info("Upload an image to calibrate its axes and digitize points.")
        return

    image_bytes = uploaded_image.getvalue()
    image_id = hashlib.sha256(image_bytes).hexdigest()

    if (
        st.session_state.get("image_id") != image_id
        or "calibration" not in st.session_state
        or "origin_x_value" not in st.session_state
        or "origin_x_input" not in st.session_state
        or "image_source" not in st.session_state
    ):
        st.session_state.image_id = image_id
        st.session_state.calibration = None
        st.session_state.calibration_points = {}
        st.session_state.calibration_stage = None
        reset_digitized_lines()
        st.session_state.last_click_time = None
        st.session_state.origin_x_value = 0.0
        st.session_state.origin_y_value = 0.0
        st.session_state.x_reference_value = 1.0
        st.session_state.y_reference_value = 1.0
        st.session_state.origin_x_input = 0.0
        st.session_state.origin_y_input = 0.0
        st.session_state.x_reference_input = 1.0
        st.session_state.y_reference_input = 1.0
        st.session_state.axis_x_scale = "Linear"
        st.session_state.axis_y_scale = "Linear"
        st.session_state.image_source = image_data_url(image_bytes)

    image_source = st.session_state.image_source

    if "digitized_editor_version" not in st.session_state:
        st.session_state.digitized_editor_version = 0

    if "line_series" not in st.session_state:
        existing_points = st.session_state.get("points", [])
        st.session_state.line_series = [
            {
                "name": "Line 1",
                "x_column": "X",
                "y_column": "Y",
                "points": existing_points,
            }
        ]
        st.session_state.active_line_index = 0
    elif "active_line_index" not in st.session_state:
        st.session_state.active_line_index = 0

    for line_index, line in enumerate(st.session_state.line_series):
        line.setdefault("x_column", "X" if line_index == 0 else f"{line['name']} X")
        line.setdefault("y_column", "Y" if line_index == 0 else f"{line['name']} Y")
        name_key = f"line_name_{line_index}"
        x_key = f"line_x_column_{line_index}"
        y_key = f"line_y_column_{line_index}"
        if name_key not in st.session_state:
            st.session_state[name_key] = line["name"]
        if x_key not in st.session_state:
            st.session_state[x_key] = line["x_column"]
        if y_key not in st.session_state:
            st.session_state[y_key] = line["y_column"]

    st.sidebar.header("Graph calibration")
    st.sidebar.selectbox(
        "X-axis scale",
        options=["Linear", "Logarithmic"],
        key="axis_x_scale",
        disabled=(
            st.session_state.calibration is not None
            or st.session_state.calibration_stage is not None
        ),
    )
    st.sidebar.selectbox(
        "Y-axis scale",
        options=["Linear", "Logarithmic"],
        key="axis_y_scale",
        disabled=(
            st.session_state.calibration is not None
            or st.session_state.calibration_stage is not None
        ),
    )
    st.sidebar.caption(
        "Choose each axis independently for linear, semi-log, or log-log plots."
    )

    if st.sidebar.button("Calibrate axes"):
        st.session_state.calibration = None
        st.session_state.calibration_points = {}
        st.session_state.calibration_stage = "origin"
        reset_digitized_lines()
        st.session_state.origin_x_value = 0.0
        st.session_state.origin_y_value = 0.0
        st.session_state.x_reference_value = 1.0
        st.session_state.y_reference_value = 1.0
        st.session_state.origin_x_input = 0.0
        st.session_state.origin_y_input = 0.0
        st.session_state.x_reference_input = 1.0
        st.session_state.y_reference_input = 1.0

    has_points = any(line["points"] for line in st.session_state.line_series)
    if st.sidebar.button("Clear points", disabled=not has_points):
        for line in st.session_state.line_series:
            line["points"] = []
        st.session_state.points = st.session_state.line_series[0]["points"]
        st.session_state.digitized_editor_version += 1

    if st.sidebar.button("Reset calibration"):
        st.session_state.calibration = None
        st.session_state.calibration_points = {}
        st.session_state.calibration_stage = None
        reset_digitized_lines()

    stage = st.session_state.calibration_stage
    calibration_points = st.session_state.calibration_points
    st.sidebar.subheader("Calibration points")
    if "origin" in calibration_points:
        origin_position = calibration_points["origin"]
        if stage == "origin_values":
            origin_x_input = st.session_state.get(
                "origin_x_input", st.session_state.origin_x_value
            )
            origin_y_input = st.session_state.get(
                "origin_y_input", st.session_state.origin_y_value
            )
            st.sidebar.caption(
                f"Origin: image ({origin_position[0]:.4f}, "
                f"{origin_position[1]:.4f}); "
                f"({origin_x_input:g}, {origin_y_input:g}) pending confirmation"
            )
        else:
            st.sidebar.caption(
                f"Origin: image ({origin_position[0]:.4f}, "
                f"{origin_position[1]:.4f}); "
                f"({st.session_state.origin_x_value:g}, "
                f"{st.session_state.origin_y_value:g})"
            )
    else:
        st.sidebar.caption("Origin: not selected")
    if "x_reference" in calibration_points:
        x_position = calibration_points["x_reference"]
        if stage == "x_value":
            x_reference_input = st.session_state.get(
                "x_reference_input", st.session_state.x_reference_value
            )
            st.sidebar.caption(
                f"X reference: image ({x_position[0]:.4f}, "
                f"{x_position[1]:.4f}); "
                f"({x_reference_input:g}, "
                f"{st.session_state.origin_y_value:g}) pending confirmation"
            )
        else:
            st.sidebar.caption(
                f"X reference: image ({x_position[0]:.4f}, "
                f"{x_position[1]:.4f}); "
                f"({st.session_state.x_reference_value:g}, "
                f"{st.session_state.origin_y_value:g})"
            )
    else:
        st.sidebar.caption("X reference: not selected")
    if "y_reference" in calibration_points:
        y_position = calibration_points["y_reference"]
        if stage == "y_value":
            y_reference_input = st.session_state.get(
                "y_reference_input", st.session_state.y_reference_value
            )
            st.sidebar.caption(
                f"Y reference: image ({y_position[0]:.4f}, "
                f"{y_position[1]:.4f}); "
                f"({st.session_state.origin_x_value:g}, "
                f"{y_reference_input:g}) pending confirmation"
            )
        else:
            st.sidebar.caption(
                f"Y reference: image ({y_position[0]:.4f}, "
                f"{y_position[1]:.4f}); "
                f"({st.session_state.origin_x_value:g}, "
                f"{st.session_state.y_reference_value:g})"
            )
    else:
        st.sidebar.caption("Y reference: not selected")

    if stage == "origin":
        st.sidebar.info("Click the axes' origin.")
    elif stage == "origin_values":
        origin_x_input = st.sidebar.number_input(
            "Origin X coordinate",
            step=0.1,
            key="origin_x_input",
        )
        origin_y_input = st.sidebar.number_input(
            "Origin Y coordinate",
            step=0.1,
            key="origin_y_input",
        )
        if st.sidebar.button("Set origin coordinates"):
            if (
                st.session_state.axis_x_scale == "Logarithmic"
                and origin_x_input <= 0
            ) or (
                st.session_state.axis_y_scale == "Logarithmic"
                and origin_y_input <= 0
            ):
                st.sidebar.error("Logarithmic axes require positive coordinates.")
            else:
                st.session_state.origin_x_value = origin_x_input
                st.session_state.origin_y_value = origin_y_input
                st.session_state.calibration_stage = "x_reference"
                st.rerun()
    elif stage == "x_reference":
        st.sidebar.info("Click a known point on the X axis.")
    elif stage == "x_value":
        x_reference_input = st.sidebar.number_input(
            "X coordinate at the selected reference point",
            step=0.1,
            key="x_reference_input",
        )
        if st.sidebar.button("Set X reference value"):
            if (
                st.session_state.axis_x_scale == "Logarithmic"
                and x_reference_input <= 0
            ):
                st.sidebar.error("Logarithmic axes require positive coordinates.")
            elif x_reference_input == st.session_state.origin_x_value:
                st.sidebar.error(
                    "The X reference coordinate must differ from the origin X."
                )
            else:
                st.session_state.x_reference_value = x_reference_input
                st.session_state.calibration_stage = "y_reference"
                st.rerun()
    elif stage == "y_reference":
        st.sidebar.info("Click a known point on the Y axis.")
    elif stage == "y_value":
        y_reference_input = st.sidebar.number_input(
            "Y coordinate at the selected reference point",
            step=0.1,
            key="y_reference_input",
        )
        if st.sidebar.button("Set Y reference value"):
            if (
                st.session_state.axis_y_scale == "Logarithmic"
                and y_reference_input <= 0
            ):
                st.sidebar.error("Logarithmic axes require positive coordinates.")
            elif y_reference_input == st.session_state.origin_y_value:
                st.sidebar.error(
                    "The Y reference coordinate must differ from the origin Y."
                )
            else:
                origin = st.session_state.calibration_points["origin"]
                x_reference = st.session_state.calibration_points["x_reference"]
                y_reference = st.session_state.calibration_points["y_reference"]
                st.session_state.calibration = {
                    "origin": origin,
                    "origin_x": st.session_state.origin_x_value,
                    "origin_y": st.session_state.origin_y_value,
                    "x_scale": st.session_state.axis_x_scale,
                    "x_reference": x_reference,
                    "x_value": st.session_state.x_reference_value,
                    "y_scale": st.session_state.axis_y_scale,
                    "y_reference": y_reference,
                    "y_value": y_reference_input,
                }
                st.session_state.y_reference_value = y_reference_input
                st.session_state.calibration_stage = None
                st.rerun()
    elif st.session_state.calibration is None:
        st.sidebar.caption("Calibrate the axes before selecting points.")
    else:
        st.sidebar.success("Axes calibrated. Click the graph to add points.")

    line_series = st.session_state.line_series
    stage = st.session_state.calibration_stage
    can_digitize = st.session_state.calibration is not None and stage is None
    if st.sidebar.button(
        "Add dataset",
        disabled=not can_digitize,
    ):
        line_series.append(
            {
                "name": f"Line {len(line_series) + 1}",
                "x_column": f"Line {len(line_series) + 1} X",
                "y_column": f"Line {len(line_series) + 1} Y",
                "points": [],
            }
        )
        st.session_state.active_line_index = len(line_series) - 1
        st.session_state.digitized_editor_version += 1
        line_index = len(line_series) - 1
        st.session_state[f"line_x_column_{line_index}"] = line_series[line_index][
            "x_column"
        ]
        st.session_state[f"line_y_column_{line_index}"] = line_series[line_index][
            "y_column"
        ]
        st.session_state[f"line_name_{line_index}"] = line_series[line_index][
            "name"
        ]

    active_line_index = st.sidebar.selectbox(
        "Active dataset",
        options=range(len(line_series)),
        format_func=lambda index: line_series[index]["name"],
        key="active_line_index",
        disabled=not can_digitize,
    )
    active_line = line_series[active_line_index]
    st.sidebar.text_input(
        "Dataset name",
        key=f"line_name_{active_line_index}",
        on_change=update_line_name,
        args=(active_line_index,),
    )
    st.sidebar.subheader(f"{active_line['name']} column names")
    active_line["x_column"] = st.sidebar.text_input(
        "X column name",
        key=f"line_x_column_{active_line_index}",
        on_change=update_column_name,
        args=(active_line_index, "x_column"),
    ).strip()
    if st.sidebar.button("Undo last point", disabled=not active_line["points"]):
        active_line["points"].pop()
        st.session_state.points = st.session_state.line_series[0]["points"]
        st.session_state.digitized_editor_version += 1
    st.sidebar.button(
        "Delete dataset",
        disabled=len(line_series) <= 1,
        on_click=delete_active_line,
    )
    active_line["y_column"] = st.sidebar.text_input(
        "Y column name",
        key=f"line_y_column_{active_line_index}",
        on_change=update_column_name,
        args=(active_line_index, "y_column"),
    ).strip()
    if can_digitize:
        if active_line_index == 0:
            st.sidebar.caption("Click the graph to add points to Line 1.")
        else:
            st.sidebar.caption(f"Click the graph to add points to {active_line['name']}.")
        st.sidebar.caption("Each line keeps its own X and Y values.")

    st.caption(
        "Hover over the graph to inspect coordinates. Drag the magnifier to move it."
    )
    active_marker = (
        {
            "color": line_color(active_line_index),
            "label": str(len(active_line["points"]) + 1),
        }
        if can_digitize
        else None
    )
    component_key = f"graph-image-{image_id}"
    component_state = st.session_state.get(component_key)
    if isinstance(component_state, dict) and component_state.get("image_loaded"):
        st.session_state.image_component_loaded_id = component_state.get(
            "component_instance_id"
        )
    component_instance_id = (
        component_state.get("component_instance_id")
        if isinstance(component_state, dict)
        else None
    )
    source_to_send = (
        image_source
        if component_instance_id is None
        or component_instance_id
        != st.session_state.get("image_component_loaded_id")
        else ""
    )
    click = display_image(
        source_to_send,
        key=component_key,
        calibration=st.session_state.calibration,
        markers=image_markers(
            st.session_state.calibration_points,
            st.session_state.line_series,
        ),
        overlay_revision=st.session_state.digitized_editor_version,
        active_marker=active_marker,
    )
    if isinstance(click, dict) and click.get("image_loaded"):
        st.session_state.image_component_loaded_id = click.get(
            "component_instance_id"
        )

    if (
        isinstance(click, dict)
        and click.get("unix_time") is not None
        and click.get("unix_time") != st.session_state.last_click_time
    ):
        st.session_state.last_click_time = click.get("unix_time")
        display_width = click.get("width", 0)
        display_height = click.get("height", 0)
        if display_width > 0 and display_height > 0:
            x_fraction = click["x"] / display_width
            y_fraction = click["y"] / display_height
            stage = st.session_state.calibration_stage

            if stage == "origin":
                st.session_state.calibration_points = {
                    "origin": (x_fraction, y_fraction)
                }
                st.session_state.calibration_stage = "origin_values"
                st.session_state.digitized_editor_version += 1
                st.rerun()
            elif stage == "x_reference":
                origin = st.session_state.calibration_points["origin"]
                if (x_fraction, y_fraction) == origin:
                    st.warning(
                        "Choose an X reference point different from the origin."
                    )
                else:
                    st.session_state.calibration_points["x_reference"] = (
                        x_fraction,
                        y_fraction,
                    )
                    st.session_state.calibration_stage = "x_value"
                    st.session_state.digitized_editor_version += 1
                    st.rerun()
            elif stage == "y_reference":
                origin = st.session_state.calibration_points["origin"]
                x_reference = st.session_state.calibration_points["x_reference"]
                determinant = (
                    (x_reference[0] - origin[0]) * (y_fraction - origin[1])
                    - (x_fraction - origin[0]) * (x_reference[1] - origin[1])
                )
                if isclose(determinant, 0.0, abs_tol=1e-12):
                    st.warning(
                        "Choose a Y reference point that is not collinear with "
                        "the origin and X reference."
                    )
                else:
                    st.session_state.calibration_points["y_reference"] = (
                        x_fraction,
                        y_fraction,
                    )
                    st.session_state.calibration_stage = "y_value"
                    st.session_state.digitized_editor_version += 1
                    st.rerun()
            elif stage in {"x_value", "y_value"}:
                st.warning("Enter the reference value in the sidebar.")
            elif st.session_state.calibration is None:
                st.warning("Calibrate the axes before selecting points.")
            else:
                active_line = st.session_state.line_series[active_line_index]
                active_line["points"].append((x_fraction, y_fraction))
                st.session_state.points = st.session_state.line_series[0]["points"]
                st.session_state.digitized_editor_version += 1
                st.rerun()

    name_error = column_name_error(st.session_state.line_series)
    if name_error:
        st.error(name_error)
        rows, fieldnames = [], []
    elif st.session_state.calibration is not None:
        rows, fieldnames = build_digitized_rows(
            st.session_state.line_series,
            st.session_state.calibration,
        )
    else:
        rows, fieldnames = [], []

    editor_error = False
    if st.session_state.calibration is not None and not name_error:
        editor_rows = rows or [
            {"Point": 1, **{name: None for name in fieldnames[1:]}}
        ]
        st.subheader("Digitized points")
        st.caption("Edit values or add rows below; the graph updates to match.")
        edited_rows = st.data_editor(
            editor_rows,
            key=f"digitized_data_editor_{st.session_state.digitized_editor_version}",
            disabled=["Point"],
            hide_index=True,
            num_rows="dynamic",
            width="stretch",
        )
        if edited_rows != editor_rows:
            try:
                updated_points = points_from_editor_rows(
                    edited_rows,
                    st.session_state.line_series,
                    st.session_state.calibration,
                )
            except ValueError as error:
                st.error(str(error))
                editor_error = True
            else:
                for line, points in zip(
                    st.session_state.line_series, updated_points
                ):
                    line["points"] = points
                st.session_state.points = st.session_state.line_series[0]["points"]
                rows, fieldnames = build_digitized_rows(
                    st.session_state.line_series,
                    st.session_state.calibration,
                )
                st.session_state.digitized_editor_version += 1
                st.rerun()

    if rows and not editor_error and not name_error:
        st.download_button(
            "Download points as CSV",
            data=build_csv_text(
                st.session_state.line_series,
                st.session_state.calibration,
            ),
            file_name="digitized_points.csv",
            mime="text/csv",
        )
        st.download_button(
            "Download points as Excel",
            data=build_excel_bytes(rows, fieldnames),
            file_name="digitized_points.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


if __name__ == "__main__":
    main()
