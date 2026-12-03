#!/usr/bin/env python3
"""
814 NAS Flying Tigers: Sortie data builder.

Reads every Pupil Labs Neon "Timeseries Data + Scene Video" export found in
folders named <Role>_Sortie_<n> next to index.html (e.g. Aircrew_Sortie_1,
Pilot_Sortie_1) and writes assets/sortie_data.js, which index.html loads.

  python3 tools/build_sortie.py            # build (uses cached video analysis)
  python3 tools/build_sortie.py --fresh    # redo the video analysis
  python3 tools/build_sortie.py --debug    # also write check images to assets/_build

Needs Python 3.8+. Video areas (vessel / outside / inside aircraft) need
opencv-python and numpy; without them everything else still builds.
"""
import argparse, array, base64, csv, glob, json, math, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "assets", "sortie_data.js")
GAZE_HZ = 50          # resampled gaze rate written for the page
AOI_HZ = 10           # rate of the automatic area labels
IMU_HZ = 10
CACHE_NAME = "_sortie_cache.json"
CACHE_VERSION = 4
AUDIO_EXT = (".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus", ".flac")

ROLE_INFO = {  # label, where, name for "inside"
    "aircrew": ("Aircrewman", "Winch operator · cabin door", "Cabin"),
    "aircrewman": ("Aircrewman", "Winch operator · cabin door", "Cabin"),
    "pilot": ("Pilot", "Cockpit", "Cockpit"),
    "p1": ("Pilot (P1)", "Cockpit", "Cockpit"),
    "p2": ("Pilot (P2)", "Cockpit", "Cockpit"),
    "observer": ("Observer", "Cabin", "Cabin"),
}
ROLE_ORDER = {"pilot": 0, "p1": 0, "p2": 1, "observer": 2, "aircrew": 3, "aircrewman": 3}

# Area codes shared with index.html
AOI_NONE, AOI_VESSEL, AOI_OUTSIDE, AOI_INSIDE = 0, 1, 2, 3


def log(*a):
    print(*a, flush=True)


def b64(arr):
    return base64.b64encode(arr.tobytes()).decode("ascii")


def find_exports():
    found = []
    for d in sorted(glob.glob(os.path.join(ROOT, "*_Sortie_*"))):
        if not os.path.isdir(d):
            continue
        m = re.match(r"(.+?)_Sortie_(\d+)$", os.path.basename(d), re.I)
        if not m:
            continue
        gaze = sorted(glob.glob(os.path.join(d, "**", "gaze.csv"), recursive=True))
        if not gaze:
            log(f"  {os.path.basename(d)}: no gaze.csv yet, shown as 'data to come'")
            found.append({"dir": d, "role": m.group(1), "sortie": int(m.group(2)), "exp": None})
            continue
        found.append({"dir": d, "role": m.group(1), "sortie": int(m.group(2)), "exp": os.path.dirname(gaze[0])})
    return found


def read_csv(path):
    with open(path, newline="") as f:
        r = csv.reader(f)
        head = next(r)
        idx = {h: i for i, h in enumerate(head)}
        rows = list(r)
    return idx, rows


def scene_video(exp):
    vids = [v for v in glob.glob(os.path.join(exp, "*.mp4")) if "overlay" not in os.path.basename(v).lower()]
    vids.sort(key=os.path.getsize, reverse=True)
    return vids[0] if vids else None


