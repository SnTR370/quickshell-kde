## QS-KDE ab.0.2 — Günlük Deneyim Güncellemesi (Alpha-Beta Geliştirme Ön Sürümü)

Masaüstün, düzenin.

> **Geliştirme ön sürümü bildirimi:** `ab.0.2`, KDE Plasma 6 / KWin Wayland üzerinde doğrulanan bir `alpha-beta` geliştirme ön sürümüdür. Evrensel olarak sertifikalanmış kararlı sürüm değildir.

`ab.0.2`, `ab.0.1`'in günlük masaüstü kullanımından çıkan geri bildirimler üzerine inşa edildi: yerel klavye ve pano bütünleşmesi, yerel Bildirim Merkezi, modül bazlı Üst Bar denetimi, özelleştirilebilir Başlatıcı, tutarlı cam yüzey opaklığı, Türkçe ve İngilizce yerelleştirme, yerel öncelikli medya seçimi, kesintisiz kaydırıcı sürükleme ve Wayland yeniden bağlanma dayanıklılığı.

---

### Yenilikler

- **Yerel Super (Meta) Başlatıcı Kısayolu ve Super+V Pano Geçmişi**
  - İsteğe bağlı tek başına **Super** tuşuna basıp bırakma hareketi, KDE'nin yerel `KGlobalAccel` (`Qt::Key_Meta`) servisi üzerinden Üst Bar görünürlüğünden bağımsız olarak etkin monitörde Başlatıcıyı açıp kapatır; `Alt+F1`, `Meta+1..9` ve `Meta+V` kısayollarını korur.
  - Önceki Meta ataması oturum geneli XDG durum dizininde (`~/.local/state/quickshell-kde/`) kilitli ve atomik olarak yedeklenir; devre dışı bırakma, kaldırma veya Arena ile `ab.0.1`'e geri alma sırasında geri yüklenir. Kayıt ve kaldırma akışı üst akış `kglobalacceld 6.8.4` use-after-free hatasını tetiklemeyecek şekilde düzeltildi.
  - **Super+V** pano geçmişi, Plasma paneli veya görünür Üst Bar olmadan çalışır: `org.kde.klipper` D-Bus üzerinde sahipsizse KDE'nin kendi `libklipper.so.6` (`org.kde.plasma.private.clipboard`) bileşeni yüklenir. İkinci pano servisi oluşturulmaz; pano içeriği okunmaz veya günlüğe yazılmaz.
- **Yerel Bildirim Merkezi**
  - QS-KDE'nin mevcut bildirim altyapısını yeniden kullanan (ikinci bildirim sunucusu açmayan) kronolojik Bildirim Merkezi: uygulama bazlı gruplama, okunmamış sayısı, tekil/grup/tümünü temizleme, desteklenen bildirim eylemleri, genişletilebilir kartlar, kaydırma, boş durum ve Rahatsız Etmeyin modu.
  - İsteğe bağlı Üst Bar göstergesinden ve Üst Bar göstergesi gizliyken bile Kontrol Merkezi içinden erişilebilir. Oturuma özel sınırlı geçmiş tutar; geçici bildirim kutusunun kapanması geçmişi silmez; bildirim içeriği günlüğe yazılmaz.
- **Bağımsız Üst Bar Modül Görünürlüğü (12 Modül)**
  - **Ayarlar → Üst Bar** üzerinden tüm Üst Bar modülleri (`Uygulama Başlatıcı`, `Çalışma Alanları`, `Saat ve Takvim`, `Medya Oynatıcı`, `Sistem Tepsisi`, `Ağ`, `Pil ve Güç`, `Ses`, `Parlaklık`, `Bildirim Merkezi`, `Kontrol Merkezi`, `Güç Menüsü`) bağımsız olarak açılıp kapatılabilir.
  - Gizlenen modüller boşluk bırakmaz ve sistem servislerini ya da Kontrol Merkezindeki karşılıklarını devre dışı bırakmaz.
- **Başlatıcı Deneyimi ve Ayar Kategorisi**
  - Yeni **Ayarlar → Başlatıcı** kategorisi: **Ekran Ortası** ve **Dock'a Bağlı** yerleşim (dock yönü, monitör, ekran profili ve kenar boşluklarına uyar; dock yoksa ekran ortasına düşer), bağımsız ölçek (`%80–%130`), bağımsız cam opaklığı ve Super tuşu ayarları.
  - Koyu, açık ve saydam cam temalarında iyileştirilmiş aralıklar, arama alanı, dengeli uygulama ızgarası ve uzun uygulama adları için 2 satır sarmalama ile araç ipuçları.
