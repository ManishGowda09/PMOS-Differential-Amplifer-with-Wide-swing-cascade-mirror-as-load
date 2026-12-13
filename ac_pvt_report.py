
import csv
import re
import math
import numpy as np

from pathlib import Path
from html import escape

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# =====================================
# Configuration
# =====================================

folder = Path(__file__).resolve().parent / "AC_PVT_RESULTS"

corners = ["TT", "SS", "FF"]

colors = {
    "TT": "blue",
    "SS": "red",
    "FF": "green"
}

# Design specifications

GAIN_SPEC = 100.0
GBW_SPEC = 5e6
PM_SPEC = 60.0
GM_SPEC = 10.0

results = {}
settings = {}
curves = {}

# =====================================
# Crossing frequency interpolation
# =====================================

def crossings(f, y, target, falling=True):

    found = []

    for i in range(len(y) - 1):

        y1 = y[i]
        y2 = y[i + 1]

        if falling:
            crossed = y1 > target >= y2
        else:
            crossed = y1 < target <= y2

        if crossed:

            ratio = (target-y1)/(y2-y1)

            logf = (
                np.log10(f[i])
                + ratio * (
                    np.log10(f[i+1])
                    - np.log10(f[i])
                )
            )

            found.append(10**logf)

    return found


def interpolate(f, y, fx):

    if fx is None:
        return None

    return float(
        np.interp(
            np.log10(fx),
            np.log10(f),
            y
        )
    )

# =====================================
# Extract AC results
# =====================================

for c in corners:

    log = (folder / f"{c}.txt").read_text()

    if "AC_STABILITY_DATA_END" not in log:
        raise SystemExit(
            f"Incomplete simulation: {c}"
        )

    data = np.loadtxt(
        folder / f"{c}_bode.dat",
        skiprows=1
    )

    if (
        data.ndim != 2
        or data.shape[1] != 3
        or len(data) != 2001
        or not np.all(np.isfinite(data))
    ):
        raise SystemExit(
            f"Invalid or incomplete Bode data: {c}"
        )

    f = data[:, 0]
    gain = data[:, 1]
    phase = data[:, 2]

    if np.any(f <= 0) or np.any(np.diff(f) <= 0):
        raise SystemExit(
            f"Invalid frequency scale: {c}"
        )

    curves[c] = (f, gain, phase)

    # Low-frequency gain

    a0_db = float(gain[0])
    a0_linear = 10**(a0_db/20)

    # -3 dB bandwidth

    bw_cross = crossings(
        f, gain, a0_db - 3.0103
    )

    bw = bw_cross[0] if bw_cross else None

    # Unity gain frequency

    unity_cross = crossings(f, gain, 0)

    ugb = unity_cross[0] if unity_cross else None

    # Phase margin

    pm = None

    if ugb is not None:

        phase_ugb = interpolate(f, phase, ugb)

        pm = 180 + phase_ugb

    # Gain margin

    phase_cross = crossings(f, phase, -180)

    gm_db = None
    f180 = None

    if phase_cross:

        f180 = phase_cross[0]

        gm_db = -interpolate(
            f, gain, f180
        )

    # Gain bandwidth product

    gbw = a0_linear*bw if bw is not None else None

    # Save measurements

    results[c] = {
        "a0_db": a0_db,
        "a0_linear": a0_linear,
        "bw": bw,
        "ugb": ugb,
        "pm": pm,
        "gm_db": gm_db,
        "f180": f180,
        "gbw": gbw,
        "unity_crossings": len(unity_cross),
        "phase_crossings": len(phase_cross)
    }

    # Read design parameters from netlist

    net = (folder / f"{c}.spice").read_text()

    params = {
        k.upper(): v
        for k, v in re.findall(
            r"^\s*\.param\s+(\w+)\s*=\s*(\S+)",
            net,
            re.M | re.I
        )
    }

    params["TEMPERATURE"] = re.search(
        r"^\s*\.temp\s+(\S+)",
        net,
        re.M | re.I
    )[1]

    params["PROCESS"] = c.lower()

    settings[c] = params

