# OpenOBD Pulse 🚗⚡

**OpenOBD Pulse** é uma plataforma progressiva (PWA) de telemetria automotiva em tempo real, diagnóstico de injeção eletrônica, cálculo de eficiência energética e mapas de calor de rotas, projetada para se conectar diretamente a scanners OBD-II (Bluetooth Classic SPP / BLE) direto do navegador Google Chrome no Android e computadores.

---

## 🔒 Privacidade e Propriedade dos Dados

- **100% Local no Dispositivo**: Todas as leituras de sensores, viagens, paradas e históricos de abastecimento são armazenados exclusivamente na memória do seu próprio aparelho através do banco de dados local **IndexedDB** (`obd_trips_db`).
- **Nenhum Dado é Coletado ou Enviado a Servidores**: O projeto **não possui servidores de telemetria centralizados** e não envia dados pela internet.
- **Backup Pessoal Opcional**: O usuário pode, a seu próprio critério, exportar arquivos CSV/JSON ou conectar seu próprio Google Drive para backup pessoal privativo.
- **Garantia Ética de Localização**: Mesmo em eventuais recursos futuros de compartilhamento comunitário de calibração de consumo, **dados de GPS, localização, mapas e trajetos jamais serão compartilhados**.

---

## 📱 Compatibilidade: Android (Foco Principal) & iPhone (iOS)

- **Android (Foco Principal — Experiência Completa)**: Instale como PWA pelo Google Chrome. Suporta conexão direta ao scanner OBD-II via **Web Serial (Bluetooth Classic SPP)** e **Web Bluetooth (BLE)**, gravação contínua e alertas por voz.
- **iPhone / iOS (Compatibilidade PWA)**:
  - **Instalação**: Abra no **Safari**, toque em **Compartilhar (⬆️)** e escolha **"Adicionar à Tela de Início"** (protege os dados locais contra limpeza automática do Safari e abre em tela cheia respeitando Notch/Dynamic Island).
  - **Recursos Nativos no Safari**: **Modo `📍 Só GPS`**, **Mapa HUD ao vivo**, **Diário de Posto & Tanque**, **Custos & Manutenção** e exportação via folha de compartilhamento do iOS funcionam normalmente.
  - **Scanner OBD-II no iPhone**: Como o Safari/WebKit não suporta Web Serial nem Web Bluetooth, para ler sensores ao vivo no iPhone utilize um **scanner OBD-II BLE (4.0/5.0)** abrindo o link no navegador gratuito **Bluefy** (App Store). Scanners Bluetooth Classic (SPP) antigos não são compatíveis com iOS.
  - **Tela Ligada & 2º Plano no iPhone**: Pela política da Apple para navegadores/PWAs (Safari e Bluefy), o iOS pausa o GPS e o Bluetooth quando a tela apaga ou o app vai para segundo plano (mesmo com música tocando). Para gravar sem cortes no iPhone, mantenha o app aberto na tela com **"🔆 Tela Ligada: ON"**.

---

## 🤖 App Android Nativo (APK — 2º Plano Real com Música)

Para quem dirige ouvindo **Spotify, YouTube Music ou podcasts**, o navegador Chrome/PWA tem uma limitação do próprio sistema: ao perder o foco de áudio silencioso, o Android suspende o GPS e o JavaScript em **~60 segundos**.

O **APK Android nativo (Capacitor)** resolve esse limite sem abrir mão da privacidade 100% local:

- **`OpenObdForegroundService` (`location|connectedDevice`)**: mantém a gravação ativa com a tela apagada e música tocando normalmente, sem conflito de foco de áudio.
- **Notificação silenciosa com botão `⏹ Parar`**: controle rápido para encerrar a sessão a qualquer momento.
- **Encerramento limpo (`START_NOT_STICKY` + `stopWithTask="true"`)**: ao fechar o aplicativo pelos recentes, o serviço, o Bluetooth e o GPS param imediatamente — **0% de consumo de bateria** em segundo plano.
- **Bluetooth Classic SPP (`RFCOMM ELM327`) + BLE GATT nativos (`BluetoothGatt`, `v3.0.0`)**: conexão direta ao scanner OBD-II (Classic ou BLE 4.0/5.0) sem depender do Web Serial do Chrome, com splash transparente sem borda sobre `#0B0F17`.
- **Atualização unificada Android + iPhone**: o APK aponta para `https://wagnerglorenz.github.io/OpenOBD-Pulse/` com fallback offline via Service Worker, então melhorias de tela/cálculos atualizam automaticamente nos dois sistemas ao abrir o app.
- **Assinatura fixa no APK (`v2.6.1+`)**: compilado em `release` com chave permanente nos *GitHub Secrets* — quando houver atualização nativa, o novo APK instala por cima mantendo 100% dos dados locais.
- **Onde baixar o APK**: disponível em **GitHub Releases** (compilado automaticamente pelo workflow `build-android-apk.yml`).

---

## ⚡ Principais Funcionalidades

