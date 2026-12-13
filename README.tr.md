[English](README.md) · [Русский](README.ru.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · **Türkçe** · [Українська](README.uk.md) · [O‘zbekcha](README.uz.md) · [简体中文](README.zh.md) · [日本語](README.ja.md)

# DiskLens

Sürücünüzü neyin doldurduğunu gösterir, bunun ne olduğunu sade bir dille açıklar ve yer açmanıza yardımcı olur. Windows 10/11 (x64) için, 11 dilde.

![DiskLens](docs/screenshot.en.png)

## Kurulum

1. [Releases](https://github.com/Fazilbek-dev/DiskLens/releases/latest) sayfasından `DiskLens-Setup-<version>.exe` dosyasını indirin ve çalıştırın.
2. Windows “Windows bilgisayarınızı korudu” derse “Daha fazla bilgi”ye, ardından “Yine de çalıştır”a tıklayın. Bu, yükleyicinin dijital imzasının olmamasından kaynaklanır.

Yönetici hakları gerekmez. Uygulamayı kaldırmak için: Windows Ayarlar → “Uygulamalar” → “DiskLens”.

## Neler yapabilir

- **Ne yer kaplıyor** — klasör labirenti yerine anlaşılır bir liste: her öğenin ne olduğu ve silinip silinemeyeceği.
- **Alan aç** — ne kadar yer geri kazanacağınızı hesaplayan bir plan. Güvenli önbellekler tek seferde temizlenebilir.
- **Taşı** — bir klasörü başka bir sürücüye taşır ve yerinde bir bağlantı bırakır, böylece programlar çalışmaya devam eder. Tek bir düğme onu geri taşır.
- **Yenilikler** ve **Geçmiş** — son 7 ve 30 gündeki yeni dosyalar ve taramalar arasında nelerin büyüdüğü.
- **Klasörler**, **Büyük dosyalar** ve **Bellek (RAM)**.
- **Saatin yanındaki simge** — kapat düğmesi pencereyi oraya gizler, program çalışmaya devam eder: boş alanı görmek için simgenin üzerine gelin, pencereyi açmak için tıklayın. Çıkmak için simgeye sağ tıklayın → “Çıkış”. Kapat düğmesinin programı kapatmasını isterseniz “Kapat düğmesine basınca bildirim alanına küçült” seçeneğinin işaretini kaldırın.

Bir sürücünün tamamını veya yalnızca tek bir klasörü tarayabilirsiniz.

## Güvenlik

- Onayınız olmadan hiçbir şey silinmez ve önce her zaman tam listeyi görürsünüz.
- Uygulama; Windows dosyalarını, yüklü programları, kullanıcı klasörünüzün tamamını ve oturum açma anahtarlarını silmeyi veya taşımayı reddeder.
- Bir sürücü için Geri Dönüşüm Kutusu kapalıysa, uygulama dosyaların geri yüklenebileceğini vaat etmek yerine bunu söyler.
- Önbelleklerde yalnızca içerik silinir. Kullanımdaki dosyalar ve bir günden eski olmayan geçici dosyalar korunur.
- Taşırken orijinal, ancak her dosya kopyalanıp bayt bayt karşılaştırıldıktan sonra silinir. Bir şey ters giderse her şey eski yerine döner.
- Uygulama internete yalnızca “Güncellemeleri denetle” düğmesine bastığınızda ya da otomatik denetimi açarsanız (varsayılan olarak kapalı) günde bir kez ve yalnızca GitHub'a bağlanır. Her güncelleme yüklenmeden önce dijital imzayla doğrulanır. Ayarlar, tarama geçmişi ve taşıma günlüğü `%USERPROFILE%\.disklens` içinde saklanır.

İpuçları, bilinen klasörlerin yerleşik bir listesinden gelir. Bir şeyi silmeden önce açıklamayı okuyun: karar sizindir.

## Kaynak koddan çalıştırma

Python 3.12 veya daha yenisi gerekir, başka kitaplık gerekmez. `app.pyw` dosyasını çalıştırın.

- Testler: `python -m unittest`
- Uygulama ve yükleyici: `powershell -File build.ps1` (PyInstaller ve Inno Setup 6 gerekir)

| Dosya | İçinde ne var |
|---|---|
| `app.pyw` | pencere |
| `core.py` | tarama, plan, geçmiş, bellek |
| `rules.py` | bilinen klasörlerin listesi: ne oldukları ve onlarla ne yapılacağı |
| `remove.py` | silme, hatalara karşı korumalı |
| `relocate.py` | klasörleri başka bir sürücüye taşıma |
| `tray.py` | saatin yanındaki simge, tek çalışan kopya |
| `i18n.py`, `lang/` | diller |

Yazar: Fazilbek (Fazilbek-dev).
