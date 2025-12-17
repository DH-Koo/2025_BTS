import cv2
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
import argparse, json, os

def default_hsv_ranges():
    # 비교적 보편적인 실내 조명 기준(필요시 조정)
    return {
        "red1":  {"low": [0,   120, 70],  "high": [10,  255, 255]},
        "red2":  {"low": [170, 120, 70],  "high": [180, 255, 255]},
        "yellow":{"low": [15,  100, 80],  "high": [35,  255, 255]},
        "blue":  {"low": [90,  80,  60],  "high": [130, 255, 255]},
    }

def load_hsv(json_path):
    with open(json_path, "r") as f:
        data = json.load(f)
    return data

def save_hsv(json_path, hsv_dict):
    with open(json_path, "w") as f:
        json.dump(hsv_dict, f, indent=2)

def mask_by_color(hsv, ranges):
    masks = {}

    # RED (두 구간 합치기)
    r1 = cv2.inRange(hsv, np.array(ranges["red1"]["low"]), np.array(ranges["red1"]["high"]))
    r2 = cv2.inRange(hsv, np.array(ranges["red2"]["low"]), np.array(ranges["red2"]["high"]))
    red = cv2.bitwise_or(r1, r2)

    yellow = cv2.inRange(hsv, np.array(ranges["yellow"]["low"]), np.array(ranges["yellow"]["high"]))
    blue   = cv2.inRange(hsv, np.array(ranges["blue"]["low"]),   np.array(ranges["blue"]["high"]))

    masks["red"] = red
    masks["yellow"] = yellow
    masks["blue"] = blue
    return masks

