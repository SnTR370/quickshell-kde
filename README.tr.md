# QS-KDE

**Masaüstün, düzenin.**

Quickshell ile geliştirilmiş, KDE Plasma 6 ve KWin Wayland için özelleştirilebilir bir masaüstü kabuğu.

[İndir](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1) · [Kurulum](docs/INSTALLATION.md) · [Belgeler](#belgeler) · [English](README.md)

## Kendine göre şekillendir

- **Üst Bar:** Konumunu, boyutunu, saydamlığını ve hangi ekranlarda görüneceğini belirle.
- **Dock:** Akıcı büyütme, canlı pencere önizlemeleri, akıllı gizlenme ve monitör bazlı düzenler.
- **Başlatıcı:** İş akışını bölmeden uygulamaları bul ve başlat.
- **Kontrol Merkezi:** Ses, ağ, parlaklık ve günlük sistem kontrollerini doğrudan kabuk içinden yönet.
- **Kişiselleştirme:** Yedi yerleşik temayı keşfet ve aranabilir ayarlar üzerinden masaüstünü düzenle.

## KDE için geliştirildi

QS-KDE yeni bir bileştirici ya da başka bir işletim sistemi değildir. KWin ve KDE ekosistemini kullanırken masaüstünün görünümü ve etkileşimleri üzerinde tam kontrol sağlar.

Kurulum kullanıcı bazlıdır ve root yetkisi gerektirmez. Otomatik başlatma isteğe bağlıdır. Mevcut Plasma yapılandırman senin kontrolünde kalır ve kurulum aracı istediğin zaman temiz geri alma ve kaldırma desteği sunar.

## Başlangıç

Güncel sürüm olan [`ab.0.1`](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1), KDE Plasma 6 ve KWin Wayland üzerinde Arch Linux'ta test edilmiş bir geliştirme ön sürümüdür. Diğer dağıtımlar, ekran kartları ve donanım yapılandırmaları için evrensel uyumluluk garanti edilmez.

Quickshell 0.3.2+, Qt 6 ve Python 3.9+ gerektirir. Sürümler yalnızca kaynak kod olarak dağıtılır; önceden derlenmiş ikili dosyalar paketlenmez ve isteğe bağlı yerel KWin olay köprüsünü kullanmak istersen yerel olarak derlemen gerekir.

Herhangi bir değişiklik yapmadan önce sürüm etiketini klonla, ortamını kontrol et ve kurulum planını önizle:

```sh
git clone --branch ab.0.1 https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
./install.sh --dry-run
```

Kurulum adımları, [Arena Installer](installer/README.md) kullanımı ve isteğe bağlı [KWin olay köprüsü](services/kwin/bridge/README.md) kurulumu için [kurulum kılavuzuna](docs/INSTALLATION.md) bak.

## Belgeler

- [Kurulum](docs/INSTALLATION.md)
- [Yapılandırma](docs/CONFIGURATION.md)
- [Modül referansı](docs/MODULES.md)
- [Mimari](docs/ARCHITECTURE.md)
- [Sürüm notları ve bilinen sınırlamalar](docs/releases/ab.0.1.md) ([Değişiklik günlüğü](CHANGELOG.md))
- [Katkıda bulunma](CONTRIBUTING.md)
- [Hata bildir](https://github.com/SnTR370/quickshell-kde/issues)

[Sena](https://github.com/SnTR370) tarafından sürdürülmektedir. [MIT](LICENSE) lisanslıdır ([atıflar](ATTRIBUTION.md)).
