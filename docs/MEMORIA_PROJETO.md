# Memória Permanente do Projeto — OpenOBD Pulse

Documento vivo de memória arquitetural, decisões técnicas, descobertas reais de telemetria e próximos passos do **OpenOBD Pulse**.

> **Privacidade:** este arquivo **nunca** armazena coordenadas GPS brutas (`lat`/`lon`), endereços ou rotas pessoais. Backups JSON brutos ficam fora do repositório (`.gitignore`: `data/`, `*.apk`).

---

## 1. Visão Geral & Princípios Inegociáveis

- **Produto:** OpenOBD Pulse — telemetria automotiva em tempo real, diagnóstico de injeção eletrônica OBD-II, estimativa estequiométrica de mistura de combustível e acompanhamento de custos/rotas.
- **100% Local & Privacy-First:** todos os dados residem exclusivamente no dispositivo (`IndexedDB` `obd_trips_db` + `localStorage`). **Zero** servidores centrais de telemetria; **zero** envio de GPS, mapas ou trajetos para terceiros.
- **Backups pessoais:** exportação manual JSON/CSV (ou Google Drive pessoal do próprio usuário). Nenhum backup real deve ser commitado no Git.
- **Alvo principal:** Android (PWA Chrome + App Nativo Capacitor APK), mantendo compatibilidade PWA no iPhone/iOS (Safari `Só GPS` + Bluefy para BLE).

---

## 2. Proteção de Layout e UI Existentes

**Não refazer, rearranjar ou sobrescrever sem aprovação explícita do usuário:**

- Arquitetura das abas principais: `🚗 Cockpit`, `⚡ Elétrica` (com alternância `🔬 ECU & Matriz`), `⛽ Posto` (`Leva & Tanque | Abastecer | Postos & Levas`), `🗺️ Rotas`, `📊 Custos` e `ℹ️ Sobre`.
- Modo `🗺️ Mapa HUD` em tela cheia com rotação automática (`🧭 Rotação: ON/OFF`), indicador de economia/`⚡ Cut-Off` e trava `🎯 Seguir`.
- Fluxo de `Setup Wizard`, modal de instalação iOS (`#iosInstallModal`), edição de posto (`#editRefuelStationModal`) e modal informativo (`#fuelCalcInfoModal`).
- Regras visuais existentes e safe areas (`viewport-fit=cover`, `font-size: 16px` em inputs no iOS).

---

## 3. Decisões Arquiteturais (`v2.4.1` → `v3.0.0`)

### 3.1 Core Web / Telemetria (`v2.5.0`)
- **Fim da duplicação `"Partida do motor"`:** sessões de partida não abrem mais registro paralelo separado da `"Rota automática (movimento)"`, eliminando a inflação artificial da lista de viagens.
- **Detecção real de Cut-Off:** inclusão de **`PID 0145`** (posição relativa da borboleta — `relTps`) e regra por **`lambdaCmd >= 1.85 && rpm > 1100`** (além do fallback `tps <= 15 && load <= 18 && (stft == 0 || lambdaReal >= 1.1)` e `tps <= 1.5`), já que carros drive-by-wire como o Honda R18A1 nunca reportam `TPS <= 1,5%`.
- **Baseline adaptativo de STFT:** calibração relativa ao comportamento real do próprio veículo/injeção, evitando falsos alarmes fixos quando há offset natural de fábrica/desgaste/mistura local.
- **Indicador de cobertura via `PID 0131`:** acompanhamento do odômetro interno da ECU desde o reset de DTCs para medir km reais vs. km gravados.
- **Backup compactado & radiografia local:** redução de tamanho do JSON de backup e inclusão de [scripts/analyze_backup.py](../scripts/analyze_backup.py) (100% privacy-safe, zero coordenadas GPS impressas).