def clean_mask(mask):
    # 작은 노이즈 제거 & 구멍 메우기
    kernel = np.ones((5,5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    return mask

def find_candidates(mask, color_name, min_area=30, max_area=5000, min_circularity=0.6):
    # contour 기반 원형성 필터
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cnts:
        area = cv2.contourArea(c)
        if area < min_area or area > max_area:
            continue
        perim = cv2.arcLength(c, True)
        if perim == 0:
            continue
        circularity = 4*np.pi*area/(perim*perim)
        if circularity < min_circularity:
            continue
        M = cv2.moments(c)
        if M["m00"] == 0: 
            continue
        cx = M["m10"]/M["m00"]
        cy = M["m01"]/M["m00"]
        # confidence = 원형성*0.7 + 정규화 면적*0.3
        conf = float(0.7*circularity + 0.3*min(1.0, area/1000.0))
        out.append({"x":cx, "y":cy, "area":area, "color":color_name, "conf":conf})
    return out

def assign_tracks(prev_tracks, detections, max_dist=60.0):
    """
    prev_tracks: list of dicts with keys id,x,y
    detections:  list of dicts with keys x,y,color,area,conf
    returns: updated_tracks(list), assigned(list of detections with id), unassigned_tracks_idx, unassigned_dets_idx
    """
    if len(prev_tracks)==0 or len(detections)==0:
        return [], [], list(range(len(prev_tracks))), list(range(len(detections)))

    cost = np.zeros((len(prev_tracks), len(detections)), dtype=np.float32)
    for i,t in enumerate(prev_tracks):
        for j,d in enumerate(detections):
            dx = t["x"] - d["x"]
            dy = t["y"] - d["y"]
            cost[i,j] = np.hypot(dx, dy)

    row_ind, col_ind = linear_sum_assignment(cost)
    assigned = []
    used_tracks = set()
    used_dets = set()

    for r, c in zip(row_ind, col_ind):
        if cost[r,c] <= max_dist:
            assigned.append((r, c))
            used_tracks.add(r)
            used_dets.add(c)

    unassigned_tracks = [i for i in range(len(prev_tracks)) if i not in used_tracks]
    unassigned_dets   = [j for j in range(len(detections))  if j not in used_dets]

    updated_tracks = prev_tracks.copy()
    for r,c in assigned:
        d = detections[c]
        updated_tracks[r]["x"] = d["x"]
        updated_tracks[r]["y"] = d["y"]
        updated_tracks[r]["color"] = d["color"]
        updated_tracks[r]["conf"] = d["conf"]
        updated_tracks[r]["visible"] = True

    return updated_tracks, assigned, unassigned_tracks, unassigned_dets

def interpolate_tracks(history_df):
    # 프레임별로 id 그룹에서 결측 x,y 선형 보간
    df = history_df.copy()
    df[["x","y"]] = df.groupby("id")[["x","y"]].apply(lambda g: g.interpolate(limit_direction="both"))
    return df

def smooth_tracks(history_df, win=5):
    df = history_df.copy()
    df[["x","y"]] = df.groupby("id")[["x","y"]].apply(lambda g: g.rolling(win, min_periods=1, center=True).mean())
    return df

def draw_overlay(frame, dets, tracks):
    out = frame.copy()
    # detections
    for d in dets:
        cv2.circle(out, (int(d["x"]), int(d["y"])), 6, (255,255,255), 2)
        cv2.putText(out, d["color"], (int(d["x"])+8, int(d["y"])-8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,255,255), 1, cv2.LINE_AA)
    # tracks
    for t in tracks:
        color = (0,255,0) if t.get("visible",False) else (0,0,255)
        cv2.circle(out, (int(t["x"]), int(t["y"])), 8, color, 2)
        cv2.putText(out, f'ID{t["id"]}', (int(t["x"])+8, int(t["y"])+14), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True, help="path to input video")
    ap.add_argument("--out",   required=True, help="output CSV path")
    ap.add_argument("--hsv-json", default=None, help="load HSV ranges from json")
    ap.add_argument("--save-hsv", default=None, help="save HSV ranges to json after run")
    ap.add_argument("--preview", action="store_true", help="show overlay while processing")
    ap.add_argument("--min-area", type=int, default=30)
    ap.add_argument("--max-area", type=int, default=5000)
    ap.add_argument("--min-circ", type=float, default=0.6)
    ap.add_argument("--max-dist", type=float, default=60.0)
    ap.add_argument("--expected", type=int, default=4, help="expected number of markers")
    ap.add_argument("--smooth", type=int, default=5, help="moving average window")
    args = ap.parse_args()

    hsv_ranges = load_hsv(args.hsv_json) if args.hsv_json else default_hsv_ranges()

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise RuntimeError("Cannot open video: "+args.video)

    fps = cap.get(cv2.CAP_PROP_FPS)
    fps = fps if fps>0 else 30.0
    history = []

    # 초기 트랙(첫 프레임에서 발견된 상위 confidence N개 선택)
    tracks = []  # dict: id, x, y, color, conf, visible
    next_id = 0
    frame_idx = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame_idx += 1
        tsec = frame_idx / fps

        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # 컬러 마스크
        masks = mask_by_color(hsv, hsv_ranges)
        dets = []
        for cname, m in masks.items():
            cmask = clean_mask(m)
            cand = find_candidates(
                cmask, cname, 
                min_area=args.min_area, max_area=args.max_area, min_circularity=args.min_circ
            )
            dets.extend(cand)

        # 위신뢰 순으로 최대 expected개까지만 사용(필요시)
        dets_sorted = sorted(dets, key=lambda d: d["conf"], reverse=True)
        # 너무 많으면 상위만
        if len(dets_sorted) > args.expected*3:
            dets_sorted = dets_sorted[:args.expected*3]

        if len(tracks) == 0:
            # 첫 프레임: 상위 expected개를 트랙으로 초기화
            seed = dets_sorted[:args.expected]
            for d in seed:
                tracks.append({"id": next_id, "x": d["x"], "y": d["y"], "color": d["color"], "conf": d["conf"], "visible": True})
                next_id += 1
            # 부족하면 더미 채우기
            while len(tracks) < args.expected:
                tracks.append({"id": next_id, "x": np.nan, "y": np.nan, "color": "unknown", "conf": 0.0, "visible": False})
                next_id += 1
            assigned_pairs = []
        else:
            # 매칭
            tracks, assigned_pairs, unassigned_tracks, unassigned_dets = assign_tracks(tracks, dets_sorted, max_dist=args.max_dist)
            # 매칭 안 된 detection을 아직 빈 트랙에 채우기
            for ti in unassigned_tracks:
                if unassigned_dets:
                    j = unassigned_dets.pop(0)
                    d = dets_sorted[j]
                    tracks[ti]["x"] = d["x"]; tracks[ti]["y"] = d["y"]
                    tracks[ti]["color"] = d["color"]; tracks[ti]["conf"] = d["conf"]
                    tracks[ti]["visible"] = True
                else:
                    tracks[ti]["visible"] = False

        # 기록
        for t in tracks:
            history.append({
                "frame": frame_idx,
                "time_sec": round(tsec, 6),
                "id": t["id"],
                "x": t["x"],
                "y": t["y"],
                "color": t.get("color","unknown"),
                "area": np.nan,  # 필요시 area를 tracks에도 넣어 확장 가능
                "confidence": t.get("conf", 0.0),
            })

        if args.preview:
            overlay = draw_overlay(frame, dets_sorted, tracks)
            cv2.imshow("tracking preview", overlay)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:  # ESC
                break

    cap.release()
    if args.preview:
        cv2.destroyAllWindows()

    df = pd.DataFrame(history)

    # 보간 & 스무딩
    df = df.sort_values(["id","frame"])
    df = interpolate_tracks(df)
    if args.smooth > 1:
        df = smooth_tracks(df, win=args.smooth)

    # 정리해서 저장
    cols = ["frame","time_sec","id","x","y","color","area","confidence"]
    df[cols].to_csv(args.out, index=False)
    print(f"Saved: {os.path.abspath(args.out)}")

    # HSV 저장 옵션
    if args.save_hsv:
        save_hsv(args.save_hsv, hsv_ranges)
        print(f"HSV ranges saved to {args.save_hsv}")

if __name__ == "__main__":
    main()
