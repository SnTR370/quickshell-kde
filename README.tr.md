<p align="center">
  <img src="docs/assets/wordmark.svg" alt="quickshell-kde — Masaüstün, düzenin." width="100%">
</p>

# quickshell-kde

**Quickshell (Qt 6 / QML) ile geliştirilmiş, KWin Wayland üzerinde KDE Plasma 6 için birleştirilebilir masaüstü kabuğu.** KDE masaüstü ortamını koruyarak bar, dock, başlatıcı, hızlı ayarlar ve diğer masaüstü yüzeylerini kendi düzenine göre şekillendir.

[English](README.md) · [Türkçe](README.tr.md) · [Sürüm](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v) · [Belgeler](#belgeler) · [Hata bildir](https://github.com/SnTR370/quickshell-kde/issues)

[![Sürüm: a.b-0.02v](https://img.shields.io/badge/release-a.b--0.02v-287da8)](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v)
[![Kanal: alpha/beta](https://img.shields.io/badge/channel-alpha%2Fbeta-d97706)](CHANGELOG.md)
[![Doğrulama: statik izin listesi](https://img.shields.io/badge/validation-static%20allowlist-16835d)](#sürüm-doğrulaması)
[![Lisans: MIT](https://img.shields.io/badge/license-MIT-64748b)](LICENSE)

> [!IMPORTANT]
> **İkinci birleşik geliştirme ön sürümü — `a.b-0.02v` (7 Aralık 2026).** Deneysel bir ön sürümdür; günlük kullanım kararlılığı doğrulanmış bir alternatif değildir. Öncelikle ayrı bir KDE Wayland test oturumunda veya sanal makinede değerlendir.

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
| **Bar** | Yüzen veya sabit, dört kenar yerleşimi, modül yuvaları, çalışma alanları, sistem çekmecesi ve taşma menüsü. |
| **Dock** | Otomatik gizleme / Intellihide, ikon büyütme, çalışan uygulama göstergeleri, sürükleyerek sıralama, yığınlar, klavye navigasyonu ve pencere eylemleri. |
| **Başlatıcı** | İndekslenmiş masaüstü uygulamalarında Spotlight tarzı arama. |
| **Kontrol Merkezi** | Yerel servislerle ses, parlaklık, medya ve oturum kontrollerine hızlı erişim. |
| **Açılır pencereler ve OSD** | Çıpalı menüler, bağlamsal pencere seçimi ve ekran üzeri geri bildirim. |
| **Ayarlar ve temalar** | Yüzey ve monitör seçimi, JSON temaları, Everyday / Classic / Minimal düzen önayarları. |
| **Bildirimler** | İsteğe bağlı bildirim sunucusu; Plasma ile çakışmayı önlemek için varsayılan olarak kapalı. |

KWin entegrasyonunun merkezinde `KWinService` ve `WindowService` bulunur. İsteğe bağlı derlenmiş olay köprüsü (protokol 2), anlık durum sorgularıyla yapılan senkronizasyonu destekler ve olay güdümlü etkinleştirme yoklama azaltımını açar; kaynak sürümle birlikte derlenmiş `.so` ikili dosyaları dağıtılmaz (`libkwineventbridgeplugin.so` ve `libkwineventbridge.so` birlikte `services/kwin/bridge/` içinden yerel olarak derlenmelidir).

Ayrıntılı yapılandırma şeması için [yapılandırma](docs/CONFIGURATION.md) ve [modül referansına](docs/MODULES.md) bak. Özellik bazlı test kaynakları [`tests/`](tests/) dizinindedir.

### Görsel vitrin

Henüz gerçek masaüstü ekran görüntüleri eklenmedi. Üstteki banner proje kimliğidir; çalışan arayüzü gösteren bir ekran görüntüsü değildir. Planlanan gerçek masaüstü vitrini için [görsel kayıt kontrol listesine](docs/MAINTAINER.md) bak.

## Başlangıç

Hedef: Linux, KDE Plasma 6 / KWin Wayland, Quickshell **0.3.2+**, Qt 6 ve Python 3.9+. Depo, Arch Linux'u referans ortamı olarak belgeler; diğer dağıtımlar bu sürüm için doğrulanmış sayılmaz. [Çalışma zamanı gereksinimleri](docs/INSTALLATION.md).

Değişebilen bir geliştirme dalı yerine yayımlanmış sürüm etiketini klonla:

```sh
git clone --branch a.b-0.02v https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
python3 installer/arena_installer.py install . --version a.b-0.02v --dry-run
```

Devam etmeden önce kaynak kodunu, bağımlılıkları ve kurulum planını incele. İsteğe bağlı yerel KWin olay köprüsünü (olay güdümlü etkinleştirme yoklama azaltımı ve Intellihide için gereklidir) kullanmak istiyorsan kurulumdan önce derle ([köprü derleme kılavuzu](services/kwin/bridge/README.md)). Deneysel sürümün riskini kabul ediyorsan yalnızca ayrı bir KDE test oturumunda veya sanal makinede kur ve başlat:

```sh
python3 installer/arena_installer.py install . --version a.b-0.02v
~/.local/bin/quickshell-kde
```

Kabuk çalıştığında gerçek masaüstü oturumunda eylemler yürütür; **bir güvenlik sandbox'ı değildir.** Mevcut Plasma düzenini erişilebilir tut. Güncelleme, geri alma, teşhis, kaldırma ve kurtarma için [Arena Installer](installer/README.md) kılavuzuna bak. Kurulum aracı sürümlendirilmiş kullanıcı alanı kurulumları, atomik etkinleştirme bağlantısı ve sahiplik kontrolleri kullanır; otomatik başlatma isteğe bağlıdır. Etkinleştirme ile manifest kaydı arasındaki çökme aralığı tamamen journal ile korunmaz.

## Sürüm doğrulaması

`a.b-0.02v` entegrasyonu (`integration/ab-002`, `4c00252` commit'ine kadar doğrulandı), Wave 1'i (dock sabit mod girdi bölgesi ve yuvarlak köşe bulanıklık düzeltmeleri, birleşik üst bar yüzeyi/düzeni, ipucu açılır pencere boyutlandırması ve varsayılan olarak güvenli test keşfi) ile Wave 2'yi (varışla kanıtlanmış olay güdümlü KWin etkinleştirme yoklaması, protokol-2 köprü kapısı, sıra sıfırlama ve yetenek geçersiz kılma) birleştirir.

| Entegrasyon doğrulama kapsamı (statik izin listesi, çalışma zamanı opt-in'leri kapalı) | Sonuç |
| --- | ---: |
| Wave 1 izin listesi (`d3c743d`: güvenlik/izolasyon, dock sabit girdi, üst bar, ipucu, runtime_ux, dock_blitz/opacity, rush) | 154 başarılı, 18 kapılı atlama |
| Wave 2 izin listesi (`4c00252`: güvenlik/izolasyon, köprü güvenilirlik/kayıt/intellihide, geri dönüş/rig, monitör profilleri/runtime_ux, dock_blitz/meta_shortcuts) | 199 başarılı, 22 kapılı atlama |
| `WindowService.qml` ve `KWinService.qml` üzerinde `qmllint` | Temiz |
| Yerel köprü derleme kontrolü (`services/kwin/bridge/`, gitignored) | Protokol-2 UTF-16LE belirteci doğrulandı |

Bu kayıt yerel ve **yalnızca statik** doğrulamadır (tüm offscreen, iç içe KWin Wayland rig ve canlı oturum opt-in'leri kapalıdır); **CI rozeti veya çalışma zamanı E2E geçiş iddiası değildir.** Önceki `a.b-0.01v` Bubblewrap sandbox tabanı (`5947395` üzerinde 77/77 seçili test) için [CHANGELOG.md](CHANGELOG.md) dosyasına bak.

- **Varsayılan güvenli testler ve Colosseum** — standart `unittest` keşfi yalnızca statik sözleşmeleri, deterministik fixture'ları, saf JS testlerini, `qmllint` ve sahte (mock) testleri çalıştırır; çalışma zamanı paketleri kısıtlı özel D-Bus yapılandırmasıyla açık `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1` veya `QS_KDE_LIVE_SESSION_TESTS=1` opt-in'i gerektirir (`AGENTS.md`, [izolasyon raporu](docs/development/COLOSSEUM_TEST_ISOLATION_WAVE2.md)). Bu yardımcılar tek başına güvenlik sandbox'ı değildir.
- **Arena** — sürümlendirilmiş kurulum, güncelleme, geri alma, `doctor` ve sahipliğe dayalı kaldırma. [Kurulum aracı kılavuzu](installer/README.md).

### Henüz doğrulanmayanlar

Offscreen QML yoklamaları, iç içe `kwin_wayland --virtual` düzenekleri (köprü entegrasyonu, çağrı sıklığı ölçümleri ve dock sabit girdi E2E dâhil), canlı oturum D-Bus testleri ve `Properties.Set current` masaüstü geçişi birleşik `a.b-0.02v` ağacında yeniden çalıştırılmadı ve ertelenmiş durumdadır. Fiziksel çoklu monitör davranışı, donanımlar arası kesirli ölçekleme, yüzen dock yuvarlak köşe bulanıklık çizimi, bileştirici yeniden başlatma sonrası toparlanma, yerel fare/menü yakalamaları ve günlük kullanım kararlılığı canlı donanım doğrulaması gerektirir. Doğrulanmamış tek tıkla çift uygulama başlatma bildirimi açık durumdadır. Yerel PipeWire canlı pencere önizlemeleri (`feat/dock-native-live-preview`) `a.b-0.02v` sürümüne dâhil değildir; pencere seçici başlık ve ikon kullanmaya devam eder. CI ve gerçek ekran görüntüleri henüz hazır değildir.

[Sürüm notları ve sınırlamalar](CHANGELOG.md) · [Yayımlanmış sürüm](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v)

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