### 3.2 Motor Químico v2 & Gestão em Cascata (`v2.6.0`)
- **Regime de Cruzeiro Estável (`isSteadyCruiseFuelSample`):** filtra apenas amostras quentes (`>= 80°C`), `Closed Loop`, `0,97 <= lambdaCmd <= 1,03`, `>= 20 km/h`, `1400–3000 RPM`, `load 18–55%` e `|ΔTPS| <= 1,5%`, removendo distorções de enriquecimento em aceleração e viés de marcha lenta.
- **Estatística robusta + confiança:** usa `0,5 × mediana + 0,5 × média aparada (15%)`, dispersão **IQR** e selo de confiança (`Alta` quando `n >= 150` e `IQR <= 9%`, `Média` se `n >= 40`, senão `Baixa`), além do **diagnóstico Lenta vs. Cruzeiro** (alerta de entrada falsa de ar/vácuo se `lenta_med - cruzeiro_med > +6,0%`).
- **Purga `15 km / 1,5 L`:** ignora o combustível residual na linha/galeria e início do tanque antes de calcular a química da leva.
- **Desconvolução de tanque parcial:** separa **mistura no tanque** de **estimativa isolada da bomba** descontando `vOld` e o etanol da leva anterior (`((vOld + vNew) * E_tanque - vOld * E_ant) / vNew`).
- **Âncora `PID 0131`:** vincula viagens ao abastecimento usando `firstEcu0131 + odoOffset` (dentro de `±24h` da janela), com fallback por data/hora.
- **Detector automático de troca de lote:** dispara `#autoRefuelDetectBanner` se as últimas 2 viagens quentes deslocarem o STFT de cruzeiro em `>= 3,5%` frente ao início da leva, oferecendo atalho de 1 toque para registrar o abastecimento esquecido.
- **Editor completo de abastecimento/odômetro com recálculo em cascata:** `#editRefuelStationModal` (posto, combustível, odômetro, data/hora local sem shift UTC, litros, preço/total bidirecionais, riscos antes e tanque cheio) + `recalculateVehicleRefuelsCascade()`, recalculando `deltaKm`, `pumpKml`, `costPerKm`, `lastKnownOdoKm` e `odoOffset`.

### 3.3 App Android Nativo (Capacitor + Foreground Service)
- **Motivo:** no Chrome/PWA, quando há apps de música tocando (Spotify / YouTube Music), o áudio silencioso usado para manter a aba viva perde foco e o Android suspende o GPS/JS em **~60 segundos**.
- **Arquitetura escolhida:**
  - Empacotamento Capacitor com **`OpenObdForegroundService`** declarado com tipos `location|connectedDevice`.
  - **Bluetooth Classic SPP nativo (`RFCOMM ELM327`) + BLE GATT nativo (`BluetoothGatt`, `v3.0.0`):** compatível tanto com scanners Bluetooth Classic quanto BLE 4.0/5.0, com auto-detecção de características (`FFF0`/`FFE0`/`18F0`/`E7810A71…`) e sem depender de Web Serial no Chrome.
  - **GPS nativo** em paralelo, sem conflitar com o foco de áudio de música.
  - **Notificação silenciosa persistente** com botão **`⏹ Parar`** para encerramento imediato pelo usuário.
  - **`START_NOT_STICKY` + `stopWithTask="true"`:** ao fechar/remover o app dos recentes, o serviço, o Bluetooth (SPP e BLE) e o GPS são encerrados imediatamente (**0% de consumo em segundo plano**).
  - **Ícones e splash transparente (`v3.0.0`):** splash sem borda quadrada visível sobre `#0B0F17`.
- **Distribuição:** APK compilado via workflow GitHub Actions (`build-android-apk.yml`) e publicado no **GitHub Releases**.

### 3.4 Plataforma Universal (`v3.0.0` — Ondas 1, 2 e 3)
- **Onda 1 — Super-Motor de Combustível Universal:** soma **`STFT + LTFT` (`PID 0107`)**, prioriza sensor Flex físico **`PID 0152`** (`ECU_0152`), suporta **Etanol vs. Gasolina** com faixas específicas, adiciona **Calculadora Flex (`R$/km`)**, **Gráfico de Evolução dos Postos em SVG**, **Laudo do Posto** compartilhável **sem GPS** e remove textos hardcoded do Civic.
- **Onda 2 — APK Android Universal:** Bluetooth Classic SPP + BLE GATT nativos no `OpenObdForegroundService`, `scripts/sync-www.js` sincronizando `design-system/` e `src/`, e splash transparente sem borda.
- **Onda 3 — Modularização, Design System & Saúde do Motor:** módulos UMD independentes ([src/fuel-engine-v3.js](../src/fuel-engine-v3.js) e [src/health-engine.js](../src/health-engine.js)), tokens e utilitários em [design-system/tokens.css](../design-system/tokens.css) + [docs/DESIGN_SYSTEM.md](DESIGN_SYSTEM.md), Onboarding de 3 passos e painel **Saúde do Motor (0–100)** em 4 pilares (Térmico, Elétrico, Injeção e Eficiência).