def load_export(exp):
    info = json.load(open(os.path.join(exp, "info.json")))
    start = int(info["start_time"])
    dur_ns = int(info.get("duration", 0))

    # world timestamps -> frame times (ms from start)
    wts = []
    p = os.path.join(exp, "world_timestamps.csv")
    if os.path.exists(p):
        idx, rows = read_csv(p)
        c = idx["timestamp [ns]"]
        wts = [(int(r[c]) - start) / 1e6 for r in rows]
    if not dur_ns and wts:
        dur_ns = int(wts[-1] * 1e6)
    dur_ms = dur_ns / 1e6

    # gaze -> 50 Hz, -1 when blinking / not worn
    idx, rows = read_csv(os.path.join(exp, "gaze.csv"))
    ct, cx, cy = idx["timestamp [ns]"], idx["gaze x [px]"], idx["gaze y [px]"]
    cw = idx.get("worn")
    cb = idx.get("blink id")
    n = int(dur_ms / (1000 / GAZE_HZ)) + 1
    gx = array.array("h", [-1]) * n
    gy = array.array("h", [-1]) * n
    raw = []  # (ms, x, y, valid) for the video pass
    for r in rows:
        t = (int(r[ct]) - start) / 1e6
        ok = True
        if cw is not None and r[cw] not in ("1", "1.0", "True", "true"):
            ok = False
        if cb is not None and r[cb] not in ("",):
            ok = False
        try:
            x, y = float(r[cx]), float(r[cy])
        except ValueError:
            ok = False
            x = y = -1
        raw.append((t, x, y, ok))
        i = int(round(t * GAZE_HZ / 1000))
        if 0 <= i < n and ok:
            gx[i] = int(round(x))
            gy[i] = int(round(y))

    fix = []
    p = os.path.join(exp, "fixations.csv")
    if os.path.exists(p):
        idx, rows = read_csv(p)
        for r in rows:
            t0 = (int(r[idx["start timestamp [ns]"]]) - start) / 1e6
            fix.append([round(t0), int(float(r[idx["duration [ms]"]])),
                        round(float(r[idx["fixation x [px]"]])), round(float(r[idx["fixation y [px]"]])), AOI_NONE])

    blinks = []
    p = os.path.join(exp, "blinks.csv")
    if os.path.exists(p):
        idx, rows = read_csv(p)
        for r in rows:
            t0 = (int(r[idx["start timestamp [ns]"]]) - start) / 1e6
            blinks.append([round(t0), int(float(r[idx["duration [ms]"]]))])

    # head turn speed from the IMU gyro, peak per 100 ms, deg/s capped at 255
    head = None
    p = os.path.join(exp, "imu.csv")
    if os.path.exists(p):
        idx, rows = read_csv(p)
        m = int(dur_ms / (1000 / IMU_HZ)) + 1
        head = array.array("B", [0]) * m
        gx_, gy_, gz_ = idx["gyro x [deg/s]"], idx["gyro y [deg/s]"], idx["gyro z [deg/s]"]
        for r in rows:
            t = (int(r[ct]) - start) / 1e6
            i = int(t * IMU_HZ / 1000)
            if 0 <= i < m:
                try:
                    s = math.sqrt(float(r[gx_]) ** 2 + float(r[gy_]) ** 2 + float(r[gz_]) ** 2)
                except ValueError:
                    continue
                v = min(255, int(s))
                if v > head[i]:
                    head[i] = v

    return dict(info=info, start=start, dur_ms=dur_ms, wts=wts, gx=gx, gy=gy, raw=raw,
                fix=fix, blinks=blinks, head=head)


