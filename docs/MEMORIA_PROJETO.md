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

## 3. Decisões Arquiteturais (`v2.4.1` → `v2.5.0`)

### 3.1 Core Web / Telemetria (`v2.5.0`)
- **Fim da duplicação `"Partida do motor"`:** sessões de partida não abrem mais registro paralelo separado da `"Rota automática (movimento)"`, eliminando a inflação artificial da lista de viagens.
- **Detecção real de Cut-Off:** inclusão de **`PID 0145`** (posição relativa da borboleta — `relTps`) e regra por **`lambdaCmd >= 1.85 && rpm > 1100`** (além do fallback `tps <= 15 && load <= 18 && (stft == 0 || lambdaReal >= 1.1)` e `tps <= 1.5`), já que carros drive-by-wire como o Honda R18A1 nunca reportam `TPS <= 1,5%`.
- **Baseline adaptativo de STFT:** calibração relativa ao comportamento real do próprio veículo/injeção, evitando falsos alarmes fixos quando há offset natural de fábrica/desgaste/mistura local.
- **Indicador de cobertura via `PID 0131`:** acompanhamento do odômetro interno da ECU desde o reset de DTCs para medir km reais vs. km gravados.
- **Backup compactado & radiografia local:** redução de tamanho do JSON de backup e inclusão de [scripts/analyze_backup.py](../scripts/analyze_backup.py) (100% privacy-safe, zero coordenadas GPS impressas).

### 3.2 App Android Nativo (Capacitor + Foreground Service)
- **Motivo:** no Chrome/PWA, quando há apps de música tocando (Spotify / YouTube Music), o áudio silencioso usado para manter a aba viva perde foco e o Android suspende o GPS/JS em **~60 segundos**.
- **Arquitetura escolhida:**
  - Empacotamento Capacitor com **`OpenObdForegroundService`** declarado com tipos `location|connectedDevice`.
  - **Bluetooth Classic SPP nativo (`RFCOMM ELM327`)** — sem depender de Web Serial no Chrome.
  - **GPS nativo** em paralelo, sem conflitar com o foco de áudio de música.
  - **Notificação silenciosa persistente** com botão **`⏹ Parar`** para encerramento imediato pelo usuário.
  - **`START_NOT_STICKY` + `stopWithTask="true"`:** ao fechar/remover o app dos recentes, o serviço, o Bluetooth e o GPS são encerrados imediatamente (**0% de consumo em segundo plano**).
- **Distribuição:** APK compilado via workflow GitHub Actions (`build-android-apk.yml`) e publicado no **GitHub Releases**.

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

---

## 5. Próximos Passos

1. **Compilar e instalar o APK Android (`v2.5.0`)** no celular físico (via GitHub Actions `build-android-apk.yml` / GitHub Releases).
2. **Testar em uso real:**
   - Gravação contínua em 2º plano com Spotify/YouTube Music tocando e tela apagada (> 5 min).
   - Encerramento limpo pelo botão **`⏹ Parar`** na notificação e ao remover o app dos recentes (`stopWithTask="true"` + `START_NOT_STICKY`), validando **0%** de dreno em repouso.
   - Cobertura `dist_obd / delta_PID_0131` próxima de 100% em trajetos completos.
3. **Calibrar o baseline adaptativo de STFT** após um tanque cheio completo no Civic R18A1 e acompanhar a evolução entre postos.
4. **Modularização futura:** extrair gradualmente cálculos OBD/combustível, IndexedDB e ponte nativa Capacitor de `index.html` para módulos dedicados e testáveis.
