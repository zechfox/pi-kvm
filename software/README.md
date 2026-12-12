# KVM software

The browser console runs on the Raspberry Pi at **http://10.0.0.11:8080**.
It provides live HDMI video, keyboard input, absolute mouse movement, mouse buttons,
scrolling, special keys, fullscreen keyboard capture, text paste, copying visible
text with OCR, and JPEG snapshots.

## Confirmed hardware and software

| Component | Configuration |
| --- | --- |
| Raspberry Pi | 2 Model B Rev 1.1, armv7l, approximately 1 GB RAM |
| Operating system | Raspberry Pi OS / Raspbian 13 (trixie), Python 3.13 |
| Capture | MACROSILICON `345f:2109`, UVC MJPEG |
| Video device | `/dev/v4l/by-id/usb-MACROSILICON_2109-video-index0` |
| Stream | 1920×1080, requested 30 fps; capture's JPEG frames pass through without software encoding |
| CH9329 UART | `/dev/serial0` → `/dev/ttyAMA0`, 9600 baud, 8N1 |
| CH9329 version | `0x38`; USB connection status available from the chip |
| UART GPIO | Physical pin 8 TXD → CH9329 RXD; physical pin 10 RXD ← CH9329 TXD; pin 6 ground |
| Web listener | `10.0.0.11:8080`, HTTP Basic authentication |
| Video backend | uStreamer on `127.0.0.1:8081`, accessed through the authenticated web service |

The capture supports other MJPEG sizes including 1280×720 and 640×480. Use MJPEG
with the hardware passthrough encoder on this Pi: uncompressed capture followed by
software encoding adds unnecessary CPU load. Capture runs more slowly when there
are no viewers. The configured fps is a request; `/api/status` reports actual capture
and stream rates.

## Using the console

1. Open the console URL and log in as `kvm`. The installer generates a random password.
2. Click **Enable control**, then click the video to focus keyboard input.
3. Use the mouse over the video. Keyboard positions follow the target's keyboard layout.
4. Click **Disable control**, or press **Ctrl + Alt + Shift**, to relinquish control.

Only one browser can control the target at a time; other authenticated browsers can
view video. Held keys and mouse buttons are released on loss of focus or disconnect.
The server also relinquishes control if the browser stops sending heartbeats for
five seconds. Special-key buttons help send keys intercepted by the local browser.
**Ctrl + Alt + Del** asks for confirmation because it can reboot a Linux text console.

### Copy and paste

- **Paste to the target:** enable control, click **Paste text**, paste into the box,
  review it, then click **Type text**. Pressing **Ctrl+V** or **Command+V** while the
  video is focused also opens the review box with clipboard text. **Read clipboard**
  can fill it automatically on HTTPS or localhost when the browser permits access.
- The CH9329 types the text as USB keystrokes. Set the target's keyboard layout to
  **US**. Up to 4,096 characters are supported: English letters, numbers, US symbols,
  tabs and newlines. Caps Lock is accounted for. Unsupported characters reject the
  entire paste before anything is typed. Newlines press **Enter**, including in a
  shell, so review commands before sending them.
- **Stop paste**, loss of video focus, loss of browser focus, disconnect, or
  **Ctrl + Alt + Shift** stops further typing and releases held keys. The server
  acknowledges each USB report and keeps processing heartbeats during a paste.
- **Copy from the target:** click **Copy text from screen**, drag over an area of
  the snapshot, click **Read selected text**, review or correct the result, then
  click **Copy to clipboard**. Without a selection, it reads the whole snapshot.
  Recognition runs locally on the Pi using Tesseract; OCR may make mistakes.
- Copy also works for viewers without input control. On plain HTTP, the copy button
  uses the browser's older clipboard support; if access is blocked, select the
  result and use **Ctrl+C** or **Command+C**. The clipboard dialogs always use local
  editing shortcuts.

This does not read or synchronize the target OS's clipboard: HDMI carries pixels
and the CH9329 supplies keyboard/mouse input. The **Send a shortcut…** menu includes
**Ctrl+V (target clipboard)** and **Ctrl+Shift+V (target clipboard)** when the text
is already in the target's own clipboard.

The installer includes English OCR. To recognize another language, install its
Tesseract data package (for example `tesseract-ocr-chi-sim`), set
`KVM_OCR_LANGUAGE=eng+chi_sim` in `/etc/pi-kvm/kvm.env`, and restart `pi-kvm`.
Recognition is limited to one image at a time, a 4 MiB PNG / 8 megapixels, and
30 seconds. Selecting a small text area helps on the Pi 2B.

### Browser shortcuts

With control enabled, click the video to send keys to the target. The page suppresses
the default action of the key events it receives, including Ctrl+W, Ctrl+R and Ctrl+T,
and forwards them to the target. **Send Ctrl+W** always sends that combination
through the on-screen button; in a shell using Readline it deletes the previous word.
The shortcut menu provides other combinations reserved by browsers or the local OS.

For physical keyboard shortcuts, use **Fullscreen** in a Chromium browser over
**HTTPS or localhost** and allow keyboard capture if prompted. The page requests
the Keyboard Lock API and displays whether capture is active. The toolbar and
clipboard controls remain available in fullscreen. Keyboard Lock is released when
control is disabled, fullscreen exits, the browser loses focus, or a clipboard
dialog opens. **Ctrl + Alt + Shift** relinquishes control.

