#!/bin/bash
# Uygulamayı kullanıcı için kurar (sudo gerekmez).
set -euo pipefail
D="$(dirname "$(readlink -f "$0")")"
install -Dm755 "$D/acer-fan.py" ~/.local/share/acer-fan/acer-fan.py
install -Dm644 "$D/acer-fan.svg" ~/.local/share/icons/hicolor/scalable/apps/acer-fan.svg
mkdir -p ~/.local/bin
ln -sf ~/.local/share/acer-fan/acer-fan.py ~/.local/bin/acer-fan

install -Dm644 /dev/stdin ~/.local/share/applications/acer-fan.desktop <<EOF
[Desktop Entry]
Type=Application
Name=Fan Kontrol
Comment=Acer fan modları ve sıcaklıklar
Exec=$HOME/.local/bin/acer-fan
Icon=acer-fan
Categories=System;Settings;HardwareSettings;
Keywords=fan;sıcaklık;acer;soğutma;
StartupWMClass=io.github.acerfan
EOF

# Oturum açılışında son seçilen modu uygula
install -Dm644 /dev/stdin ~/.config/autostart/acer-fan.desktop <<EOF
[Desktop Entry]
Type=Application
Name=Fan Kontrol (son modu uygula)
Exec=$HOME/.local/bin/acer-fan --apply
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF
gtk-update-icon-cache -q ~/.local/share/icons/hicolor 2>/dev/null || true
update-desktop-database -q ~/.local/share/applications 2>/dev/null || true
echo "Uygulama kuruldu: menüde 'Fan Kontrol'."
