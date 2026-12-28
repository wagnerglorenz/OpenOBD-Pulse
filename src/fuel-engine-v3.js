(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.OpenObdFuelV3 = api;
  }
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this), function () {
  'use strict';

  const BADGE_CLASSES = {
    cyan: 'px-2 py-0.5 rounded-full bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 text-[10px]',
    emerald: 'px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 text-[10px]',
    amber: 'px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40 text-[10px]',
    rose: 'px-2 py-0.5 rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/40 text-[10px]'
  };

  function isFiniteNum(v) {
    return typeof v === 'number' && !Number.isNaN(v) && Number.isFinite(v);
  }

  function escapeXml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function computeTotalFuelTrim(stft, ltft) {
    return (stft || 0) + (typeof ltft === 'number' && !Number.isNaN(ltft) ? ltft : 0);
  }

  function calcMedian(arr) {
    if (!arr || !arr.length) return null;
    const s = [...arr].sort((a, b) => a - b);
    const mid = Math.floor(s.length / 2);
    return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
  }

  function calcTrimmedMean(arr, trimFrac = 0.15) {
    if (!arr || !arr.length) return null;
    const s = [...arr].sort((a, b) => a - b);
    const k = Math.min(Math.floor(s.length * trimFrac), Math.floor((s.length - 1) / 2));
    const slice = s.slice(k, s.length - k);
    if (!slice.length) return s[Math.floor(s.length / 2)];
    return slice.reduce((acc, v) => acc + v, 0) / slice.length;
  }

  function calcIqr(arr) {
    if (!arr || arr.length < 4) return null;
    const s = [...arr].sort((a, b) => a - b);
    const q = (p) => {
      const pos = (s.length - 1) * p;
      const base = Math.floor(pos);
      const rest = pos - base;
      return s[base + 1] !== undefined ? s[base] + rest * (s[base + 1] - s[base]) : s[base];
    };
    return q(0.75) - q(0.25);
  }

  function isSteadyCruiseSample(r, prev) {
    if (!r) return false;
    return (r.coolant || 0) >= 80
      && r.fuelSys === 'Closed Loop'
      && r.lambdaCmd >= 0.97 && r.lambdaCmd <= 1.03
      && (r.speed || 0) >= 20
      && (r.rpm || 0) >= 1400 && (r.rpm || 0) <= 3000
      && (r.load || 0) >= 18 && (r.load || 0) <= 55
      && typeof r.stft === 'number'
      && Math.abs((r.tps || 0) - (prev?.tps ?? r.tps ?? 0)) <= 1.5;
  }

  function isWarmIdleSample(r) {
    if (!r) return false;
    return (r.coolant || 0) >= 80
      && r.fuelSys === 'Closed Loop'
      && r.lambdaCmd >= 0.97 && r.lambdaCmd <= 1.03
      && (r.speed || 0) <= 2
      && (r.rpm || 0) >= 550 && (r.rpm || 0) <= 980
      && typeof r.stft === 'number';
  }

  function classifyGasolineBand(ethanolPct, gasPct, adjTrim, baseNote, source, isSensor) {
    const srcText = isSensor ? 'Sensor Flex (PID 0152)' : `${source === 'STFT_LTFT' ? 'STFT+LTFT' : 'STFT'} ajustado em ${adjTrim > 0 ? '+' : ''}${adjTrim.toFixed(1)}%`;
    if (!isSensor && adjTrim < -8.5) {
      return {
        qualityLabel: '⚠️ Suspeita de Solvente / Rica',
        badgeClass: BADGE_CLASSES.rose,
        verdict: `ECU tirando muito combustível (${srcText}${baseNote}). Indício de hidrocarboneto pesado/solvente ou regulador.`,
        score: 4.0
      };
    }
    if (ethanolPct <= 28) {
      return {
        qualityLabel: `🏆 Gasolina Forte (E${ethanolPct})`,
        badgeClass: BADGE_CLASSES.cyan,
        verdict: `Alta proporção de gasolina pura (${gasPct}% Gasolina / ${ethanolPct}% Álcool) via ${srcText}. Rende mais km/L!${baseNote}`,
        score: 9.8
      };
    }
    if (ethanolPct <= 32) {
      return {
        qualityLabel: `✅ Padrão RS (E${ethanolPct})`,
        badgeClass: BADGE_CLASSES.emerald,
        verdict: `Mistura normal do RS (${gasPct}% Gasolina / ${ethanolPct}% Álcool) via ${srcText}.${baseNote}`,
        score: 8.8
      };
    }
    if (ethanolPct <= 36) {
      return {
        qualityLabel: `🟠 Álcool Acima (E${ethanolPct})`,
        badgeClass: BADGE_CLASSES.amber,
        verdict: `Álcool elevado (${ethanolPct}% Álcool / apenas ${gasPct}% Gasolina) via ${srcText}. Aumenta o consumo em ~4% a 7%.${baseNote}`,
        score: 6.5
      };
    }
    return {
      qualityLabel: `🚨 Excesso de Álcool (E${ethanolPct})`,
      badgeClass: BADGE_CLASSES.rose,
      verdict: `Alerta! ${srcText}${baseNote} indica ~${ethanolPct}% de álcool na gasolina (possível combustível batizado).`,
      score: 3.5
    };
  }

  function estimateFuelUniversal(params) {
    const {
      stft = 0,
      ltft = null,
      ethanolSensorPct = null,
      fuelType = 'Gasolina Comum',
      baseline = 0,
      steadyCount = 0,
      iqr = null,
      idleCruiseDiff = null,
      confidenceOverride = null
    } = params || {};

    const safeStft = isFiniteNum(stft) ? stft : 0;
    const hasLtft = typeof ltft === 'number' && !Number.isNaN(ltft) && Number.isFinite(ltft);
    const totalTrim = computeTotalFuelTrim(safeStft, hasLtft ? ltft : null);
    const base = isFiniteNum(baseline) ? baseline : 0;
    const adjTrim = totalTrim - base;
    const baseNote = base !== 0 ? ` (ref. calibrada: ${base > 0 ? '+' : ''}${base.toFixed(1)}%)` : '';
    const iqrVal = isFiniteNum(iqr) ? +iqr.toFixed(1) : null;
    const idleDiffVal = isFiniteNum(idleCruiseDiff) ? +idleCruiseDiff.toFixed(1) : null;
    const isEtanolPump = String(fuelType || '').toLowerCase().includes('etanol');
    const hasSensor0152 = typeof ethanolSensorPct === 'number'
      && !Number.isNaN(ethanolSensorPct)
      && ethanolSensorPct >= 0
      && ethanolSensorPct <= 100;

    let ethanolPct;
    let gasPct;
    let source;
    let qualityLabel;
    let badgeClass;
    let verdict;
    let score;

    if (hasSensor0152) {
      // Priority 1: Direct Flex ethanol sensor (PID 0152)
      ethanolPct = Math.round(ethanolSensorPct);
      gasPct = 100 - ethanolPct;
      source = 'ECU_0152';
      if (isEtanolPump) {
        if (ethanolPct >= 85) {
          qualityLabel = `✅ Etanol dentro do padrão (E${ethanolPct})`;
          badgeClass = BADGE_CLASSES.emerald;
          verdict = `Sensor Flex (PID 0152) confirma ${ethanolPct}% de etanol no tanque (faixa esperada >= 85%).${baseNote}`;
          score = ethanolPct >= 90 ? 9.5 : 8.8;
        } else {
          qualityLabel = `⚠️ Suspeita de água/gasolina no etanol (E${ethanolPct})`;
          badgeClass = BADGE_CLASSES.rose;
          verdict = `Sensor Flex (PID 0152) mediu apenas ${ethanolPct}% de etanol (< 85%). Suspeita de água ou mistura com gasolina.${baseNote}`;
          score = ethanolPct >= 75 ? 5.5 : 3.5;
        }
      } else {
        const cls = classifyGasolineBand(ethanolPct, gasPct, adjTrim, baseNote, source, true);
        qualityLabel = cls.qualityLabel;
        badgeClass = cls.badgeClass;
        verdict = cls.verdict;
        score = cls.score;
      }
    } else {
      // Priority 2: Combined STFT + LTFT (or STFT fallback)
      source = hasLtft ? 'STFT_LTFT' : 'STFT';
      const trimTag = hasLtft ? 'STFT+LTFT' : 'STFT';
      if (isEtanolPump) {
        const deltaEth = adjTrim < 0 ? adjTrim * 0.6 : -adjTrim * 0.4;
        ethanolPct = Math.min(100, Math.max(70, Math.round(92 + deltaEth)));
        gasPct = 100 - ethanolPct;
        const absTrim = Math.abs(adjTrim);
        if (absTrim > 10) {
          qualityLabel = '⚠️ Suspeita de água/adulteração';
          badgeClass = BADGE_CLASSES.rose;
          verdict = `${trimTag} ajustado em ${adjTrim > 0 ? '+' : ''}${adjTrim.toFixed(1)}%${baseNote} foge muito da referência do etanol hidratado. Suspeita de água ou adulteração.`;
          score = 4.0;
        } else if (absTrim > 6) {
          qualityLabel = '🟠 Variação moderada';
          badgeClass = BADGE_CLASSES.amber;
          verdict = `${trimTag} ajustado em ${adjTrim > 0 ? '+' : ''}${adjTrim.toFixed(1)}%${baseNote}. Pequeno desvio frente ao etanol padrão; acompanhe nas próximas viagens.`;
          score = 6.8;
        } else {
          qualityLabel = '✅ Etanol dentro do padrão';
          badgeClass = BADGE_CLASSES.emerald;
          verdict = `${trimTag} ajustado em ${adjTrim > 0 ? '+' : ''}${adjTrim.toFixed(1)}%${baseNote} está estável dentro da faixa esperada para etanol.`;
          score = 9.0;
        }
      } else {
        const rawEth = 26.5 + (adjTrim / 0.43);
        ethanolPct = Math.min(65, Math.max(18, Math.round(rawEth)));
        gasPct = 100 - ethanolPct;
        const cls = classifyGasolineBand(ethanolPct, gasPct, adjTrim, baseNote, source, false);
        qualityLabel = cls.qualityLabel;
        badgeClass = cls.badgeClass;
        verdict = cls.verdict;
        score = cls.score;
      }
    }

    const confidence = confidenceOverride
      || (source === 'ECU_0152'
        ? 'Alta'
        : (steadyCount >= 150 && (iqrVal === null || iqrVal <= 9))
          ? 'Alta'
          : steadyCount >= 40
            ? 'Média'
            : 'Baixa');

    const vacuumLeakHint = typeof idleDiffVal === 'number' && idleDiffVal > 6.0;

    return {
      gasPct,
      ethanolPct,
      stft: +safeStft.toFixed(1),
      ltft: hasLtft ? +ltft.toFixed(1) : null,
      totalTrim: +totalTrim.toFixed(1),
      adjTrim: +adjTrim.toFixed(1),
      adjStft: +adjTrim.toFixed(1),
      baseline: +base.toFixed(1),
      source,
      confidence,
      steadyCount,
      iqr: iqrVal,
      idleCruiseDiff: idleDiffVal,
      vacuumLeakHint,
      qualityLabel,
      badgeClass,
      verdict,
      score
    };
  }

  function deconvolvePumpEthanol(vOld, vNew, tankEth, prevEth) {
    if (!isFiniteNum(vOld) || vOld < 0 || !isFiniteNum(vNew) || vNew <= 0) return null;
    if (!isFiniteNum(tankEth) || prevEth === null || !isFiniteNum(prevEth)) return null;
    const raw = ((vOld + vNew) * tankEth - vOld * prevEth) / vNew;
    const isolatedEthanolPct = Math.min(65, Math.max(18, Math.round(raw)));
    return {
      isolatedEthanolPct,
      isolatedGasPct: 100 - isolatedEthanolPct
    };
  }

  function calcFlexBreakEven(params) {
    const { gasPrice, ethPrice, gasKml, ethKml = null } = params || {};
    if (!isFiniteNum(gasPrice) || gasPrice <= 0) return null;
    if (!isFiniteNum(ethPrice) || ethPrice <= 0) return null;
    if (!isFiniteNum(gasKml) || gasKml <= 0) return null;

    const effEthKmlRaw = (isFiniteNum(ethKml) && ethKml > 0) ? ethKml : (gasKml * 0.70);
    const gasCostPerKm = gasPrice / gasKml;
    const ethCostPerKm = ethPrice / effEthKmlRaw;
    const ratioPct = (ethPrice / gasPrice) * 100;
    const maxEthPrice = gasPrice * (effEthKmlRaw / gasKml);

    let winner = 'EMPATE';
    if (Math.abs(ethCostPerKm - gasCostPerKm) > 0.002) {
      winner = ethCostPerKm < gasCostPerKm ? 'ETANOL' : 'GASOLINA';
    }

    return {
      gasCostPerKm: +gasCostPerKm.toFixed(4),
      ethCostPerKm: +ethCostPerKm.toFixed(4),
      effEthKml: +effEthKmlRaw.toFixed(2),
      ratioPct: +ratioPct.toFixed(1),
      winner,
      maxEthPrice: +maxEthPrice.toFixed(2)
    };
  }

  function parseRefuelTime(r) {
    const raw = r?.ts || r?.date || r?.createdAt;
    if (!raw) return 0;
    const t = new Date(raw).getTime();
    return Number.isFinite(t) ? t : 0;
  }

  function shortDateLabel(r) {
    if (r?.label && /^\d{2}\/\d{2}/.test(String(r.label))) {
      return String(r.label).slice(0, 5);
    }
    const ms = parseRefuelTime(r);
    if (!ms) return '--/--';
    const d = new Date(ms);
    const dd = String(d.getDate()).padStart(2, '0');
    const mm = String(d.getMonth() + 1).padStart(2, '0');
    return `${dd}/${mm}`;
  }

  function shortStationLabel(name) {
    const clean = String(name || 'Posto').trim();
    return clean.length > 10 ? clean.slice(0, 9) + '…' : clean;
  }

  function renderFuelEvolutionSvg(vehRefs) {
    const list = Array.isArray(vehRefs) ? vehRefs : [];
    const filtered = list
      .filter((r) => {
        if (!r || typeof r !== 'object') return false;
        const eth = isFiniteNum(r.isolatedEthanolPct)
          ? r.isolatedEthanolPct
          : isFiniteNum(r.tankEthanolPct)
            ? r.tankEthanolPct
            : r.ethanolPct;
        return isFiniteNum(eth) || (isFiniteNum(r.obdKml) && r.obdKml > 0);
      })
      .sort((a, b) => parseRefuelTime(a) - parseRefuelTime(b))
      .slice(-8);

    const W = 600;
    const H = 180;
    if (!filtered.length) {
      return `<svg viewBox="0 0 ${W} ${H}" class="w-full h-auto block" role="img" aria-label="Evolução dos postos e consumo">
  <rect x="0" y="0" width="${W}" height="${H}" rx="10" fill="#020617" />
  <text x="${W / 2}" y="${H / 2}" text-anchor="middle" fill="#94a3b8" font-size="12" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">Sem dados suficientes de etanol (%) ou km/L OBD nas levas.</text>
</svg>`;
    }

    const padLeft = 42;
    const padRight = 42;
    const padTop = 28;
    const padBottom = 42;
    const plotW = W - padLeft - padRight;
    const plotH = H - padTop - padBottom;
    const baseY = padTop + plotH;

    const ethValues = filtered.map((r) => (
      isFiniteNum(r.isolatedEthanolPct)
        ? r.isolatedEthanolPct
        : isFiniteNum(r.tankEthanolPct)
          ? r.tankEthanolPct
          : isFiniteNum(r.ethanolPct)
            ? r.ethanolPct
            : null
    ));
    const maxEthVal = Math.max(0, ...ethValues.filter(isFiniteNum));
    const ethScaleMax = maxEthVal > 65 ? 100 : 65;

    const kmlValues = filtered.map((r) => (isFiniteNum(r.obdKml) && r.obdKml > 0 ? r.obdKml : null));
    const validKml = kmlValues.filter(isFiniteNum);
    const kmlMin = validKml.length ? Math.max(0, Math.min(...validKml) - 1.5) : 0;
    const kmlMax = validKml.length ? Math.max(...validKml) + 1.5 : 20;
    const kmlSpan = Math.max(1, kmlMax - kmlMin);

    const stepX = plotW / filtered.length;
    const barW = Math.min(34, Math.max(16, stepX * 0.52));

    const gridLines = [0, 0.5, 1].map((frac) => {
      const y = +(baseY - frac * plotH).toFixed(1);
      const ethTick = Math.round(frac * ethScaleMax);
      return `<line x1="${padLeft}" y1="${y}" x2="${W - padRight}" y2="${y}" stroke="#1e293b" stroke-width="1" stroke-dasharray="${frac === 0 ? '' : '3 3'}" />`
        + `<text x="${padLeft - 6}" y="${y + 3}" text-anchor="end" fill="#64748b" font-size="9" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${ethTick}%</text>`;
    }).join('');

    const barsAndLabels = filtered.map((r, i) => {
      const cx = padLeft + stepX * i + stepX / 2;
      const eth = ethValues[i];
      const isEtanol = String(r.fuelType || '').toLowerCase().includes('etanol');
      let barSvg = '';
      if (isFiniteNum(eth)) {
        const clampedEth = Math.max(0, Math.min(ethScaleMax, eth));
        const bh = Math.max(3, (clampedEth / ethScaleMax) * plotH);
        const by = baseY - bh;
        const barColor = isEtanol
          ? (eth >= 85 ? '#10b981' : '#f43f5e')
          : (eth <= 32 ? '#10b981' : eth <= 36 ? '#f59e0b' : '#f43f5e');
        barSvg = `<rect x="${(cx - barW / 2).toFixed(1)}" y="${by.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="4" fill="${barColor}" fill-opacity="0.82" />`
          + `<text x="${cx.toFixed(1)}" y="${Math.max(padTop - 2, by - 4).toFixed(1)}" text-anchor="middle" fill="#e2e8f0" font-size="9" font-weight="700" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">E${Math.round(eth)}</text>`;
      }
      const dLbl = escapeXml(shortDateLabel(r));
      const sLbl = escapeXml(shortStationLabel(r.stationName));
      const lblSvg = `<text x="${cx.toFixed(1)}" y="${baseY + 14}" text-anchor="middle" fill="#cbd5e1" font-size="9" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${dLbl}</text>`
        + `<text x="${cx.toFixed(1)}" y="${baseY + 26}" text-anchor="middle" fill="#64748b" font-size="8.5" font-family="system-ui, sans-serif">${sLbl}</text>`;
      return barSvg + lblSvg;
    }).join('');

    const kmlPts = [];
    let kmlDots = '';
    filtered.forEach((_, i) => {
      const kml = kmlValues[i];
      if (!isFiniteNum(kml)) return;
      const cx = padLeft + stepX * i + stepX / 2;
      const y = baseY - ((kml - kmlMin) / kmlSpan) * plotH;
      kmlPts.push(`${cx.toFixed(1)},${y.toFixed(1)}`);
      kmlDots += `<circle cx="${cx.toFixed(1)}" cy="${y.toFixed(1)}" r="3.5" fill="#06b6d4" stroke="#020617" stroke-width="1.5" />`
        + `<text x="${cx.toFixed(1)}" y="${Math.max(12, y - 7).toFixed(1)}" text-anchor="middle" fill="#67e8f9" font-size="8.5" font-weight="700" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${kml.toFixed(1)}</text>`;
    });

    const lineSvg = kmlPts.length >= 2
      ? `<polyline points="${kmlPts.join(' ')}" fill="none" stroke="#06b6d4" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />`
      : '';

    const kmlAxis = validKml.length
      ? `<text x="${W - padRight + 6}" y="${padTop + 4}" text-anchor="start" fill="#67e8f9" font-size="8.5" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${kmlMax.toFixed(0)} km/L</text>`
        + `<text x="${W - padRight + 6}" y="${baseY + 3}" text-anchor="start" fill="#67e8f9" font-size="8.5" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${kmlMin.toFixed(0)} km/L</text>`
      : '';

    return `<svg viewBox="0 0 ${W} ${H}" class="w-full h-auto block" role="img" aria-label="Evolução dos postos: Etanol % e Consumo OBD km/L">
  <rect x="0" y="0" width="${W}" height="${H}" rx="10" fill="#020617" />
  <g font-size="9.5" font-family="system-ui, sans-serif">
    <rect x="${padLeft}" y="8" width="10" height="8" rx="2" fill="#10b981" />
    <text x="${padLeft + 14}" y="15" fill="#94a3b8">Álcool (%) ideal</text>
    <rect x="${padLeft + 100}" y="8" width="10" height="8" rx="2" fill="#f59e0b" />
    <text x="${padLeft + 114}" y="15" fill="#94a3b8">Alto</text>
    <rect x="${padLeft + 148}" y="8" width="10" height="8" rx="2" fill="#f43f5e" />
    <text x="${padLeft + 162}" y="15" fill="#94a3b8">Alerta</text>
    <line x1="${padLeft + 210}" y1="12" x2="${padLeft + 226}" y2="12" stroke="#06b6d4" stroke-width="2" />
    <circle cx="${padLeft + 218}" cy="12" r="2.5" fill="#06b6d4" />
    <text x="${padLeft + 231}" y="15" fill="#67e8f9">Média OBD (km/L)</text>
  </g>
  ${gridLines}
  ${kmlAxis}
  ${barsAndLabels}
  ${lineSvg}
  ${kmlDots}
</svg>`;
  }

  function formatSourceLabel(src) {
    if (src === 'ECU_0152') return 'PID 0152';
    if (src === 'STFT_LTFT') return 'STFT+LTFT';
    if (src === 'STFT') return 'STFT';
    return src ? String(src) : 'STFT';
  }

  function formatMixLine(ethPct, gasPct) {
    if (!isFiniteNum(ethPct)) return 'Indisponível';
    const e = Math.round(ethPct);
    const g = isFiniteNum(gasPct) ? Math.round(gasPct) : (100 - e);
    return `E${e} (${g}% Gasolina / ${e}% Álcool)`;
  }

  function buildStationReportText(ref, vehicle) {
    const r = ref || {};
    const v = vehicle || {};
    const vehName = [v.nickname, v.brand, v.model].filter(Boolean).join(' • ')
      || 'Veículo não informado';
    const station = r.stationName || 'Posto não informado';
    const fuelType = r.fuelType || 'Gasolina Comum';
    let dateStr = r.label || '';
    if (!dateStr) {
      const ms = parseRefuelTime(r);
      dateStr = ms ? new Date(ms).toLocaleDateString('pt-BR') : 'Data não informada';
    }
    const tankEth = isFiniteNum(r.tankEthanolPct) ? r.tankEthanolPct : r.ethanolPct;
    const tankGas = isFiniteNum(r.tankGasPct) ? r.tankGasPct : r.gasPct;
    const isoEth = isFiniteNum(r.isolatedEthanolPct) ? r.isolatedEthanolPct : null;
    const isoGas = isFiniteNum(r.isolatedGasPct) ? r.isolatedGasPct : null;
    const inferredSource = r.fuelSource || r.source || (isFiniteNum(r.ltftAvg) ? 'STFT_LTFT' : 'STFT');
    const sourceLabel = formatSourceLabel(inferredSource);
    const confidence = r.confidence || 'Baixa';
    const steadyCount = isFiniteNum(r.steadyCount) ? r.steadyCount : (r.batchReport?.steadyCount ?? 0);
    const obdKml = isFiniteNum(r.obdKml) && r.obdKml > 0 ? `${r.obdKml.toFixed(2)} km/L` : 'N/D';
    const pumpKml = isFiniteNum(r.pumpKml) && r.pumpKml > 0 ? `${r.pumpKml.toFixed(2)} km/L` : 'N/D';
    const verdict = r.qualityLabel || r.verdict || 'Em consolidação';

    // Privacy-safe report: NEVER reads or emits lat/lon/GPS/coordinates/routes.
    return [
      'OpenOBD Pulse — Laudo de Combustível',
      `Veículo: ${vehName}`,
      `Posto: ${station}`,
      `Combustível: ${fuelType}`,
      `Data: ${dateStr}`,
      `Mistura isolada da bomba: ${isoEth !== null ? formatMixLine(isoEth, isoGas) : 'Aguardando leva anterior'}`,
      `Mistura no tanque: ${isFiniteNum(tankEth) ? formatMixLine(tankEth, tankGas) : 'Em consolidação'}`,
      `Fonte: ${sourceLabel}`,
      `Confiança: ${confidence}`,
      `Amostras em cruzeiro: ${steadyCount}`,
      `Média OBD: ${obdKml}`,
      `Média Bomba: ${pumpKml}`,
      `Veredito: ${verdict}`,
      'Privacidade: laudo gerado sem dados de localização/GPS.'
    ].join('\n');
  }

  return {
    computeTotalFuelTrim,
    calcMedian,
    calcTrimmedMean,
    calcIqr,
    isSteadyCruiseSample,
    isWarmIdleSample,
    estimateFuelUniversal,
    deconvolvePumpEthanol,
    calcFlexBreakEven,
    renderFuelEvolutionSvg,
    buildStationReportText
  };
});