---

## 4. Descobertas Reais — Backup Honda Civic 2007 R18A1 (13/11–26/12/2026)

Radiografia obtida via [scripts/analyze_backup.py](../scripts/analyze_backup.py) sobre backup pessoal `v2.4.1` (**43,50 MB**, **118 sessões**, **51.793 amostras**, **4 abastecimentos**, **31 PIDs** descobertos — **nenhuma coordenada GPS registrada aqui**):

| Dimensão | Resultado Verificado | Diagnóstico / Ação Derivada |
| --- | --- | --- |
| **Odômetro real (`PID 0131`)** | `9.098 → 9.772 km` (**674,0 km reais**) vs. **207,44 km** gravados (`dt <= 15s`; `205,73 km` GPS Haversine) | **466,6 km (69,2%) perdidos** fora do app/suspensão do navegador → motivou o APK nativo e o indicador `PID 0131`. |
| **Sessões duplicadas** | **63 / 118 (53,4%)** com motivo `"Partida do motor"` (`50` handoffs `< 15s` para `"Rota automática"`) | Inflava viagens curtas (`68/118 < 0,1 km` OBD) → eliminado na `v2.5.0`. |
| **Cortes em movimento** | **17 sessões** encerradas com `últ. vel >= 10 km/h` (excl. handoffs `< 15s`), padrão recorrente de **`gpsStale` ~55–59s** (`55,2s`, `57,7s`, `57,9s`, `58,8s`, `59,3s`) | Assinatura clara do limite de **~60s** de suspensão de GPS em 2º plano no Chrome → resolvido pelo `OpenObdForegroundService`. |
| **GPS congelado / teleportes** | **20 sessões** com GPS congelado (`>= 15s` com `vel >= 15 km/h`); **26 teleportes** (`> 300 m`) entre sessões consecutivas | Reforça perda de continuidade quando o PWA é suspenso em trânsito. |
| **TPS & Cut-Off** | TPS válido: mín **`12,2%`**, moda **`14,5%`** (faixa de repouso `14,1%–14,5%`), máx **`62,7%`**. Regra antiga (`tps <= 1,5`): **0m 00s** (1 sentinela `= 0`). Regra corrigida: **1h 08m 51s (`14,64%` do tempo, 7.726 amostras)** | TPS absoluto do R18A1 nunca zera → `v2.5.0` usa `PID 0145` (`relTps`) + `lambdaCmd >= 1.85 && rpm > 1100`. |
| **STFT & Combustível** | Global quente Closed Loop (`>= 72°C`): **`+10,09%`** (incl. cut-off, `n = 32.822`) / **`+10,43%`** (excl. cut-off, `n = 31.750`). **Shell Neo (23/12):** **`+9,19%`** excl. cut-off (`+8,93%` incl.) — queda de **`-1,94%`** excl. (`-1,82%` incl.) vs. leva anterior (`11/12`: `+11,13%` / `+10,75%`). | Offset alto constante nas levas de `Meu Posto Padrão` (`+10,46%` a `+11,13%`) motivou o **baseline adaptativo de STFT**. |
| **Saúde do Motor** | Água: mín válido **`22°C`**, máx **`98°C`**, p95 **`92°C`**; aquecimento até `80°C` (`n = 31`): **mediana `158s`** (média `206,1s`); alternador (`RPM > 550`): **média `14,34V`** (mín `7,92V`, máx `14,72V`; `118` amostras `< 13,0V`); VE%: **média `65,9%`** (p95 `87,0%`); uso: **`25,7%` marcha lenta** (`vel <= 2 km/h`) vs. **`74,3%` movendo** (`7h 50m 18s`). | Saúde mecânica e térmica excelente; maior parte do uso em `1000–1999 RPM` (`58,6%`) e `< 1000 RPM` (`27,1%`). |

### 4.1 Reanálise com Motor Químico v2 (`scripts/analyze_backup.py`, `v2.6.0`)