A regular web page cannot override every browser or OS shortcut. In particular,
Ctrl+W may bypass JavaScript in an ordinary browser tab, and the LAN HTTP URL does
not provide Keyboard Lock. Firefox/Safari or a denied permission may also leave
reserved shortcuts with the browser. Use the on-screen buttons in those cases.
While control is enabled the page requests a browser confirmation before closing
or navigating away; browsers control whether that confirmation is shown.
The SSH tunnel below exposes the console on localhost, enabling the secure-context
APIs without changing the Pi's HTTP service.

## Installation and configuration

Copy this directory to the Raspberry Pi, then run:

```sh
sudo sh software/install.sh
sudo reboot
```

If you copied the contents directly into a directory, run `sudo sh install.sh` there.
The installer adds distribution packages, creates an unprivileged `pi-kvm` service
account, installs the console under `/opt/pi-kvm`, and enables two systemd services.
It backs up `/boot/firmware/cmdline.txt` and `config.txt` as `*.pre-pi-kvm`, removes
the kernel UART console, enables UART hardware, and masks the serial login service.
The reboot completes the kernel-console change.

Configuration and the generated password are stored only on the Pi:

```sh
sudo cat /etc/pi-kvm/kvm.env
sudoedit /etc/pi-kvm/kvm.env
sudo systemctl restart pi-kvm-video pi-kvm
```

The configuration file is readable by root and the service group. Reinstalling
preserves it. To change resolution, edit `KVM_RESOLUTION` and `KVM_FPS`. To change
the network address or credentials, edit `KVM_HOST`, `KVM_PORT`, `KVM_USER`, and
`KVM_PASSWORD`. A configured password must not be empty; at least 12 characters is
recommended. This console does not
modify the CH9329's flash configuration or baud rate.

HTTP is suitable for a trusted local network. For an encrypted connection, forward
the console through SSH and open `http://127.0.0.1:8080` on the client:

```sh
ssh -N -L 127.0.0.1:8080:10.0.0.11:8080 zechfox@10.0.0.11
```

## Service checks and troubleshooting

```sh
systemctl status pi-kvm pi-kvm-video
journalctl -u pi-kvm -u pi-kvm-video -n 80 --no-pager
vcgencmd get_throttled
curl http://127.0.0.1:8081/state
```

The authenticated `/api/status` endpoint reports video, CH9329 UART and target USB
status, plus active undervoltage/throttling flags. `/snapshot` returns a JPEG and
`/stream` returns multipart MJPEG. `/ws` carries input reports and controller
heartbeats; all routes require authentication and reject cross-origin input.

- **Black image:** the target may have blanked its display. Enable control and tap
  Shift. A capture device can remain online while the HDMI source is black.
- **UART disconnected:** check crossed TX/RX and common ground, target USB power,
  `/dev/serial0`, and that `serial-getty@ttyAMA0` is masked. Review the
  [wiring and voltage guide](../docs/ch9329-wiring.md).
- **Target USB disconnected:** check the cable from the CH9329 to the target.
- **Power warning:** fix the supply/cable before assessing stability. The low bits
  of `vcgencmd get_throttled` describe current conditions; upper bits retain earlier
  events until reboot. `0x50000` alone records past undervoltage/throttling.
- **uStreamer quality warning:** this capture does not implement the JPEG-quality
  control. uStreamer uses the device's existing JPEG encoding and continues streaming.
- **Mouse alignment:** absolute pointing assumes the captured output represents the
  target's desktop. Multiple target monitors can affect the mapping.

## Verification

Run the protocol and server tests on a system with `python3-aiohttp` and `python3-serial`:

```sh
cd software
PYTHONPATH=. python3 -m unittest discover -s tests -v
node --check static/app.js
node --check static/clipboard.js
```

The tests cover known CH9329 frames, report validation, reply checksum/timeouts,
authentication on video and input routes, cross-origin rejection, exclusive input
ownership, text validation and US layout/Caps Lock mapping, repeated characters,
paste cancellation and disconnect, OCR authentication/image validation, and key
release when the controller disconnects. They use simulated HID hardware and do
not send commands to the target.

Live verification on 2026-12-12 confirmed 1920×1080 at 30 fps in Chromium, browser
keystrokes appearing on the target's OpenMediaVault login prompt (test text erased
without submitting), and acknowledged absolute mouse reports. All nine automated
tests passed. Both services started automatically after reboot, the UART kernel
console was absent, and power remained normal under streaming load with
`throttled=0x0`. The target was at a text console, so pointer alignment on a graphical
desktop remains unverified.

The clipboard and shortcut update passed 20 automated tests and Chromium browser
checks with simulated HID hardware and a real Tesseract engine. Browser checks
covered native Ctrl+V, text validation, paste cancellation, snapshot cropping and
copying, fullscreen Keyboard Lock, ordinary HTTP clipboard fallbacks, navigation
protection, and mobile layout. These checks did not operate the live target.

The update was installed on the Pi on 2026-12-12. All 20 tests also passed with
the Pi's Python 3.13 and aiohttp 3.11.16. Live Chromium checks confirmed OCR of the
HDMI console, clipboard copying on the LAN HTTP URL, USB text paste, and fullscreen
Keyboard Lock through a localhost SSH tunnel. Test text was erased from the target
login prompt without submitting it. Both services remained active, and power was
normal (`throttled=0x0`). The installation backup is
`/var/backups/pi-kvm-20261212T115152Z` on the Pi.

Disconnect cleanup is shielded from request cancellation so ownership and held
keys are released even when aiohttp cancels a disconnected handler during a paste.
The update also accepts an existing nonempty configured password, preserving the
Pi's saved credentials when the service restarts.
