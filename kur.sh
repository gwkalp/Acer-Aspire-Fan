#!/bin/bash
# Acer Aspire A715-43G fan kontrolü: kalıcı kurulum.
# Geri almak için: ./kaldir.sh
set -euo pipefail
D="$(dirname "$(readlink -f "$0")")"
U="${SUDO_USER:-$USER}"
MOD=linuwu_sense
VER=0.612
SRC=/usr/src/$MOD-$VER

if [ "$(id -u)" -ne 0 ]; then exec sudo "$0" "$@"; fi

echo "==> 1/6 Gerekli paketler (dkms, kernel headers)"
apt-get install -y dkms "linux-headers-$(uname -r)" >/dev/null

echo "==> 2/6 Modül DKMS'e ekleniyor ve derleniyor"
dkms remove -m $MOD -v $VER --all >/dev/null 2>&1 || true
rm -rf "$SRC"; mkdir -p "$SRC"
cp "$D/module/linuwu_sense.c" "$D/module/Makefile" "$D/module/dkms.conf" "$SRC/"
dkms add -m $MOD -v $VER
dkms build -m $MOD -v $VER
dkms install -m $MOD -v $VER --force

echo "==> 3/6 Açılış ayarları (acer_wmi devre dışı, linuwu_sense nitro_v4=1)"
cat > /etc/modprobe.d/acer-fan.conf <<EOF
# acer-fan: orijinal sürücü yerine yamalı linuwu_sense
blacklist acer_wmi
options linuwu_sense nitro_v4=1
EOF
echo $MOD > /etc/modules-load.d/acer-fan.conf

echo "==> 4/6 '$U' kullanıcısına fan_speed yazma izni"
getent group acerfan >/dev/null || groupadd --system acerfan
usermod -aG acerfan "$U"
install -Dm755 /dev/stdin /usr/local/lib/acer-fan/izin.sh <<'EOF'
#!/bin/sh
f="/sys$1/nitro_sense/fan_speed"
[ -e "$f" ] && chgrp acerfan "$f" && chmod 0664 "$f"
exit 0
EOF
cat > /etc/udev/rules.d/99-acer-fan.rules <<'EOF'
ACTION=="add|bind", SUBSYSTEM=="platform", KERNEL=="acer-wmi", DRIVER=="acer-wmi", RUN+="/usr/local/lib/acer-fan/izin.sh %p"
EOF
udevadm control --reload

echo "==> 5/6 Modül yeniden yükleniyor (DKMS sürümü)"
rmmod $MOD 2>/dev/null || true
rmmod acer_wmi 2>/dev/null || true
modprobe $MOD
sleep 1
/usr/local/lib/acer-fan/izin.sh /devices/platform/acer-wmi
update-initramfs -u >/dev/null 2>&1 || true

echo "==> 6/6 Uygulama '$U' için kuruluyor"
sudo -u "$U" bash "$D/uygulama-kur.sh"

echo
F=/sys/devices/platform/acer-wmi/nitro_sense/fan_speed
ls -l "$F"
echo "Tamam. Grup izninin geçerli olması için oturumu kapatıp aç (ya da yeniden başlat)."
