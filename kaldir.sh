#!/bin/bash
# acer-fan kurulumunu tamamen geri alır, orijinal acer_wmi sürücüsüne döner.
set -u
U="${SUDO_USER:-$USER}"
if [ "$(id -u)" -ne 0 ]; then exec sudo "$0" "$@"; fi

F=/sys/devices/platform/acer-wmi/nitro_sense/fan_speed
[ -e "$F" ] && echo 0,0 > "$F"   # fanları otomatiğe al
rm -f /etc/modprobe.d/acer-fan.conf /etc/modules-load.d/acer-fan.conf \
      /etc/udev/rules.d/99-acer-fan.rules
rm -rf /usr/local/lib/acer-fan
udevadm control --reload
rmmod linuwu_sense 2>/dev/null
dkms remove -m linuwu_sense -v 0.612 --all 2>/dev/null
rm -rf /usr/src/linuwu_sense-0.612
modprobe acer_wmi
gpasswd -d "$U" acerfan 2>/dev/null; groupdel acerfan 2>/dev/null
H=$(getent passwd "$U" | cut -d: -f6)
rm -f "$H/.local/share/applications/acer-fan.desktop" "$H/.config/autostart/acer-fan.desktop" \
      "$H/.local/bin/acer-fan" "$H/.local/share/icons/hicolor/scalable/apps/acer-fan.svg"
rm -rf "$H/.local/share/acer-fan"
update-initramfs -u >/dev/null 2>&1
echo "Geri alındı. Orijinal acer_wmi yüklü:"; lsmod | grep -E "^acer_wmi|^linuwu" || true
