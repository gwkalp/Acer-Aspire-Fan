#!/usr/bin/env python3
"""Acer Fan Kontrol: linuwu_sense modülü için GTK4/libadwaita arayüzü.

Kullanım:
  acer-fan            arayüzü açar
  acer-fan --apply    kaydedilmiş modu uygular, arayüz açmaz (oturum açılışında)
"""
import glob
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

APP_ID = "io.github.acerfan"
FAN_SPEED = "/sys/devices/platform/acer-wmi/nitro_sense/fan_speed"
CONFIG = os.path.join(GLib.get_user_config_dir(), "acer-fan", "mode")
# ---------- BIOSUN YONETMESI BUTUN ISI BOZDU BRO YA ----------
# Ayar: "auto" (BIOS yönetir) ya da 0..100 arası manuel yüzde.
# Modülde "0,0" otomatik demek; manuel %0 için en düşük özel değer (1,1) yazılır.
AUTO = "auto"
OLD_PRESETS = {"balanced": 50, "performance": 75, "max": 100}  # eski config uyumu

# Manuel modda sıcaklık bu sınırları aşarsa geçici olarak %100'e çıkılır
SAFE_CPU_C = 92
SAFE_GPU_C = 87


# ---------- donanım ----------
def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def hwmon(name):
    for d in glob.glob("/sys/class/hwmon/hwmon*"):
        if _read(f"{d}/name") == name:
            return d
    return None


def read_int(path, div=1):
    v = _read(path) if path else None
    try:
        return int(v) // div
    except (TypeError, ValueError):
        return None


def nvidia_pci():
    for d in glob.glob("/sys/bus/pci/devices/*"):
        if _read(f"{d}/vendor") == "0x10de" and (_read(f"{d}/class") or "").startswith("0x03"):
            return d
    return None


def write_mode(mode):
    """mode: AUTO ya da 0..100 tamsayı."""
    if mode == AUTO:
        val = "0,0"
    else:
        p = max(1, min(100, int(mode)))
        val = f"{p},{p}"
    with open(FAN_SPEED, "w") as f:
        f.write(val)


def current_mode():
    """sysfs'teki değeri AUTO ya da yüzdeye çevirir; çözülemezse None."""
    try:
        cpu, gpu = (int(x) for x in (_read(FAN_SPEED) or "").split(","))
    except ValueError:
        return None
    if cpu == 0 and gpu == 0:
        return AUTO
    p = max(cpu, gpu)
    return 0 if p == 1 else p


def parse_mode(text):
    if text == AUTO:
        return AUTO
    if text in OLD_PRESETS:
        return OLD_PRESETS[text]
    try:
        return max(0, min(100, int(text)))
    except (TypeError, ValueError):
        return None


def save_mode(mode):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    with open(CONFIG, "w") as f:
        f.write(str(mode))


def saved_mode():
    m = parse_mode(_read(CONFIG))
    return AUTO if m is None else m


MANUAL_CONFIG = os.path.join(os.path.dirname(CONFIG), "manual")


def save_manual(p):
    os.makedirs(os.path.dirname(MANUAL_CONFIG), exist_ok=True)
    with open(MANUAL_CONFIG, "w") as f:
        f.write(str(p))


def saved_manual():
    m = parse_mode(_read(MANUAL_CONFIG))
    return m if isinstance(m, int) else 50


# ---------- arayüz ----------
CSS = b"""
.stat { padding: 18px 12px; }
.stat-value { font-size: 30px; font-weight: 800; font-feature-settings: "tnum"; }
.stat-value.text { font-size: 20px; font-weight: 700; opacity: .55; }
.stat-unit { font-size: 14px; font-weight: 600; opacity: .6; }
.stat-label { font-size: 12px; font-weight: 700; letter-spacing: .06em; opacity: .65; }
.hot { color: var(--warning-color, @warning_color); }
.critical { color: var(--error-color, @error_color); }
.mode-desc { opacity: .7; }
.pct { font-size: 22px; font-weight: 800; font-feature-settings: "tnum"; min-width: 64px; }
"""


