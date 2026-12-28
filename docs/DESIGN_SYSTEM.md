# Design System — OpenOBD Pulse

Guia enxuto dos tokens semânticos e classes auxiliares em [tokens.css](../design-system/tokens.css). As classes são **complementares ao Tailwind** e usam prefixo `.obd-` para nunca sobrescrever estilos existentes.

---

## 1. Tokens Semânticos (`:root`)

| Token | Valor | Uso principal |
| --- | --- | --- |
| `--obd-bg` | `#0b0f17` | Fundo global da aplicação (tema escuro) |
| `--obd-surface` | `#0f172a` | Superfície de cards e painéis |
| `--obd-surface-deep` | `#020617` | Áreas internas, gráficos, métricas e inputs |
| `--obd-border` | `#1e293b` | Bordas sutis e divisórias |
| `--obd-text` | `#e2e8f0` | Texto principal |
| `--obd-muted` | `#94a3b8` | Legendas, rótulos e metadados |
| `--obd-cyan` | `#06b6d4` | Destaque primário, dados OBD e linha de consumo |
| `--obd-emerald` | `#10b981` | Estado saudável, economia e gasolina dentro do padrão |
| `--obd-amber` | `#f59e0b` | Alerta moderado, posto/abastecimento e atenção |
| `--obd-rose` | `#f43f5e` | Alerta crítico, adulteração e falhas |
| `--obd-purple` | `#a855f7` | Diagnósticos especiais e modo Shadow |
| `--obd-radius-card` | `1rem` | Arredondamento padrão de cards |
| `--obd-radius-pill` | `9999px` | Arredondamento de badges e pills |
| `--obd-font-mono` | `ui-monospace, SFMono-Regular, Menlo, monospace` | Valores numéricos e leituras técnicas |

---

## 2. Classes Auxiliares

- **`.obd-pill`** — Badge compacto em pílula para status, fonte (`ECU_0152`, `STFT_LTFT`) e notas. Variantes semânticas: `.obd-pill--cyan`, `.obd-pill--emerald`, `.obd-pill--amber`, `.obd-pill--rose`, `.obd-pill--purple`.
- **`.obd-health-ring`** — Anel circular de progresso para o painel **Saúde do Motor (0–100)**. Controlado por `--score` (`0` a `100`), `--ring-color` e opcionalmente `--ring-size` (padrão `5.5rem`).
- **`.obd-station-badge`** — Selo monoespaçado para identificar postos, confiança da análise e mistura isolada.
- **`.obd-quickstart`** — Container de destaque sutil para o guia rápido / onboarding de 3 passos.
- **`.obd-chart-wrap`** — Envelope escuro e responsivo para gráficos inline `<svg>` (ex.: evolução de etanol e km/L entre levas).

### Exemplo rápido

```html
<div class="obd-health-ring" style="--score: 86; --ring-color: var(--obd-emerald);">
  <span class="font-black text-xl text-white">86</span>
</div>
<span class="obd-pill obd-pill--emerald">Excelente</span>
```

---

## 3. Como Estender

1. **Novas cores ou raios:** adicione variáveis em `:root` com prefixo `--obd-` e reutilize `var(--obd-*)` nos componentes.
2. **Novas variantes:** siga o padrão BEM leve (`.obd-pill--<estado>`) sem alterar as classes base `.card`, `.mono` ou utilitários Tailwind já em uso em `index.html`.
3. **Gráficos e acessibilidade:** mantenha contraste alto sobre `--obd-surface-deep`, inclua `viewBox` + `aria-label` em SVGs e escape qualquer texto vindo do usuário (ex.: nome do posto).
