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