# =====================================
# Plot magnitude response
# =====================================

plt.figure(figsize=(10, 6))

for c in corners:

    f, gain, phase = curves[c]

    plt.semilogx(
        f, gain,
        label=c,
        color=colors[c],
        linewidth=1.8
    )

plt.axhline(
    0, color="black",
    linestyle="--", linewidth=0.8
)

plt.xlabel("Frequency (Hz)")
plt.ylabel("Loop Gain (dB)")
plt.title("AC PVT - Magnitude Response")
plt.grid(True, which="both", alpha=0.25)
plt.legend()
plt.tight_layout()

plt.savefig(
    folder / "Gain_PVT.png",
    dpi=200
)

plt.close()

# =====================================
# Plot phase response
# =====================================

plt.figure(figsize=(10, 6))

for c in corners:

    f, gain, phase = curves[c]

    plt.semilogx(
        f, phase,
        label=c,
        color=colors[c],
        linewidth=1.8
    )

    ugb = results[c]["ugb"]

    if ugb is not None:

        p = interpolate(f, phase, ugb)

        plt.plot(
            ugb, p, "o",
            color=colors[c]
        )

plt.axhline(
    -180, color="black",
    linestyle="--", linewidth=0.8
)

plt.xlabel("Frequency (Hz)")
plt.ylabel("Phase (degrees)")
plt.title("AC PVT - Phase Response")
plt.grid(True, which="both", alpha=0.25)
plt.legend()
plt.tight_layout()

plt.savefig(
    folder / "Phase_PVT.png",
    dpi=200
)

plt.close()

# =====================================
# Report specification settings
# =====================================

rows = [

    ("DC Gain", "a0_linear",
     "V/V", 1, GAIN_SPEC),

    ("DC Gain", "a0_db",
     "dB", 1, 20*math.log10(GAIN_SPEC)),

    ("Bandwidth", "bw",
     "kHz", 1e-3, None),

    ("Unity Gain Frequency", "ugb",
     "MHz", 1e-6, None),

    ("Gain Bandwidth Product", "gbw",
     "MHz", 1e-6, GBW_SPEC*1e-6),

    ("Phase Margin", "pm",
     "deg", 1, PM_SPEC),

    ("Gain Margin", "gm_db",
     "dB", 1, GM_SPEC),

    ("Phase Crossing Frequency", "f180",
     "MHz", 1e-6, None),

    ("Falling Unity Gain Crossings",
     "unity_crossings", "-", 1, None),

    ("Falling -180 Crossings",
     "phase_crossings", "-", 1, None)

]


def fmt(v):

    return "N/A" if v is None else f"{v:.5g}"


def status(value, spec):

    if spec is None:
        return "-"

    if value is None:
        return "UNVERIFIED"

    return "PASS" if value >= spec else "FAIL"


def cell(value, cls=""):

    return (
        f'<td class="{cls}">'
        f'{escape(str(value))}</td>'
    )

# =====================================
# HTML report
# =====================================

style = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>AC Stability PVT Report</title>
<style>

body {
    font-family: Arial, sans-serif;
    margin: 30px;
    color: #243447;
    background: white;
}

table {
    border-collapse: collapse;
    width: 100%;
    margin-bottom: 25px;
}

th, td {
    border: 1px solid #bbc4ce;
    padding: 9px;
    text-align: center;
}

th {
    background: #35495e;
    color: white;
}

td:first-child {
    text-align: left;
}

tr:nth-child(even) {
    background: #f0f3f6;
}

.PASS {
    background: #d9ead3;
    color: #176b24;
}

.FAIL {
    background: #f4cccc;
    color: #a00000;
}

.UNVERIFIED {
    background: #fff2cc;
}

img {
    max-width: 100%;
    display: block;
    margin: 25px auto;
}