- **Assistente Inicial de Configuração (Setup Wizard)**: Cadastro de múltiplos veículos (marca, modelo, cilindrada do motor, tipo de câmbio e combustível).
- **Cockpit em Tempo Real**: Velocidade real, rotação (RPM), indicador dinâmico de marcha engatada, consumo instantâneo (km/L e L/h), temperatura da água, avanço de ignição e sonda lambda.
- **Diagnóstico & Saúde da ECU**: Varredura dos subsistemas da injeção eletrônica, leitura de códigos de falha (DTCs Mode 03 / Mode 07), corrente da sonda Wideband (mA) e eficiência volumétrica (VE%).
- **Detector Estimado de Mistura (Gasolina % vs. Etanol %)**: Cálculo estequiométrico estimado por correção de combustível STFT e sonda lambda, além de classificador de postos de combustível.
- **Diário de Abastecimento & Odômetro Inteligente**: Registro de litros e valor na bomba, odômetro integrado via ECU (PID 0131) ou manual, cálculo de km rodados e custo real por quilômetro.
- **Mapas de Calor de Trajetos**: Visualização Leaflet/OpenStreetMap colorida por intensidade de consumo e trânsito.

### Novidades da `v2.5.0` → `v3.0.0`
- **`v3.0.0` — Plataforma Universal (Ondas 1–3)**: Super-Motor de Combustível Universal (`STFT + LTFT` `PID 0107`, sensor Flex `PID 0152`, suporte Etanol vs. Gasolina, Calculadora Flex `R$/km`, Gráfico de Evolução dos Postos em SVG, Laudo do Posto compartilhável **sem GPS**, textos livres de acoplamento ao Civic); APK Android Universal (SPP + **BLE GATT** nativos + splash transparente sem borda); modularização ([`src/fuel-engine-v3.js`](src/fuel-engine-v3.js), [`src/health-engine.js`](src/health-engine.js)), Design System ([`design-system/tokens.css`](design-system/tokens.css), [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md)), Onboarding de 3 passos e Painel **Saúde do Motor (0–100)**.
- **`v2.6.0` — Motor Químico v2 & Editor em Cascata**: análise em **cruzeiro estável** (`>= 80°C`, Closed Loop, `λ 0,97–1,03`, `>= 20 km/h`, `1400–3000 RPM`, `load 18–55%`, `|ΔTPS| <= 1,5%`) com estatística robusta (`mediana + média aparada 15%`), IQR/confiança e alerta de entrada falsa de ar (**Lenta vs. Cruzeiro** `> +6,0%`); purga de **`15 km / 1,5 L`**; **desconvolução de tanque parcial**; **âncora `PID 0131`**; **detector automático de troca de lote** (`ΔSTFT >= 3,5%`); e **editor completo de abastecimento/odômetro** com recálculo em cascata.
- **`v2.5.0` — Core & Diagnóstico**: fim da duplicação de sessões `"Partida do motor"`, cut-off real via `PID 0145` (`relTps`) + `lambdaCmd >= 1.85`, baseline adaptativo de STFT, indicador de cobertura `PID 0131`, backup compactado e script local privacy-safe [`scripts/analyze_backup.py`](scripts/analyze_backup.py) (nunca imprime coordenadas GPS; atualizado na `v3.0.0` com `STFT+LTFT`, `PID 0152` e **Score Saúde do Motor 0–100**).
- Documentação viva: [`docs/MEMORIA_PROJETO.md`](docs/MEMORIA_PROJETO.md), [`docs/EVOLUTION.md`](docs/EVOLUTION.md), [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md) e [`CHANGELOG.md`](CHANGELOG.md).

---

## 🧪 Como Funciona a Análise de Combustível (OBD-II)

Como carros a gasolina não têm sensor físico de álcool, o aplicativo estima a mistura lendo diretamente pela central do carro (OBD-II) o **STFT (`PID 0106`)** — que mostra quanto combustível a injeção precisa adicionar ou cortar — junto com a leitura da **sonda lambda (`PID 0134` vs. alvo `PID 0144`)**, sempre com o motor quente (**≥ 72°C**) e em malha fechada (*Closed Loop*). Como a gasolina pura tem relação ar/combustível de **14,7:1** e o etanol anidro de **9,0:1**, cada **1% a mais de álcool** na bomba exige cerca de **+0,43%** a mais de combustível para manter a queima ideal ($\lambda = 1$); assim, dividimos a correção efetiva da injeção por 0,43 sobre a base calibrada (26,5%) para obter o percentual aproximado de **Álcool Anidro** e **Gasolina Pura** — aguardando **3 viagens válidas (≥ 0,30 km)** após abastecer para que o restinho do combustível anterior no tanque não distorça o resultado.

### Referências Técnicas e Normativas
- **Padrão OBD-II SAE J1979 (Mode 01)**: `PID 0106` (STFT Bank 1), `PID 0134` (Wideband O2 $\lambda$ Real), `PID 0144` (Commanded Equivalence Ratio $\lambda$ Alvo), `PID 0105` (Temp. Água), `PID 0103` (Fuel System Status) e `PID 010C` (RPM).
- **Química Estequiométrica (AFR)**: Gasolina pura ($\approx 14{,}7:1$) vs. Etanol anidro ($\approx 9{,}0:1$) → misturas de referência `E25` (`13,28:1`), `E27` (`13,15:1`), `E30` (`12,99:1`) e `E32` (`12,88:1`).
- **Regulamentação Brasileira (CNPE / ANP)**: Faixas de classificação alinhadas às misturas obrigatórias vigentes no Brasil (Resolução CNPE nº 9/2025, Resolução ANP nº 988/2025 e evolução E30/E32).

---

## 📜 Licença

Proprietário — Uso Gratuito (**Freemium**).
Copyright (c) 2026 Wagner Lorenz. Todos os direitos reservados.
O uso pessoal do aplicativo é gratuito e livre. É vedada a engenharia reversa, redistribuição comercial ou modificação não autorizada do código-fonte.