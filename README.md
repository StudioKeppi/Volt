# VOLT — Personal Device Control

**A minimalist Windows 11 tray utility by [StudioKeppi](https://github.com/StudioKeppi).**

0.7.4 beta · Windows x64 · Local-first

[English](#english) | [Português](#português)

## English

VOLT brings three personal peripherals together in a compact system-tray panel: battery levels, mouse DPI and independent Windows audio volume. It remembers the last valid battery reading and labels stale or unavailable data.

| Device | Battery | Controls |
| --- | --- | --- |
| Logitech G903 HERO LIGHTSPEED | HID++ via USB/receiver | DPI and favorite DPI |
| JBL Quantum 910 Wireless | USB receiver events; charging status unavailable | Windows output volume and mute |
| JBL Flip 7 | Bluetooth, when available; charging when reported | Windows output volume and mute |

Features include startup on sign-in, individual battery alerts (20% and 10%), tray tooltip, local cached readings, light/dark palettes, live audio sliders and local diagnostics. Windows controls tray placement. Other device models are not confirmed compatible.

### Download and setup

The first public prerelease and source package are being prepared for upload. Use [Releases](https://github.com/StudioKeppi/Volt/releases) when available. Keep Windows security protections enabled and verify the installer SHA-256. The installer is unsigned; integrity checks do not guarantee safety. First installation requires internet for dependencies. No telemetry is implemented in VOLT's own code.

**Beta limitations:** headset readings are event-driven, Bluetooth readings may be intermittent and Windows/G HUB may affect DPI or audio output. Cached readings are not live battery values. The 48 unit tests and GUI checks were simulated in Linux. A clean install and 0.7.4 hardware validation in Windows and a full third-party binary audit are pending. This is an independent application, not an official Logitech or JBL product.

## Português

O VOLT reúne três periféricos em um painel compacto na bandeja do Windows 11: bateria, DPI do mouse e volume independente das saídas de áudio. Mantém a última leitura válida com indicação de idade e estado de conexão. Possui início automático, alertas aos 20% e 10%, temas claro/escuro, DPI favorito, volume em tempo real e diagnóstico local.

### Instalação

A primeira pré-release e o código-fonte estão sendo preparados para envio. Consulte [Releases](https://github.com/StudioKeppi/Volt/releases) quando disponível. Confira o SHA-256 do instalador, mantenha o Defender ativo e não desative as proteções do Windows. O instalador não é assinado digitalmente.

**Limitações:** Quantum 910 informa bateria por eventos e não informa o estado de carga; a Flip 7 pode responder de forma intermitente. Os percentuais armazenados não são leituras atuais. Outros modelos não foram validados. Testes de instalação limpa, hardware da versão 0.7.4 e auditoria integral dos binários externos ainda estão pendentes.

## Credits and licensing / Créditos e licenças

- [HaloBattery](https://github.com/HeyOkay/HaloBattery), historical 1.18.0 commit `3c2a07260ee0946879dbf4851939506ee20ef72f`, MIT.
- [JBLControl](https://github.com/ffrafat/JBLControl), protocol reference, MIT.

VOLT's original code has not yet been granted a separate public reuse license. Public visibility is not a grant of open-source rights; third-party components retain their own licenses. / O código próprio ainda não recebeu uma licença pública de reutilização. As licenças de terceiros permanecem válidas.
