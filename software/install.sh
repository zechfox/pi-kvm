#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    printf '%s\n' 'Run this installer with sudo on the Raspberry Pi.' >&2
    exit 1
fi
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export DEBIAN_FRONTEND=noninteractive
apt-get install -y --no-install-recommends ustreamer python3-aiohttp python3-serial v4l-utils tesseract-ocr tesseract-ocr-eng
if ! id pi-kvm >/dev/null 2>&1; then
    useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin pi-kvm
fi
usermod -a -G dialout,video pi-kvm
install -d -m 0755 /opt/pi-kvm /opt/pi-kvm/static
install -d -m 0750 -o root -g pi-kvm /etc/pi-kvm
install -m 0644 "$source_dir/hid.py" "$source_dir/server.py" /opt/pi-kvm/
install -m 0644 "$source_dir"/static/* /opt/pi-kvm/static/
install -m 0644 "$source_dir"/systemd/*.service /etc/systemd/system/
if [ ! -f /etc/pi-kvm/kvm.env ]; then
    python3 - <<'PY'
import os
from pathlib import Path
import secrets

os.umask(0o077)
Path('/etc/pi-kvm/kvm.env').write_text(
    'KVM_HOST=10.0.0.11\n'
    'KVM_PORT=8080\n'
    'KVM_USER=kvm\n'
    f'KVM_PASSWORD={secrets.token_urlsafe(18)}\n'
    'KVM_SERIAL=/dev/serial0\n'
    'KVM_BAUD=9600\n'
    'KVM_VIDEO_DEVICE=/dev/v4l/by-id/usb-MACROSILICON_2109-video-index0\n'
    'KVM_RESOLUTION=1920x1080\n'
    'KVM_FPS=30\n'
    'KVM_VIDEO_URL=http://127.0.0.1:8081\n'
)
PY
fi
chown root:pi-kvm /etc/pi-kvm/kvm.env
chmod 0640 /etc/pi-kvm/kvm.env
python3 - <<'PY'
from pathlib import Path
import shutil

for name in ('cmdline.txt', 'config.txt'):
    path = Path('/boot/firmware') / name
    backup = path.with_name(name + '.pre-pi-kvm')
    if not backup.exists():
        shutil.copy2(path, backup)
    text = path.read_text()
    if name == 'cmdline.txt':
        text = ' '.join(
            arg for arg in text.split()
            if not arg.startswith(('console=serial', 'console=ttyAMA', 'console=ttyS'))
        ) + '\n'
    else:
        text += '\n[all]\n# Pi KVM: primary GPIO UART for CH9329\nenable_uart=1\n' if 'enable_uart=1' not in text.splitlines() else ''
    path.write_text(text)
PY
systemctl mask --now serial-getty@ttyAMA0.service
systemctl daemon-reload
systemctl enable pi-kvm-video.service pi-kvm.service
systemctl restart pi-kvm-video.service pi-kvm.service
printf '%s\n' 'Installed. Credentials: sudo cat /etc/pi-kvm/kvm.env' 'Reboot once to release the kernel serial console.'