class Stat(Gtk.Box):
    def __init__(self, label, unit):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        self.add_css_class("card")
        self.add_css_class("stat")
        row = Gtk.Box(spacing=4, halign=Gtk.Align.CENTER)
        self.value = Gtk.Label(label="–", css_classes=["stat-value"])
        self.unit = Gtk.Label(label=unit, css_classes=["stat-unit"], valign=Gtk.Align.BASELINE)
        self.value.set_valign(Gtk.Align.BASELINE)
        row.append(self.value)
        row.append(self.unit)
        self.append(row)
        self.append(Gtk.Label(label=label.upper(), css_classes=["stat-label"]))

    def set(self, value, warn=None, crit=None):
        for c in ("hot", "critical", "text"):
            self.value.remove_css_class(c)
        if value is None:
            self.value.set_label("–")
            return
        if isinstance(value, str):
            self.value.set_label(value)
            self.value.add_css_class("text")
            self.unit.set_visible(False)
            return
        self.unit.set_visible(True)
        self.value.set_label(str(value))
        if crit is not None and value >= crit:
            self.value.add_css_class("critical")
        elif warn is not None and value >= warn:
            self.value.add_css_class("hot")


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Fan Kontrol", default_width=460, default_height=520)
        self.acer = hwmon("acer")
        self.k10 = hwmon("k10temp")
        self.nv = nvidia_pci()
        self.gpu_temp = None
        self.gpu_busy = False
        self._syncing = False
        self._pending = None

        self.toasts = Adw.ToastOverlay()
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        self.banner = Adw.Banner()
        view.add_top_bar(self.banner)

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                       margin_top=12, margin_bottom=24, margin_start=16, margin_end=16)

        fans = Gtk.Box(spacing=12, homogeneous=True)
        self.cpu_fan = Stat("CPU fanı", "RPM")
        self.gpu_fan = Stat("GPU fanı", "RPM")
        fans.append(self.cpu_fan)
        fans.append(self.gpu_fan)
        temps = Gtk.Box(spacing=12, homogeneous=True)
        self.cpu_t = Stat("CPU sıcaklığı", "°C")
        self.gpu_t = Stat("GPU sıcaklığı", "°C")
        temps.append(self.cpu_t)
        temps.append(self.gpu_t)
        page.append(fans)
        page.append(temps)

        page.append(Gtk.Label(label="Mod", xalign=0, css_classes=["heading"], margin_top=6))
        self.toggles = Adw.ToggleGroup(homogeneous=True, css_classes=["round"])
        self.toggles.add(Adw.Toggle(name="auto", label="Otomatik"))
        self.toggles.add(Adw.Toggle(name="manual", label="Manuel"))
        self.toggles.connect("notify::active-name", self.on_toggle)
        page.append(self.toggles)

        self.manual_box = Gtk.Box(spacing=12)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
        self.scale.set_hexpand(True)
        self.scale.set_draw_value(False)
        for mark in (0, 25, 50, 75, 100):
            self.scale.add_mark(mark, Gtk.PositionType.BOTTOM, f"{mark}")
        self.scale.connect("value-changed", self.on_scale)
        self.pct = Gtk.Label(label="0%", css_classes=["pct"], xalign=1)
        self.manual_box.append(self.scale)
        self.manual_box.append(self.pct)
        page.append(self.manual_box)

        self.desc = Gtk.Label(xalign=0, wrap=True, css_classes=["mode-desc"])
        page.append(self.desc)

        clamp = Adw.Clamp(maximum_size=520, child=page)
        scroller = Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER)
        view.set_content(scroller)
        self.toasts.set_child(view)
        self.set_content(self.toasts)

        self.check_access()
        self.sync_ui(current_mode())
        self.refresh()
        GLib.timeout_add(1500, self.refresh)
        GLib.timeout_add(3000, self.poll_gpu)
        self.poll_gpu()

    # --- durum ---
    def check_access(self):
        if not os.path.exists(FAN_SPEED):
            self.banner.set_title("linuwu_sense modülü yüklü değil. kur.sh'i çalıştır.")
            self.banner.set_revealed(True)
            self.set_controls(False)
        elif not os.access(FAN_SPEED, os.W_OK):
            self.banner.set_title("Fan ayarına yazma izni yok. Oturumu kapatıp aç.")
            self.banner.set_revealed(True)
            self.set_controls(False)
        else:
            self.banner.set_revealed(False)
            self.set_controls(True)

    def set_controls(self, ok):
        self.toggles.set_sensitive(ok)
        self.scale.set_sensitive(ok)

    def describe(self, mode):
        if mode == AUTO:
            return "Fanı BIOS yönetir. Günlük kullanım için."
        if mode == 0:
            return "En sessiz. Fan BIOS'un izin verdiği en düşük devire iner."
        if mode == 100:
            return "Tam güç. En serin, en gürültülü."
        return f"Fanlar sabit %{mode} hızda döner."

    def sync_ui(self, mode):
        self._syncing = True
        if mode is None:
            self.desc.set_label("Özel ayar (uygulama dışından değiştirilmiş).")
        elif mode == AUTO:
            self.toggles.set_active_name("auto")
            self.scale.set_value(saved_manual())
            self.desc.set_label(self.describe(AUTO))
        else:
            self.toggles.set_active_name("manual")
            self.scale.set_value(mode)
            self.desc.set_label(self.describe(mode))
        self.pct.set_label(f"{int(self.scale.get_value())}%")
        self.manual_box.set_visible(self.toggles.get_active_name() == "manual")
        self._syncing = False

    def apply(self, mode):
        try:
            write_mode(mode)
            save_mode(mode)
            if mode != AUTO:
                save_manual(mode)
            self.desc.set_label(self.describe(mode))
        except OSError as e:
            self.toasts.add_toast(Adw.Toast(title=f"Yazılamadı: {e.strerror}"))
            self.sync_ui(current_mode())

    def manual_value(self):
        return int(round(self.scale.get_value()))

    def on_toggle(self, group, _pspec):
        if self._syncing:
            return
        name = group.get_active_name()
        if not name:
            return
        self.manual_box.set_visible(name == "manual")
        self.apply(AUTO if name == "auto" else self.manual_value())

    def on_scale(self, scale):
        v = self.manual_value()
        self.pct.set_label(f"{v}%")
        if self._syncing:
            return
        # Kaydırırken her adımda değil, durunca yaz; 0'a inince beklemeden yaz
        if self._pending:
            GLib.source_remove(self._pending)
            self._pending = None
        if v == 0:
            self.apply(0)
        else:
            self._pending = GLib.timeout_add(120, self._flush)

    def _flush(self):
        self._pending = None
        self.apply(self.manual_value())
        return False

    def refresh(self):
        a = self.acer
        self.cpu_fan.set(read_int(f"{a}/fan1_input") if a else None)
        self.gpu_fan.set(read_int(f"{a}/fan2_input") if a else None)
        cpu = read_int(f"{self.k10}/temp1_input", 1000) if self.k10 else None
        self.cpu_t.set(cpu, warn=80, crit=SAFE_CPU_C)
        if self.gpu_temp is None:
            self.gpu_t.set("Uykuda" if self.nv else None)
        else:
            self.gpu_t.set(self.gpu_temp, warn=78, crit=SAFE_GPU_C)
        self.safety_guard(cpu, self.gpu_temp)
        return True

    def safety_guard(self, cpu, gpu):
        if self.toggles.get_active_name() != "manual" or not self.toggles.get_sensitive():
            return
        if self.manual_value() >= 100:
            return
        if (cpu or 0) >= SAFE_CPU_C or (gpu or 0) >= SAFE_GPU_C:
            try:
                write_mode(100)
            except OSError:
                return
            self.sync_ui(100)
            self.toasts.add_toast(Adw.Toast(
                title="Sıcaklık çok yükseldi, güvenlik için %100'e çıkıldı", timeout=6))

    def poll_gpu(self):
        # GPU uykudaysa uyandırmamak için nvidia-smi çağırma
        if not self.nv or self.gpu_busy:
            return True
        if _read(f"{self.nv}/power/runtime_status") != "active":
            self.gpu_temp = None
            return True
        try:
            p = Gio.Subprocess.new(
                ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self.nv = None
            return True
        self.gpu_busy = True
        p.communicate_utf8_async(None, None, self._gpu_done)
        return True

    def _gpu_done(self, proc, res):
        self.gpu_busy = False
        try:
            _, out, _ = proc.communicate_utf8_finish(res)
            self.gpu_temp = int(out.strip().splitlines()[0])
        except (GLib.Error, ValueError, IndexError, AttributeError):
            self.gpu_temp = None


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Adw.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        win = self.get_active_window() or Window(self)
        win.present()


def main():
    if "--apply" in sys.argv:
        try:
            write_mode(saved_mode())
        except OSError as e:
            print(f"acer-fan: {e}", file=sys.stderr)
            return 1
        return 0
    return App().run([a for a in sys.argv if a != "--apply"])


if __name__ == "__main__":
    sys.exit(main())