| Regime / Leva (`>= 80°C`) | `n` | Mediana | Trim 15% | Rep / IQR | Diagnóstico |
| --- | ---: | ---: | ---: | ---: | --- |
| **Cruzeiro estável (global)** | `5.462` | `+10,90%` | `+11,09%` | IQR `9,30%` | Referência limpa (sem carga alta / lenta) |
| **Marcha lenta quente (global)** | `5.926` | `+13,30%` | `+12,71%` | IQR `7,80%` | Lenta − Cruzeiro = **`+2,40%`** (**OK** `<= +6,0%`) |
| **Aceler. / Carga alta (CL)** | `7.481` | `+4,70%` | `+5,01%` | IQR `6,30%` | Enriquecimento puxava a média p/ baixo na v1 |
| **[1] 09/11 Meu Posto Padrão** (`hora`) | `1.886` | `+10,20%` | `+10,49%` | **`+10,35%`** / `8,50%` | Conf. **Alta** · Tanque **E51** |
| **[2] 28/11 Meu Posto Padrão** (`0131`) | `910` | `+10,90%` | `+11,10%` | **`+11,00%`** / `8,60%` | Conf. **Alta** · Tanque **E52** / Isolado **E52** |
| **[3] 11/12 Meu Posto Padrão** (`0131`) | `675` | `+11,70%` | `+12,34%` | **`+12,02%`** / `9,40%` | Conf. **Média** · Tanque **E54** / Isolado **E55** |
| **[4] 23/12 Shell Neo** (`0131`, pós-purga) | `478` | **`+5,50%`** | **`+6,21%`** | **`+5,86%`** / **`6,30%`** | Conf. **Alta** · **`-6,16%`** vs ant. · Tanque **E40** → **Bomba isolada E35 (65% Gas / 35% Álc)** · lenta−cruz **`+6,20%` `[ALERTA vácuo]`** |

> **Impacto prático da v2:** apenas removendo aceleração/lenta/pré-purga e desconvolvendo os `9,7 L` residuais (`E54`) dos `25,47 L` abastecidos no Shell Neo (`23/12`), a diferença real frente à leva anterior saltou de `-1,94%` (v1) para **`-6,16%`**, com **IQR** reduzido de `9,40%` para **`6,30%`** e estimativa isolada da bomba em **`E35`** (antes mesmo de descontar o `stftBaseline` mecânico do carro). O alerta pontual `lenta-cruz = +6,20%` na leva Shell Neo merece acompanhamento nas próximas viagens quentes para descartar entrada falsa de ar/vácuo (globalmente está em `+2,40%`).

### 4.2 Score Saúde do Motor (`v3.0.0`, 4 pilares × 25%)

Resultado obtido via Seção 9 de [scripts/analyze_backup.py](../scripts/analyze_backup.py) no backup real Civic 2007 R18A1 (`LTFT`/`PID 0152` ausentes neste backup `v2.4.1`, fallback automático para `STFT`):

- **Score Global:** **`90/100` (`Excelente`)**
- **Térmico:** `100/100` (água máx `98°C`, mediana até `80°C`: `158s`)
- **Elétrico:** `95/100` (média `14,34V`, `0,23%` das amostras `< 13,0V`)
- **Injeção:** `86/100` (`IQR 9,3%`, lenta−cruz global `+2,40%`, `VE%` média `65,9%`)
- **Eficiência:** `79/100` (`25,7%` parado, `14,6%` em cut-off)
- **Dicas acionáveis geradas:** acompanhar `118` amostras `< 13,0V` (`97` após `> 15s`), calibrar baseline após tanque cheio (`IQR 9,3%`), monitorar lenta−cruz `+6,20%` da última leva (Shell Neo) e observar impacto do trânsito parado (`25,7%`).

---

## 5. Próximos Passos

1. **Compilar e instalar o APK Android (`v3.0.0`)** no celular físico (via GitHub Actions `build-android-apk.yml` / GitHub Releases) e validar SPP + BLE GATT + splash transparente.
2. **Testar em uso real:**
   - Gravação contínua em 2º plano com Spotify/YouTube Music tocando e tela apagada (> 5 min).
   - Encerramento limpo pelo botão **`⏹ Parar`** na notificação e ao remover o app dos recentes (`stopWithTask="true"` + `START_NOT_STICKY`), validando **0%** de dreno em repouso.
   - Cobertura `dist_obd / delta_PID_0131` próxima de 100% em trajetos completos.
3. **Calibrar o baseline adaptativo de STFT** após um tanque cheio completo no Civic R18A1 e validar em uso real o Motor Químico v2 (acompanhando o indicador Lenta vs. Cruzeiro após o alerta pontual `+6,20%` na leva Shell Neo).
4. **Modularização contínua:** expandir a arquitetura iniciada em `src/fuel-engine-v3.js` e `src/health-engine.js`, extraindo IndexedDB e bridge Capacitor de `index.html` com testes automatizados.
