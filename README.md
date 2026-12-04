# Codex Quotas for Flipper Zero

See the remaining and used percentages for the general 5-hour and weekly Work and Codex quotas. The Flipper also displays the time until each reset.

[Instructions en français](LISEZ-MOI.md)

## Requirements

- Flipper Zero with a microSD card and a data-capable USB cable
- Linux PC with Python 3, internet access and [Codex CLI](https://learn.chatgpt.com/docs/codex/cli) signed in with your ChatGPT account
- Official Flipper firmware 1.5.1 or Momentum mntm-012 for the corresponding build

The relay requests quotas through the local Codex App Server and sends only usage percentages and reset countdowns over USB. Your ChatGPT credentials stay on the computer.

## Install and run

Install the firmware-matched build from the Flipper Apps Catalog when available, or build from source. For manual installation, copy the FAP to SD Card → apps → Tools in qFlipper. Close qFlipper, disconnect USB and open Codex Quotas in Apps → Tools. Reconnect USB.

In a terminal at the root of this repository, set up the relay once.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Start the relay with `.venv/bin/python relais.py`. Use `--demo` for sample data or `--check` to read quotas in the terminal without the Flipper.

| Button | Action |
| --- | --- |
| Left or Right | Switch between remaining and used quotas |
| OK | Show reset countdowns or return to quotas |
| Hold OK | Switch English or French |
| Back | Exit |

## Build and test

Install [uFBT](https://github.com/flipperdevices/flipperzero-ufbt) and select the SDK that matches the device. Run `ufbt` from `source/flipper`. The result is in `source/flipper/dist/codex_quotas.fap`.

```sh
.venv/bin/python -m unittest discover -s source/tests -v
```

Tests cover USB port detection, the serial handshake, Codex responses, and the C parser. The catalogue images render the application draw code with demo values.

Unofficial community app. [GPL-3.0](LICENSE).