# ---------------------------------------------------------------- video areas
def classify_patch(hsv, x, y, r, np):
    """Label a gaze patch from colour and texture.

    Vessel: the patch is mostly saturated red (the target vessel).
    Outside: the wider area round the gaze point is sea or sky (mid to bright,
    not strongly coloured) and the patch itself is smooth.
    Inside aircraft: everything else (dark cabin, crew, kit, hands, door frame).
    Checked by eye against 54 clear-cut fixations from Aircrew_Sortie_1: about 9 in 10
    agree. Glare, the cabin windows and the door frame are the usual confusions.
    """
    h, w = hsv.shape[:2]
    if x < 0 or y < 0 or x >= w or y >= h:
        return AOI_NONE

    def patch(rr):
        x0, x1 = max(0, x - rr), min(w, x + rr + 1)
        y0, y1 = max(0, y - rr), min(h, y + rr + 1)
        return hsv[y0:y1, x0:x1].reshape(-1, 3).astype(np.int16)

    p = patch(r)
    H, S, V = p[:, 0], p[:, 1], p[:, 2]
    red = (((H <= 8) | (H >= 170)) & (S >= 110) & (V >= 90)).mean()
    if red >= 0.20:
        return AOI_VESSEL
    if (V < 70).mean() >= 0.40:
        return AOI_INSIDE
    q = patch(r * 3)
    QH, QS, QV = q[:, 0], q[:, 1], q[:, 2]
    qred = ((QH <= 8) | (QH >= 170)) & (QS >= 110)
    outside_like = ((QV >= 105) & (QS <= 85) & ~qred).mean()
    mh, ms = float(np.median(H)), float(np.median(S))
    warm = ms >= 45 and (mh <= 25 or mh >= 160)   # skin, gloves, kit
    if outside_like >= 0.55 and float(V.std()) < 30 and not warm:
        return AOI_OUTSIDE
    return AOI_INSIDE


