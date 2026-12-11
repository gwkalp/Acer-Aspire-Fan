# Acer-Aspire-Fan

Acer Aspire 7 (A715-43G) için Linux'ta fan kontrolü. Windows'taki PredatorSense'in yaptığı işi yapar: fanları elle hızlandırmanı sağlar ve fan devirlerini, sıcaklıkları gösterir.

![Fan Kontrol](docs/ekran.png)

## Neden?

Aspire 7'de BIOS oyun sırasında fanları yeterince hızlandırmıyor ve Linux'ta bunu değiştirmenin resmi bir yolu yok. Laptop, Predator ve Nitro serisiyle aynı Acer WMI "gaming" arayüzünü (`7A4DDFE7-5B5D-40B4-8595-4408E0CC7F56`) taşıyor. Bu proje o arayüzü [Linuwu-Sense](https://github.com/0x7375646F/Linuwu-Sense) çekirdek modülüyle kullanıyor ve üstüne GNOME'a uygun bir arayüz ekliyor.

## Özellikler

- **Modlar:** Otomatik (fanı BIOS yönetir) ve Manuel (slider ile %0–100). Slider %0'a çekilince fan BIOS'un izin verdiği en düşük devire hemen geçer.
- **Canlı göstergeler:** CPU ve GPU fanının RPM'i, CPU ve GPU sıcaklığı
- NVIDIA GPU uykudayken uyandırılmaz, sıcaklığı sadece GPU zaten çalışırken okunur
- **Güvenlik:** Manuel modda CPU ≥ 92°C veya GPU ≥ 87°C olursa %100'e çıkar (uygulama açıkken)
- Son seçilen mod oturum açılışında yeniden uygulanır
- Fan değiştirmek için şifre gerekmez (`acerfan` grubu)
- DKMS: kernel güncellenince modül otomatik olarak yeniden derlenir

## Test edilen sistem

| | |
|---|---|
| Model | Acer Aspire 7 A715-43G (BIOS V1.05) |
| CPU / GPU | Ryzen 5 5625U / RTX 3050 Mobile |
| Sistem | Debian 13 (trixie), kernel 6.12, GNOME 48 |

Başka Aspire modellerinde çalışıp çalışmadığı bilinmiyor. Önce aşağıdaki kontrolü yap.

## Kurulum

Önce laptopunda Acer'ın gaming WMI arayüzü olup olmadığını kontrol et:

```sh
ls /sys/bus/wmi/devices/ | grep -i 7A4DDFE7
```

Çıktı boşsa bu proje senin laptopunda çalışmaz.

```sh
git clone https://github.com/gwkalp/Acer-Aspire-Fan.git
cd Acer-Aspire-Fan
./kur.sh
```

Sonra oturumu kapatıp aç ve menüden **Fan Kontrol**'ü başlat.

`kur.sh` şunları yapar:

1. `dkms` ve kernel header paketlerini kurar.
2. `module/` klasöründeki modülü DKMS'e ekleyip derler.
3. `/etc/modprobe.d/acer-fan.conf` ile `acer_wmi` sürücüsünü devre dışı bırakır ve `linuwu_sense nitro_v4=1` yükler.
4. `acerfan` grubunu ve udev kuralını oluşturur, böylece `fan_speed` dosyasına kullanıcı yazabilir.
5. Uygulamayı `~/.local` altına kurar.

Secure Boot açıksa modülü imzalaman ya da Secure Boot'u kapatman gerekir.

### Kaldırma

```sh
./kaldir.sh
```

Her şeyi siler ve orijinal `acer_wmi` sürücüsüne geri döner.

## Komut satırı

```sh
F=/sys/devices/platform/acer-wmi/nitro_sense/fan_speed
cat $F                # mevcut ayar (CPU,GPU)
echo 100,100 > $F     # ikisi de tam hız
echo 0,0 > $F         # otomatiğe dön
acer-fan --apply      # kaydedilmiş modu uygula (auto ya da 0-100)
```

## Bilinen sınırlamalar

- Performans profili (`platform_profile`) Aspire'ın BIOS'unda desteklenmiyor, `dmesg`'de `Platform profile setup failed (-5)` görünmesi normal.
- Fan tamamen durdurulamıyor: modülde `0,0` otomatik demek, manuel %0 için `1,1` yazılır ve BIOS fanı ~3000 RPM'in altına indirmiyor.
- Hız düşürülürken BIOS fanı birkaç saniyede kademeli yavaşlatır, artırırken anında hızlanır.
- Fan ayarı, BIOS tarafından ek bir koruma olmadan uygulanır. Uygulamanın sıcaklık koruması sadece uygulama açıkken çalışır.

**Kendi sorumluluğunda kullan.** Bu araç resmi olarak desteklenmeyen bir donanımda üreticinin arayüzünü kullanıyor.

## Linuwu-Sense'e göre değişiklikler

`module/linuwu_sense.c`, Linuwu-Sense'in `4483b6c` commit'inden alınmıştır. Güncel Linuwu-Sense kernel 6.14 ve üstündeki `platform_profile` API'sini kullandığı için Debian 13'ün 6.12 kerneliyle derlenmiyor. Yapılan tek değişiklik, `LINUX_VERSION_CODE < 6.14` koşuluyla eklenen uyumluluk katmanıdır:

- `platform_profile_ops` / `devm_platform_profile_register` yerine eski `platform_profile_handler` / `platform_profile_register` kullanılır.
- `platform_profile_notify()` argümansız çağrılır.
- Modül kaldırılırken `platform_profile_remove()` çağrılır.

6.14 ve üstü kernellerde kod orijinal haliyle derlenir.

## Lisans

GPL-3.0. Çekirdek modülü [Linuwu-Sense](https://github.com/0x7375646F/Linuwu-Sense) projesine (GPL-2.0-or-later) ve Linux'taki `acer-wmi` sürücüsüne dayanır.
