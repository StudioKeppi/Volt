> **Security notice / Aviso de segurança:** Distribution of executable builds is suspended pending investigation of a Microsoft Defender detection (`Trojan:Script/Conteban.A!ml`) involving the 0.7.4 installer. The detection has not been confirmed as a false positive. Do not run or redistribute earlier installers, or bypass security protections. / A distribuição de executáveis está suspensa até esclarecer a detecção. Não execute os instaladores anteriores nem desative proteções.

![VOLT — Personal Device Control](assets/banner.png)

# VOLT

**A minimalist Windows 11 tray utility by [StudioKeppi](https://github.com/StudioKeppi).**  
**0.7.4 beta** · Windows x64 · Local-first

[English](#english) | [Português](#português)

![Interface preview with simulated data](assets/demo.gif)

## English

VOLT brings three personal peripherals together in a compact system-tray panel: battery levels, mouse DPI and independent Windows audio volume. It remembers the last valid battery reading and labels stale or unavailable data.

| Device | Battery | Controls |
| --- | --- | --- |
| Logitech G903 HERO LIGHTSPEED | HID++ via USB/receiver | DPI and favorite DPI |
| JBL Quantum 910 Wireless | USB receiver events; charging status unavailable | Windows output volume and mute |
| JBL Flip 7 | Bluetooth, when available; charging when reported | Windows output volume and mute |

Features include startup on sign-in, individual battery alerts (20% and 10%), tray tooltip, local cached readings, light/dark palettes, live audio sliders and local diagnostics. The Windows tray placement is controlled by Windows. Other device models are not confirmed compatible.

### Download and setup

Use [Releases](https://github.com/StudioKeppi/Volt/releases) when a prerelease is available. Download the Windows x64 installer bundle, extract it, compare the EXE SHA-256 with `SHA256.txt`, scan with Microsoft Defender and run as a normal user. Keep Windows security protections enabled. First installation requires internet for Python, pinned dependencies and the HaloBattery provider subset; the installer checks hashes and known vulnerability databases. Existing installations reuse their environment. The installer is unsigned; the checks do not guarantee safety. No subscription or account is required. No telemetry is implemented in VOLT's own code.

**Beta limitations:** headset readings are event-driven, Bluetooth readings may be intermittent and Windows/G HUB may affect DPI or audio output. Cached readings are not live battery values. The UI and logic were tested with simulated hardware in Linux (48 unit tests plus GUI checks). A clean install and the 0.7.4 update have not been independently validated in Windows; external binaries have not been fully audited. Earlier builds were tested on the three devices. This is not an official Logitech or JBL application.

## Português

O VOLT reúne três periféricos em um painel compacto na bandeja do Windows 11: bateria, DPI do mouse e volume independente das saídas de áudio. Mantém a última leitura válida com indicação de idade e estado de conexão. Possui início automático, alertas aos 20% e 10%, temas claro/escuro, DPI favorito, volume em tempo real e diagnóstico local.

### Instalação

Baixe o pacote de instalação em [Releases](https://github.com/StudioKeppi/Volt/releases), quando disponível, extraia, confira o SHA-256 do EXE em `SHA256.txt` e faça uma verificação com o Defender antes de executar como usuário comum. A primeira instalação exige internet; atualizações reaproveitam dependências existentes. Não desative as proteções do Windows. O instalador não é assinado digitalmente.

**Limitações:** Quantum 910 informa bateria por eventos e não informa o estado de carga; a Flip 7 pode responder de forma intermitente. Os percentuais armazenados não são leituras atuais. Outros modelos não foram validados. Os 48 testes unitários e testes de interface simulada passaram em Linux; instalação limpa, atualização 0.7.4 e auditoria integral de binários no Windows ainda estão pendentes. Aplicativo independente, sem vínculo com Logitech ou JBL.

## Screenshots / Capturas

| Dark | Light |
| --- | --- |
| ![Dark](assets/dark.png) | ![Light](assets/light.png) |

The screenshots and slideshow use simulated device data. / Capturas e GIF com dados simulados.

## Build and tests / Compilação e testes

The source files are at the repository root. `make074.py` generates the Windows installer using Python/Pillow, clang and lld-link with the included resource and import files. It operates on `setup061.ps1`, `upgrade.ps1`, `volt.pyw`, `supervisor.pyw` and the icon; generated `setup.ps1` is included for inspection. Dependency pins are in `verify_install.py`.

```sh
python -m unittest -v test_volt
xvfb-run -a python test_gui.py
python make074.py
```

The unit/GUI tests are simulated and do not exercise real Windows hardware. See [SECURITY.md](SECURITY.md) for reporting and safety notes.

## Credits and licensing / Créditos e licenças

- [HaloBattery](https://github.com/HeyOkay/HaloBattery), historical 1.18.0 commit `3c2a07260ee0946879dbf4851939506ee20ef72f`, MIT; original license in [licenses/HaloBattery-MIT.txt](licenses/HaloBattery-MIT.txt).
- [JBLControl](https://github.com/ffrafat/JBLControl), protocol reference; original MIT license in [licenses/JBLControl-MIT.txt](licenses/JBLControl-MIT.txt).
- See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the other dependencies.

VOLT's original code has not yet been granted a separate public reuse license. Public visibility is not a grant of open-source rights; third-party components retain their own licenses. / O código próprio ainda não recebeu uma licença pública de reutilização. As licenças de terceiros permanecem válidas.

---

<!-- StudioKeppi shared signature -->
<p align="center">
  <a href="https://github.com/StudioKeppi"><img src="https://avatars.githubusercontent.com/u/368084327?v=4" alt="StudioKeppi avatar" width="64" height="64"></a><br>
  <strong><a href="https://github.com/StudioKeppi">StudioKeppi</a></strong><br>
  <sub>ARCHITECTURE · DESIGN · TECHNOLOGY</sub>
</p>
<!-- /StudioKeppi shared signature -->
