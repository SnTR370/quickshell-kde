<div align="center">

# QS-KDE

### Masaüstün, düzenin.

Quickshell ile geliştirilen, KDE Plasma 6 ve KWin Wayland için özelleştirilebilir masaüstü kabuğu.

[**Arena Manager'ı İndir (AppImage)**](https://github.com/SnTR370/quickshell-kde/releases/tag/arena-manager-v0.1.1) · [`ab.0.1` Kabuk Sürümü](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1) · [Görseller](docs/assets/showcase/README.md) · [Kurulum](#başlangıç) · [Belgeler](#belgeler) · [English](README.md)

<img src="docs/assets/showcase/desktop.webp" alt="Saydam yüzen üst bar ve ortalanmış dock ile QS-KDE masaüstü" width="100%">

<sub>Gerçek QS-KDE ekran görüntüsü · ab.0.1 geliştirme ön sürümü</sub>

</div>

## Kendine göre şekillendir

Sabit bir panel düzenine alışmak yerine, masaüstünü kendi çalışma biçimine göre düzenle.

| **7 yerleşik tema** | **3 düzen şablonu** | **Monitör bazlı düzen** |
| :---: | :---: | :---: |
| Açık, koyu ve saydam cam | Everyday · Classic · Minimal | Bağımsız üst bar ve dock seçimi |

<img src="docs/assets/showcase/settings.webp" alt="Yedi tema önizlemesiyle aranabilir QS-KDE ayarları" width="100%">

Üst barın, dock'un ve Kontrol Merkezi'nin boyutunu ve arka plan opaklığını ayarla; üst bar ve dock için konum ve görünürlük seç. Ayarlar yeniden başlatıldığında korunur. Monitörlere özel dock profilleri oluştur, ayrılmış çalışma alanı ile overlay arasında seçim yap ve üst barı istediğin ekranlarda veya tüm ekranlarda kapat.

## Günlük kullanım için tasarlandı

### Dock ve pencere yönetimi

<table>
<tr>
<td width="53%"><img src="docs/assets/showcase/dock-preview.webp" alt="Dock üzerinde Dolphin canlı pencere önizlemesi"></td>
<td width="47%"><img src="docs/assets/showcase/dock-context.webp" alt="Pencere işlemleri içeren dock bağlam menüsü"></td>
</tr>
</table>

Akıcı büyütme, akıllı gizlenme, yakalama desteklendiğinde canlı pencere önizlemesi, birden fazla pencere arasından seçim ve pencere işlemleri. Dock'u ihtiyaç duyduğun ekranlarda kullan.

### Uygulama başlatıcı

<table>
<tr>
<td width="50%"><img src="docs/assets/showcase/launcher-dark.webp" alt="Koyu temada uygulama başlatıcı"></td>
<td width="50%"><img src="docs/assets/showcase/launcher-light.webp" alt="Açık temada uygulama başlatıcı"></td>
</tr>
</table>

Kategoriler, arama, klavye ile gezinme ve dock'a sabitleme özelliklerine sahip, ekranı bütünüyle kaplamayan başlatıcı. Uygulamanı aç ve masaüstüne dön.

### Kontrol Merkezi ve hızlı ayarlar

<table>
<tr>
<td align="center"><img src="docs/assets/showcase/control-center.webp" alt="Ses, iki ekranın parlaklığı ve medya kontrolleriyle koyu Kontrol Merkezi" width="300"></td>
<td align="center"><img src="docs/assets/showcase/control-center-light.webp" alt="Aynı hızlı kontrolleri içeren açık cam Kontrol Merkezi" width="300"></td>
</tr>
</table>

Ağ, ses aygıtları, pil, bağımsız ekran parlaklığı ve medya kontrollerini ayrı bir ayarlar uygulaması açmadan yönet. Üst bar ayrıca bütünleşik takvime ve doğrudan hızlı ayar panellerine erişim sağlar. Güç profilleri ve donanıma bağlı diğer kontroller desteklendiğinde kullanılabilir.

[Açık tema masaüstü, takvim, ağ paneli ve ses aygıtı seçicisini gör →](docs/assets/showcase/README.md)

## KDE için, senin için

QS-KDE başka bir işletim sistemi veya bileştirici değil, bir masaüstü kabuğudur. KWin ve KDE pencere yönetimini ve sistem yeteneklerini sağlar; Quickshell görsel katmanı, etkileşimleri ve özelleştirmeyi üstlenir.

Amaç, çalışan sistem servislerini baştan yazmadan sana ait hissettiren modern bir masaüstü sunmak. QS-KDE kullanıcı düzeyinde çalışır; otomatik başlatma isteğe bağlıdır ve mevcut Plasma yapılandırman senin kontrolünde kalır. Arena kurulum aracı geri alma ve kaldırmayı destekler.

## Başlangıç

### Arena Manager ile Kurulum (Önerilen)

Depo klonlamadan resmi QS-KDE sürümlerini grafiksel olarak kurmak, güncellemek, geri almak, onarmak veya kaldırmak için [**Arena Manager v0.1.1**](https://github.com/SnTR370/quickshell-kde/releases/tag/arena-manager-v0.1.1) sürümünü ([`QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage`](https://github.com/SnTR370/quickshell-kde/releases/download/arena-manager-v0.1.1/QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage) ve [`.sha256`](https://github.com/SnTR370/quickshell-kde/releases/download/arena-manager-v0.1.1/QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage.sha256)) indir:

```sh
sha256sum -c QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage.sha256
chmod +x QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage
./QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage
```

- **Desteklenen kapsam:** `x86_64` Linux (`glibc >= 2.35`); Arch Linux, KDE Plasma 6 ve KWin Wayland üzerinde doğrulandı. Tüm Linux dağıtımları için evrensel uyumluluk iddia edilmez.
- **Masaüstü kabuğu gereksinimleri:** Quickshell 0.3.2+, Qt 6, Python 3.9+, KDE Plasma 6 ve KWin Wayland. Önerilen kabuk sürümü [`ab.0.1`](https://github.com/SnTR370/quickshell-kde/releases/tag/ab.0.1) (yalnızca kaynak kod; isteğe bağlı yerel KWin olay köprüsü yerel olarak derlenir).

### Manuel CLI Kurulumu (İleri düzey kullanıcılar)

Değişiklik yapmadan önce doğrudan sabitlenmiş `ab.0.1` kaynak etiketinden ortamını kontrol et ve kurulum planını önizle:

```sh
git clone --branch ab.0.1 https://github.com/SnTR370/quickshell-kde.git
cd quickshell-kde
python3 installer/arena_installer.py doctor
./install.sh --dry-run
```

Kurulum ve kurtarma için [kurulum kılavuzuna](docs/INSTALLATION.md), komut ayrıntıları için [Arena Installer kılavuzuna](installer/README.md), yerel köprü için [isteğe bağlı KWin köprü kılavuzuna](services/kwin/bridge/README.md) bak.

## Sürüm durumu

ab.0.1, geliştiricinin çift monitörlü masaüstünde kabul testlerinden geçti. Güvenli otomatik test taramasında 703 test başarılı oldu, 48 isteğe bağlı çalışma zamanı testi atlandı ve hiçbir hata veya başarısızlık görülmedi. Bu, her ekran kartı, dağıtım veya donanım bileşimi için sertifika değildir.

Bazı bileştirici, donanım ve görsel sınırlamalar, belirli popup yüzeylerindeki opaklık tutarsızlıkları dahil, devam ediyor. QS-KDE'yi tek panel düzenin olarak kullanmadan önce [sürüm notlarını](docs/releases/ab.0.1.md) incele.

## Belgeler

- [Yapılandırma](docs/CONFIGURATION.md) · [Modül referansı](docs/MODULES.md) · [Mimari](docs/ARCHITECTURE.md)
- [Sürüm notları](docs/releases/ab.0.1.md) · [Değişiklik günlüğü](CHANGELOG.md)
- [Katkıda bulunma](CONTRIBUTING.md) · [Hata bildir](https://github.com/SnTR370/quickshell-kde/issues)

---

[Sena](https://github.com/SnTR370) tarafından sürdürülmektedir · [MIT lisansı](LICENSE) · [Atıflar](ATTRIBUTION.md)
