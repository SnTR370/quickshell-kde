<p align="center">
  <img src="docs/assets/wordmark.svg" alt="quickshell-kde — Masaüstün, düzenin." width="100%">
</p>

# quickshell-kde

**Quickshell (Qt 6 / QML) ile geliştirilmiş, KWin Wayland üzerinde KDE Plasma 6 için birleştirilebilir masaüstü kabuğu.** KDE masaüstü ortamını koruyarak bar, dock, başlatıcı, hızlı ayarlar ve diğer masaüstü yüzeylerini kendi düzenine göre şekillendir.

[English](README.md) · [Türkçe](README.tr.md) · [Sürüm](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.01v) · [Belgeler](#belgeler) · [Hata bildir](https://github.com/SnTR370/quickshell-kde/issues)

[![Sürüm: a.b-0.01v](https://img.shields.io/badge/release-a.b--0.01v-287da8)](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.01v)
[![Kanal: alpha/beta](https://img.shields.io/badge/channel-alpha%2Fbeta-d97706)](CHANGELOG.md)
[![Seçili regresyon testleri: 77/77](https://img.shields.io/badge/selected%20tests-77%2F77-16835d)](#sürüm-doğrulaması)
[![Lisans: MIT](https://img.shields.io/badge/license-MIT-64748b)](LICENSE)

> [!IMPORTANT]
> **İlk birleşik geliştirme sürümü — `a.b-0.01v` (5 Aralık 2026).** Deneysel bir ön sürümdür; günlük kullanım kararlılığı doğrulanmış bir alternatif değildir. Öncelikle ayrı bir KDE Wayland test oturumunda veya sanal makinede değerlendir.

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

KWin entegrasyonunun merkezinde `KWinService` ve `WindowService` bulunur. İsteğe bağlı derlenmiş olay köprüsü, anlık durum sorgularıyla yapılan senkronizasyonu destekler; kaynak sürümle birlikte derlenmiş eklenti dağıtılmaz.

Ayrıntılı yapılandırma şeması için [yapılandırma](docs/CONFIGURATION.md) ve [modül referansına](docs/MODULES.md) bak. Özellik bazlı test kaynakları [`tests/`](tests/) dizinindedir.

### Görsel vitrin

Henüz gerçek masaüstü ekran görüntüleri eklenmedi. Üstteki banner proje kimliğidir; çalışan arayüzü gösteren bir ekran görüntüsü değildir. Planlanan gerçek masaüstü vitrini için [görsel kayıt kontrol listesine](docs/MAINTAINER.md) bak.

## Başlangıç

Hedef: Linux, KDE Plasma 6 / KWin Wayland, Quickshell **0.3.2+**, Qt 6 ve Python 3.9+. Depo, Arch Linux'u referans ortamı olarak belgeler; diğer dağıtımlar bu sürüm için doğrulanmış sayılmaz. [Çalışma zamanı gereksinimleri](docs/INSTALLATION.md).

Değişebilen bir geliştirme dalı yerine yayımlanmış sürüm etiketini klonla:

```sh
git clone --branch a.b-0.01v https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
python3 installer/arena_installer.py install . --version a.b-0.01v --dry-run
```

Devam etmeden önce kaynak kodunu, bağımlılıkları ve kurulum planını incele. Deneysel sürümün riskini kabul ediyorsan yalnızca ayrı bir KDE test oturumunda veya sanal makinede kur ve başlat:

```sh
python3 installer/arena_installer.py install . --version a.b-0.01v
~/.local/bin/quickshell-kde
```

Kabuk çalıştığında gerçek masaüstü oturumunda eylemler yürütür; **bir güvenlik sandbox'ı değildir.** Mevcut Plasma düzenini erişilebilir tut. Güncelleme, geri alma, teşhis, kaldırma ve kurtarma için [Arena Installer](installer/README.md) kılavuzuna bak. Kurulum aracı sürümlendirilmiş kullanıcı alanı kurulumları, atomik etkinleştirme bağlantısı ve sahiplik kontrolleri kullanır; otomatik başlatma isteğe bağlıdır. Etkinleştirme ile manifest kaydı arasındaki çökme aralığı tamamen journal ile korunmaz.

## Sürüm doğrulaması

`a.b-0.01v`, denetim sonrası geliştirme ağacını, arayüz kararlılık düzeltmelerini, Colosseum test izolasyonunu ve Arena Installer'ı birleştirir. Seçili regresyon paketi [`5947395`](https://github.com/SnTR370/quickshell-kde/commit/5947395) entegrasyon commit'ine karşı Bubblewrap içinde, salt okunur kaynak ağacı, geçici HOME ve ayrı namespace alanlarıyla çalıştırıldı.

| Seçili test paketi | Başarılı |
| --- | ---: |
| Isolation Contract | 10/10 |
| Slider Binding | 10/10 |
| Anchored Popup | 10/10 |
| Arena Installer | 47/47 |
| **Toplam** | **77/77** |

Seçilen 77 testin tamamı geçti; başarısız veya atlanan test olmadı. Bu kayıt yerel sandbox doğrulamasıdır; **CI sonucu veya bütün birleşik test paketinin geçtiği iddiası değildir.** Sürüm metadata'sı eklendikten sonra installer testleri ayrıca yeniden geçti.

- **Colosseum** — ortak probe ortamı, geçici çalışma alanları, özel D-Bus oturumları ve AST regresyon korumaları. [İzolasyon raporu](docs/development/COLOSSEUM_TEST_ISOLATION_WAVE2.md). Bu yardımcılar tek başına güvenlik sandbox'ı değildir.
- **Arena** — sürümlendirilmiş kurulum, güncelleme, geri alma, `doctor` ve sahipliğe dayalı kaldırma. [Kurulum aracı kılavuzu](installer/README.md).

### Henüz doğrulanmayanlar

Fiziksel çoklu monitör davranışı, donanımlar arası kesirli ölçekleme, bileştirici yeniden başlatma sonrası toparlanma, yerel fare/menü yakalamaları ve günlük kullanım kararlılığı ek doğrulama gerektirir. Bütün birleşik test paketi bu sürüm için yeniden çalıştırılmadı. Canlı pencere küçük resimleri uygulanmış değildir; pencere seçici başlık ve ikon kullanır. CI ve gerçek ekran görüntüleri henüz hazır değildir.

[Sürüm notları ve sınırlamalar](CHANGELOG.md) · [Yayımlanmış sürüm](https://github.com/SnTR370/quickshell-kde/releases/tag/a.b-0.01v)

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