- **Birleşik Yüzey Görünümü (Genel Opaklık ve Yüzey Başına Ayarlar)**
  - **Ayarlar → Görünüm** altındaki **Genel Yüzey Opaklığı**; Üst Bar, Dock, Başlatıcı, Kontrol Merkezi, Bildirim Merkezi, hızlı pencereler, Takvim, Medya penceresi, bağlam menüleri, pencere önizlemeleri, sistem tepsisi taşma penceresi, bildirimler ve Kabuk Ayarları dahil tüm kabuk yüzeylerinde çift katmanlı alfa birikmesi olmadan tutarlı cam saydamlığı sağlar.
  - Bağımsız yüzey opaklık ve boyut geçersiz kılmaları ile tek tıkla **Tüm Yüzeylere Uygula** / **Geneli İzle**. Mevcut `ab.0.1` opaklık ve boyut tercihleri sessizce sıfırlanmadan korunur.
- **Türkçe ve İngilizce Yerelleştirme**
  - Varsayılan olarak etkin KDE/Qt sistem dilini izler (`tr` / `en`, diğer dillerde İngilizce yedek) ve **Ayarlar → Görünüm** üzerinden manuel dil seçimi sunar.
  - Başlatıcı, Ayarlar, Üst Bar, Bildirim Merkezi, Kontrol Merkezi, açılır pencereler, bağlam menüleri, ipuçları, durum/hata metinleri, yerel tarih/saat biçimi ve yerelleştirilmiş `.desktop` alanlarını kapsar.
- **Yerel Öncelikli Medya Kaynağı Politikası (MPRIS ve KDE Connect)**
  - Varsayılan olarak yerel MPRIS oynatıcılarını tercih eder, yerel oynatma duraklatıldığında beklenmedik biçimde KDE Connect telefon oynatıcısına geçmez, tüm medya yüzeylerinde aynı oynatıcıyı paylaşır, oynatma düğmelerini gerçek MPRIS yeteneklerine göre etkinleştirir ve elle seçim (`Yerel` / `Uzak` / `Otomatik`) ile isteğe bağlı uzak oynatıcı katılımını destekler.
- **Ortak Kaydırıcı Etkileşimi ve Wayland Yeniden Bağlanma Dayanıklılığı**
  - `components/Slider.qml` bileşenindeki işaretçi yakalama kaybı giderildi; imleç kaydırıcı sınırının dışına çıksa bile ses, parlaklık, opaklık ve ölçek kaydırıcıları kesintisiz sürüklenir.
  - `ClipboardService` ve `MprisService` bağlama döngüleri giderildi, Wayland bileştirici yeniden bağlantısında kopuk ekran nesneleri ve yinelenen Dock IPC hedefleri engellendi ve QML günlük zaman damgalarına açık UTC saat dilimi farkı eklendi.

---

### Yükseltme ve Uyumluluk

- Mevcut `ab.0.1` kullanıcı yapılandırması (`~/.config/quickshell-kde/`) yükseltme boyunca tercihleri sıfırlamadan korunur.
- Grafiksel yükseltme için **Arena Manager v0.1.2** önerilir; gerektiğinde `ab.0.1` sürümüne temiz biçimde geri dönülebilir (Arena, `ab.0.1`'e geri alırken yönetilen KDE Super kısayolunu otomatik olarak geri yükler).

---

### Bilinen Sınırlamalar

- **Quickshell / Qt sürüm uyuşmazlığı:** Arena Manager, sistemdeki Quickshell/Qt yama sürümü farklarını gizlemeden göstermeye devam eder ve sistem paketlerine otomatik müdahale etmez.
- **Super+V kullanılabilirliği:** Sistemde KDE Plasma 6'nın `org.kde.plasma.private.clipboard` (`plasma-workspace`) QML modülünü gerektirir; mevcut değilse sorunsuz biçimde devre dışı kalır.
- **Üst akış `kglobalacceld 6.8.4`:** QS-KDE üst akış `doRegister("_launch")` use-after-free hatasını tetiklemekten kaçınır; ancak altta yatan hata KDE tarafında düzeltilene kadar `libKGlobalAccelD 6.8.4` içinde kalır.
- **Çalışma zamanı kapsamı:** Arch Linux üzerinde KDE Plasma 6 ve KWin Wayland ile doğrulanmıştır; tüm Linux dağıtımları ve ekran kartları için evrensel uyumluluk iddia edilmez.

**Kullanıcı alanını bozmuyoruz.**