</style>
</head>
<body>
"""

h = [
    style,
    "<h1>AC and Stability PVT Report</h1>",
    "<h2>Design Parameters</h2>",
    "<table><tr><th>Parameter</th>"
    "<th>TT</th><th>SS</th><th>FF</th></tr>"
]

# Design variables table

all_keys = dict.fromkeys(
    k for c in corners for k in settings[c]
)

for k in all_keys:

    h.append(
        "<tr>"
        + cell(k)
        + "".join(
            cell(settings[c].get(k, "-"))
            for c in corners
        )
        + "</tr>"
    )

h.append("</table>")

# AC measurements table

headers = [
    "Parameter", "Unit", "Specification",
    "Overall", "Min", "Max", "TT", "SS", "FF"
]

h.append(
    "<h2>AC and Stability Results</h2><table>"
    "<tr>"
    + "".join(f"<th>{x}</th>" for x in headers)
    + "</tr>"
)

csvrows = []

for name, key, unit, scale, spec in rows:

    vals = [
        results[c][key]
        for c in corners
    ]

    vals = [
        v*scale if v is not None else None
        for v in vals
    ]

    valid = [v for v in vals if v is not None]

    lo = min(valid) if valid else None
    hi = max(valid) if valid else None

    sts = [status(v, spec) for v in vals]

    if spec is None:
        overall = "-"

    elif "FAIL" in sts:
        overall = "FAIL"

    elif "UNVERIFIED" in sts:
        overall = "UNVERIFIED"

    else:
        overall = "PASS"

    spec_text = (
        f">= {spec:.5g}"
        if spec is not None else "-"
    )

    row = [
        name, unit, spec_text,
        overall, fmt(lo), fmt(hi),
        *[fmt(v) for v in vals]
    ]

    csvrows.append(row)

    h.append(
        "<tr>"
        + "".join(
            cell(v, overall if i == 3 else "")
            for i, v in enumerate(row[:6])
        )
        + "".join(
            cell(fmt(v), st)
            for v, st in zip(vals, sts)
        )
        + "</tr>"
    )

h.append("</table>")

h.append("""
<p>
N/A means that the requested measurement
could not be established within the
simulated frequency range.
</p>

<p>
Gain margin is unverified when no falling
-180 degree phase crossing is found.
Multiple crossings require additional
stability assessment.
</p>

<p>
Loop gain is estimated by single-voltage
injection in unity feedback.
</p>
""")

h.append(
    '<h2>Magnitude Response</h2>'
    '<img src="Gain_PVT.png">'
    '<h2>Phase Response</h2>'
    '<img src="Phase_PVT.png">'
    '</body></html>'
)

(folder / "AC_PVT_Report.html").write_text(
    "\n".join(h),
    encoding="utf-8"
)

# =====================================
# CSV report
# =====================================

with (folder / "AC_PVT_Report.csv").open(
    "w", newline="", encoding="utf-8"
) as file:

    writer = csv.writer(file)

    writer.writerow(headers)
    writer.writerows(csvrows)

# =====================================
# Terminal summary
# =====================================

for c in corners:

    r = results[c]

    print("="*40)
    print(f"Corner : {c}")
    print("="*40)

    print("DC Gain (dB) :", fmt(r["a0_db"]))
    print("DC Gain (V/V):", fmt(r["a0_linear"]))

    print("Bandwidth (Hz):", fmt(r["bw"]))
    print("UGB (Hz)      :", fmt(r["ugb"]))
    print("GBW (Hz)      :", fmt(r["gbw"]))
    print("PM (deg)      :", fmt(r["pm"]))
    print("GM (dB)       :", fmt(r["gm_db"]))

    if r["gm_db"] is None:
        print("No falling -180 degree crossing found")

    if r["unity_crossings"] != 1:
        print("WARNING: Review unity gain crossings")

    print()

print("Reports saved in:", folder)
