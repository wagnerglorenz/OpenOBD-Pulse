(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.OpenObdHealth = api;
  }
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this), function () {
  'use strict';

  function isFiniteNum(v) {
    return typeof v === 'number' && !Number.isNaN(v) && Number.isFinite(v);
  }

  function clamp(val, min = 0, max = 100) {
    return Math.min(max, Math.max(min, val));
  }

  function escapeHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function calcMedian(arr) {
    if (!arr || !arr.length) return null;
    const s = [...arr].sort((a, b) => a - b);
    const mid = Math.floor(s.length / 2);
    return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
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

  function calcAvg(arr) {
    if (!arr || !arr.length) return null;
    return arr.reduce((a, b) => a + b, 0) / arr.length;
  }

  function isCutoffSample(r) {
    if (!r) return false;
    const rpm = r.rpm || 0;
    const cLcmd = isFiniteNum(r.lambdaCmd) && r.lambdaCmd >= 1.85 && rpm > 1100;
    const cRel = isFiniteNum(r.relTps) && r.relTps <= 2.5;
    const cTps = isFiniteNum(r.tps) && r.tps <= 1.5;
    const cLow = isFiniteNum(r.tps) && r.tps <= 15 && isFiniteNum(r.load) && r.load <= 18
      && ((isFiniteNum(r.stft) && r.stft === 0) || (isFiniteNum(r.lambdaReal) && r.lambdaReal >= 1.1));
    return cLcmd || cRel || cTps || cLow;
  }

  function getRowTotalTrim(r) {
    if (!r || !isFiniteNum(r.stft)) return null;
    const ltft = isFiniteNum(r.ltft) ? r.ltft : 0;
    return r.stft + ltft;
  }

  function isSteadyRow(r, prev) {
    if (!r) return false;
    return (r.coolant || 0) >= 80
      && r.fuelSys === 'Closed Loop'
      && r.lambdaCmd >= 0.97 && r.lambdaCmd <= 1.03
      && (r.speed || 0) >= 20
      && (r.rpm || 0) >= 1400 && (r.rpm || 0) <= 3000
      && (r.load || 0) >= 18 && (r.load || 0) <= 55
      && isFiniteNum(r.stft)
      && Math.abs((r.tps || 0) - (prev?.tps ?? r.tps ?? 0)) <= 1.5;
  }

  function isWarmIdleRow(r) {
    if (!r) return false;
    return (r.coolant || 0) >= 80
      && r.fuelSys === 'Closed Loop'
      && r.lambdaCmd >= 0.97 && r.lambdaCmd <= 1.03
      && (r.speed || 0) <= 2
      && (r.rpm || 0) >= 550 && (r.rpm || 0) <= 980
      && isFiniteNum(r.stft);
  }

  function computeEngineHealthScore(params) {
    const {
      sessions = [],
      refuels = [],
      vehicle = null,
      thermalProfile = null
    } = params || {};

    const warnNearMax = isFiniteNum(thermalProfile?.warnNearMax) ? thermalProfile.warnNearMax : 98;
    const tips = [];

    let sampleCount = 0;
    let coolantMax = null;
    let coolantValidCount = 0;
    let coolantOverWarnCount = 0;
    const secTo80List = [];

    const runningVolts = [];
    let voltLow13Count = 0;

    const steadyTrims = [];
    const idleTrims = [];
    const veValues = [];

    let totalRunTimeS = 0;
    let idleTimeS = 0;
    let cutoffTimeS = 0;
    const ecoScores = [];

    const sessionList = Array.isArray(sessions) ? sessions : [];
    for (const s of sessionList) {
      if (!s || typeof s !== 'object') continue;
      if (isFiniteNum(s.secTo80) && s.secTo80 > 0 && s.secTo80 < 3600) {
        secTo80List.push(s.secTo80);
      }
      if (isFiniteNum(s.ecoScore) && s.ecoScore >= 0 && s.ecoScore <= 100) {
        ecoScores.push(s.ecoScore);
      }

      const rows = Array.isArray(s.rows) ? s.rows : [];
      let prev = null;
      let prevTsMs = null;

      for (const r of rows) {
        if (!r || typeof r !== 'object') continue;
        sampleCount++;

        const tsMs = r.ts ? new Date(r.ts).getTime() : NaN;
        let dt = 1;
        if (Number.isFinite(tsMs) && prevTsMs !== null && tsMs > prevTsMs) {
          const rawDt = (tsMs - prevTsMs) / 1000;
          dt = rawDt <= 15 ? rawDt : 1;
        }

        const rpm = r.rpm || 0;
        const speed = r.speed || 0;

        // Thermal
        if (isFiniteNum(r.coolant) && r.coolant > 0 && r.coolant <= 150) {
          coolantValidCount++;
          if (coolantMax === null || r.coolant > coolantMax) coolantMax = r.coolant;
          if (r.coolant > warnNearMax) coolantOverWarnCount++;
        }

        // Electrical
        if (rpm > 550 && isFiniteNum(r.ecuVolt) && r.ecuVolt > 5 && r.ecuVolt < 20) {
          runningVolts.push(r.ecuVolt);
          if (r.ecuVolt < 13.0) voltLow13Count++;
        }

        // Injection
        const trim = getRowTotalTrim(r);
        if (trim !== null) {
          if (isSteadyRow(r, prev)) steadyTrims.push(trim);
          if (isWarmIdleRow(r)) idleTrims.push(trim);
        }
        if (isFiniteNum(r.vePct) && r.vePct > 0 && r.vePct < 200) {
          veValues.push(r.vePct);
        }

        // Efficiency
        if (rpm > 300) {
          totalRunTimeS += dt;
          if (speed <= 2) idleTimeS += dt;
          if (isCutoffSample(r)) cutoffTimeS += dt;
        }

        prev = r;
        if (Number.isFinite(tsMs)) prevTsMs = tsMs;
      }
    }

    // 1. Thermal pillar (0..100)
    const warmupMedianSec = secTo80List.length ? Math.round(calcMedian(secTo80List)) : null;
    let thermal = 75;
    if (coolantValidCount > 0 || warmupMedianSec !== null) {
      thermal = 100;
      if (coolantMax !== null) {
        if (coolantMax > warnNearMax) {
          const excess = coolantMax - warnNearMax;
          const overFrac = coolantValidCount > 0 ? (coolantOverWarnCount / coolantValidCount) : 0;
          thermal -= excess * 5 + overFrac * 40;
          tips.push(`Temperatura máxima (${Math.round(coolantMax)}°C) passou do limite (${warnNearMax}°C): confira ventoinha, líquido e radiador.`);
        } else if (coolantValidCount >= 50 && coolantMax < 75) {
          thermal -= 18;
          tips.push(`Motor permaneceu abaixo de 75°C (máx. ${Math.round(coolantMax)}°C): verifique se a válvula termostática está travada aberta.`);
        }
      }
      if (warmupMedianSec !== null && warmupMedianSec > 360) {
        const extraMin = (warmupMedianSec - 360) / 60;
        thermal -= Math.min(25, extraMin * 8);
        tips.push(`Aquecimento lento até 80°C (mediana ${warmupMedianSec}s): acompanhe a válvula termostática.`);
      }
    }
    thermal = Math.round(clamp(thermal));

    // 2. Electrical pillar (0..100)
    const voltAvg = runningVolts.length ? +calcAvg(runningVolts).toFixed(2) : null;
    const voltMin = runningVolts.length ? +Math.min(...runningVolts).toFixed(2) : null;
    const voltMax = runningVolts.length ? +Math.max(...runningVolts).toFixed(2) : null;
    const low13Pct = runningVolts.length ? +((voltLow13Count / runningVolts.length) * 100).toFixed(2) : null;
    let electrical = 75;
    if (runningVolts.length > 0) {
      electrical = 100;
      if (voltAvg < 13.2) {
        electrical -= 40;
        tips.push(`Tensão média com motor ligado baixa (${voltAvg.toFixed(2)}V): teste alternador, correia e cabos de aterramento.`);
      } else if (voltAvg < 13.6) {
        electrical -= 15;
        tips.push(`Tensão média do alternador levemente baixa (${voltAvg.toFixed(2)}V): monitore carga com farol e ar ligados.`);
      } else if (voltAvg > 14.9) {
        electrical -= 30;
        tips.push(`Tensão média alta (${voltAvg.toFixed(2)}V): suspeita de regulador de voltagem sobrecarregando a bateria.`);
      }
      if (low13Pct > 15) {
        electrical -= 35;
      } else if (low13Pct > 5) {
        electrical -= 20;
        tips.push(`${low13Pct.toFixed(1)}% das leituras ficaram abaixo de 13,0V: bateria ou alternador podem estar cedendo em baixa rotação.`);
      } else if (low13Pct > 1) {
        electrical -= 8;
      }
      if (voltMin !== null && voltMin < 10.5 && voltLow13Count > 1) {
        electrical -= 6;
      }
    }
    electrical = Math.round(clamp(electrical));

    // 3. Injection pillar (0..100)
    const refList = Array.isArray(refuels) ? [...refuels] : [];
    refList.sort((a, b) => new Date(b?.ts || b?.date || 0).getTime() - new Date(a?.ts || a?.date || 0).getTime());
    const latestAnalyzedRef = refList.find((rf) => rf && (isFiniteNum(rf.iqr) || isFiniteNum(rf.idleCruiseDiff)));

    const computedIqr = steadyTrims.length >= 4 ? +calcIqr(steadyTrims).toFixed(1) : null;
    const trimIqr = isFiniteNum(latestAnalyzedRef?.iqr) ? +latestAnalyzedRef.iqr.toFixed(1) : computedIqr;

    const steadyMed = calcMedian(steadyTrims);
    const idleMed = calcMedian(idleTrims);
    const computedDiff = (steadyMed !== null && idleMed !== null) ? +(idleMed - steadyMed).toFixed(1) : null;
    const idleCruiseDiff = isFiniteNum(latestAnalyzedRef?.idleCruiseDiff) ? +latestAnalyzedRef.idleCruiseDiff.toFixed(1) : computedDiff;

    const veAvg = veValues.length ? +calcAvg(veValues).toFixed(1) : null;
    let injection = 75;
    if (trimIqr !== null || idleCruiseDiff !== null || veAvg !== null) {
      injection = 100;
      if (trimIqr !== null) {
        if (trimIqr > 16) {
          injection -= 35;
          tips.push(`Correção de combustível instável (IQR ${trimIqr.toFixed(1)}%): verifique sonda lambda, velas e pressão da linha.`);
        } else if (trimIqr > 12) {
          injection -= 22;
          tips.push(`Dispersão moderada-alta nos trims (IQR ${trimIqr.toFixed(1)}%): acompanhe em cruzeiro após tanque cheio.`);
        } else if (trimIqr > 9) {
          injection -= 10;
        }
      }
      if (idleCruiseDiff !== null) {
        if (idleCruiseDiff > 9.0) {
          injection -= 30;
          tips.push(`Diferença Lenta − Cruzeiro em +${idleCruiseDiff.toFixed(1)}%: forte indício de entrada falsa de ar/vácuo.`);
        } else if (idleCruiseDiff > 6.0) {
          injection -= 18;
          tips.push(`Lenta +${idleCruiseDiff.toFixed(1)}% mais positiva que cruzeiro: investigue possível entrada falsa de ar ou mangueira de vácuo.`);
        } else if (idleCruiseDiff < -8.0) {
          injection -= 12;
          tips.push(`Lenta muito mais rica que cruzeiro (${idleCruiseDiff.toFixed(1)}%): confira bicos injetores ou purga EVAP.`);
        }
      }
      if (veAvg !== null) {
        if (veAvg < 45) {
          injection -= 18;
          tips.push(`Eficiência volumétrica média baixa (VE ${veAvg.toFixed(1)}%): cheque filtro de ar e limpeza do sensor MAF/MAP.`);
        } else if (veAvg < 55) {
          injection -= 8;
        } else if (veAvg > 110) {
          injection -= 10;
        }
      }
    }
    injection = Math.round(clamp(injection));

    // 4. Efficiency pillar (0..100)
    const idlePct = totalRunTimeS > 0 ? +((idleTimeS / totalRunTimeS) * 100).toFixed(1) : null;
    const cutoffPct = totalRunTimeS > 0 ? +((cutoffTimeS / totalRunTimeS) * 100).toFixed(1) : null;
    const avgEcoScore = ecoScores.length ? +calcAvg(ecoScores).toFixed(1) : null;

    let efficiency = 75;
    if (totalRunTimeS > 0 || avgEcoScore !== null) {
      let proxy = 85;
      if (idlePct !== null) {
        // <= 18% idle is great; > 45% hurts urban economy
        proxy = 100 - Math.max(0, (idlePct - 18) * 1.15);
      }
      if (cutoffPct !== null) {
        if (cutoffPct >= 10) proxy += 8;
        else if (cutoffPct >= 5) proxy += 3;
        else if (cutoffPct < 2) proxy -= 8;
      }
      proxy = clamp(proxy);
      efficiency = avgEcoScore !== null ? (avgEcoScore * 0.55 + proxy * 0.45) : proxy;

      if (idlePct !== null && idlePct > 30) {
        tips.push(`Tempo parado em marcha lenta alto (${idlePct.toFixed(1)}%): trajetos alternativos podem reduzir desperdício no trânsito.`);
      }
      if (cutoffPct !== null && cutoffPct < 4) {
        tips.push(`Pouco uso de freio motor/cut-off (${cutoffPct.toFixed(1)}%): antecipar desacelerações engrenado economiza combustível.`);
      }
    }
    efficiency = Math.round(clamp(efficiency));

    const score = Math.round(thermal * 0.25 + electrical * 0.25 + injection * 0.25 + efficiency * 0.25);
    const grade = score >= 85
      ? 'Excelente'
      : score >= 70
        ? 'Boa'
        : score >= 50
          ? 'Atenção'
          : 'Crítica';

    if (!tips.length) {
      if (sampleCount === 0) {
        tips.push('Grave viagens com o scanner conectado para gerar o diagnóstico completo dos 4 pilares.');
      } else {
        tips.push('Todos os 4 pilares estão saudáveis. Mantenha manutenções em dia e acompanhe após cada abastecimento.');
      }
    }

    return {
      score,
      grade,
      pillars: {
        thermal,
        electrical,
        injection,
        efficiency
      },
      details: {
        vehicleLabel: vehicle?.nickname || vehicle?.model || null,
        sampleCount,
        coolantMax,
        warnNearMax,
        warmupMedianSec,
        voltAvg,
        voltMin,
        voltMax,
        low13Pct,
        trimIqr,
        steadyTrimCount: steadyTrims.length,
        idleCruiseDiff,
        veAvg,
        idlePct,
        cutoffPct,
        avgEcoScore
      },
      tips
    };
  }

  function colorForScore(val) {
    if (val >= 85) return { hex: '#10b981', pill: 'obd-pill--emerald', bar: 'bg-emerald-500', text: 'text-emerald-300' };
    if (val >= 70) return { hex: '#06b6d4', pill: 'obd-pill--cyan', bar: 'bg-cyan-500', text: 'text-cyan-300' };
    if (val >= 50) return { hex: '#f59e0b', pill: 'obd-pill--amber', bar: 'bg-amber-500', text: 'text-amber-300' };
    return { hex: '#f43f5e', pill: 'obd-pill--rose', bar: 'bg-rose-500', text: 'text-rose-300' };
  }

  function renderEngineHealthCardHtml(result) {
    const res = result || computeEngineHealthScore({});
    const score = Math.round(clamp(isFiniteNum(res.score) ? res.score : 0));
    const grade = escapeHtml(res.grade || 'Boa');
    const c = colorForScore(score);
    const p = res.pillars || { thermal: 0, electrical: 0, injection: 0, efficiency: 0 };

    const pillarRows = [
      { key: 'thermal', label: '🌡️ Térmico', val: Math.round(clamp(p.thermal || 0)) },
      { key: 'electrical', label: '⚡ Elétrico', val: Math.round(clamp(p.electrical || 0)) },
      { key: 'injection', label: '🧪 Injeção', val: Math.round(clamp(p.injection || 0)) },
      { key: 'efficiency', label: '🍃 Eficiência', val: Math.round(clamp(p.efficiency || 0)) }
    ].map((row) => {
      const rc = colorForScore(row.val);
      return `<div class="space-y-1">
        <div class="flex items-center justify-between text-[11px]">
          <span class="text-slate-300 font-semibold">${row.label}</span>
          <span class="mono font-bold ${rc.text}">${row.val}/100</span>
        </div>
        <div class="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
          <div class="h-full ${rc.bar} transition-all duration-300" style="width:${row.val}%"></div>
        </div>
      </div>`;
    }).join('');

    const tipsList = (Array.isArray(res.tips) ? res.tips : []).slice(0, 3)
      .map((t) => `<li class="leading-relaxed">${escapeHtml(t)}</li>`)
      .join('');

    return `<section class="card p-3.5 space-y-3" style="border-color: var(--obd-border);">
      <div class="flex items-center gap-3.5">
        <div class="obd-health-ring" style="--score:${score}; --ring-color:${c.hex};" aria-label="Saúde do motor ${score} de 100">
          <div class="text-center leading-none">
            <div class="mono text-xl font-black text-white">${score}</div>
            <div class="text-[9px] text-slate-400 font-bold">/100</div>
          </div>
        </div>
        <div class="min-w-0 flex-1 space-y-1">
          <div class="flex flex-wrap items-center gap-2">
            <h3 class="text-sm font-black text-white">Saúde do Motor</h3>
            <span class="obd-pill ${c.pill}">${grade}</span>
          </div>
          <p class="text-[11px] text-slate-400">Índice ponderado (25% cada pilar) baseado nas suas sessões e levas gravadas localmente.</p>
        </div>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 bg-slate-950 border border-slate-800 rounded-xl p-3">
        ${pillarRows}
      </div>
      ${tipsList ? `<ul class="text-[11px] text-slate-300 bg-slate-950 border border-slate-800 rounded-xl p-3 space-y-1 list-disc list-inside">${tipsList}</ul>` : ''}
    </section>`;
  }

  return {
    computeEngineHealthScore,
    renderEngineHealthCardHtml
  };
});
