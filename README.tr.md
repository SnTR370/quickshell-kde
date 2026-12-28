<p align="center">
  <img src="docs/assets/wordmark.svg" alt="quickshell-kde — Masaüstün, düzenin." width="100%">
</p>

# quickshell-kde

**Quickshell (Qt 6 / QML) ile geliştirilmiş, KWin Wayland üzerinde KDE Plasma 6 için birleştirilebilir masaüstü kabuğu.** KDE masaüstü ortamını koruyarak bar, dock, başlatıcı, hızlı ayarlar ve diğer masaüstü yüzeylerini kendi düzenine göre şekillendir.

[English](README.md) · [Türkçe](README.tr.md) · [Sürüm (`ab.0.1`)](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1) · [Sürüm notları](docs/releases/ab.0.1.md) · [Belgeler](#belgeler) · [Hata bildir](https://github.com/SnTR370/quickshell-kde/issues)

[![Ön sürüm: ab.0.1](https://img.shields.io/badge/pre--release-ab.0.1-287da8)](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1)
[![Kanal: alpha/beta](https://img.shields.io/badge/channel-alpha%2Fbeta-d97706)](CHANGELOG.md)
[![Doğrulama: varsayılan güvenli](https://img.shields.io/badge/validation-safe--by--default-16835d)](#sürüm-doğrulaması)
[![Lisans: MIT](https://img.shields.io/badge/license-MIT-64748b)](LICENSE)

> [!IMPORTANT]
> **Geliştirme ön sürümü — `ab.0.1` (28 Aralık 2026).** Ön sürüm olarak yayımlanmıştır; **evrensel olarak onaylanmış kararlı bir üretim sürümü değildir.** Bakımcının Arch Linux / KDE Plasma 6 / KWin Wayland çift ekran ortamında kabul testlerinden geçmiştir; mevcut Plasma düzenini bozmadan kontrollü bir KDE Wayland oturumunda değerlendir.

## Masaüstün, düzenin.

quickshell-kde, KDE ekosisteminden ayrılmadan özelleştirilebilir bir kabuk isteyenler için geliştirilir. Yeni bir bileştirici ya da tüm masaüstü ortamının yerine geçen bir sistem değildir. Quickshell sunumu, bileşimi ve yapılandırmayı; KDE ve Qt ise desteklenen yerel platform davranışlarını sağlar.

| Tasarım ilkesi | Anlamı |
| --- | --- |
| **KDE-native** | Başka bir bileştiriciye bağımlı olmadan KWin pencere kimlikleri, sanal masaüstleri, Plasma servisleri ve sistem ayarlarıyla bütünleşmek. |
| **Composable** | Yüzeyleri, ekran kenarlarını, modülleri, monitörleri ve temaları kendi iş akışına göre düzenlemek. |
| **Userspace-first** | Root gerektiren kurulum yok, otomatik paket yükleme yok, habersiz otomatik başlatma yok. Sahiplik ve geri alma açık olmalı. |
| **İddia yerine kanıt** | Uygulanmış özellikleri, yalıtılmış regresyon kanıtlarını ve gerçek donanım doğrulamasını birbirinden ayırmak. Desteklenmeyen bileştirici yeteneklerini taklit etmemek. |

**We do not break userspace.** Bu söz, geliştirme kuralımız ve güvenlik hedefimizdir; deneysel yazılımın hiç hata içermeyeceği garantisi değildir.

## Neler yapabilirsin?

| Yüzey | Birleşik kaynak ağacındaki yetenekler |
| --- | --- |
| **Bar** | Yüzen veya sabit, Alan Ayırma (Reserve Space) veya Katman (Overlay) politikası, dört kenar yerleşimi, özelleştirilebilir yükseklik ve cam opaklığı, bütünleşik Takvim, Ağ/Ses/Pil/Parlaklık hızlı açılır pencereleri, çalışma alanları, sistem çekmecesi ve sıfır ekran dahil bağımsız monitör ataması. |
| **Dock** | Akıcı `SmoothedAnimation` ikon büyütme, KDE yerel PipeWire canlı pencere önizlemeleri, Otomatik gizleme / Intellihide, özelleştirilebilir ikon boyutu ve cam opaklığı, monitör bazlı profiller, çalışan göstergeler, sürükleyerek sıralama, klasör/uygulama yığınları, klavye navigasyonu ve Meta+1..9 kısayolları. |
| **Başlatıcı** | Ekran sınırlarına uyumlu masaüstü açılır penceresi, hızlı uygulama araması, kategoriler, klavye navigasyonu ve dış tıklama/Escape ile kapanma. |
| **Kontrol Merkezi** | Kabuk içi Ağ, Ses aygıtları/seviyesi, bağımsız çoklu ekran Parlaklık, Pil/Güç profilleri, Medya ve KDE onaylı oturum eylemleri; özelleştirilebilir düzen ölçeği ve cam opaklığı. |
| **Açılır pencereler ve OSD** | Wayland `grabFocus` çıpalı menüler, pasif üzerine gelme önizlemeleri ve KDE Plasma'da yinelenmeyen yerel OSD varsayılanı (isteğe bağlı bağımsız OSD tercihi). |
| **Ayarlar ve temalar** | Sekiz kanonik kategorili ve eşanlamlı aramalı yeniden tasarlanmış Ayarlar penceresi, `Aether Glass` / `Aether Light` + beş yerleşik tema, KWin bulanıklığı, Azaltılmış Hareket ve `Everyday` / `Classic` / `Minimal` düzen önayarları. |
| **Bildirimler** | İsteğe bağlı bağımsız bildirim sunucusu; KDE Plasma bildirimleriyle çakışmamak için varsayılan olarak kapalı. |

KWin entegrasyonunun merkezinde `KWinService` ve `WindowService` bulunur. İsteğe bağlı derlenmiş olay köprüsü (protokol 2), anlık durum sorgularıyla yapılan senkronizasyonu destekler ve olay güdümlü etkinleştirme yoklama azaltımını açar; kaynak sürümle birlikte derlenmiş `.so` ikili dosyaları dağıtılmaz (`libkwineventbridgeplugin.so` ve `libkwineventbridge.so` birlikte `services/kwin/bridge/` içinden yerel olarak derlenmelidir).

Ayrıntılı yapılandırma şeması için [yapılandırma](docs/CONFIGURATION.md) ve [modül referansına](docs/MODULES.md) bak. Özellik bazlı test kaynakları [`tests/`](tests/) dizinindedir.

### Görsel vitrin

Henüz gerçek masaüstü ekran görüntüleri eklenmedi. Üstteki banner proje kimliğidir; çalışan arayüzü gösteren bir ekran görüntüsü değildir. Planlanan gerçek masaüstü vitrini için [görsel kayıt kontrol listesine](docs/MAINTAINER.md) bak.

## Başlangıç

Hedef: Linux, KDE Plasma 6 / KWin Wayland, Quickshell **0.3.2+**, Qt 6 ve Python 3.9+. Depo, Arch Linux'u referans ortamı olarak belgeler; diğer dağıtımlar bu sürüm için doğrulanmış sayılmaz. [Çalışma zamanı gereksinimleri](docs/INSTALLATION.md).

Yayımlanan ön sürüm etiketini (`ab.0.1`) klonla:

```sh
git clone --branch ab.0.1 https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
python3 installer/arena_installer.py install . --dry-run
# veya yaygın yol için (root ile çalışmayı reddeder, asla sudo kullanmaz):
./install.sh --dry-run
```

Devam etmeden önce kaynak kodunu, bağımlılıkları ve kurulum planını incele. İsteğe bağlı yerel KWin olay köprüsünü (olay güdümlü etkinleştirme yoklama azaltımı ve Intellihide için gereklidir) kullanmak istiyorsan kurulumdan önce derle ([köprü derleme kılavuzu](services/kwin/bridge/README.md)) ya da `./install.sh --build-bridge` kullan. Deneysel sürümün riskini kabul ediyorsan yalnızca kontrollü bir KDE oturumunda veya sanal makinede kur ve başlat:

```sh
./install.sh
~/.local/bin/quickshell-kde
```

Kabuk çalıştığında gerçek masaüstü oturumunda eylemler yürütür; **bir güvenlik sandbox'ı değildir.** Mevcut Plasma düzenini erişilebilir tut. Güncelleme, geri alma, `repair`, `deactivate`, `activate`, `prune`, teşhis ve kaldırma için [Arena Installer](installer/README.md) kılavuzuna bak. Arena Installer v0.2 sürümlendirilmiş kullanıcı alanı kurulumları, `.transaction.json` süreç-çökme kurtarma günlüğü, atomik etkinleştirme bağlantısı, kurulumla sınırlı sonlandırma (`~/.local/bin/quickshell-kde kill`) ve sahiplik kontrolleri kullanır; otomatik başlatma isteğe bağlıdır. Süreç-çökme kurtarması doğrulanmıştır; güç kesintisi dayanıklılığı iddia edilmez.

## Sürüm doğrulaması

`ab.0.1` ön sürümü, `ab.0.03v` (`1034b5a`) AB-003 güvenilirlik temeli üzerine tam ürün deneyimi yenilemesini getirir: modern yarı saydam cam temaları (`Aether Glass`, `Aether Light`, `Breeze Light`), akıcı `SmoothedAnimation` dock büyütme, KDE yerel PipeWire canlı pencere önizlemeleri, Wayland `grabFocus` menü kapanması ve sınırlı Başlatıcı, kabuk içi hızlı ayarlar (Ağ, Ses, bağımsız çoklu ekran Parlaklık, Pil/Güç, bütünleşik Takvim), bağımsız Üst Bar/Dock/Kontrol Merkezi özelleştirmesi ve arama, düzen önayarları, monitör bazlı Dock profilleri ile sıfır Üst Bar ekranı dahil (`"none"`) bağımsız monitör atamalı 8 kategorili yeni Ayarlar uygulaması.

| Doğrulanan sürüm kapsamı (`ab.0.1`, çalışma zamanı opt-in'leri kapalı) | Sonuç |
| --- | ---: |
| Tam varsayılan güvenli keşif (`python3 -m unittest discover -s tests`) | 751 keşfedildi: 703 başarılı, 48 atlanan, 0 hata |
| Kontrol Merkezi modül paketi (`modules/controlcenter/test_controlcenter.py`) | 9 keşfedildi: 8 başarılı, 1 atlanan, 0 hata |
| RUSH denetleyici paketi (`python3 -m unittest discover -s tools/rush/tests`) | 42 başarılı, 0 hata |
| QML lint doğrulaması (`qmllint`, Qt 6 ve Qt 5) | 88 QML dosyası lint'ten geçti (çıkış 0) |
| Arena Installer paketleme taraması (`installer/arena_installer.py`) | 160 izlenen çalışma zamanı dosyası doğrulandı, eksik QML/JS/tema yok |
| Bakımcı çift ekran masaüstü kabul testleri | Arch Linux / KDE Plasma 6 / KWin Wayland üzerinde geçti |

Bu kayıt yerel ve **varsayılan güvenli** doğrulama ile bakımcının çift ekranlı masaüstü kabul testlerini yansıtır; **CI rozeti veya evrensel kararlı üretim sertifikasyonu değildir.** Önceki `ab.0.03v`, `a.b-0.02v` ve `a.b-0.01v` tabanları için [CHANGELOG.md](CHANGELOG.md) dosyasına bak.

- **Varsayılan güvenli testler ve Colosseum** — standart `unittest` keşfi yalnızca statik sözleşmeleri, deterministik fixture'ları, saf JS testlerini, `qmllint` ve sahte (mock) testleri çalıştırır; çalışma zamanı paketleri kısıtlı özel D-Bus yapılandırmasıyla açık `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1` veya `QS_KDE_LIVE_SESSION_TESTS=1` opt-in'i gerektirir (`AGENTS.md`, [izolasyon raporu](docs/development/COLOSSEUM_TEST_ISOLATION_WAVE2.md)). Bu yardımcılar tek başına güvenlik sandbox'ı değildir.
- **Arena** — sürümlendirilmiş kurulum, güncelleme, geri alma, `repair`, `deactivate`, `activate`, `prune`, `doctor` ve sahipliğe dayalı kaldırma. [Kurulum aracı kılavuzu](installer/README.md).

### Bakımcı çalışma zamanı gözlemleri

Arch Linux / KDE Plasma 6 / KWin Wayland üzerinde çift ekranlı fiziksel masaüstü kabul testlerinde doğrulananlar:

- Modern cam temaları (`Aether Glass`, `Aether Light`) ve Üst Bar, Dock ile Kontrol Merkezi boyut/ölçek ve arka plan opaklığı özelleştirmeleri canlı uygulanıyor ve yeniden başlatma sonrası korunuyor.
- Akıcı dock büyütme, takılmadan kapanan canlı PipeWire pencere önizlemeleri ve otomatik gizleme/intellihide/sabit dock modları beklenen biçimde çalışıyor.
- Üst Bar çalışma alanı ayırma ve katman modu, sınırlı Başlatıcı kapanması ve Wayland menü odak davranışı her iki ekranda tutarlı çalışıyor.
- Kabuk içi Ağ, Ses, bağımsız çoklu ekran Parlaklık, Pil ve Takvim etkileşimleri yinelenen KDE OSD'si olmadan çalışıyor.
- 8 kategorili yeni Ayarlar, eşanlamlı arama, düzen önayarları, monitör bazlı Dock profilleri ve sıfır Üst Bar ekranı dahil bağımsız monitör ataması kabul testlerinden geçti.

### Bilinen sınırlamalar ve henüz doğrulanmayanlar

`ab.0.1` bir **ön sürüm** olarak yayımlanır; evrensel olarak onaylanmış kararlı üretim sürümü değildir. Açıklanan bilinen sınırlamalar:

- Bakımcı ortamındaki Quickshell, Qt 6.12.0 ile derlenmiş olup sistem Qt 6.12.1 üzerinde çalıştığı için Qt yama-sürümü uyuşmazlığı bildiriyor.
- Test edilen ortamda `PowerProfiles` servisi mevcut değildir (desteklenmediğinde arayüz bunu dürüstçe gösterir).
- Flatpak Discord (`xdg-dbus-proxy`) kaynaklı üst akış `StatusNotifierItem` (`IconName`) uyarıları QS-KDE dışında devam etmektedir.
- Çalışma zamanı doğrulaması bakımcının test ettiği Arch Linux / KDE Plasma 6 / KWin Wayland çift ekran kurulumuyla sınırlıdır; diğer dağıtımlar ve donanımlar onaylanmamıştır.
- 48 opt-in otomatik çalışma zamanı entegrasyon testi (`QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1`, `QS_KDE_LIVE_SESSION_TESTS=1`) sürüm doğrulamasında çalıştırılmamıştır; otomatik CI ve gerçek masaüstü ekran görüntüleri henüz beklemededir.

[Sürüm notları](docs/releases/ab.0.1.md) · [Ayarlar raporu](docs/development/AB01_SETTINGS_EXPERIENCE_REPORT.md) · [Hızlı Etkileşimler raporu](docs/development/AB01_NATIVE_QUICK_INTERACTIONS_REPORT.md) · [Değişiklik günlüğü](CHANGELOG.md)

## Mimari

```text
Sunum             Bar / Dock / Başlatıcı / Kontrol Merkezi / Ayarlar / OSD
                  ↓ QML bağları ve sinyaller
Bileşim           Components / ModuleRegistry / yapılandırma / tema
                  ↓ servis sözleşmeleri
Entegrasyon       KWinService / WindowService / ses / güç / medya / tray
                  ↓ yerel arayüzler
Platform          KDE Plasma 6 / KWin Wayland / D-Bus / Qt / sistem servisleri
```

Bileştiriciye özgü eylemleri servis adaptörlerinde tut. Kullanılamayan platform yeteneklerini taklit etmek yerine yerel mekanizmaları ve açık geri dönüş yollarını tercih et.

## Belgeler

| Buradan başla | Derinlemesine |
| --- | --- |
| [Kurulum ve gereksinimler](docs/INSTALLATION.md) | [Mimari](docs/ARCHITECTURE.md) |
| [Arena Installer](installer/README.md) | [KWin entegrasyonu](docs/KWIN_INTEGRATION.md) |
| [Yapılandırma](docs/CONFIGURATION.md) | [İsteğe bağlı KWin olay köprüsü](services/kwin/bridge/README.md) |
| [Modül referansı](docs/MODULES.md) | [UX belirtimi](docs/UX_SPEC_V1.md) |
| [Sürüm notları](CHANGELOG.md) | [Geliştirme akışı](DEVELOPMENT.md) |
| [Katkıda bulunma](CONTRIBUTING.md) | [Bakım kılavuzu](docs/MAINTAINER.md) |

[Sürüm etiketindeki README](https://github.com/SnTR370/quickshell-kde/blob/a.b-0.01v/README.tr.md), önceki ayrıntılı alt sistem tablosunu, mimariyi ve tarihli ekosistem karşılaştırmasını korur. Güncel uygulama için `main` dalına, yeniden üretilebilir sürüm kanıtı için yayımlanmış etikete ve değişiklik günlüğüne bak.

## Katkıda bulunma

Değişiklikleri sınırlı tut, kullanıcı verilerini koru, yerel API'leri tercih et ve test sonuçlarıyla sınırlamaları açıkça kaydet. Ayrı dallar ve yalıtılmış çalışma zamanı testleri kullan; geliştiricinin aktif oturumunda tam bileştirici test düzeneğini başlatma. [Katkı kuralları](CONTRIBUTING.md), [geliştirme kılavuzu](DEVELOPMENT.md) ve [özellik geliştirme protokolü](docs/development/RUSH_PROTOCOL.md).

[Sena](https://github.com/SnTR370) tarafından geliştirilmekte ve sürdürülmektedir. [MIT](LICENSE) lisanslıdır; kaynak atıfları ve lisans bildirimleri [ATTRIBUTION.md](ATTRIBUTION.md) dosyasındadır.

---

<p align="center"><strong>Your desktop, your layout.</strong><br>We do not break userspace.</p>
