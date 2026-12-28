(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.OpenObdStations = api;
  }
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this), function () {
  'use strict';

  function isFiniteNum(v) {
    return typeof v === 'number' && !Number.isNaN(v) && Number.isFinite(v);
  }

  function avg(arr) {
    if (!arr.length) return null;
    return arr.reduce((sum, v) => sum + v, 0) / arr.length;
  }

  function parseTimeMs(r) {
    const raw = r?.ts || r?.date || r?.createdAt;
    if (!raw) return 0;
    const ms = new Date(raw).getTime();
    return Number.isFinite(ms) ? ms : 0;
  }

  function formatDateLabel(r) {
    if (r?.label && String(r.label).trim()) return String(r.label).trim();
    const ms = parseTimeMs(r);
    if (!ms) return 'Data N/D';
    try {
      return new Date(ms).toLocaleDateString('pt-BR');
    } catch (_) {
      return 'Data N/D';
    }
  }

  function escapeHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function escAttr(str) {
    return String(str == null ? '' : str)
      .replace(/\\/g, '\\\\')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function normalizeStationKey(name, neighborhood = '') {
    const clean = (s) => String(s == null ? '' : s)
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '');
    const n = clean(name);
    const nb = clean(neighborhood);
    if (!n && !nb) return 'posto';
    return nb ? `${n || 'posto'}__${nb}` : n;
  }

  function aggregateStationProfiles(vehRefs = []) {
    const list = Array.isArray(vehRefs) ? vehRefs : [];
    const groups = new Map();

    for (const r of list) {
      if (!r || typeof r !== 'object') continue;
      const key = normalizeStationKey(r.stationName, r.neighborhood);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(r);
    }

    const profiles = [];
    for (const [key, rawGroup] of groups.entries()) {
      const group = [...rawGroup].sort((a, b) => parseTimeMs(a) - parseTimeMs(b));
      const latestRef = group[group.length - 1];

      const lastNonEmpty = (field, fallback = '') => {
        for (let i = group.length - 1; i >= 0; i--) {
          const val = String(group[i][field] || '').trim();
          if (val) return val;
        }
        return fallback;
      };

      const name = lastNonEmpty('stationName', 'Posto sem nome');
      const brand = lastNonEmpty('brand', '');
      const neighborhood = lastNonEmpty('neighborhood', '');
      const fuelType = lastNonEmpty('fuelType', 'Gasolina Comum');

      const evaluated = group.filter((r) => isFiniteNum(r.qualityScore) || isFiniteNum(r.ethanolPct));
      const scored = group.filter((r) => isFiniteNum(r.qualityScore));
      const evaluatedCount = evaluated.length;
      const approvedCount = scored.filter((r) => r.qualityScore >= 7.5).length;
      const badCount = scored.filter((r) => r.qualityScore < 6.0).length;

      const latestEval = evaluated.length ? evaluated[evaluated.length - 1] : null;
      const latestScore = latestEval && isFiniteNum(latestEval.qualityScore)
        ? +latestEval.qualityScore.toFixed(1)
        : null;
      const latestConfidence = latestEval?.confidence || latestRef?.confidence || null;
      const latestFuelSource = latestEval?.fuelSource || latestEval?.source || latestRef?.fuelSource || latestRef?.source || null;

      let reputation = '⏳ Em análise';
      let reputationColor = '#94a3b8';
      if ((approvedCount >= 2 && badCount === 0)
        || (approvedCount === 1 && latestScore !== null && latestScore >= 8.5 && latestConfidence !== 'Baixa')) {
        reputation = '🏅 Confiável';
        reputationColor = '#10b981';
      } else if (badCount >= 2
        || (latestScore !== null && latestScore < 5.0 && latestConfidence !== 'Baixa')) {
        reputation = '🚫 Evitar';
        reputationColor = '#f43f5e';
      } else if (evaluatedCount > 0) {
        reputation = '⚠️ Sob Observação';
        reputationColor = '#f59e0b';
      }

      let trend = '⏳ Aguardando';
      if (scored.length >= 2) {
        const lastScore = scored[scored.length - 1].qualityScore;
        const earlierMean = avg(scored.slice(0, -1).map((r) => r.qualityScore));
        const delta = lastScore - earlierMean;
        if (delta >= 0.6) trend = '↗️ Melhorou';
        else if (delta <= -0.6) trend = '↘️ Piorou';
        else trend = '➡️ Estável';
      } else if (evaluatedCount === 1) {
        trend = '🆕 1ª análise';
      }

      const isoVals = group.map((r) => r.isolatedEthanolPct).filter(isFiniteNum);
      const tankVals = group
        .map((r) => (isFiniteNum(r.tankEthanolPct) ? r.tankEthanolPct : r.ethanolPct))
        .filter(isFiniteNum);
      const scoreVals = scored.map((r) => r.qualityScore);
      const kmlVals = group.map((r) => r.obdKml).filter((v) => isFiniteNum(v) && v > 0);
      const priceVals = group.map((r) => r.pricePerLiter).filter((v) => isFiniteNum(v) && v > 0);

      const avgIsolatedEthanol = isoVals.length ? Math.round(avg(isoVals)) : null;
      const avgTankEthanol = tankVals.length ? Math.round(avg(tankVals)) : null;
      const avgScore = scoreVals.length ? +avg(scoreVals).toFixed(1) : null;
      const avgObdKml = kmlVals.length ? +avg(kmlVals).toFixed(2) : null;
      const avgPricePerLiter = priceVals.length ? +avg(priceVals).toFixed(2) : null;

      const realCostPerKm = (avgObdKml !== null && avgObdKml > 0 && avgPricePerLiter !== null && avgPricePerLiter > 0)
        ? +(avgPricePerLiter / avgObdKml).toFixed(2)
        : null;

      const isEtanol = String(fuelType || '').toLowerCase().includes('etanol');
      const effEth = avgIsolatedEthanol !== null ? avgIsolatedEthanol : avgTankEthanol;
      let equivalentGoodGasPrice = null;
      if (!isEtanol && avgPricePerLiter !== null && avgPricePerLiter > 0 && effEth !== null) {
        const penalty = 1 + Math.max(0, (effEth - 27) * 0.0043);
        equivalentGoodGasPrice = +(avgPricePerLiter * penalty).toFixed(2);
      }

      let lat = null;
      let lon = null;
      for (let i = group.length - 1; i >= 0; i--) {
        const sLat = group[i].stationLat;
        const sLon = group[i].stationLon;
        if (isFiniteNum(sLat) && isFiniteNum(sLon) && sLat >= -90 && sLat <= 90 && sLon >= -180 && sLon <= 180) {
          lat = sLat;
          lon = sLon;
          break;
        }
      }

      profiles.push({
        key,
        name,
        brand,
        neighborhood,
        fuelType,
        batchesCount: group.length,
        evaluatedCount,
        approvedCount,
        badCount,
        latestScore,
        latestConfidence,
        latestFuelSource,
        latestRef,
        reputation,
        reputationColor,
        trend,
        avgIsolatedEthanol,
        avgTankEthanol,
        avgScore,
        avgObdKml,
        avgPricePerLiter,
        realCostPerKm,
        equivalentGoodGasPrice,
        lat,
        lon,
        monthlySavingsVsWorst: null,
        isBestValue: false
      });
    }

    const costProfiles = profiles.filter((p) => isFiniteNum(p.realCostPerKm));
    if (costProfiles.length) {
      const worstCostPerKm = Math.max(...costProfiles.map((p) => p.realCostPerKm));
      const bestCostPerKm = Math.min(...costProfiles.map((p) => p.realCostPerKm));
      for (const p of costProfiles) {
        p.monthlySavingsVsWorst = +Math.round((worstCostPerKm - p.realCostPerKm) * 1000);
        p.isBestValue = p.realCostPerKm === bestCostPerKm;
      }
    }

    profiles.sort((a, b) => {
      const aEval = a.evaluatedCount > 0 ? 1 : 0;
      const bEval = b.evaluatedCount > 0 ? 1 : 0;
      if (aEval !== bEval) return bEval - aEval;
      const aScore = isFiniteNum(a.avgScore) ? a.avgScore : -1;
      const bScore = isFiniteNum(b.avgScore) ? b.avgScore : -1;
      if (aScore !== bScore) return bScore - aScore;
      if (a.batchesCount !== b.batchesCount) return b.batchesCount - a.batchesCount;
      return a.name.localeCompare(b.name, 'pt-BR');
    });

    return profiles;
  }

  function drawRoundedRect(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.lineTo(x + w - rad, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
    ctx.lineTo(x + w, y + h - rad);
    ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
    ctx.lineTo(x + rad, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
    ctx.lineTo(x, y + rad);
    ctx.quadraticCurveTo(x, y, x + rad, y);
    ctx.closePath();
  }

  function truncateText(ctx, text, maxWidth) {
    const s = String(text || '');
    if (ctx.measureText(s).width <= maxWidth) return s;
    let out = s;
    while (out.length > 1 && ctx.measureText(out + '…').width > maxWidth) {
      out = out.slice(0, -1);
    }
    return out + '…';
  }

  function wrapLines(ctx, text, maxWidth, maxLines) {
    const words = String(text || '').trim().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    const lines = [];
    let current = '';
    for (let i = 0; i < words.length; i++) {
      const test = current ? `${current} ${words[i]}` : words[i];
      if (ctx.measureText(test).width <= maxWidth) {
        current = test;
      } else {
        if (lines.length === maxLines - 1) {
          lines.push(truncateText(ctx, test, maxWidth));
          return lines;
        }
        if (current) lines.push(current);
        current = words[i];
      }
    }
    if (current) lines.push(truncateText(ctx, current, maxWidth));
    return lines.slice(0, maxLines);
  }

  function renderStationReportCardPng(ref, profile, vehicle) {
    const r = ref || {};
    const p = profile || {};
    const v = vehicle || {};

    return new Promise((resolve, reject) => {
      try {
        const canvas = document.createElement('canvas');
        canvas.width = 1080;
        canvas.height = 1080;
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          reject(new Error('Canvas 2D indisponível'));
          return;
        }

        const sans = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';
        const mono = 'ui-monospace, SFMono-Regular, Menlo, Monaco, monospace';

        // Background
        ctx.fillStyle = '#0b0f17';
        ctx.fillRect(0, 0, 1080, 1080);

        // Subtle outer glow header bar
        drawRoundedRect(ctx, 48, 48, 984, 984, 36);
        ctx.fillStyle = '#0f172a';
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = '#1e293b';
        ctx.stroke();

        // Top accent stripe
        drawRoundedRect(ctx, 48, 48, 984, 10, 5);
        ctx.fillStyle = '#06b6d4';
        ctx.fill();

        // Header
        ctx.fillStyle = '#06b6d4';
        ctx.font = `700 22px ${mono}`;
        ctx.textAlign = 'left';
        ctx.fillText('OPENOBD PULSE • LAUDO DE COMBUSTÍVEL', 92, 118);

        ctx.fillStyle = '#94a3b8';
        ctx.font = `600 22px ${mono}`;
        ctx.textAlign = 'right';
        ctx.fillText(truncateText(ctx, formatDateLabel(r), 260), 988, 118);

        // Divider
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(92, 146);
        ctx.lineTo(988, 146);
        ctx.stroke();

        // Station name & meta
        const stationName = r.stationName || p.name || 'Posto não informado';
        ctx.textAlign = 'left';
        ctx.fillStyle = '#ffffff';
        ctx.font = `800 50px ${sans}`;
        ctx.fillText(truncateText(ctx, stationName, 890), 92, 224);

        const brand = String(r.brand || p.brand || '').trim();
        const hood = String(r.neighborhood || p.neighborhood || '').trim();
        const fuelType = String(r.fuelType || p.fuelType || 'Gasolina Comum').trim();
        const metaParts = [brand, hood, fuelType].filter(Boolean);
        ctx.fillStyle = '#94a3b8';
        ctx.font = `600 26px ${sans}`;
        ctx.fillText(truncateText(ctx, metaParts.join(' • '), 890), 92, 268);

        // Score panel
        const rawScore = isFiniteNum(r.qualityScore) ? r.qualityScore : (isFiniteNum(p.avgScore) ? p.avgScore : null);
        const scoreColor = rawScore === null
          ? '#94a3b8'
          : rawScore >= 8.0
            ? '#10b981'
            : rawScore >= 6.0
              ? '#f59e0b'
              : '#f43f5e';

        drawRoundedRect(ctx, 92, 306, 896, 172, 24);
        ctx.fillStyle = '#020617';
        ctx.fill();
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.fillStyle = '#94a3b8';
        ctx.font = `700 20px ${sans}`;
        ctx.textAlign = 'left';
        ctx.fillText('NOTA DE QUALIDADE', 130, 356);

        ctx.fillStyle = scoreColor;
        ctx.font = `900 84px ${mono}`;
        ctx.fillText(rawScore !== null ? rawScore.toFixed(1) : '--', 130, 444);

        const scoreWidth = ctx.measureText(rawScore !== null ? rawScore.toFixed(1) : '--').width;
        ctx.fillStyle = '#64748b';
        ctx.font = `700 34px ${mono}`;
        ctx.fillText('/ 10', 142 + scoreWidth, 442);

        // Reputation pill
        const badgeText = p.reputation || r.qualityLabel || '⏳ Em análise';
        const badgeColor = p.reputationColor || scoreColor;
        ctx.font = `700 26px ${sans}`;
        const bw = Math.min(430, Math.max(220, ctx.measureText(badgeText).width + 54));
        const bx = 950 - bw;
        const by = 362;
        drawRoundedRect(ctx, bx, by, bw, 62, 31);
        ctx.fillStyle = `${badgeColor}24`;
        ctx.fill();
        ctx.strokeStyle = `${badgeColor}88`;
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.fillStyle = badgeColor;
        ctx.textAlign = 'center';
        ctx.fillText(truncateText(ctx, badgeText, bw - 36), bx + bw / 2, by + 40);

        // Horizontal fuel blend bar
        const hasIsolated = isFiniteNum(r.isolatedEthanolPct);
        const ethPctRaw = hasIsolated
          ? r.isolatedEthanolPct
          : isFiniteNum(r.tankEthanolPct)
            ? r.tankEthanolPct
            : isFiniteNum(r.ethanolPct)
              ? r.ethanolPct
              : null;

        const barY = 524;
        ctx.textAlign = 'left';
        ctx.fillStyle = '#e2e8f0';
        ctx.font = `700 24px ${sans}`;
        const mixTitle = hasIsolated
          ? 'MISTURA ISOLADA DA BOMBA (DESCONVOLUÇÃO)'
          : 'MISTURA ESTIMADA NO TANQUE';
        ctx.fillText(mixTitle, 92, barY);

        if (ethPctRaw !== null) {
          const eth = Math.max(0, Math.min(100, Math.round(ethPctRaw)));
          const gas = 100 - eth;
          const isEtanolPump = fuelType.toLowerCase().includes('etanol');
          const ethColor = isEtanolPump
            ? (eth >= 85 ? '#06b6d4' : '#f43f5e')
            : (eth <= 32 ? '#06b6d4' : eth <= 36 ? '#f59e0b' : '#f43f5e');

          ctx.fillStyle = '#6ee7b7';
          ctx.font = `700 24px ${mono}`;
          ctx.textAlign = 'left';
          ctx.fillText(`${gas}% Gasolina Pura`, 92, barY + 42);

          ctx.fillStyle = ethColor;
          ctx.textAlign = 'right';
          ctx.fillText(`${eth}% Álcool Anidro (E${eth})`, 988, barY + 42);

          // Bar background
          drawRoundedRect(ctx, 92, barY + 58, 896, 40, 20);
          ctx.fillStyle = '#1e293b';
          ctx.fill();

          ctx.save();
          drawRoundedRect(ctx, 92, barY + 58, 896, 40, 20);
          ctx.clip();
          const gasW = (gas / 100) * 896;
          if (gasW > 0) {
            ctx.fillStyle = '#10b981';
            ctx.fillRect(92, barY + 58, gasW, 40);
          }
          if (gasW < 896) {
            ctx.fillStyle = ethColor;
            ctx.fillRect(92 + gasW, barY + 58, 896 - gasW, 40);
          }
          ctx.restore();
        } else {
          ctx.fillStyle = '#94a3b8';
          ctx.font = `600 24px ${sans}`;
          ctx.fillText('Aguardando purga (15 km ou 1,5 L) para consolidar mistura química.', 92, barY + 52);
          drawRoundedRect(ctx, 92, barY + 68, 896, 30, 15);
          ctx.fillStyle = '#1e293b';
          ctx.fill();
        }

        // 4 metric tiles (2x2)
        const obdKml = isFiniteNum(r.obdKml) && r.obdKml > 0
          ? r.obdKml
          : (isFiniteNum(p.avgObdKml) && p.avgObdKml > 0 ? p.avgObdKml : null);
        const priceL = isFiniteNum(r.pricePerLiter) && r.pricePerLiter > 0
          ? r.pricePerLiter
          : (isFiniteNum(p.avgPricePerLiter) && p.avgPricePerLiter > 0 ? p.avgPricePerLiter : null);
        const costKm = (obdKml !== null && priceL !== null)
          ? (priceL / obdKml)
          : (isFiniteNum(r.costPerKm) && r.costPerKm > 0 ? r.costPerKm : (isFiniteNum(p.realCostPerKm) ? p.realCostPerKm : null));
        const confText = String(r.confidence || p.latestConfidence || 'Baixa');
        const steadySamples = isFiniteNum(r.steadyCount)
          ? r.steadyCount
          : (isFiniteNum(r.batchReport?.steadyCount) ? r.batchReport.steadyCount : 0);

        const tiles = [
          { label: 'CONSUMO OBD', val: obdKml !== null ? `${obdKml.toFixed(2)} km/L` : 'N/D', color: '#06b6d4' },
          { label: 'CUSTO REAL', val: costKm !== null ? `R$ ${costKm.toFixed(2).replace('.', ',')}/km` : 'N/D', color: '#10b981' },
          { label: 'CONFIANÇA', val: confText, color: confText === 'Alta' ? '#10b981' : (confText === 'Média' ? '#f59e0b' : '#94a3b8') },
          { label: 'AMOSTRAS CRUZEIRO', val: String(steadySamples), color: '#e2e8f0' }
        ];

        const tileW = 434;
        const tileH = 108;
        const gap = 28;
        tiles.forEach((tile, idx) => {
          const col = idx % 2;
          const row = Math.floor(idx / 2);
          const tx = 92 + col * (tileW + gap);
          const ty = 656 + row * (tileH + 20);
          drawRoundedRect(ctx, tx, ty, tileW, tileH, 20);
          ctx.fillStyle = '#020617';
          ctx.fill();
          ctx.strokeStyle = '#1e293b';
          ctx.lineWidth = 2;
          ctx.stroke();

          ctx.textAlign = 'left';
          ctx.fillStyle = '#94a3b8';
          ctx.font = `700 18px ${sans}`;
          ctx.fillText(tile.label, tx + 28, ty + 38);

          ctx.fillStyle = tile.color;
          ctx.font = `800 36px ${mono}`;
          ctx.fillText(truncateText(ctx, tile.val, tileW - 56), tx + 28, ty + 84);
        });

        // Verdict (wrapped max 2 lines)
        const verdictText = r.verdict || r.qualityLabel || 'Análise concluída com telemetria local da ECU.';
        ctx.textAlign = 'left';
        ctx.fillStyle = '#cbd5e1';
        ctx.font = `600 22px ${sans}`;
        const vLines = wrapLines(ctx, `Veredito: ${verdictText}`, 896, 2);
        vLines.forEach((ln, i) => {
          ctx.fillText(ln, 92, 926 + i * 30);
        });

        // Footer divider & privacy note (strictly zero GPS/coordinates)
        ctx.strokeStyle = '#1e293b';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(92, 974);
        ctx.lineTo(988, 974);
        ctx.stroke();

        ctx.fillStyle = '#64748b';
        ctx.font = `600 19px ${sans}`;
        ctx.textAlign = 'left';
        ctx.fillText('Medido localmente via ECU OBD-II • Sem dados de GPS', 92, 1006);

        const vehText = [v.nickname, v.brand, v.model].filter(Boolean).join(' • ');
        if (vehText) {
          ctx.fillStyle = '#94a3b8';
          ctx.font = `600 19px ${mono}`;
          ctx.textAlign = 'right';
          ctx.fillText(truncateText(ctx, vehText, 360), 988, 1006);
        }

        if (typeof canvas.toBlob !== 'function') {
          reject(new Error('canvas.toBlob não suportado'));
          return;
        }
        canvas.toBlob((blob) => {
          if (blob) resolve(blob);
          else reject(new Error('Falha ao gerar PNG'));
        }, 'image/png');
      } catch (err) {
        reject(err);
      }
    });
  }

  function renderStationRankingHtml(profiles) {
    const list = Array.isArray(profiles) ? profiles : [];
    if (!list.length) {
      return '<div class="text-slate-400 bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs">Nenhum posto registrado ainda para montar o ranking.</div>';
    }

    return list.map((p) => {
      const repColor = escapeHtml(p.reputationColor || '#94a3b8');
      const metaParts = [p.brand, p.neighborhood].filter(Boolean).map((s) => escapeHtml(s));
      const metaBadge = metaParts.length
        ? `<span class="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">${metaParts.join(' • ')}</span>`
        : '';

      const ethVal = isFiniteNum(p.avgIsolatedEthanol)
        ? { val: `E${p.avgIsolatedEthanol}`, note: 'Isolado' }
        : isFiniteNum(p.avgTankEthanol)
          ? { val: `E${p.avgTankEthanol}`, note: 'Tanque' }
          : null;

      const scoreText = isFiniteNum(p.avgScore) ? `${p.avgScore.toFixed(1)}/10` : 'N/D';
      const kmlText = isFiniteNum(p.avgObdKml) ? `${p.avgObdKml.toFixed(2)} km/L` : 'N/D';
      const costText = isFiniteNum(p.realCostPerKm) ? `R$ ${p.realCostPerKm.toFixed(2).replace('.', ',')}/km` : 'N/D';
      const eqBadge = isFiniteNum(p.equivalentGoodGasPrice)
        ? `<span class="obd-station-badge">Equiv. E27: R$ ${p.equivalentGoodGasPrice.toFixed(2).replace('.', ',')}</span>`
        : '';
      const saveBadge = (p.isBestValue && isFiniteNum(p.monthlySavingsVsWorst) && p.monthlySavingsVsWorst > 0)
        ? `<span class="obd-pill obd-pill--emerald">💰 Economia ~R$ ${p.monthlySavingsVsWorst}/mês</span>`
        : '';

      const refId = p.latestRef?.id != null ? String(p.latestRef.id) : '';
      const hasCoords = isFiniteNum(p.lat) && isFiniteNum(p.lon);

      const actionButtons = [
        refId ? `<button type="button" onclick="shareStationCardPng('${escAttr(refId)}')" class="px-2.5 py-1.5 rounded-lg bg-cyan-600/20 hover:bg-cyan-600/35 text-cyan-300 border border-cyan-500/40 font-bold text-[11px]">🖼️ Cartão PNG</button>` : '',
        refId ? `<button type="button" onclick="shareStationReport('${escAttr(refId)}')" class="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 font-semibold text-[11px]">📋 Texto</button>` : '',
        hasCoords ? `<button type="button" onclick="focusStationOnMap('${escAttr(p.key)}')" class="px-2.5 py-1.5 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/35 text-emerald-300 border border-emerald-500/40 font-semibold text-[11px]">📍 Mapa</button>` : ''
      ].filter(Boolean).join('');

      return `<div class="bg-slate-950 border border-slate-800 rounded-xl p-3 space-y-2.5">
        <div class="flex flex-wrap items-start justify-between gap-2">
          <div class="min-w-0 space-y-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="font-extrabold text-white text-sm truncate">${escapeHtml(p.name)}</span>
              ${metaBadge}
            </div>
            <div class="flex flex-wrap items-center gap-1.5 text-[10px]">
              <span class="obd-pill" style="color:${repColor}; border-color:${repColor}66; background-color:${repColor}1f;">${escapeHtml(p.reputation)}</span>
              <span class="obd-pill">${escapeHtml(p.trend)}</span>
              <span class="text-slate-400 mono">${p.batchesCount} ${p.batchesCount === 1 ? 'leva' : 'levas'} • ${escapeHtml(p.fuelType)}</span>
              ${saveBadge}
            </div>
          </div>
          <div class="text-right shrink-0">
            <div class="text-[10px] text-slate-400 uppercase font-bold">Nota</div>
            <div class="mono text-base font-black" style="color:${repColor};">${scoreText}</div>
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-1.5 text-[11px] mono">
          <span class="obd-station-badge">${ethVal ? `${ethVal.note}: ${ethVal.val}` : 'Etanol: --'}</span>
          <span class="obd-station-badge">OBD: ${kmlText}</span>
          <span class="obd-station-badge">Custo Real: ${costText}</span>
          ${eqBadge}
        </div>
        ${actionButtons ? `<div class="flex flex-wrap items-center gap-1.5 pt-0.5">${actionButtons}</div>` : ''}
      </div>`;
    }).join('');
  }

  return {
    normalizeStationKey,
    aggregateStationProfiles,
    renderStationReportCardPng,
    renderStationRankingHtml
  };
});
