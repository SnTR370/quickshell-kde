<p align="center">
  <img src="docs/assets/wordmark.svg" alt="quickshell-kde — Masaüstün, düzenin." width="100%">
</p>

# quickshell-kde

**Quickshell (Qt 6 / QML) ile geliştirilmiş, KWin Wayland üzerinde KDE Plasma 6 için birleştirilebilir masaüstü kabuğu.** KDE masaüstü ortamını koruyarak bar, dock, başlatıcı, hızlı ayarlar ve diğer masaüstü yüzeylerini kendi düzenine göre şekillendir.

[English](README.md) · [Türkçe](README.tr.md) · [Aday sürüm notları](docs/releases/a.b-0.03v.md) · [Son yayımlanmış etiket (`a.b-0.02v`)](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.02v) · [Belgeler](#belgeler) · [Hata bildir](https://github.com/SnTR370/quickshell-kde/issues)

[![Aday: a.b-0.03v](https://img.shields.io/badge/candidate-a.b--0.03v-287da8)](docs/releases/a.b-0.03v.md)
[![Kanal: alpha/beta](https://img.shields.io/badge/channel-alpha%2Fbeta-d97706)](CHANGELOG.md)
[![Doğrulama: varsayılan güvenli](https://img.shields.io/badge/validation-safe--by--default-16835d)](#sürüm-doğrulaması)
[![Lisans: MIT](https://img.shields.io/badge/license-MIT-64748b)](LICENSE)

> [!IMPORTANT]
> **Üçüncü birleşik geliştirme ön sürüm adayı — `a.b-0.03v` (24 Aralık 2026, insan çalışma zamanı doğrulaması bekliyor).** Bu aday henüz etiketlenmemiş, yayımlanmamış ve günlük kullanım için onaylanmamıştır. Mevcut Plasma düzenini bozmadan kontrollü bir KDE Wayland oturumunda değerlendir.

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

Yayımlanmış bir etiketi klonla (son yayımlanmış etiket: `a.b-0.02v`) veya yerel `a.b-0.03v` entegrasyon adayı kaynak dizinini değerlendir:

```sh
# Kontrol edilen aday veya yayımlanmış etiket dizini içinde:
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

`a.b-0.03v` entegrasyon adayı (`integration/ab-003`), `a.b-0.02v` (`62758983`) tabanı üzerine servis regresyon düzeltmelerini (bildirim zaman aşımı birimleri, reaktif çoklu ekran parlaklığı), yerel arayüz güvenliğini (KDE `org.kde.LogoutPrompt` onayı, `Qt.color()` doğrulamalı ve uygulama sonrası kalıcılıklı asenkron `FileView` tema yükleme), KWin köprü güvenilirliğini (sınırlı pozitif D-Bus bütçeleri, tüketici onaylı anlık görüntü hazırlığı, KWin sahip değişimi geçersiz kılma, temizlik sahipliği) ve süreç-çökme kurtarmalı Arena Installer v0.2'yi birleştirir.

| Aday doğrulama kapsamı (`integration/ab-003`, çalışma zamanı opt-in'leri kapalı) | Sonuç |
| --- | ---: |
| Tam varsayılan güvenli keşif (`python3 -m unittest discover -s tests`) | 595 başarılı, 43 kapılı atlama, 0 hata |
| Rush denetleyici paketi (`python3 -m unittest discover -s tools/rush/tests`) | 42 başarılı, 0 hata |
| `shell.qml` ve değişen tüm QML dosyalarında `qmllint` (Qt 6.12.1 + sözdizimi) | Temiz (depo genelinde 0 sözdizimi hatası) |
| Temiz yerel köprü Release derlemesi (`services/kwin/bridge/`, gitignored) | Derlendi/bağlandı, Qt 6.12 ABI ve protokol-2 doğrulandı |

Bu kayıt yerel ve **varsayılan güvenli** doğrulamadır (tüm offscreen, iç içe KWin Wayland rig ve canlı oturum opt-in'leri kapalıdır); **CI rozeti, çalışma zamanı eklenti yükleme kanıtı veya günlük kullanım sertifikasyonu değildir.** Önceki `a.b-0.02v` ve `a.b-0.01v` tabanları için [CHANGELOG.md](CHANGELOG.md) dosyasına bak.

- **Varsayılan güvenli testler ve Colosseum** — standart `unittest` keşfi yalnızca statik sözleşmeleri, deterministik fixture'ları, saf JS testlerini, `qmllint` ve sahte (mock) testleri çalıştırır; çalışma zamanı paketleri kısıtlı özel D-Bus yapılandırmasıyla açık `QS_KDE_OFFSCREEN_TESTS=1`, `QS_KDE_WAYLAND_RIG_TESTS=1` veya `QS_KDE_LIVE_SESSION_TESTS=1` opt-in'i gerektirir (`AGENTS.md`, [izolasyon raporu](docs/development/COLOSSEUM_TEST_ISOLATION_WAVE2.md)). Bu yardımcılar tek başına güvenlik sandbox'ı değildir.
- **Arena** — sürümlendirilmiş kurulum, güncelleme, geri alma, `repair`, `deactivate`, `activate`, `prune`, `doctor` ve sahipliğe dayalı kaldırma. [Kurulum aracı kılavuzu](installer/README.md).

### Henüz doğrulanmayanlar

Offscreen QML yoklamaları, yeniden derlenen KWin olay köprüsü eklentisinin çalışma zamanı yüklemesi, iç içe `kwin_wayland --virtual` düzenekleri ve canlı oturum D-Bus testleri `a.b-0.03v` entegrasyonu sırasında **çalıştırılmadı** ve insan onaylı kontrollü masaüstü doğrulaması bekliyor. Canlı KDE `org.kde.LogoutPrompt` onay/iptal akışı, asenkron `FileView` / `Qt.color()` tema yüklemesi, çoklu ekran `ScreenBrightness` reaktivitesi, bildirim rozeti zamanlaması, fiziksel çoklu monitör davranışı, kesirli ölçekleme, bileştirici yeniden başlatma, uyku/uyanma ve günlük kullanım kararlılığı gerçek donanım kabulü gerektirir. Yerel PipeWire canlı pencere önizlemeleri (`feat/dock-preview-productization-ab002`) ve kurulu çalışma zamanı test düzeneği (`test/installed-runtime-ab002`) `a.b-0.03v` kapsamı dışında bırakılmıştır. CI ve gerçek ekran görüntüleri henüz hazır değildir.

[Aday sürüm notları](docs/releases/a.b-0.03v.md) · [Entegrasyon raporu](docs/development/AB003_FINAL_INTEGRATION_REPORT.md) · [Değişiklik günlüğü](CHANGELOG.md)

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
