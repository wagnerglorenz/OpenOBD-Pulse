# Evolução do Projeto — OpenOBD Pulse

Linha do tempo consolidada das versões do **OpenOBD Pulse** (detalhes completos de cada release em [CHANGELOG.md](../CHANGELOG.md)).

---

## Histórico de Versões (`v1.5.0` → `v3.0.0`)

| Versão | Data | Principais Marcos |
| --- | --- | --- |
| **v1.5.0** | 16/11/2026 | Aba `⛽ Posto` reorganizada (`Leva & Tanque \| Abastecer \| Postos & Levas`), dossiê consolidado por leva ativa e tanque virtual calibrável por riscos (Civic 2007: 50 L / 20 riscos). |
| **v1.6.0** | 16/11/2026 | Mapa HUD com rotação automática no sentido da via (`🧭 Rotação: ON/OFF`) e perfis térmicos multi-veículo com alerta sonoro apenas perto da temperatura máxima. |
| **v1.7.0** | 16/11/2026 | **Shadow** (`👻 Shadow: ON/OFF`): guia virtual de economia em tempo real comparando a rota atual por GPS (`<= 85 m`) com a viagem mais econômica do mesmo trajeto. |
| **v1.8.0** | 16/11/2026 | Busca gratuita de ficha técnica (BrasilAPI FIPE + NHTSA vPIC + catálogo local) e auto-descoberta real de sensores OBD-II (`0100/0120/0140`). |
| **v1.9.0** | 16/11/2026 | Atualização in-app (`🔄 Update`) via `version.json` (`no-store`) + Service Worker (`SKIP_WAITING`), preservando `IndexedDB`/`localStorage` e alertando quando exigir reinstalação. |
| **v2.0.0** | 16/11/2026 | Botão `🗺️ Mapa HUD` destacado no Cockpit, nova aba `ℹ️ Sobre` (versão, update, privacidade e changelog) e medidor de Economia/`⚡ Cut-Off` no HUD do mapa. |
| **v2.1.0** | 16/11/2026 | Cache 100% offline real (incluindo Tailwind e Leaflet), loop OBD acelerado via `isPidSupported`, Mapa HUD incremental, compartilhamento/importação de perfil de carro sem GPS e filtro de 5 min para alerta de bateria `< 13.0V`. |
| **v2.2.0** | 17/11/2026 | 10 perfis térmicos específicos por família de motor (`THERMAL_PROFILES`: Honda R18/i-VTEC, VW EA111/EA211, GM Onix/Tracker, Fiat Firefly/GSE, Toyota Dual VVT-i, Hyundai Kappa, Ford Dragon, Renault K4M/SCe e Jeep E-TorQ/T270). |
| **v2.3.0** | 03/12/2026 | Compatibilidade **iPhone (iOS)** como PWA no Safari (safe areas, anti-zoom 16px, modal de instalação, compartilhamento nativo, voz desbloqueada e orientação BLE via **Bluefy**), mantendo Android como foco principal. |
| **v2.4.0** | 11/12/2026 | Edição do posto no dossiê/histórico (`✏️ Editar Posto`), modal informativo `ℹ️ Como calculamos`, limpeza automática da análise química ao reabastecer com carência de **3 viagens válidas (`>= 0,30 km`)** e correção de horário para abastecimento no dia atual. |
| **v2.4.1** | 11/12/2026 | Correção de distância e tempo em 2º plano (`Haversine` sem truncar gaps `> 15s`), gravação direta no `watchPosition`, retomada de sessão em até 5 min contra corridas picotadas e aviso de pausa do áudio silencioso quando há música tocando. |
| **v2.5.0** | 28/12/2026 | **Core + App Android Nativo (Capacitor)**: fim da duplicação de sessões `"Partida do motor"`, cut-off real via `PID 0145` (`relTps`) + `lambdaCmd >= 1.85` (corrigindo TPS em repouso de 14,1% do R18A1), baseline adaptativo de STFT, indicador `PID 0131`, backup compactado, script privacy-safe `scripts/analyze_backup.py` e **`OpenObdForegroundService`** (Bluetooth Classic SPP RFCOMM + GPS nativo em 2º plano real sem conflitar com Spotify/YouTube Music, com `START_NOT_STICKY` + `stopWithTask="true"` para encerrar tudo ao fechar o app). |
| **v2.6.0** | 28/12/2026 | **Motor Químico v2 & Editor Completo em Cascata**: regime de cruzeiro estável (`>= 80°C`, `CL`, `λ 0,97–1,03`, `>= 20 km/h`, `1400–3000 RPM`, `load 18–55%`, `|ΔTPS| <= 1,5%`), estatística robusta (`mediana + média aparada 15%`), IQR/confiança e diagnóstico **Lenta vs. Cruzeiro** (alerta de vácuo `> +6,0%`); purga de **`15 km / 1,5 L`**; **desconvolução de tanque parcial** (tanque vs. bomba isolada); **âncora `PID 0131`** (`±24h`) para vínculo de levas; **detector automático de troca de lote** (`ΔSTFT >= 3,5%`); **editor completo de abastecimento/odômetro** com recálculo em cascata (`deltaKm`, `pumpKml`, `costPerKm`, `lastKnownOdoKm`, `odoOffset`); e ranking de postos evoluído + Motor Químico v2 em `scripts/analyze_backup.py`. |
| **v3.0.0** | 28/12/2026 | **Plataforma Universal (Ondas 1–3)**: **Onda 1** — Super-Motor de Combustível Universal (`STFT + LTFT` `PID 0107`, sensor Flex `PID 0152`, suporte Etanol vs. Gasolina, Calculadora Flex `R$/km`, Gráfico SVG de Evolução dos Postos, Laudo do Posto compartilhável **sem GPS** e remoção de textos hardcoded do Civic); **Onda 2** — APK Android Universal com **Bluetooth Classic SPP + BLE GATT** nativos no `OpenObdForegroundService` e splash transparente sem borda sobre `#0B0F17`; **Onda 3** — Modularização (`src/fuel-engine-v3.js`, `src/health-engine.js`), Design System (`design-system/tokens.css`, `docs/DESIGN_SYSTEM.md`), Onboarding de 3 passos, Painel **Saúde do Motor (0–100)** e Seção 9 em `scripts/analyze_backup.py`. |

