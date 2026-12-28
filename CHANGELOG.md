# CHANGELOG — OpenOBD Pulse

Todas as alterações notáveis deste projeto serão documentadas neste arquivo, seguindo o padrão [Semantic Versioning (SemVer)](https://semver.org/lang/pt-BR/): `MAJOR.MINOR.PATCH`.

---

## [v3.1.1] - 2026-12-28
### UX & Compatibilidade iPhone (iOS)
- **Avisos Claros de Tela Ligada & 2º Plano no iOS (`index.html`, `README.md`)**: Adicionado aviso visível no modal de instalação iPhone (`#iosInstallModal`) e banner dispensável no Cockpit (`#iosForegroundNotice`) alertando que a Apple pausa GPS/OBD quando a tela apaga ou o app é minimizado (mesmo com música tocando), orientando manter o app aberto na tela com **`🔆 Tela Ligada: ON`**.
- **Pílula Dedicada no iOS (`updatePowerButtonsUi`)**: Em iPhones, `#btnToggleBgAudio` passa a exibir **`🍎 iOS: Manter na tela`** e, ao tocar, ativa `Tela Ligada: ON` com aviso claro (sem usar áudio silencioso).
- **Service Worker (`sw.js`)**: Cache atualizado para `openobd-pulse-v24`.

---

## [v3.1.0] - 2026-12-28
### Adicionado & Melhorado
- **Inteligência de Postos (`src/station-intelligence.js`, `index.html`)**: Normalização de chave por posto/bairro (`normalizeStationKey`), reputação (`🏅 Confiável`, `⚠️ Sob Observação`, `🚫 Evitar`), tendência entre levas, custo real (`R$/km`), preço equivalente E27 e economia mensal estimada (`1.000 km/mês`).
- **Bandeira, Bairro & GPS Local Privado do Posto (`index.html`)**: Novos campos no cadastro e na edição de abastecimentos (`#refuelBrandSelect`, `#refuelNeighborhoodInput`, `#btnCaptureStationGps`, `#btnEditUseCurrentGps`, `#btnEditPullTripGps`) com captura automática ao salvar no dia atual quando o GPS estiver ativo — dados mantidos exclusivamente no aparelho.
- **Mapa Local de Postos Avaliados (`#stationsMapSection`)**: Mapa Leaflet colorido pela reputação do posto com popups informativos, foco em 1 toque (`focusStationOnMap`) e `invalidateSize()` compatível com Android APK WebView e iPhone Safari.
- **Cartão PNG Compartilhável (1080×1080, Zero GPS)**: Botão **`🖼️ Cartão PNG`** (`shareStationCardPng`) gerando laudo visual via Canvas e compartilhando via Web Share (fallback download) sem nenhuma coordenada geográfica.
- **Service Worker (`sw.js`)**: Cache atualizado para `openobd-pulse-v23` incluindo `./src/station-intelligence.js`.

---

## [v3.0.0] - 2026-12-28
### Onda 1 — Super-Motor Universal de Combustível
- **Suporte `STFT + LTFT` (`PID 0107`) e Sensor Flex (`PID 0152`) (`src/fuel-engine-v3.js`, `index.html`)**: Polling condicional de `0107` e `0152` no `slowTick`, priorizando leitura direta de etanol (`ECU_0152`) sobre `STFT_LTFT` e `STFT`, com suporte completo a bombas de **Etanol Hidratado** em `#refuelFuelTypeSelect` e `#editStationFuelTypeSelect`.
- **Gráfico de Evolução SVG, Calculadora Flex R$/km & Laudo sem GPS (`index.html`, `src/fuel-engine-v3.js`)**: Novos blocos `#fuelEvolutionChartBox` e `#flexBreakEvenBox` na aba `⛽ Posto`, selo da fonte química (`ECU 0152` / `STFT+LTFT` / `STFT`) no dossiê e ranking, e botão **`📤 Laudo`** (Web Share / área de transferência, zero coordenadas GPS).
- **Textos Universais Multi-Veículo**: Removidos textos fixos de Civic 2007 da UI e exibido `#seedNov09Box` apenas quando o veículo ativo for `veh_civic_r18`.

### Onda 2 — APK Android Universal (SPP + BLE GATT) & Ícones Transparentes
- **Bluetooth BLE GATT Nativo (`OpenObdForegroundService.java`, `OpenObdBackgroundPlugin.java`, `index.html`)**: Nova ponte `NATIVE_BLE` em `connectBLE()`, `sendObdCommand()` e `markDisconnected()` com descoberta de serviços ELM327 BLE, encerramento completo em `onTaskRemoved` e sincronização de `design-system/` + `src/` via `scripts/sync-www.js`.
- **Splash & Launcher Sem Borda**: Emblema transparente em `#0B0F17` gerado para todas as densidades Android.

### Onda 3 — Modularização, Design System, Onboarding & Saúde do Motor
- **Design System & Motores Modulares (`design-system/tokens.css`, `docs/DESIGN_SYSTEM.md`, `src/fuel-engine-v3.js`, `src/health-engine.js`)**: Tokens semânticos CSS e módulos UMD integrados ao `index.html` e ao cache offline (`openobd-pulse-v22`).
- **Onboarding 3 Passos & Painel Saúde do Motor (0–100)**: Novo cartão dispensável `#fuelQuickStartCard` na aba `⛽ Posto` e painel `#engineHealthCard` (4 pilares: Térmico, Elétrico, Injeção e Eficiência) na aba `⚡ Elétrica`.

---

## [v2.6.3] - 2026-12-28
### Corrigido & Melhorado
- **2º Plano Nativo Automático na Interface (`index.html`)**: No APK Android, o botão `🔋 2º Plano: OFF/ON` agora exibe um selo informativo **`🔋 2º Plano Nativo: Automático`** (sem acionar áudio silencioso nem disputar foco com a música); o botão continua ativo apenas na PWA de navegador.
- **Detecção Rápida de Motor/Chave Desligada e Fim da Mistura de Viagens (`index.html`)**:
  - `closeActiveTrip` salva `closeReason` e atualiza a notificação nativa do Android (`"<motivo> — aguardando próxima partida"`).
  - `startNewSession` reduz a janela de retomada após `Motor desligado` / `Chave desligada` para **45 segundos** (evita apagar o sinal no semáforo sem juntar viagens quando você desliga o carro e volta após 3 minutos); para falhas rápidas de Bluetooth mantém **3 minutos**.
  - Limite de falhas consecutivas de `010C` (`ecuOffCount`) reduzido de `6` para `2` leituras (~10–15s).
- **Service Worker (`sw.js`)**: Cache atualizado para `openobd-pulse-v21`.

---

## [v2.6.2] - 2026-12-28
### Visual & Android
- **Ícone Oficial no Instalador e Launcher Android (`android/app/src/main/res/mipmap-*`, `ic_launcher_background.xml`)**: Substituídos os ícones padrão do Capacitor pelo ícone oficial do **OpenOBD Pulse** (`icon-512.png`) em todas as densidades (`mdpi` a `xxxhdpi`), com fundo adaptativo escuro `#0B0F17`, versão circular e zona segura de 66%.
- **Splash Screen Escura (`drawable*/splash.png`)**: Geradas telas de abertura escuras (`#0B0F17`) com o ícone centralizado preservando todas as resoluções retrato e paisagem.
- **Service Worker (`sw.js`)**: Cache atualizado para `openobd-pulse-v20`.

---

## [v2.6.1] - 2026-12-28
### Adicionado & Melhorado
- **APK Android Assinado com Chave Fixa (`android/app/build.gradle`, `.github/workflows/build-android-apk.yml`)**: Pipeline atualizado para `assembleRelease` com keystore permanente armazenada em *GitHub Secrets* e `versionCode` / `versionName` derivados automaticamente de `version.json`, permitindo instalar futuras atualizações nativas diretamente por cima sem perder dados locais.
- **Atualização Unificada Android + iPhone (`capacitor.config.json`)**: O APK agora aponta para `https://wagnerglorenz.github.io/OpenOBD-Pulse/` com `errorPath: "index.html"` e cache offline do Service Worker (`openobd-pulse-v19`), mantendo a mesma versão atualizada automaticamente tanto no APK Android quanto na PWA do iPhone (Safari/Bluefy).

---

## [v2.6.0] - 2026-12-28
### Adicionado & Melhorado
- **Editor Completo de Abastecimento & Odômetro com Recálculo em Cascata (`index.html`)**: `#editRefuelStationModal` ampliado para editar posto, combustível, odômetro, data/hora local, litros, preço R$/L, total R$ (sincronização bidirecional), riscos antes e tanque cheio; `recalculateVehicleRefuelsCascade()` recalcula `deltaKm`, `pumpKml`, `costPerKm`, `lastKnownOdoKm` e `odoOffset` (pelo `PID 0131` mais próximo) ao editar ou excluir registros.
- **Motor Químico v2 (`index.html`)**: Novos helpers estatísticos (`calcMedian`, `calcTrimmedMean`, `calcIqr`) e filtros de cruzeiro estável (`isSteadyCruiseFuelSample`) e marcha lenta quente (`isWarmIdleFuelSample`); `estimateFuelMixtureFromEcu` suporta `steadyMode` sem ruído de sonda transitória e entrega nível de confiança (`Alta`/`Média`/`Baixa`), IQR e alerta de possível entrada falsa de ar (`idleCruiseDiff > 6%`).
- **Separação Automática de Levas, Purga `15 km / 1,5 L` & Desconvolução Parcial (`index.html`)**: `computeRefuelBatchStats` ancora sessões via `PID 0131` (com fallback por janela temporal sem duplicar sessões), exige purga de `15 km` ou `1,5 L` queimados (ou 3 viagens válidas com `>= 10 km`), estima o etanol **isolado do posto** descontando o resíduo da leva anterior e detecta automaticamente trocas de lote não lançadas (`#autoRefuelDetectBanner`).
- **Ranking de Postos, Metodologia & SW (`index.html`, `sw.js`)**: `renderStationClassifier` exibe etanol isolado do posto, Δ STFT de cruzeiro, `km/L OBD`, `R$/km` e confiança; modal `ℹ️ Como calculamos` atualizado; cache do Service Worker atualizado para `openobd-pulse-v18`.

---

## [v2.5.0] - 2026-12-28
### Adicionado & Corrigido
- **Fim da Duplicação `"Partida do motor"` → `"Rota automática (movimento)"` (`index.html`)**: Ao entrar em movimento (`> 5 km/h` por 5s), a sessão inicial de partida agora é promovida no próprio registro em vez de abrir uma segunda viagem; removido o limite em memória de 50 sessões em `startNewSession` e adicionado o botão **`🧹 Mesclar partidas duplicadas`** (`mergeDuplicateStartSessions()`) em `📊 Custos`.
- **Cut-Off, Aceleração Forte, EcoBar e Shadow para Carros Drive-by-Wire (`index.html`)**: Leitura do `PID 0145` (posição relativa da borboleta) no loop ao vivo e novos helpers compartilhados `isCutOffSample()` e `isHarshSample()` usados no resumo de viagem, barra Eco ao vivo, HUD do mapa e guia Shadow.
- **Referência STFT Adaptativa por Veículo & Limpeza de Amostras (`index.html`)**: `computeRefuelBatchStats` agora filtra apenas leituras `Closed Loop` sem cut-off (`lambdaCmd < 1.5`), `estimateFuelMixtureFromEcu` desconta o `stftBaseline` do veículo ativo e foi adicionado o botão **`🎯 Calibrar Ref. STFT`** na aba `⛽ Posto`.
- **Isolamento Multi-Veículo, Backup Compacto Completo & Alertas de Lacuna (`index.html`)**: `calcSessionsSince` e `#btnAnalyzeAll` passam a usar `getVehicleSessions()`; backup JSON compactado (`JSON.stringify` sem indentação) agora salva e restaura `lastEcu0131Km`, `oilLastKm`, `fuelBlend` e `fuelPrice`; cartões de viagem exibem badges de **`⚠️ Corte em movimento`** e **`⚠️ +X km fora do registro`** (via salto do `PID 0131`).
- **Ponte Nativa Android via Capacitor (`OpenObdBackground`)**: Integração em `index.html` para serviço em 2º plano com notificação persistente, GPS nativo mesmo com tela apagada + música, listener `serviceStopped` e conexão Bluetooth SPP nativa (fallback para Web Serial/BLE no navegador).
- **Service Worker (`sw.js`)**: Cache atualizado para `openobd-pulse-v17`.

---

## [v2.4.1] - 2026-12-11
### Corrigido
- **Distância e Tempo Real em 2º Plano (`summarizeSession` em `index.html`)**: Corrigido o cálculo que truncava intervalos `> 15s` para `1s`; agora utiliza distância real por Haversine entre coordenadas GPS válidas e tempo real decorrido em gaps de segundo plano ou modo `Só GPS`.
- **Gravação Contínua no Modo Só GPS (`recordGpsOnlyPoint` / `startGpsAlwaysOn`)**: Pontos agora são gravados diretamente no callback do `watchPosition` (além do fallback `setInterval` e eventos `visibilitychange`), garantindo registro e salvamento mesmo quando timers são limitados pelo navegador.
- **Prevenção de Corridas Picotadas (`startNewSession` / `handleAutoTripTick`)**: Sessões encerradas automaticamente podem ser retomadas em até 5 minutos, pausas causadas por congelamento em 2º plano não disparam `"Parado > 2 min"` indevidamente e o limite de falhas de `010C` subiu para 6 leituras.
- **Modo 2º Plano + Música (`startSilentBgAudio`)**: Adicionada detecção de pausa por foco de áudio para avisar o usuário e tentar retomar ao retornar para o app.
- **Service Worker (`sw.js`)**: Cache atualizado para `openobd-pulse-v16`.

---

## [v2.4.0] - 2026-12-11
### Adicionado & Corrigido
- **Edição do Último Posto (e Histórico) com Botão `💾 Salvar` (`index.html`)**: Adicionado botão `✏️ Editar Posto` no dossiê da leva ativa e em cada abastecimento do histórico, abrindo modal (`#editRefuelStationModal`) com sugestões de postos anteriores (`#knownStationsList`) e opção de salvar alterações no nome do posto e tipo de combustível.
- **Botão Informativo `ℹ️ Como calculamos` (`#fuelCalcInfoModal`)**: Explicação completa e transparente da metodologia de cálculo (PIDs OBD-II SAE J1979 `0106`, `0134`, `0144`, `0105`, `0103`, `010C`, base estequiométrica Gasolina `14,7:1` vs. Etanol `9,0:1` e motivo da carência de 3 viagens).
- **Limpeza Automática ao Reabastecer + Carência de 3 Viagens Válidas**: Ao registrar um novo abastecimento, a análise química anterior é imediatamente limpa (`resetMixtureUiBox`) e permanece bloqueada até completar **3 viagens válidas (`>= 0,30 km`)** para eliminar o efeito do combustível residual no fundo do tanque e na linha.
- **Correção de Horário no Abastecimento do Dia Atual**: `saveRefuelRecord()` agora usa o horário exato atual quando a data selecionada é hoje, evitando que viagens feitas mais cedo no mesmo dia entrem na leva nova.
- **Service Worker (`sw.js`)**: Cache atualizado para `openobd-pulse-v15`.

---

## [v2.3.0] - 2026-12-03
### Compatibilidade iPhone (iOS) — mantendo Android como foco principal
- **PWA Instalável no iOS (`index.html`)**: Adicionadas meta tags `apple-mobile-web-app-capable`, `apple-mobile-web-app-status-bar-style="black-translucent"`, `apple-mobile-web-app-title`, `apple-touch-icon` (192px e 512px) e modal de instalação passo a passo no Safari (`#iosInstallModal`) ativado pelo botão `📲` quando fora do modo standalone.
- **Safe Area & Anti-Zoom no Safari (`index.html`)**: Adicionado `viewport-fit=cover`, espaçamentos `env(safe-area-inset-top)` / `env(safe-area-inset-bottom)` no topo, barra de navegação (`min-height: 44px`), toast e controles do Mapa HUD, além de regra CSS exclusiva para iOS (`@supports (-webkit-touch-callout: none)`) mantendo `font-size: 16px` em inputs/selects para evitar zoom automático sem alterar o layout do Android.
- **Tratamento Seguro de Bluetooth/Serial no iOS**: Corrigido erro de runtime em `forgetSerialPorts()` quando `navigator.serial` não existe; `connectSerialSPP()` e `connectBLE()` agora exibem orientações claras no iPhone (Modo `📍 Só GPS` + Mapa HUD no Safari, ou uso do navegador gratuito **Bluefy** com scanner OBD-II BLE 4.0/5.0).
- **Exportação, Voz e 2º Plano no iOS**: Helper unificado `exportOrDownloadFile` (priorizando `navigator.share` com fallback DOM-safe), destravamento de `speechSynthesis` no primeiro gesto no iOS, retorno de status em `requestWakeLock()` e aviso contextual no botão `🔋 2º Plano`.
- **Service Worker (`sw.js`)**: Cache atualizado para `openobd-pulse-v14`.

---

## [v2.2.0] - 2026-11-17
### Adicionado
- **10 Perfis Térmicos Específicos por Família de Motor (`THERMAL_PROFILES`)**: Honda R18/i-VTEC, VW EA111, VW EA211 TSI, GM Onix/Tracker, Fiat Firefly/GSE, Toyota Dual VVT-i, Hyundai Kappa, Ford Dragon, Renault K4M/SCe e Jeep E-TorQ/T270 com seleção automática ou manual no cadastro de veículos.

---

## [v2.1.0] - 2026-11-16
### Adicionado & Otimizado
- **100% Offline Real (`sw.js`)**: Service Worker pré-armazena e mantém em cache também Tailwind CSS e Leaflet JS/CSS (inclusive respostas cross-origin/opaque) para abrir sem internet em subsolos/garagens.
- **Loop OBD-II Acelerado por PIDs Descobertos (`isPidSupported`)**: Pula automaticamente sensores que o veículo não possui após o mapeamento `0100/0120/0140`, aumentando a taxa de atualização no ELM327 v1.5.
- **Mapa HUD Incremental**: Desenha apenas os segmentos novos do trajeto e reutiliza o marcador do carro, eliminando travamentos em viagens longas.
- **Compartilhar / Importar Perfil do Carro (`📤 Perfil p/ Amigos` / `📥 Importar Perfil`)**: Permite trocar apenas a ficha técnica e o mapa de sensores do veículo com amigos, sem viagens ou dados de GPS.
- **Filtro de 5 Minutos para Alerta de Bateria/Alternador**: Evita falso alarme ao desligar a chave; o alerta sonoro de tensão baixa (`< 13.0V`) só dispara após 5 minutos contínuos com o motor realmente ligado (`RPM > 550`).

---

## [v2.0.0] - 2026-11-16
### Adicionado & Melhorado
- **Botão `🗺️ Mapa HUD` Mais Evidente no Cockpit**: Ícone ampliado e rótulo claro ao lado de `📍 Só GPS` para identificar o mapa ao vivo na hora.
- **Nova Aba `ℹ️ Sobre` após `📊 Custos`**: Exibe a versão instalada do aplicativo, botão `🔄 Buscar Update`, resumo de privacidade local e o histórico das últimas melhorias do `CHANGELOG.md`.
- **Medidor de Economia no HUD do Mapa**: Substitui a temperatura fixa da água no painel flutuante do mapa pelo indicador ao vivo de Economia (`%` / `⚡ Cut-Off`), mantendo o alerta visual e sonoro caso a água se aproxime da temperatura máxima do motor.

---

## [v1.9.0] - 2026-11-16
### Adicionado
- **Atualização Dentro do App sem Precisar Desinstalar (`🔄 Update`)**:
  - Verificação automática (e manual em `🛠️ Avançado`) via `version.json` (`no-store`) + eventos do Service Worker (`sw.js` com `SKIP_WAITING`).
  - Quando sai uma versão retrocompatível, exibe o banner no topo com botão **`🔄 Update`** que limpa o cache antigo, aplica a nova versão e preserva 100% dos dados em `IndexedDB` e `localStorage` (`runDataMigrations`).
  - Quando uma versão futura não for retrocompatível (`requiresReinstall` / `minCompatibleVersion`), exibe aviso explícito orientando a desinstalar e baixar novamente com link clicável e botão de copiar.

---

## [v1.8.0] - 2026-11-16
### Adicionado
- **Busca Gratuita de Ficha & Sensores no Cadastro (`🌐 Buscar Ficha (Wi-Fi/3G)`)**:
  - Consulta bases públicas 100% gratuitas sem API key (BrasilAPI FIPE + NHTSA vPIC) cruzadas com o Catálogo Técnico Brasileiro (`BR_CAR_SPECS_DB`) e o catálogo local já descoberto.
  - Preenche automaticamente cilindrada, câmbio, capacidade do tanque, marcador do painel e perfil térmico do motor.
- **Auto-Descoberta Real de Sensores OBD-II (`0100 / 0120 / 0140`) & Catálogo Local (`openobd_vehicle_catalog_v1`)**:
  - Ao plugar o scanner em qualquer carro novo (ou tocar em `🔍 Mapear Sensores` em `🔬 ECU`), o app lê os bitmasks oficiais da central e salva a lista real de sensores no perfil do veículo, no catálogo local e no backup JSON para evolução contínua.

---

## [v1.7.0] - 2026-11-16
### Adicionado
- **Shadow — Guia Virtual de Economia em Tempo Real (`👻 Shadow: ON/OFF`)**:
  - Seleciona automaticamente a sua viagem mais econômica já gravada para o mesmo ponto de origem/rota (`findBestShadowTrip`).
  - Compara velocidade, RPM, aceleração (TPS/Cut-off) e `km/L` trecho a trecho por GPS (`<= 85 m`) e orienta por voz e banner no Cockpit/Mapa HUD (*"Vá um pouco mais devagar"*, *"Mantenha assim"*, *"Tire o pé para aproveitar o freio-motor"*).
  - Pode ser ligado ou desligado em 1 toque no `🚗 Cockpit` ou no `🗺️ Mapa HUD` (preferência salva no celular).

---

## [v1.6.0] - 2026-11-16
### Adicionado & Melhorado
- **Mapa HUD com Rotação Automática no Sentido da Via (`🧭 Rotação: ON/OFF`)**:
  - Rotação suave acompanhando a direção GPS do carro (heading/bearing) mantendo a via sempre para cima e os mostradores sempre retos.
  - Botão de 1 toque no canto superior do Mapa HUD para alternar entre rotação automática e Norte Fixo.
- **Perfis Térmicos Multi-Veículo & Alerta Sonoro Apenas Perto da Máxima**:
  - Perfis calibrados por motorização (`Honda i-VTEC`, `Turbo / TSI / Ecotec`, `Aspirado Padrão` e `Universal`) com seleção automática ou manual no cadastro do carro.
  - Removido o aviso sonoro ao atingir 80°C: o alerta por voz agora toca **exclusivamente** quando a temperatura da água se aproxima do limite máximo do motor (`108°C` no Honda/Turbo ou `104°C` nos aspirados padrão).

---

## [v1.5.0] - 2026-11-16
### Adicionado & Melhorado
- **Menu Separado na Aba `⛽ Posto` (`🧪 Leva & Tanque | ⛽ Abastecer | 🏆 Postos & Levas`)**:
  - Organização limpa separando o acompanhamento diário da leva atual, o formulário de bomba e o histórico/ranking.
- **Leva de Combustível Ativa & Dossiê Consolidado entre Abastecimentos**:
  - Atalho de 1 toque para lançar o abastecimento retroativo de **Seg 09/11 (21,0 L • R$ 150,00)** e campo de data em todos os abastecimentos.
  - Todas as viagens feitas desde o abastecimento entram automaticamente no dossiê daquela leva (`batchReport`), acumulando `km`, litros queimados, saldo dos litros colocados e **média química consolidada** (`% Gasolina / % Álcool`, `STFT` médio) em todas as viagens quentes da leva.
- **Tanque Virtual Calibrável por Riscos (Manual Civic 2007: 50 L / 20 Riscos)**:
  - Campos de **Capacidade do Tanque (L)**, **Marcador do Painel (riscos)** e **Faixa de Abastecer (2 a 3 riscos finais ≈ 9,5 L)** no cadastro de veículos.
  - Medidor visual de 20 riscos, cálculo de autonomia até chegar nos **2 a 3 riscos finais** (antes da reserva de ~8,5 L) e ferramenta **`🎯 Regular / Aferir Riscos ou Litros do Painel`** que corrige o volume e recalibra o fator de consumo (`fuelCalibFactor`).

---

## [v1.4.0] - 2026-11-15
### Adicionado
- **Isolamento Real Multi-Veículo**: Viagens, abastecimentos, médias, gráficos, revisão de óleo e odômetro filtrados automaticamente pelo veículo ativo (`vehicleId`).
- **Restaurar Backup JSON (`📥 Restaurar Backup`)**: Importação segura com merge no IndexedDB (`obd_trips_db`), veículos, locais conhecidos e abastecimentos sem duplicação.
- **Alertas por Voz ao Dirigir (`🔊 Voz: ON/OFF`)**: Avisos falados via `speechSynthesis` (pt-BR) para temperatura crítica (`>= 102°C`), alternador fora da faixa (`< 13.0V` / `> 14.9V`) e motor aquecido a `80°C`.
- **Dicionário Offline de DTCs em Português + Nível do Tanque (`PID 012F`)**: Tradução de códigos `P0xxx` no check-up e exibição opcional da % do tanque na barra ao vivo.
- **Modo Só GPS (`📍 Só GPS`)**: Gravação de trajeto, velocidade GPS e Mapa HUD mesmo sem o scanner OBD-II conectado, sem contaminar médias de combustível.
- **Raio-X de Gastos (`Parado vs Urbano vs Rodovia`)**: Quebra percentual e financeira (R$) por faixa de velocidade na aba `📊 Custos`.

---

## [v1.3.0] - 2026-11-15
### Adicionado & Corrigido
- **Encerramento Real de Viagem ao Tirar a Chave**:
  - Nova função `closeActiveTrip()`: fecha e salva a viagem no IndexedDB, limpa a sessão ativa e zera os mostradores após 3 ciclos sem resposta da ECU (~8s com chave desligada) ou queda do Bluetooth.
  - Botão explícito **⏹️ Encerrar** no `🚗 Cockpit` para fechar a viagem em 1 toque.
- **Mapa Ao Vivo em Tempo Real + Modo HUD Tela Cheia**:
  - Atualização contínua do trajeto no mapa enquanto dirige (`update`/refresh incremental) com marcador da posição atual do carro.
  - Novo modo **⛶ Mapa HUD** (tela cheia) com painel flutuante no canto exibindo velocidade (`km/h`), consumo instantâneo (`km/L`), média da viagem, marcha/RPM, temperatura da água (`°C`), distância e custo (`R$`), além de trava `🎯 Seguir`.
- **Controle de Tela Ligada & Gravação em 2º Plano**:
  - Toggles `🔆 Tela Ligada` (WakeLock com re-aquisição automática via `visibilitychange`) e `🔋 2º Plano` (áudio silencioso + `MediaSession`).
  - Gravação no IndexedDB a cada 2 amostras + flush imediato em `visibilitychange`/`pagehide`.

---

## [v1.2.0] - 2026-11-13
### Melhorado & Adicionado
- **Fluidez Mobile & Modo Direção Limpo (`🚗 Cockpit`)**:
  - Cabeçalho compactado em 1 única linha no celular.
  - Recolhimento automático das opções avançadas de pareamento e rota manual ao entrar em `Estado 4/4 (Motor Ligado)`.
  - Barra ao vivo com **Trajeto Atual (km, min, R$, km/L)**, **Eco-Score instantâneo**, detecção de **Cut-Off (consumo zero)** e indicação dinâmica do tipo de câmbio do veículo ativo (`Manual`, `Automático`, `CVT`).
- **Navegação Segmentada `⚡ Elétrica | 🔬 ECU & Matriz` + Gráficos SVG**:
  - Alternância em 1 toque entre Bateria/Alternador e ECU/Sensores.
  - Sparkline SVG de tensão elétrica e **Resumo Semafórico do Motor** (Termostática, Mistura STFT, Catalisador e Falhas).
- **Chips Rápidos em `🗺️ Rotas` & Novos Insights em `📊 Custos`**:
  - Botões de 1 toque (`🏠 Casa`, `🏫 Escola`, `🏢 Trabalho`, `🛒 Mercado`) + resumo da viagem selecionada abaixo do mapa.
  - Gráfico comparativo de gastos/eficiência das últimas 7 viagens, **Manutenção Preventiva por Odômetro** (troca de óleo 10.000 km), badge de **Eco-Score**, **Cut-Off**, **Motor Frio (<75°C)** e renomeação rápida da etiqueta da rota.

---

## [v1.1.0] - 2026-11-13
### Adicionado
- **Rotas Automáticas & Reconhecimento de Padrões (Geo-cluster)**:
  - Início automático da viagem ao detectar motor ligado (`RPM > 300`) e veículo em movimento (`> 5 km/h` por 5s), sem precisar tocar em botões.
  - Encerramento automático ao desligar o motor ou permanecer parado por mais de 2 minutos.
  - Cadastro de **Locais Conhecidos** (`openobd_known_places_v1`, raio de 150 m) e agrupamento automático por coordenadas de origem/destino (ex: `Casa ➔ Colégio do Caio`), comparando tempo e consumo com a média histórica daquela rota.
- **Nova Arquitetura em 5 Abas**:
  - `🚗 Cockpit`, `⚡ Elétrica`, `⛽ Posto` (aba exclusiva para abastecimento e odômetro), `🗺️ Rotas` e `📊 Custos` (resumo financeiro, veículos e Google Drive).
  - Acesso rápido à aba `🔬 ECU & Matriz` preservado dentro de `⚡ Elétrica`.
- **Diagnóstico Elétrico Completo (`⚡ Elétrica`)**:
  - Leitura contínua de bateria em repouso/Pino 16 (`ATRV`), queda mínima na partida (cranking drop `≥ 9.8V` / `9.0-9.7V` / `< 9.0V`) e saúde do alternador (`13.7V – 14.6V` ideal, alertas `< 13.2V` e `> 14.8V`) com histórico recente e guia de teste sob carga.

---

## [v1.0.0] - 2026-11-13
### Adicionado
- **Rebranding Oficial para OpenOBD Pulse**: Nova identidade visual com logotipo vetorial (`icon.svg`), nome e manifesto PWA universal (`manifest.webmanifest`).
- **Assistente de Boas-Vindas no Primeiro Acesso (Setup Wizard)**:
  - Apresentação completa do projeto no primeiro uso.
  - Declaração explícita de privacidade: modelo freemium/gratuito, dados 100% locais no dispositivo, nenhum envio para servidores externos.
  - Esclarecimento sobre o backup opcional no Google Drive pessoal e garantia de que futuros compartilhamentos serão estritamente consensuais, anônimos e limitados a telemetria do motor, nunca incluindo localização ou trajetos GPS.
  - Cadastro guiado do veículo: Apelido, Marca, Modelo, Cilindrada do motor (L), Tipo de Câmbio e Mistura de Combustível.
- **Gerenciador Multi-Veículos**:
  - Capacidade de alternar entre múltiplos carros cadastrados.
  - Opção de adicionar novos veículos e resetar configurações.
- **Armazenamento Contínuo e Não Destrutivo no IndexedDB**:
  - Cada viagem e ciclo de motor é salvo individualmente como registro imutável no banco local `obd_trips_db` no celular.
  - Eliminação do limite de 50 viagens e fim de qualquer sobrescrita de dados.
- **Detector Químico Estimado de Mistura (Gasolina % vs Álcool %)**:
  - Cálculo por equivalência de Lambda e compensação STFT (Sonda Wideband 0134 + 0106).
  - Classificador histórico por posto de combustível.
- **Licenciamento Proprietário de Uso Gratuito (Freemium)**:
  - Código protegido e uso livre gratuito aos motoristas.

---

## [v0.3.1] - 2026-11-13
### Adicionado
- Controle de abastecimentos na bomba com cálculo de km rodados e média real (km/L).
- Odômetro inteligente com leitura via ECU (PID 0131) e diálogo manual de confirmação em caso de motor desligado.

## [v0.3.0] - 2026-11-13
### Adicionado
- Interface reformulada em 4 abas fixas no rodapé (Cockpit, ECU & Saúde, Mapa & Rotas, Custos & Histórico).
- Mapa interativo Leaflet com desenho de rotas e cores por eficiência/trânsito.
- Calibração de marcha para câmbio manual e misturas regionais E32/E30.

## [v0.2.0] - 2026-11-12
### Adicionado
- PWA instalável offline no Android via Web Serial Bluetooth SPP (38400 baud).
- Varredura de 7 subsistemas da ECU e leitura de falhas (DTCs).

## [v0.1.0] - 2026-11-12
### Adicionado
- Versão inicial MVP do scanner OBD-II para protocolo CAN 29-bit 500k (ISO 15765-4).