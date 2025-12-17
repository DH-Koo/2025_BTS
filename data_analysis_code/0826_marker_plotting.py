
import csv
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa

CSV_PATH = "0826_sub4_right_ff_marker.csv"
MARKERS  = ["Unlabeled 1026", "Unlabeled 1025"]
NAME_ROW_IDX = 3

def sniff_delimiter(path, sample_bytes=65536):
    with open(path, "rb") as fb:
        sample = fb.read(sample_bytes)
    text = sample.decode("utf-8-sig", errors="ignore")
    try:
        return csv.Sniffer().sniff(text, delimiters=[",",";","\t","|"]).delimiter
    except Exception:
        return None

def read_rows(path, delimiter=None):
    for enc in ("utf-8-sig","utf-8","cp949"):
        try:
            with open(path, "r", newline="", encoding=enc, errors="ignore") as f:
                reader = csv.reader(f, delimiter=delimiter) if delimiter else csv.reader(f)
                rows = list(reader)
            if rows: return rows
        except Exception:
            pass
    raise RuntimeError("CSV를 읽지 못했습니다.")

def to_dataframe_padded(rows):
    max_len = max(len(r) for r in rows)
    return pd.DataFrame([r + [""]*(max_len - len(r)) for r in rows])

def find_axis_row(df, name_row_idx):
    for r in range(name_row_idx + 1, min(name_row_idx + 15, len(df))):
        vals = df.iloc[r].astype(str).str.strip().tolist()
        if any(v in {"X","Y","Z"} for v in vals):
            return r
    return None

def build_headers(df, name_row_idx):
    axis_row = find_axis_row(df, name_row_idx)
    if axis_row is None:
        raise RuntimeError("X/Y/Z 라벨 행을 찾지 못했습니다.")
    names = df.iloc[name_row_idx].astype(str).str.strip().tolist()
    axes  = df.iloc[axis_row].astype(str).str.strip().tolist()

    filled, last = [], ""
    for n in names:
        if n and n.lower() != "nan": last = n
        filled.append(last)

    headers = []
    for n, a in zip(filled, axes):
        headers.append(f"{n} {a}" if (a in {"X","Y","Z"} and n) else (n or a))
    return headers, axis_row + 1

def find_xyz_columns(df, marker_name):
    cols = [c for c in df.columns if isinstance(c, str) and c.strip().startswith(marker_name)]
    axis = {}
    for a in ["X","Y","Z"]:
        hit = [c for c in cols if c.strip().endswith(a)]
        if hit: axis[a] = hit[0]
    if len(axis) == 3:
        return axis
    cols2 = [c for c in df.columns if isinstance(c, str) and marker_name.lower() in c.lower()]
    axis = {}
    for a in ["X","Y","Z"]:
        hit = [c for c in cols2 if c.strip().endswith(a)]
        if hit: axis[a] = hit[0]
    if len(axis) == 3:
        return axis
    if len(cols) >= 3:
        return dict(zip(["X","Y","Z"], cols[:3]))
    raise KeyError(f"'{marker_name}'의 X/Y/Z 컬럼을 찾지 못했습니다.")

dlm  = sniff_delimiter(CSV_PATH)
rows = read_rows(CSV_PATH, delimiter=dlm)
raw  = to_dataframe_padded(rows)
headers, data_start = build_headers(raw, NAME_ROW_IDX)

data = raw.iloc[data_start:].reset_index(drop=True)
if data.shape[1] < len(headers):
    for _ in range(len(headers) - data.shape[1]):
        data[data.shape[1]] = np.nan
data = data.iloc[:, :len(headers)]
data.columns = headers

trajectories = {}
for m in MARKERS:
    xyz = find_xyz_columns(data, m)
    x = pd.to_numeric(data[xyz["X"]], errors="coerce")
    y = pd.to_numeric(data[xyz["Y"]], errors="coerce")
    z = pd.to_numeric(data[xyz["Z"]], errors="coerce")
    traj = pd.DataFrame({"X": x, "Y": y, "Z": z}).dropna()
    if len(traj) == 0:
        raise ValueError(f"'{m}'에서 유효한 숫자 데이터가 없습니다.")
    trajectories[m] = traj

label_map = {
    "Unlabeled 1026": "elbow",
    "Unlabeled 1025": "wrist"
}

fig = plt.figure(figsize=(8, 7))
ax = fig.add_subplot(111, projection="3d")

for m, traj in trajectories.items():
    label = label_map.get(m, m)
    ax.plot(traj["X"].values, traj["Y"].values, traj["Z"].values, label=label)

ax.set_title("Sub4 - right ff")
ax.set_xlabel("X"); ax.set_ylabel("Y"); ax.set_zlabel("Z")
ax.legend(loc="upper left")
ax.view_init(elev=90, azim=80)

def set_equal_aspect_3d(ax, all_trajs):
    X = np.concatenate([t["X"].values for t in all_trajs])
    Y = np.concatenate([t["Y"].values for t in all_trajs])
    Z = np.concatenate([t["Z"].values for t in all_trajs])
    x_min, x_max = np.nanmin(X), np.nanmax(X)
    y_min, y_max = np.nanmin(Y), np.nanmax(Y)
    z_min, z_max = np.nanmin(Z), np.nanmax(Z)
    r = max(x_max - x_min, y_max - y_min, z_max - z_min)
    ax.set_xlim((x_min+x_max-r)/2, (x_min+x_max+r)/2)
    ax.set_ylim((y_min+y_max-r)/2, (y_min+y_max+r)/2)
    ax.set_zlim((z_min+z_max-r)/2, (z_min+z_max+r)/2)

set_equal_aspect_3d(ax, list(trajectories.values()))
plt.tight_layout()
plt.show()

