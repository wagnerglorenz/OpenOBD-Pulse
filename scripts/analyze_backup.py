#!/usr/bin/env python3
"""Radiografia de telemetria privacy-safe para backups JSON do OpenOBD Pulse.

Uso:
    python scripts/analyze_backup.py <caminho_do_backup.json>

Privacidade:
    Este script NUNCA imprime coordenadas GPS (latitude/longitude) brutas.
    Apenas metricas agregadas, distancias relativas (m/km) e tempos sao exibidos.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


def configure_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def to_float(value: Any) -> float | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        f = float(value)
        return f if math.isfinite(f) else None
    try:
        f = float(str(value).strip().replace(",", "."))
        return f if math.isfinite(f) else None
    except (ValueError, TypeError):
        return None


def parse_ts(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        return v / 1000.0 if v > 1e12 else v
    if isinstance(value, str):
        s = value.strip()
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def fmt_date_br(value: Any) -> str:
    ts = parse_ts(value)
    if ts is None:
        return "N/D"
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M")


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_m = 6_371_000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (
        math.sin(dp / 2.0) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    )
    return 2.0 * radius_m * math.asin(min(1.0, math.sqrt(a)))


def valid_coords(row: dict[str, Any]) -> tuple[float, float] | None:
    lat = to_float(row.get("lat"))
    lon = to_float(row.get("lon") if "lon" in row else row.get("lng"))
    if lat is None or lon is None:
        return None
    if lat == 0.0 and lon == 0.0:
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return lat, lon


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
    return s[idx]


def quantile_linear(sorted_vals: list[float], q: float) -> float | None:
    if not sorted_vals:
        return None
    pos = q * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def robust_stats(values: list[float], trim_frac: float = 0.15) -> dict[str, float | int] | None:
    if not values:
        return None
    s = sorted(values)
    n = len(s)
    k = int(math.floor(n * trim_frac))
    trimmed = s[k : n - k] if (n - 2 * k) > 0 else s
    q1 = quantile_linear(s, 0.25)
    q3 = quantile_linear(s, 0.75)
    iqr = (q3 - q1) if (q1 is not None and q3 is not None) else 0.0
    med = statistics.median(s)
    trim_mean = statistics.mean(trimmed)
    return {
        "n": n,
        "mean": statistics.mean(s),
        "med": med,
        "trim15": trim_mean,
        "iqr": iqr,
        "rep": 0.5 * med + 0.5 * trim_mean,
    }


def compute_total_trim(row: dict[str, Any]) -> tuple[float | None, float | None, float | None]:
    stft = to_float(row.get("stft"))
    ltft = to_float(row.get("ltft"))
    if stft is None and ltft is None:
        return None, None, None
    total = (stft if stft is not None else 0.0) + (ltft if ltft is not None else 0.0)
    return total, stft, ltft


def clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, val))


def health_grade(score: float) -> str:
    if score >= 85.0:
        return "Excelente"
    if score >= 70.0:
        return "Boa"
    if score >= 50.0:
        return "Atencao"
    return "Critica"


def is_steady_cruise_sample(row: dict[str, Any], prev_tps: float | None) -> bool:
    cool = to_float(row.get("coolant")) or 0.0
    lcmd = to_float(row.get("lambdaCmd"))
    spd = to_float(row.get("speed")) or 0.0
    rpm = to_float(row.get("rpm")) or 0.0
    load = to_float(row.get("load")) or 0.0
    tps = to_float(row.get("tps"))
    stft = to_float(row.get("stft"))
    d_tps = abs((tps if tps is not None else 0.0) - (prev_tps if prev_tps is not None else (tps if tps is not None else 0.0)))
    return (
        cool >= 80.0
        and row.get("fuelSys") == "Closed Loop"
        and lcmd is not None
        and 0.97 <= lcmd <= 1.03
        and spd >= 20.0
        and 1400.0 <= rpm <= 3000.0
        and 18.0 <= load <= 55.0
        and stft is not None
        and d_tps <= 1.5
    )


def is_warm_idle_sample(row: dict[str, Any]) -> bool:
    cool = to_float(row.get("coolant")) or 0.0
    lcmd = to_float(row.get("lambdaCmd"))
    spd = to_float(row.get("speed")) or 0.0
    rpm = to_float(row.get("rpm")) or 0.0
    stft = to_float(row.get("stft"))
    return (
        cool >= 80.0
        and row.get("fuelSys") == "Closed Loop"
        and lcmd is not None
        and 0.97 <= lcmd <= 1.03
        and spd <= 2.0
        and 550.0 <= rpm <= 980.0
        and stft is not None
    )


def is_accel_high_load_sample(row: dict[str, Any], prev_tps: float | None) -> bool:
    cool = to_float(row.get("coolant")) or 0.0
    load = to_float(row.get("load")) or 0.0
    tps = to_float(row.get("tps"))
    stft = to_float(row.get("stft"))
    d_tps = abs((tps if tps is not None else 0.0) - (prev_tps if prev_tps is not None else (tps if tps is not None else 0.0)))
    return cool >= 80.0 and stft is not None and (load > 60.0 or d_tps > 4.0)


def estimate_ethanol_pct(stft_val: float, baseline: float = 0.0) -> int:
    raw_eth = 26.5 + ((stft_val - baseline) / 0.43)
    return int(min(65, max(18, round(raw_eth))))


def confidence_label(steady_n: int, iqr: float | None) -> str:
    if steady_n >= 150 and (iqr is None or iqr <= 9.0):
        return "Alta"
    if steady_n >= 40:
        return "Media"
    return "Baixa"


def is_cutoff_old(row: dict[str, Any]) -> bool:
    tps = to_float(row.get("tps"))
    return tps is not None and tps <= 1.5


def is_cutoff_fixed_detail(row: dict[str, Any]) -> tuple[bool, bool, bool, bool]:
    tps = to_float(row.get("tps"))
    rel_tps = to_float(row.get("relTps"))
    load = to_float(row.get("load"))
    stft = to_float(row.get("stft"))
    lcmd = to_float(row.get("lambdaCmd"))
    lreal = to_float(row.get("lambdaReal"))
    rpm = to_float(row.get("rpm")) or 0.0

    c_lcmd = lcmd is not None and lcmd >= 1.85 and rpm > 1100.0
    c_rel = rel_tps is not None and rel_tps <= 2.5
    c_tps = tps is not None and tps <= 1.5
    c_low = (
        tps is not None
        and tps <= 15.0
        and load is not None
        and load <= 18.0
        and (
            (stft is not None and stft == 0.0)
            or (lreal is not None and lreal >= 1.1)
        )
    )
    return c_lcmd, c_rel, c_tps, c_low


def format_duration(seconds: float) -> str:
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m}m {s:02d}s"


def section(title: str) -> None:
    print(f"\n{'=' * 72}")
    print(title)
    print("=" * 72)


def analyze(path: Path) -> int:
    if not path.exists() or not path.is_file():
        print(f"Erro: arquivo nao encontrado: {path}", file=sys.stderr)
        return 1

    size_bytes = path.stat().st_size
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        print(f"Erro: JSON invalido ({exc})", file=sys.stderr)
        return 1

    if not isinstance(data, dict):
        print("Erro: formato de backup inesperado (raiz nao e objeto JSON).", file=sys.stderr)
        return 1

    sessions_raw = data.get("sessions") or []
    sessions = sorted(
        [s for s in sessions_raw if isinstance(s, dict)],
        key=lambda s: parse_ts(s.get("startedAt")) or 0.0,
    )
    refuels_raw = data.get("refuels") or []
    refuels = sorted(
        [rf for rf in refuels_raw if isinstance(rf, dict)],
        key=lambda rf: parse_ts(rf.get("ts")) or 0.0,
    )
    vehicles = data.get("allVehicles") or ([data["vehicle"]] if isinstance(data.get("vehicle"), dict) else [])
    total_rows = sum(len(s.get("rows") or []) for s in sessions)

    # 1. Metadados
    section("1. METADADOS DO ARQUIVO (PRIVACY-SAFE: SEM COORDENADAS GPS)")
    print(f"Arquivo       : {path.name} ({size_bytes / (1024 * 1024):.2f} MB)")
    print(f"Aplicativo    : {data.get('app', 'N/D')}  |  Versao: {data.get('version', 'N/D')}")
    print(f"Exportado em  : {data.get('exportedAt', 'N/D')}")
    if sessions:
        print(
            f"Periodo       : {fmt_date_br(sessions[0].get('startedAt'))} "
            f"ate {fmt_date_br(sessions[-1].get('endedAt') or sessions[-1].get('startedAt'))}"
        )
    print(f"Veiculos      : {len(vehicles)}")
    for vh in vehicles:
        if not isinstance(vh, dict):
            continue
        pids = vh.get("supportedPids") or []
        print(
            f"  - {vh.get('nickname') or vh.get('model') or 'Sem nome'} "
            f"({vh.get('brand', '')} {vh.get('model', '')}, {vh.get('displacement', '?')}L, "
            f"{vh.get('transmission', '?')}, {len(pids)} PIDs)"
        )
    print(f"Abastecimentos: {len(refuels)}")
    print(f"Sessoes       : {len(sessions)}")
    print(f"Total amostras: {total_rows:,}".replace(",", "."))

    # Per-session & per-row aggregation
    pids_0131: list[float] = []
    sessions_with_0131 = 0
    reason_counts: Counter[str] = Counter()
    dist_obd_total_raw = 0.0
    dist_obd_total_clamped = 0.0
    dist_gps_total = 0.0
    short_obd = 0
    short_gps = 0
    no_gps_sessions = 0
    partida_handoffs_15s = 0
    partida_handoffs_30s = 0
    killed_mid_drive: list[dict[str, Any]] = []
    gps_froze_sessions: list[dict[str, Any]] = []
    teleport_jumps: list[dict[str, Any]] = []

    tps_valid: list[float] = []
    tps_zero_rows = 0
    tps_counter: Counter[float] = Counter()
    pedal_valid: list[float] = []
    rel_tps_present = 0

    old_cut_rows = 0
    old_cut_s = 0.0
    new_cut_rows = 0
    new_cut_s = 0.0
    cut_by_lcmd_rows = 0
    cut_by_rel_rows = 0
    cut_by_tps_rows = 0
    cut_by_low_rows = 0

    total_time_s = 0.0
    idle_time_s = 0.0
    moving_time_s = 0.0
    running_rows = 0
    idle_rows_spd0 = 0
    idle_rows_spd2 = 0
    rpm_bands: Counter[str] = Counter()

    coolants_valid: list[float] = []
    coolant_zero_rows = 0
    sec_to_80: list[float] = []
    volts_running: list[float] = []
    volts_low_13_all = 0
    volts_low_13_sustained = 0
    volts_zero_rows = 0
    ve_values: list[float] = []

    session_coords_bounds: list[tuple[dict[str, Any], tuple[float, float] | None, tuple[float, float] | None]] = []

    for idx, s in enumerate(sessions):
        rows = [r for r in (s.get("rows") or []) if isinstance(r, dict)]
        reason = str(s.get("reason") or "(sem motivo)")
        reason_counts[reason] += 1

        sec80 = to_float(s.get("secTo80"))
        if sec80 is not None and sec80 > 0:
            sec_to_80.append(sec80)

        s_start_ts = parse_ts(s.get("startedAt"))
        has_0131 = False
        first_coord: tuple[float, float] | None = None
        last_coord: tuple[float, float] | None = None
        prev_coord: tuple[float, float] | None = None
        prev_coord_ts: float | None = None
        prev_ts: float | None = None

        d_obd_raw = 0.0
        d_obd_clamped = 0.0
        d_gps = 0.0
        max_gps_stale_moving = 0.0

        for r in rows:
            ts = parse_ts(r.get("ts"))
            spd = to_float(r.get("speed")) or 0.0
            rpm = to_float(r.get("rpm")) or 0.0
            tps = to_float(r.get("tps"))
            rel_tps = to_float(r.get("relTps"))
            pedal = to_float(r.get("pedal"))
            cool = to_float(r.get("coolant"))
            volt = to_float(r.get("ecuVolt"))
            ve = to_float(r.get("vePct"))
            d0131 = to_float(r.get("ecuDist0131"))

            if d0131 is not None and d0131 > 0:
                pids_0131.append(d0131)
                has_0131 = True

            if tps is not None:
                if tps == 0.0:
                    tps_zero_rows += 1
                else:
                    tps_valid.append(tps)
                    tps_counter[round(tps, 1)] += 1
            if rel_tps is not None:
                rel_tps_present += 1
            if pedal is not None and pedal > 0.0:
                pedal_valid.append(pedal)

            if cool is not None:
                if cool <= 0.0:
                    coolant_zero_rows += 1
                elif cool > -40.0:
                    coolants_valid.append(cool)

            if volt is not None:
                if volt <= 0.0:
                    volts_zero_rows += 1
                elif rpm > 550.0 and volt > 5.0:
                    volts_running.append(volt)
                    if volt < 13.0:
                        volts_low_13_all += 1
                        if s_start_ts is not None and ts is not None and (ts - s_start_ts) > 15.0:
                            volts_low_13_sustained += 1

            if ve is not None and 0.0 < ve < 200.0:
                ve_values.append(ve)

            if rpm > 300.0:
                running_rows += 1
                if spd == 0.0:
                    idle_rows_spd0 += 1
                if spd <= 2.0:
                    idle_rows_spd2 += 1
                if rpm < 1000.0:
                    rpm_bands["< 1000"] += 1
                elif rpm < 2000.0:
                    rpm_bands["1000-1999"] += 1
                elif rpm < 3000.0:
                    rpm_bands["2000-2999"] += 1
                elif rpm < 4000.0:
                    rpm_bands["3000-3999"] += 1
                else:
                    rpm_bands["4000+"] += 1

            dt = 0.0
            if prev_ts is not None and ts is not None and ts > prev_ts:
                raw_dt = ts - prev_ts
                d_obd_raw += spd * (raw_dt / 3600.0)
                if raw_dt <= 15.0:
                    dt = raw_dt
                    d_obd_clamped += spd * (dt / 3600.0)
                    total_time_s += dt
                    if spd <= 2.0:
                        idle_time_s += dt
                    else:
                        moving_time_s += dt
                else:
                    d_obd_clamped += spd * (1.0 / 3600.0)

            old_c = is_cutoff_old(r)
            c_lcmd, c_rel, c_tps, c_low = is_cutoff_fixed_detail(r)
            new_c = c_lcmd or c_rel or c_tps or c_low
            if old_c:
                old_cut_rows += 1
                old_cut_s += dt
            if new_c:
                new_cut_rows += 1
                new_cut_s += dt
            if c_lcmd:
                cut_by_lcmd_rows += 1
            if c_rel:
                cut_by_rel_rows += 1
            if c_tps:
                cut_by_tps_rows += 1
            if c_low:
                cut_by_low_rows += 1

            coord = valid_coords(r)
            if coord is not None:
                if first_coord is None:
                    first_coord = coord
                last_coord = coord
                if prev_coord is not None:
                    step_m = haversine_m(prev_coord[0], prev_coord[1], coord[0], coord[1])
                    if step_m < 2000.0:
                        d_gps += step_m / 1000.0
                    if coord != prev_coord:
                        prev_coord = coord
                        prev_coord_ts = ts
                    elif ts is not None and prev_coord_ts is not None and spd >= 15.0:
                        stale = ts - prev_coord_ts
                        if stale > max_gps_stale_moving:
                            max_gps_stale_moving = stale
                else:
                    prev_coord = coord
                    prev_coord_ts = ts

            if ts is not None:
                prev_ts = ts

        if has_0131:
            sessions_with_0131 += 1
        dist_obd_total_raw += d_obd_raw
        dist_obd_total_clamped += d_obd_clamped
        dist_gps_total += d_gps

        if d_obd_clamped < 0.1:
            short_obd += 1
        if d_gps < 0.1:
            short_gps += 1
        if first_coord is None:
            no_gps_sessions += 1

        session_coords_bounds.append((s, first_coord, last_coord))

        if max_gps_stale_moving >= 15.0:
            gps_froze_sessions.append({
                "label": s.get("label") or fmt_date_br(s.get("startedAt")),
                "reason": reason,
                "max_stale_s": max_gps_stale_moving,
                "obd_km": d_obd_clamped,
            })

        next_s = sessions[idx + 1] if idx + 1 < len(sessions) else None
        gap_to_next: float | None = None
        if next_s is not None:
            t_end = parse_ts(s.get("endedAt")) or (parse_ts(rows[-1].get("ts")) if rows else None)
            t_next = parse_ts(next_s.get("startedAt"))
            if t_end is not None and t_next is not None:
                gap_to_next = t_next - t_end

        is_handoff_15 = (
            reason == "Partida do motor"
            and next_s is not None
            and str(next_s.get("reason") or "") != "Partida do motor"
            and gap_to_next is not None
            and gap_to_next < 15.0
        )
        is_handoff_30 = (
            reason == "Partida do motor"
            and next_s is not None
            and str(next_s.get("reason") or "") != "Partida do motor"
            and gap_to_next is not None
            and gap_to_next < 30.0
        )
        if is_handoff_15:
            partida_handoffs_15s += 1
        if is_handoff_30:
            partida_handoffs_30s += 1

        if rows:
            last_spd = to_float(rows[-1].get("speed")) or 0.0
            if last_spd >= 10.0 and not is_handoff_15:
                final_stale_s: float | None = None
                lc = valid_coords(rows[-1])
                last_ts = parse_ts(rows[-1].get("ts"))
                if lc is not None and last_ts is not None:
                    first_same_ts = last_ts
                    for rr in reversed(rows):
                        rc = valid_coords(rr)
                        rts = parse_ts(rr.get("ts"))
                        if rc == lc and rts is not None:
                            first_same_ts = rts
                        else:
                            break
                    final_stale_s = last_ts - first_same_ts
                killed_mid_drive.append({
                    "label": s.get("label") or fmt_date_br(s.get("startedAt")),
                    "reason": reason,
                    "last_spd": last_spd,
                    "obd_km": d_obd_clamped,
                    "final_stale_s": final_stale_s,
                    "gap_s": gap_to_next,
                })

    # Teleport jumps (> 300m between consecutive sessions)
    for i in range(len(session_coords_bounds) - 1):
        s1, _, c_end = session_coords_bounds[i]
        s2, c_start, _ = session_coords_bounds[i + 1]
        if c_end is not None and c_start is not None:
            dist_m = haversine_m(c_end[0], c_end[1], c_start[0], c_start[1])
            if dist_m > 300.0:
                teleport_jumps.append({
                    "from": s1.get("label") or fmt_date_br(s1.get("startedAt")),
                    "to": s2.get("label") or fmt_date_br(s2.get("startedAt")),
                    "dist_m": dist_m,
                })

    # 2. Odometro real vs gravado
    section("2. ODOMETRO REAL (PID 0131) VS. DISTANCIA GRAVADA")
    if pids_0131:
        odo_min, odo_max = min(pids_0131), max(pids_0131)
        odo_delta = odo_max - odo_min
        lost_obd = max(0.0, odo_delta - dist_obd_total_clamped)
        lost_obd_pct = (lost_obd / odo_delta * 100.0) if odo_delta > 0 else 0.0
        lost_gps = max(0.0, odo_delta - dist_gps_total)
        lost_gps_pct = (lost_gps / odo_delta * 100.0) if odo_delta > 0 else 0.0
        print(f"Sessoes c/ 0131 : {sessions_with_0131}/{len(sessions)}")
        print(f"PID 0131        : {odo_min:.0f} km -> {odo_max:.0f} km  (Delta real: {odo_delta:.1f} km)")
        print(f"dist_obd (dt<=15s): {dist_obd_total_clamped:.2f} km  |  perdidos vs 0131: {lost_obd:.1f} km ({lost_obd_pct:.1f}%)")
        print(f"dist_obd (bruto)  : {dist_obd_total_raw:.2f} km")
        print(f"dist_gps (Hav.)   : {dist_gps_total:.2f} km  |  perdidos vs 0131: {lost_gps:.1f} km ({lost_gps_pct:.1f}%)")
    else:
        print("PID 0131        : indisponivel nas amostras.")
        print(f"dist_obd (dt<=15s): {dist_obd_total_clamped:.2f} km")
        print(f"dist_gps (Hav.)   : {dist_gps_total:.2f} km")

    # 3. Sessoes duplicadas / cortes em movimento
    section("3. INTEGRIDADE DE SESSOES & CORTES EM MOVIMENTO")
    partida_count = reason_counts.get("Partida do motor", 0)
    partida_pct = (partida_count / len(sessions) * 100.0) if sessions else 0.0
    print("Contagem por motivo:")
    for reason, cnt in reason_counts.most_common():
        print(f"  - {reason}: {cnt} ({cnt / max(1, len(sessions)) * 100.0:.1f}%)")
    print(f"Duplicadas 'Partida do motor': {partida_count}/{len(sessions)} ({partida_pct:.1f}%)")
    print(f"  Handoffs Partida->Rota (<15s): {partida_handoffs_15s}  |  (<30s): {partida_handoffs_30s}")
    print(f"Viagens curtas (< 0.1 km OBD): {short_obd}/{len(sessions)}")
    print(f"Viagens curtas (< 0.1 km GPS): {short_gps}/{len(sessions)}")
    print(f"Cortes em movimento (ult. vel >= 10 km/h, excl. handoff Partida <15s): {len(killed_mid_drive)}")
    for item in killed_mid_drive:
        stale_str = f"{item['final_stale_s']:.1f}s" if item["final_stale_s"] is not None else "N/D"
        gap_str = f"{item['gap_s']:.1f}s" if item["gap_s"] is not None else "fim"
        print(
            f"  * {item['label']} | {item['last_spd']:.0f} km/h | "
            f"{item['obd_km']:.2f} km | gpsStale final: {stale_str} | gap prox: {gap_str}"
        )

    # 4. GPS freeze & teleporte
    section("4. DIAGNOSTICO DE GPS (CONGELAMENTOS E TELEPORTES — SEM COORDS)")
    print(f"Sessoes sem GPS valido             : {no_gps_sessions}/{len(sessions)}")
    print(f"Sessoes c/ GPS congelado (>=15s @ >=15 km/h): {len(gps_froze_sessions)}")
    for item in gps_froze_sessions:
        print(
            f"  * {item['label']} | max stale: {item['max_stale_s']:.1f}s | "
            f"{item['obd_km']:.2f} km | {item['reason']}"
        )
    print(f"Teleportes (>300m entre sessoes consecutivas): {len(teleport_jumps)}")
    for item in teleport_jumps:
        print(
            f"  * {item['from']} -> {item['to']}: {item['dist_m'] / 1000.0:.2f} km ({item['dist_m']:.0f} m)"
        )

    # 5. Cut-off antigo vs corrigido
    section("5. CUT-OFF (REGRA ANTIGA VS. REGRA CORRIGIDA)")
    if tps_valid:
        tps_mode, tps_mode_n = tps_counter.most_common(1)[0]
        print(
            f"TPS valido (excl. {tps_zero_rows} sentinela=0): "
            f"min={min(tps_valid):.1f}% | moda={tps_mode:.1f}% ({tps_mode_n}x) | max={max(tps_valid):.1f}%"
        )
    if pedal_valid:
        print(f"Pedal (PID 0149) >0: min={min(pedal_valid):.1f}% | max={max(pedal_valid):.1f}%")
    print(f"Amostras com relTps (PID 0145): {rel_tps_present}/{total_rows}")
    old_pct_rows = old_cut_rows / max(1, total_rows) * 100.0
    new_pct_rows = new_cut_rows / max(1, total_rows) * 100.0
    old_pct_time = old_cut_s / max(1.0, total_time_s) * 100.0
    new_pct_time = new_cut_s / max(1.0, total_time_s) * 100.0
    print(f"Regra ANTIGA (tps<=1.5) : {old_cut_rows:6d} amostras ({old_pct_rows:5.2f}%) | {format_duration(old_cut_s)} ({old_pct_time:5.2f}% do tempo)")
    print(f"Regra CORRIGIDA (uniao) : {new_cut_rows:6d} amostras ({new_pct_rows:5.2f}%) | {format_duration(new_cut_s)} ({new_pct_time:5.2f}% do tempo)")
    print(f"  - lambdaCmd>=1.85 & rpm>1100         : {cut_by_lcmd_rows} amostras")
    print(f"  - relTps<=2.5 (PID 0145)             : {cut_by_rel_rows} amostras")
    print(f"  - tps<=1.5                           : {cut_by_tps_rows} amostras")
    print(f"  - tps<=15 & load<=18 & (stft=0|l>=1.1): {cut_by_low_rows} amostras")

    # 6. Combustivel & STFT por leva
    section("6. COMBUSTIVEL & STFT POR LEVA (CLOSED LOOP >= 72°C, SEM CUT-OFF)")
    all_warm_excl: list[float] = []
    all_warm_incl: list[float] = []
    for s in sessions:
        for r in (s.get("rows") or []):
            if not isinstance(r, dict):
                continue
            cool = to_float(r.get("coolant"))
            stft = to_float(r.get("stft"))
            lcmd = to_float(r.get("lambdaCmd"))
            if r.get("fuelSys") == "Closed Loop" and cool is not None and cool >= 72.0 and stft is not None:
                all_warm_incl.append(stft)
                if lcmd is None or lcmd < 1.5:
                    all_warm_excl.append(stft)

    base_excl = statistics.mean(all_warm_excl) if all_warm_excl else 0.0
    base_incl = statistics.mean(all_warm_incl) if all_warm_incl else 0.0
    print(f"Media global (sem cut-off lambdaCmd<1.5, n={len(all_warm_excl)}): {base_excl:+.2f}%")
    print(f"Media global (incl. cut-off, referencia, n={len(all_warm_incl)}): {base_incl:+.2f}%")

    if refuels:
        print("\nLevas de abastecimento:")
        prev_batch_avg: float | None = None
        for i, rf in enumerate(refuels):
            t0 = parse_ts(rf.get("ts")) or 0.0
            t1 = parse_ts(refuels[i + 1].get("ts")) if i + 1 < len(refuels) else float("inf")
            vals_excl: list[float] = []
            vals_incl: list[float] = []
            for s in sessions:
                st = parse_ts(s.get("startedAt")) or 0.0
                if t0 <= st < t1:
                    for r in (s.get("rows") or []):
                        if not isinstance(r, dict):
                            continue
                        cool = to_float(r.get("coolant"))
                        stft = to_float(r.get("stft"))
                        lcmd = to_float(r.get("lambdaCmd"))
                        if r.get("fuelSys") == "Closed Loop" and cool is not None and cool >= 72.0 and stft is not None:
                            vals_incl.append(stft)
                            if lcmd is None or lcmd < 1.5:
                                vals_excl.append(stft)
            lbl = rf.get("label") or fmt_date_br(rf.get("ts"))
            station = rf.get("stationName") or "(sem posto)"
            ftype = rf.get("fuelType") or ""
            liters = to_float(rf.get("liters"))
            lit_str = f"{liters:.2f}L" if liters is not None else "N/D"
            if vals_excl:
                avg = statistics.mean(vals_excl)
                d_base = avg - base_excl
                d_prev_str = f"{avg - prev_batch_avg:+.2f}%" if prev_batch_avg is not None else "  --  "
                avg_incl = statistics.mean(vals_incl)
                prev_batch_avg = avg
                print(
                    f"  [{i + 1}] {lbl} | {station} ({ftype}, {lit_str}) | n={len(vals_excl):5d} | "
                    f"STFT={avg:+.2f}% (incl cut: {avg_incl:+.2f}%) | "
                    f"vs global={d_base:+.2f}% | vs ant.={d_prev_str}"
                )
            else:
                print(f"  [{i + 1}] {lbl} | {station} ({ftype}, {lit_str}) | sem amostras quentes")
    else:
        print("Nenhum abastecimento registrado no backup.")

    # 7. Saude do motor
    section("7. SAUDE DO MOTOR, ALTERNADOR & PERFIL DE USO")
    if coolants_valid:
        print(
            f"Temperatura agua : min={min(coolants_valid):.0f}°C | max={max(coolants_valid):.0f}°C | "
            f"p95={percentile(coolants_valid, 95):.0f}°C (excl. {coolant_zero_rows} sentinela<=0)"
        )
    if sec_to_80:
        print(
            f"Aquecimento ->80°C (n={len(sec_to_80)}): mediana={statistics.median(sec_to_80):.0f}s | "
            f"media={statistics.mean(sec_to_80):.1f}s | min={min(sec_to_80):.0f}s | max={max(sec_to_80):.0f}s"
        )
    if volts_running:
        print(
            f"Alternador/Bateria (RPM>550, n={len(volts_running)}): "
            f"min={min(volts_running):.2f}V | media={statistics.mean(volts_running):.2f}V | max={max(volts_running):.2f}V"
        )
        print(
            f"  Amostras <13.0V : {volts_low_13_all} total | "
            f"{volts_low_13_sustained} apos >15s de sessao (excl. {volts_zero_rows} sentinela<=0)"
        )
    if ve_values:
        print(
            f"Eficiencia Volum. (VE%): media={statistics.mean(ve_values):.1f}% | p95={percentile(ve_values, 95):.1f}%"
        )
    if total_time_s > 0:
        print(
            f"Tempo total analisado  : {format_duration(total_time_s)} ({total_time_s / 3600.0:.2f} h)"
        )
        print(
            f"Marcha lenta vs Movim. (tempo, vel<=2 km/h): "
            f"{idle_time_s / total_time_s * 100.0:.1f}% parado | "
            f"{moving_time_s / total_time_s * 100.0:.1f}% movendo"
        )
    if running_rows > 0:
        print(
            f"Marcha lenta (amostras): vel==0: {idle_rows_spd0 / running_rows * 100.0:.1f}% | "
            f"vel<=2: {idle_rows_spd2 / running_rows * 100.0:.1f}%"
        )
        print("Faixas de RPM (RPM > 300):")
        for band in ("< 1000", "1000-1999", "2000-2999", "3000-3999", "4000+"):
            cnt = rpm_bands.get(band, 0)
            print(f"  - {band:>9s}: {cnt:6d} ({cnt / running_rows * 100.0:5.1f}%)")

    # 8. Motor Quimico v2/v3 Universal (STFT+LTFT, PID 0152, Purga 15km/1.5L e Desconvolucao)
    section("8. MOTOR QUIMICO V2/V3 UNIVERSAL (STFT+LTFT, PID 0152, PURGA 15 KM/1.5 L)")
    purge_km = 15.0
    purge_liters = 1.5
    odo_offset = to_float(data.get("odoOffset"))
    active_vehicle = data.get("vehicle") if isinstance(data.get("vehicle"), dict) else (vehicles[0] if vehicles and isinstance(vehicles[0], dict) else {})
    stft_baseline = to_float(active_vehicle.get("stftBaseline")) or 0.0

    regime_cruise: list[float] = []
    regime_idle: list[float] = []
    regime_accel_cl: list[float] = []
    regime_accel_all: list[float] = []
    ltft_present = 0
    eth0152_all: list[float] = []

    for s in sessions:
        prev_tps: float | None = None
        for r in (s.get("rows") or []):
            if not isinstance(r, dict):
                continue
            tps = to_float(r.get("tps"))
            total_trim, stft, ltft = compute_total_trim(r)
            eth0152 = to_float(r.get("ethanolSensorPct"))
            if ltft is not None:
                ltft_present += 1
            if eth0152 is not None and 0.0 <= eth0152 <= 100.0:
                eth0152_all.append(eth0152)
            if stft is not None and total_trim is not None:
                if is_steady_cruise_sample(r, prev_tps):
                    regime_cruise.append(total_trim)
                if is_warm_idle_sample(r):
                    regime_idle.append(total_trim)
                if is_accel_high_load_sample(r, prev_tps):
                    regime_accel_all.append(total_trim)
                    if r.get("fuelSys") == "Closed Loop":
                        regime_accel_cl.append(total_trim)
            if tps is not None:
                prev_tps = tps

    trim_label = "STFT+LTFT" if ltft_present > 0 else "STFT"
    print(f"Baseline {trim_label} veiculo: {stft_baseline:+.2f}%  |  odoOffset: {f'{odo_offset:.0f} km' if odo_offset is not None else 'N/D'}")
    print(
        f"Sensores extras      : LTFT (PID 0107)={ltft_present}/{total_rows} | "
        f"Sensor Etanol (PID 0152)={len(eth0152_all)}/{total_rows}"
    )
    if eth0152_all:
        print(f"  PID 0152 leitura   : min={min(eth0152_all):.0f}% | mediana={statistics.median(eth0152_all):.0f}% | max={max(eth0152_all):.0f}%")
    print(f"\nRegimes de {trim_label} (motor >= 80°C):")
    print(f"  {'Regime':<34s} {'n':>6s} {'Media':>8s} {'Mediana':>8s} {'Trim15%':>8s} {'IQR':>7s}")
    print(f"  {'-' * 34} {'-' * 6} {'-' * 8} {'-' * 8} {'-' * 8} {'-' * 7}")
    for label_r, vals_r in (
        ("Cruzeiro estavel (CL, l 0.97-1.03)", regime_cruise),
        ("Marcha lenta quente (CL, <=2km/h)", regime_idle),
        ("Aceler./Carga alta (CL)", regime_accel_cl),
        ("Aceler./Carga alta (todos status)", regime_accel_all),
    ):
        rs = robust_stats(vals_r)
        if rs is None:
            print(f"  {label_r:<34s} {0:>6d} {'N/D':>8s} {'N/D':>8s} {'N/D':>8s} {'N/D':>7s}")
        else:
            print(
                f"  {label_r:<34s} {int(rs['n']):>6d} "
                f"{rs['mean']:+7.2f}% {rs['med']:+7.2f}% {rs['trim15']:+7.2f}% {rs['iqr']:6.2f}%"
            )

    cruise_stats_all = robust_stats(regime_cruise)
    idle_stats_all = robust_stats(regime_idle)
    global_idle_cruise_diff: float | None = None
    if cruise_stats_all and idle_stats_all:
        global_idle_cruise_diff = float(idle_stats_all["med"]) - float(cruise_stats_all["med"])
        diag_txt = (
            "ALERTA (> +6.0%): possivel entrada falsa de ar / vacuo"
            if global_idle_cruise_diff > 6.0
            else "OK (<= +6.0%)"
        )
        print(
            f"\nDiagnostico Lenta vs. Cruzeiro (global): "
            f"{idle_stats_all['med']:+.2f}% - ({cruise_stats_all['med']:+.2f}%) = {global_idle_cruise_diff:+.2f}%  ->  {diag_txt}"
        )

    latest_batch_idle_diff: float | None = None
    # Matching cronologico por ancora PID 0131 (+-24h) com fallback por janela temporal
    if refuels:
        batch_sessions: dict[int, list[dict[str, Any]]] = {i: [] for i in range(len(refuels))}
        for s in sessions:
            s_ts = parse_ts(s.get("startedAt")) or 0.0
            rows_s = [r for r in (s.get("rows") or []) if isinstance(r, dict)]
            first_0131 = next(
                (to_float(r.get("ecuDist0131")) for r in rows_s if (to_float(r.get("ecuDist0131")) or 0.0) > 0.0),
                None,
            )
            s_odo = (first_0131 + odo_offset) if (first_0131 is not None and odo_offset is not None) else None
            matched_idx: int | None = None
            for i, rf in enumerate(refuels):
                t0 = parse_ts(rf.get("ts")) or 0.0
                t1 = parse_ts(refuels[i + 1].get("ts")) if i + 1 < len(refuels) else float("inf")
                rodo = to_float(rf.get("odoKm")) or 0.0
                nodo = to_float(refuels[i + 1].get("odoKm")) if i + 1 < len(refuels) else 0.0
                near_window = (t0 - 86400.0) <= s_ts <= ((t1 + 86400.0) if math.isfinite(t1) else float("inf"))
                if s_odo is not None and rodo > 0.0 and near_window:
                    upper_ok = (s_odo < nodo) if nodo > rodo else True
                    if s_odo >= rodo and upper_ok:
                        matched_idx = i
                        break
                if t0 <= s_ts < t1 and matched_idx is None:
                    matched_idx = i
            if matched_idx is not None:
                batch_sessions[matched_idx].append(s)

        print(f"\nLevas pos-purga (>= {purge_km:.0f} km ou >= {purge_liters:.1f} L queimados) + desconvolucao:")
        prev_tank_eth: int | None = None
        prev_rep_stft: float | None = None
        for i, rf in enumerate(refuels):
            b_sess = batch_sessions[i]
            cum_km = 0.0
            cum_l = 0.0
            pp_steady: list[float] = []
            pp_idle: list[float] = []
            all_steady: list[float] = []
            all_idle: list[float] = []
            pp_eth0152: list[float] = []
            all_eth0152: list[float] = []
            batch_has_ltft = False
            for s in b_sess:
                prev_ts_b: float | None = None
                prev_tps_b: float | None = None
                for r in (s.get("rows") or []):
                    if not isinstance(r, dict):
                        continue
                    ts_b = parse_ts(r.get("ts"))
                    spd_b = to_float(r.get("speed")) or 0.0
                    flh_b = to_float(r.get("fuelLh")) or 0.0
                    if prev_ts_b is not None and ts_b is not None and ts_b > prev_ts_b:
                        dt_b = ts_b - prev_ts_b
                        if dt_b <= 15.0:
                            cum_km += spd_b * (dt_b / 3600.0)
                            cum_l += flh_b * (dt_b / 3600.0)
                    if ts_b is not None:
                        prev_ts_b = ts_b
                    purged = (cum_km >= purge_km) or (cum_l >= purge_liters)
                    total_b, stft_b, ltft_b = compute_total_trim(r)
                    eth_b = to_float(r.get("ethanolSensorPct"))
                    if ltft_b is not None:
                        batch_has_ltft = True
                    if eth_b is not None and 0.0 <= eth_b <= 100.0:
                        all_eth0152.append(eth_b)
                        if purged:
                            pp_eth0152.append(eth_b)
                    tps_b = to_float(r.get("tps"))
                    if stft_b is not None and total_b is not None:
                        if is_steady_cruise_sample(r, prev_tps_b):
                            all_steady.append(total_b)
                            if purged:
                                pp_steady.append(total_b)
                        if is_warm_idle_sample(r):
                            all_idle.append(total_b)
                            if purged:
                                pp_idle.append(total_b)
                    if tps_b is not None:
                        prev_tps_b = tps_b

            lbl = rf.get("label") or fmt_date_br(rf.get("ts"))
            station = rf.get("stationName") or "(sem posto)"
            v_new = to_float(rf.get("liters")) or 0.0
            v_old = to_float(rf.get("preTankLiters"))
            if v_old is None:
                bars = to_float(rf.get("preTankBars")) or 2.5
                v_old = bars * 2.5 + 3.45
            anchor_tag = "0131" if ((to_float(rf.get("odoKm")) or 0.0) > 0.0 and odo_offset is not None) else "hora"

            st_pp = robust_stats(pp_steady)
            st_use = st_pp if (st_pp is not None and int(st_pp["n"]) >= 15) else robust_stats(all_steady)
            purge_ok = st_pp is not None and int(st_pp["n"]) >= 15
            idle_use = robust_stats(pp_idle if pp_idle else all_idle)
            eth_sens_use = pp_eth0152 if len(pp_eth0152) >= 3 else all_eth0152

            if eth_sens_use:
                tank_eth = int(round(statistics.median(eth_sens_use)))
                tank_gas = 100 - tank_eth
                source_tag = "ECU_0152"
                conf = "Alta" if len(pp_eth0152) >= 3 else "Media (pre-purga)"
                if prev_tank_eth is not None and v_new > 0.0:
                    raw_iso = ((v_old + v_new) * tank_eth - v_old * prev_tank_eth) / v_new
                    iso_eth = int(min(100, max(0, round(raw_iso))))
                    iso_str = f"E{iso_eth} ({100 - iso_eth}% Gas / {iso_eth}% Alc)"
                else:
                    iso_str = "indisponivel (1a leva)"
                print(
                    f"  [{i + 1}] {lbl} | {station} (ancora={anchor_tag}, fonte={source_tag}, {len(b_sess)} sess, {cum_km:.1f} km / {cum_l:.2f} L)"
                )
                print(
                    f"      Sensor Flex PID 0152: n={len(eth_sens_use)} | conf={conf} | "
                    f"Tanque: E{tank_eth} ({tank_gas}% Gas / {tank_eth}% Alc) | Posto isolado: {iso_str}"
                )
                prev_tank_eth = tank_eth
            elif st_use is not None:
                rep = float(st_use["rep"])
                iqr = float(st_use["iqr"])
                n_use = int(st_use["n"])
                source_tag = "STFT_LTFT" if batch_has_ltft else "STFT"
                conf = confidence_label(n_use, iqr) if purge_ok else "Baixa (pre-purga)"
                tank_eth = estimate_ethanol_pct(rep, stft_baseline)
                tank_gas = 100 - tank_eth
                d_prev = f"{rep - prev_rep_stft:+.2f}%" if prev_rep_stft is not None else "  --  "
                if prev_tank_eth is not None and v_new > 0.0:
                    raw_iso = ((v_old + v_new) * tank_eth - v_old * prev_tank_eth) / v_new
                    iso_eth = int(min(65, max(18, round(raw_iso))))
                    iso_str = f"E{iso_eth} ({100 - iso_eth}% Gas / {iso_eth}% Alc)"
                else:
                    iso_str = "indisponivel (1a leva)"
                idle_diff_str = ""
                if idle_use is not None:
                    diff_b = float(idle_use["med"]) - float(st_use["med"])
                    latest_batch_idle_diff = diff_b
                    hint_b = " [ALERTA vacuo]" if diff_b > 6.0 else ""
                    idle_diff_str = f" | lenta-cruz={diff_b:+.2f}%{hint_b}"
                print(
                    f"  [{i + 1}] {lbl} | {station} (ancora={anchor_tag}, fonte={source_tag}, {len(b_sess)} sess, {cum_km:.1f} km / {cum_l:.2f} L)"
                )
                print(
                    f"      Pos-purga steady: n={n_use} | med={st_use['med']:+.2f}% | trim15={st_use['trim15']:+.2f}% | "
                    f"rep={rep:+.2f}% (vs ant.={d_prev}) | IQR={iqr:.2f}% | conf={conf}{idle_diff_str}"
                )
                print(
                    f"      Tanque (bruto ref. {stft_baseline:+.1f}%): E{tank_eth} ({tank_gas}% Gas / {tank_eth}% Alc) | "
                    f"Posto isolado (vOld={v_old:.1f}L, vNew={v_new:.2f}L): {iso_str}"
                )
                prev_tank_eth = tank_eth
                prev_rep_stft = rep
            else:
                print(f"  [{i + 1}] {lbl} | {station} ({len(b_sess)} sess, {cum_km:.1f} km / {cum_l:.2f} L) | sem amostras cruzeiro")

    # 9. Saude do Motor (0-100) — 4 pilares (25% cada)
    section("9. SAUDE DO MOTOR (SCORE 0-100 — 4 PILARES x 25%)")
    tips: list[str] = []

    # Pilar 1: Termico
    cool_max = max(coolants_valid) if coolants_valid else 90.0
    warn_near_max = 98.0
    temp_pts = 50.0 if cool_max <= warn_near_max else max(10.0, 50.0 - (cool_max - warn_near_max) * 5.0)
    if sec_to_80:
        warm_med = float(statistics.median(sec_to_80))
        if warm_med <= 240.0:
            warm_pts = 50.0
        elif warm_med <= 420.0:
            warm_pts = 50.0 - (warm_med - 240.0) / 180.0 * 20.0
        elif warm_med <= 600.0:
            warm_pts = 30.0 - (warm_med - 420.0) / 180.0 * 15.0
        else:
            warm_pts = 10.0
    else:
        warm_med = None
        warm_pts = 40.0
    p_thermal = clamp(temp_pts + warm_pts)
    if cool_max > warn_near_max:
        tips.append(f"Temperatura maxima elevada ({cool_max:.0f}°C): verifique ventoinha, aditivo e radiador.")
    if warm_med is not None and warm_med > 300.0:
        tips.append(f"Aquecimento lento ate 80°C (mediana {warm_med:.0f}s): monitore valvula termostatica.")

    # Pilar 2: Eletrico
    if volts_running:
        v_avg = float(statistics.mean(volts_running))
        low_pct = volts_low_13_all / len(volts_running) * 100.0
        if 13.7 <= v_avg <= 14.7:
            v_pts = 60.0
        elif (13.3 <= v_avg < 13.7) or (14.7 < v_avg <= 14.95):
            v_pts = 45.0
        elif (13.0 <= v_avg < 13.3) or (14.95 < v_avg <= 15.2):
            v_pts = 25.0
        else:
            v_pts = 10.0
        low_penalty = min(40.0, low_pct * 20.0)
        p_electrical = clamp(v_pts + (40.0 - low_penalty))
        if low_pct >= 0.2 or volts_low_13_sustained > 0:
            tips.append(
                f"{volts_low_13_all} amostras < 13.0V com motor ligado ({volts_low_13_sustained} apos >15s): "
                f"acompanhe bateria e regulador do alternador sob carga."
            )
    else:
        v_avg = None
        low_pct = 0.0
        p_electrical = 70.0

    # Pilar 3: Injecao
    if cruise_stats_all:
        c_iqr = float(cruise_stats_all["iqr"])
        if c_iqr <= 6.0:
            iqr_pts = 40.0
        elif c_iqr <= 9.0:
            iqr_pts = 34.0
        elif c_iqr <= 12.0:
            iqr_pts = 26.0
        elif c_iqr <= 16.0:
            iqr_pts = 16.0
        else:
            iqr_pts = 8.0
    else:
        c_iqr = None
        iqr_pts = 28.0
    if global_idle_cruise_diff is not None:
        if global_idle_cruise_diff <= 3.0:
            vac_pts = 35.0
        elif global_idle_cruise_diff <= 6.0:
            vac_pts = 28.0
        elif global_idle_cruise_diff <= 9.0:
            vac_pts = 14.0
        else:
            vac_pts = 5.0
    else:
        vac_pts = 25.0
    ve_avg = float(statistics.mean(ve_values)) if ve_values else None
    if ve_avg is None:
        ve_pts = 18.0
    elif ve_avg >= 60.0:
        ve_pts = 25.0
    elif ve_avg >= 50.0:
        ve_pts = 20.0
    elif ve_avg >= 40.0:
        ve_pts = 14.0
    else:
        ve_pts = 8.0
    p_injection = clamp(iqr_pts + vac_pts + ve_pts)
    if c_iqr is not None and c_iqr > 9.0:
        tips.append(f"Dispersao de {trim_label} em cruzeiro alta (IQR {c_iqr:.1f}%): calibre baseline apos tanque cheio.")
    if latest_batch_idle_diff is not None and latest_batch_idle_diff > 6.0:
        tips.append(
            f"Ultima leva com lenta-cruzeiro = {latest_batch_idle_diff:+.2f}% (> +6.0%): "
            f"monitore possivel entrada falsa de ar/vacuo nas proximas viagens."
        )
    elif global_idle_cruise_diff is not None and global_idle_cruise_diff > 6.0:
        tips.append(
            f"Lenta vs. Cruzeiro global em {global_idle_cruise_diff:+.2f}% (> +6.0%): "
            f"verifique mangueiras de vacuo e junta do coletor."
        )

    # Pilar 4: Eficiencia
    idle_pct_time = (idle_time_s / total_time_s * 100.0) if total_time_s > 0 else 25.0
    idle_pts = clamp(50.0 - max(0.0, idle_pct_time - 10.0) * 1.1, 10.0, 50.0)
    cutoff_pts = clamp(10.0 + new_pct_time * 2.5, 10.0, 50.0)
    p_efficiency = clamp(idle_pts + cutoff_pts)
    if idle_pct_time > 25.0:
        tips.append(f"Tempo em marcha lenta em {idle_pct_time:.1f}%: transito parado eleva o consumo medio.")

    total_health = round(0.25 * (p_thermal + p_electrical + p_injection + p_efficiency))
    grade = health_grade(total_health)
    print(f"Score Global : {total_health}/100  ({grade})")
    print(f"  - Termico    : {round(p_thermal):3d}/100  (agua max={cool_max:.0f}°C, med->80°C={f'{warm_med:.0f}s' if warm_med is not None else 'N/D'})")
    print(f"  - Eletrico   : {round(p_electrical):3d}/100  (media={f'{v_avg:.2f}V' if v_avg is not None else 'N/D'}, <13.0V={low_pct:.2f}%)")
    print(
        f"  - Injecao    : {round(p_injection):3d}/100  "
        f"(IQR={f'{c_iqr:.1f}%' if c_iqr is not None else 'N/D'}, "
        f"lenta-cruz={f'{global_idle_cruise_diff:+.2f}%' if global_idle_cruise_diff is not None else 'N/D'}, "
        f"VE={f'{ve_avg:.1f}%' if ve_avg is not None else 'N/D'})"
    )
    print(f"  - Eficiencia : {round(p_efficiency):3d}/100  (parado={idle_pct_time:.1f}%, cut-off={new_pct_time:.1f}%)")
    if tips:
        print("Dicas praticas:")
        for t in tips:
            print(f"  * {t}")
    else:
        print("Dicas praticas: nenhum ponto de atencao detectado.")

    print()
    return 0


def main() -> int:
    configure_stdout()
    parser = argparse.ArgumentParser(
        description="Gera radiografia privacy-safe (sem coordenadas GPS) de backup JSON do OpenOBD Pulse."
    )
    parser.add_argument("backup_json", help="Caminho para o arquivo openobd_pulse_backup_*.json")
    args = parser.parse_args()
    return analyze(Path(os.path.expanduser(args.backup_json)))


if __name__ == "__main__":
    raise SystemExit(main())