> Releases anteriores (`v0.1.0` a `v1.4.0`): MVP CAN 29-bit, PWA Android Web Serial SPP, abas fixas, Mapa Leaflet, rebranding OpenOBD Pulse com IndexedDB não destrutivo, rotas automáticas, diagnóstico elétrico, Mapa HUD tela cheia, isolamento multi-veículo, voz pt-BR, modo `📍 Só GPS` e Raio-X de gastos. Consulte [CHANGELOG.md](../CHANGELOG.md).

---

## Roadmap (Próximas Releases)

### Curto Prazo (`v3.0.x`)
- Compilar, assinar e validar em uso real o APK Android `v3.0.0` (SPP + BLE GATT + splash transparente) gerado pelo workflow `build-android-apk.yml` no GitHub Releases.
- Validar em trânsito: gravação contínua em 2º plano junto com Spotify/YouTube Music, notificação silenciosa com botão **⏹ Parar** e consumo **0%** ao deslizar o app para fora dos recentes.
- Calibrar e validar o baseline adaptativo de STFT após tanque cheio completo no Honda Civic 2007 R18A1 e acompanhar o diagnóstico Lenta vs. Cruzeiro e o score Saúde do Motor.

### Médio Prazo (`v3.1.x`)
- Comparativo longitudinal entre postos/levas utilizando deltas relativos ao baseline adaptativo de cada veículo e suporte real em frota Flex (`PID 0152` + Etanol).
- Métricas de cobertura real de odômetro (`dist_gravada / delta_PID_0131`) diretamente no painel de Saúde/Custos.
- Continuar a modularização iniciada em `src/fuel-engine-v3.js` e `src/health-engine.js` (extração de IndexedDB e camada de bridge Capacitor com testes automatizados).