def video_areas(exp, d, scale_w=400, debug=False):
    try:
        import cv2, numpy as np
    except ImportError:
        log("  opencv-python / numpy not installed: skipping automatic areas")
        return None
    vid = scene_video(exp)
    if not vid:
        return None
    cap = cv2.VideoCapture(vid)
    if not cap.isOpened():
        log("  could not open video for area detection")
        return None
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1600
    H_ = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1200
    k = scale_w / W
    sh = int(round(H_ * k))
    rad = max(4, int(round(42 * k)))  # about 2.7 deg around the gaze point
    wts = d["wts"]
    nfr = len(wts) or int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step_ms = 1000 / AOI_HZ
    n = int(d["dur_ms"] / step_ms) + 1
    lab = bytearray(n)              # gaze area per 100 ms
    vis = bytearray(n)              # % of frame that is vessel-red per 100 ms (0-100)
    raw = d["raw"]
    ri = 0
    fix = d["fix"]
    fix_mid = sorted(((f[0] + f[1] / 2, j) for j, f in enumerate(fix)))
    fi = 0
    dbg = []
    t0 = time.time()
    next_slot = 0
    for fr in range(nfr):
        ok = cap.grab()
        if not ok:
            break
        t = wts[fr] if fr < len(wts) else fr * 1000 / 30
        slot = int(t // step_ms)
        if slot < next_slot:
            continue
        ok, img = cap.retrieve()
        if not ok:
            continue
        next_slot = slot + 1
        small = cv2.resize(img, (scale_w, sh), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        Hh, Ss, Vv = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        red_frac = (((Hh <= 8) | (Hh >= 170)) & (Ss >= 110) & (Vv >= 90)).mean()
        if slot < n:
            vis[slot] = min(100, int(round(red_frac * 100 * 4)))  # x4: 25% of frame = 100
        # gaze nearest this frame
        while ri + 1 < len(raw) and raw[ri + 1][0] <= t:
            ri += 1
        g = raw[ri] if raw else None
        code = AOI_NONE
        if g and g[3] and abs(g[0] - t) < 60:
            code = classify_patch(hsv, int(g[1] * k), int(g[2] * k), rad, np)
        if slot < n:
            lab[slot] = code
        # fixations whose midpoint falls in this slot
        while fi < len(fix_mid) and fix_mid[fi][0] < t + step_ms / 2:
            mid, j = fix_mid[fi]
            if abs(mid - t) <= step_ms:
                f = fix[j]
                f[4] = classify_patch(hsv, int(f[2] * k), int(f[3] * k), rad, np)
                if debug and len(dbg) < 40 and j % 60 == 0:
                    dbg.append((small.copy(), int(f[2] * k), int(f[3] * k), f[4], t))
            fi += 1
        if fr % 3000 == 0:
            log(f"    frame {fr}/{nfr}  {t/1000:6.0f} s  ({time.time()-t0:4.0f} s elapsed)")
    cap.release()
    # fill unlabelled fixations from the 10 Hz labels
    for f in fix:
        if f[4] == AOI_NONE:
            s = int((f[0] + f[1] / 2) // step_ms)
            if 0 <= s < n:
                f[4] = lab[s]
    if debug and dbg:
        names = {0: "none", 1: "VESSEL", 2: "OUTSIDE", 3: "INSIDE"}
        cols = {0: (128, 128, 128), 1: (0, 0, 255), 2: (255, 200, 0), 3: (0, 200, 0)}
        tiles = []
        for img, x, y, c, t in dbg:
            cv2.circle(img, (x, y), rad, cols[c], 2)
            cv2.putText(img, f"{names[c]} {t/1000:.0f}s", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, cols[c], 2)
            tiles.append(img)
        while len(tiles) % 5:
            tiles.append(np.zeros_like(tiles[0]))
        rows = [np.hstack(tiles[i:i + 5]) for i in range(0, len(tiles), 5)]
        os.makedirs(os.path.join(ROOT, "assets", "_build"), exist_ok=True)
        cv2.imwrite(os.path.join(ROOT, "assets", "_build", "aoi_check_%s.jpg" % os.path.basename(os.path.dirname(exp))), np.vstack(rows))
    return {"lab": bytes(lab), "vis": bytes(vis), "fixaoi": [f[4] for f in fix], "w": W, "h": H_}


def chapters_from_vis(vis, min_s=4, gap_s=10, thr=8):
    """Stretches where the red vessel fills a visible part of the frame."""
    step = 1 / AOI_HZ
    on = [v >= thr for v in vis]
    # smooth over 2 s
    k = int(2 / step)
    sm = []
    run = 0
    for i, v in enumerate(on):
        run += v
        if i >= k:
            run -= on[i - k]
        sm.append(run >= k * 0.5)
    segs = []
    s = None
    for i, v in enumerate(sm + [False]):
        if v and s is None:
            s = i
        elif not v and s is not None:
            segs.append([s * step, i * step])
            s = None
    merged = []
    for a, b in segs:
        if merged and a - merged[-1][1] < gap_s:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [[round(a - 1, 1), round(b, 1)] for a, b in merged if b - a >= min_s]


def audio_notes(d):
    """Audio annotations kept anywhere in a crew member's folder (e.g. Pilot_Sortie_1/RNAS Culdrose 3.m4a).
    The viewer places them (RNAS Culdrose 3 at 12:19) and remembers where the team drags them."""
    out = []
    for p_ in sorted(glob.glob(os.path.join(d, "**", "*"), recursive=True)):
        b = os.path.basename(p_)
        if os.path.isfile(p_) and not b.startswith(".") and b.lower().endswith(AUDIO_EXT):
            out.append({"src": os.path.relpath(p_, ROOT).replace(os.sep, "/")})
    return out


def video_meta(exp):
    vid = scene_video(exp)
    w, h = 1600, 1200
    sc = os.path.join(exp, "scene_camera.json")
    try:
        import cv2
        cap = cv2.VideoCapture(vid)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or w
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or h
        cap.release()
    except Exception:
        pass
    return vid, w, h


def build(fresh=False, debug=False):
    exps = find_exports()
    if not exps:
        log("No <Role>_Sortie_<n> folders found next to index.html")
    sorties = {}
    for e in exps:
        role_key = e["role"].lower()
        label, where, inside = ROLE_INFO.get(role_key, (e["role"].replace("_", " "), "", "Inside"))
        log(f"{os.path.basename(e['dir'])}: {label}")
        part = {"role": role_key, "label": label, "where": where, "inside": inside, "folder": os.path.basename(e["dir"]), "ready": False}
        s = sorties.setdefault(e["sortie"], {"id": e["sortie"], "parts": []})
        s["parts"].append(part)
        if not e["exp"]:
            continue
        exp = e["exp"]
        d = load_export(exp)
        vid, W, H = video_meta(exp)
        cache_p = os.path.join(exp, CACHE_NAME)
        key = [CACHE_VERSION, os.path.basename(vid or ""), os.path.getsize(vid) if vid else 0, len(d["fix"])]
        areas = None
        if not fresh and os.path.exists(cache_p):
            try:
                c = json.load(open(cache_p))
                if c.get("key") == key:
                    areas = {"lab": base64.b64decode(c["lab"]), "vis": base64.b64decode(c["vis"]), "fixaoi": c["fixaoi"]}
                    log("  areas: from cache")
            except Exception:
                areas = None
        if areas is None and vid:
            log("  areas: analysing scene video (a few minutes)")
            areas = video_areas(exp, d, debug=debug)
            if areas:
                try:
                    json.dump({"key": key, "lab": base64.b64encode(areas["lab"]).decode(),
                               "vis": base64.b64encode(areas["vis"]).decode(), "fixaoi": areas["fixaoi"]}, open(cache_p, "w"))
                except OSError:
                    pass
        if areas:
            for f, a in zip(d["fix"], areas["fixaoi"]):
                f[4] = a
        rel = lambda p_: os.path.relpath(p_, ROOT).replace(os.sep, "/")
        part.update({
            "ready": True,
            "video": rel(vid) if vid else None,
            "startNs": str(d["start"]),
            "durS": round(d["dur_ms"] / 1000, 3),
            "w": W, "h": H,
            "recName": d["info"].get("template_data", {}).get("recording_name", ""),
            "gazeHz": GAZE_HZ, "gx": b64(d["gx"]), "gy": b64(d["gy"]),
            "fix": d["fix"], "blinks": d["blinks"],
            "imuHz": IMU_HZ, "head": b64(d["head"]) if d["head"] is not None else None,
            "aoiHz": AOI_HZ,
            "aoi": base64.b64encode(areas["lab"]).decode() if areas else None,
            "vis": base64.b64encode(areas["vis"]).decode() if areas else None,
            "chapters": chapters_from_vis(areas["vis"]) if areas else [],
            "audio": audio_notes(e["dir"]),
        })
        if part["audio"]:
            log(f"  audio notes: {', '.join(os.path.basename(a['src']) for a in part['audio'])}")
        log(f"  {d['dur_ms']/1000:.0f} s, {len(d['fix'])} fixations, {len(d['blinks'])} blinks")

    out = []
    for sid in sorted(sorties):
        s = sorties[sid]
        s["parts"].sort(key=lambda p: ROLE_ORDER.get(p["role"], 9))
        ready = [p for p in s["parts"] if p["ready"]]
        if ready:
            t0 = min(int(p["startNs"]) for p in ready)
            t1 = max(int(p["startNs"]) + p["durS"] * 1e9 for p in ready)
            s["startNs"] = str(t0)
            s["durS"] = round((t1 - t0) / 1e9, 3)
            s["crewStartS"] = round(max((int(p["startNs"]) - t0) / 1e9 for p in ready), 3)
            for p in ready:
                p["offsetS"] = round((int(p["startNs"]) - t0) / 1e9, 4)
                p["chapters"] = [[a + p["offsetS"], b + p["offsetS"]] for a, b in p["chapters"]]
        s["name"] = f"Sortie {sid}"
        out.append(s)
    data = {"built": time.strftime("%Y-%m-%d %H:%M"), "sorties": out}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write("/* Built by tools/build_sortie.py. Do not edit by hand. */\n")
        f.write("window.SORTIE_DATA = ")
        json.dump(data, f, separators=(",", ":"))
        f.write(";\n")
    log(f"Wrote {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT)/1e6:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fresh", action="store_true", help="redo the video analysis")
    ap.add_argument("--debug", action="store_true", help="write area check images to assets/_build")
    a = ap.parse_args()
    build(fresh=a.fresh, debug=a.debug)
