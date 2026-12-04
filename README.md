# Graph Digitizer

Graph Digitizer is a browser-based application for extracting coordinate data
from a graph image. Upload a graph, calibrate the X and Y axes, click points on
the graph, and download the resulting data as CSV or Excel.

## Features

- Upload PNG, JPG/JPEG, GIF, BMP, TIFF/TIF, or WebP images, including color
  and greyscale images
- Calibrate rotated or skewed graphs with a three-point origin/reference setup
- Use linear or logarithmic scales independently on either axis
- Digitize, name, undo points in, and delete multiple datasets
- Choose separate X and Y column names for each dataset
- Preview the graph with a 4x precision magnifier
- Export digitized points as CSV or `.xlsx`

## Requirements

- Python 3.14 or newer
- A modern web browser
- [uv](https://docs.astral.sh/uv/) is recommended

The project dependencies are Streamlit, Pillow, and openpyxl.

## Installation

Clone the repository and enter the project directory:

```bash
git clone https://github.com/JukeBoxXD/DIGI-assignment.git
cd DIGI-assignment
```

### Recommended: uv

```bash
uv sync
```

`uv` will create the virtual environment and install all dependencies from
`pyproject.toml` and `uv.lock`.

### Alternative: pip

Create and activate a virtual environment, then install the dependencies:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

On Windows, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

## Start the application

With uv:

```bash
uv run streamlit run DIGI.py
```

With an activated virtual environment:

```bash
streamlit run DIGI.py
```

Open the local URL printed by Streamlit, usually
<http://localhost:8501>. To stop the app, press `Ctrl+C` in the terminal.

## Deploy publicly

The source repository is public at
<https://github.com/JukeBoxXD/DIGI-assignment>. To publish a hosted app:

1. Sign in to [Streamlit Community Cloud](https://share.streamlit.io/) with
   GitHub.
2. Select **Create app**, then choose `JukeBoxXD/DIGI-assignment`, branch
   `main`, and entrypoint `DIGI.py`.
3. In **Advanced settings**, choose Python 3.14, then deploy.

Community Cloud installs the project dependencies from `uv.lock`. Once
deployment completes, copy the generated `*.streamlit.app` URL into the
assignment submission comment. The local `localhost` URL is not accessible to
other people.

## How to operate

### 1. Upload a graph

Select **Upload your graph image** and choose a graph image. The supported
formats are PNG, JPG/JPEG, GIF, BMP, TIFF/TIF, and WebP. The first frame of an
animated GIF is used. Color and greyscale images are both supported.

Uploading a new image resets the calibration and digitized points.

### 2. Calibrate the axes

In the sidebar, choose **Linear** or **Logarithmic** for each axis before
calibrating. Choosing a logarithmic scale on only one axis gives a semi-log
plot; choosing it on both gives a log-log plot. Logarithmic calibration
coordinates must be positive.

Select **Calibrate axes**, then complete these steps:

1. Click the graph origin.
2. Enter the origin's X coordinate and Y coordinate in the sidebar.
3. Select **Set origin coordinates**.
4. Click a known point on the X axis.
5. Enter the X coordinate for that reference point.
6. Select **Set X reference value**.
7. Click a known point on the Y axis.
8. Enter the Y coordinate for that reference point.
9. Select **Set Y reference value**.

The origin and reference points must form a valid non-collinear calibration.
The three image points need not align exactly horizontally or vertically, so
rotated scans can be calibrated. A calibrated axis scale cannot be changed
without resetting the calibration.

The X reference coordinate must differ from the origin X coordinate, and the
Y reference coordinate must differ from the origin Y coordinate.

Calibration points are marked on the preview as:

- Red: origin
- Green: X reference
- Orange: Y reference

### 3. Digitize points

After calibration, move the pointer over the graph to use the 4x magnifier and
inspect the calculated X/Y values. Click the graph to add a point to the active
line. The selected point appears in the preview and in the points table.

The sidebar **Active dataset** controls which dataset receives new clicks. Use
**Dataset name** to name it, and **X column name** and **Y column name** to
choose its axis labels. Each dataset's points are shown in its own color.

To add another dataset:

1. Select **Add dataset**.
2. Choose the new dataset from **Active dataset**.
3. Give it a name and click its points.

Use **Undo last point** to remove the latest point from the active dataset.
**Delete dataset** removes the active dataset. Each dataset keeps independent X
and Y values and a separate point count.

Axis column names must be non-empty and unique. `Point` is reserved and cannot
be used as a column name.

### 4. Edit points in the table

The **Digitized points** table is editable. Change an X or Y value to move that
point on the image, or add a row and enter an X/Y pair to add a point to the
graph. Leave both cells blank to omit a dataset's point from a row; enter both
values for every point. Table edits are reflected in the CSV and Excel
downloads.

### 5. Download or reset

When at least one point has been digitized, use the download buttons below the
table to save:

- `digitized_points.csv`
- `digitized_points.xlsx`

The workbook contains a sheet named **Digitized points**.

Use **Clear points** to remove all digitized points while keeping the calibration.
Use **Reset calibration** or **Calibrate axes** to start a new calibration.

## Data layout

The CSV starts with two header rows: the first identifies each dataset and the
second gives that dataset's X and Y column names. Subsequent rows contain the
converted coordinate pairs; shorter datasets are padded with blank cells.
Datasets are arranged side-by-side in pairs of columns. The Excel export and
on-screen table use a single header row and include a point number.

Example CSV:

```csv
Experiment A,,Experiment B,
Time (s),Signal,Distance,Pressure
2000,10,2300,15
3000,20,,
```

## Run tests

```bash
uv run python -m unittest discover -s tests -v
```

This validates coordinate conversion, calibration, column names, Excel export,
and the Streamlit calibration workflow.