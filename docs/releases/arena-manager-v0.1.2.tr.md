## Arena Manager v0.1.2

**QS-KDE** için bağımsız grafiksel kurulum, güncelleme, geri alma, onarım ve kaldırma yöneticisi. Etkin QS-KDE kabuğundan bağımsız çalıştığı için bir kabuk sürümü başlamasa bile geri alma, onarım ve kaldırma işlemleri her zaman erişilebilir kalır.

---

### v0.1.2 Yenilikleri

- **Kanal Farkındalıklı ve Bağımsız Kabuk Sürüm Keşfi:** GitHub Sürümlerini sayfalama desteğiyle depo geneli `Latest` işaretinden bağımsız tarar (Arena Manager depo geneli Latest seçilse bile kabuk sürümleri gizlenmez), GitHub'ın `prerelease` bayrağından bağımsız olarak `ab.0.2` sürümünü `ab.0.1` üzerinde önerilen `alpha-beta` yükseltmesi olarak algılar ve Geliştirme Ön Sürümü ile gelecekteki Kararlı sürüm kanallarını açıkça ayırır.
- **Kesinlikle Salt Okunur Önizleme Planı (Dry-Run):** Kurulum veya güncelleme planı önizlemesi yalnızca okuma amaçlıdır (yalnızca `Close` düğmesi bulunur); kurulum durumunu değiştirmez, çalışan kabuğu durdurmaz, otomatik başlatmayı açmaz veya güncelleme başlatmaz.
- **Kaldırma ve Geri Almada Güvenli KDE Super Kısayolu Temizliği:** Kaldırma ve `ab.0.2 → ab.0.1` geri alma işlemleri, dosya değişikliğinden önce QS-KDE'nin yönettiği `KGlobalAccel` Super kısayolunu temizce kaldırır ve oturum geneli XDG durum dizinindeki (`~/.local/state/quickshell-kde/`) yedekten önceki KDE Meta atamasını geri yükler.
- **Korunan Tanılama ve Yapılandırma:** Mevcut `~/.config/quickshell-kde/` tercihleri yükseltme ve geri alma boyunca korunur; sistemdeki Quickshell/Qt sürüm uyuşmazlığı uyarıları gizlenmeden gösterilir ve sistem paketlerine dokunulmaz.

---

### Kurulum ve Doğrulama (Taşınabilir `x86_64` AppImage)

```sh
sha256sum -c QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage.sha256
chmod +x QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage
./QS-KDE-Arena-Manager-0.1.2-x86_64.AppImage
```

- **FUSE olmayan ortamlar:** FUSE kurulu değilse `--appimage-extract-and-run` parametresiyle çalıştırın.
- **Desteklenen kapsam:** `x86_64` Linux (GitHub Actions `ubuntu-22.04` yayın derlemesi için `glibc >= 2.35`); Arch Linux, KDE Plasma 6 ve KWin Wayland üzerinde doğrulanmıştır. Evrensel Linux dağıtımı uyumluluğu iddia edilmez.
- **Paket içi lisanslar:** MIT, PSF-2.0, PyInstaller Bootloader Exception ve Qt 6 / PySide6 LGPL-3.0-only bildirimleri `THIRD_PARTY_NOTICES.md` dosyasında ve AppImage içinde `usr/share/licenses/qs-kde-arena-manager/` konumunda yer alır.
