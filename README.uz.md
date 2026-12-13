[English](README.md) · [Русский](README.ru.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [Українська](README.uk.md) · **O‘zbekcha** · [简体中文](README.zh.md) · [日本語](README.ja.md)

# DiskLens

Diskingizni nima to‘ldirayotganini ko‘rsatadi, bu nimaligini oddiy so‘zlar bilan tushuntiradi va joy bo‘shatishga yordam beradi. Windows 10/11 (x64) uchun, 11 tilda.

![DiskLens](docs/screenshot.en.png)

## O‘rnatish

1. [Releases](https://github.com/Fazilbek-dev/DiskLens/releases/latest) sahifasidan `DiskLens-Setup-<version>.exe` faylini yuklab oling va ishga tushiring.
2. Windows “Windows kompyuteringizni himoya qildi” desa, “Batafsil ma’lumot”, so‘ng “Baribir bajarish” tugmasini bosing. Bu o‘rnatuvchida raqamli imzo yo‘qligi sababli yuz beradi.

Administrator huquqlari kerak emas. Ilovani olib tashlash uchun: Windows Sozlamalari → “Ilovalar” → “DiskLens”.

## Nimalarga qodir

- **Nima joy egallaydi** — papkalar labirinti o‘rniga tushunarli ro‘yxat: har bir element nima ekani va uni o‘chirsa bo‘ladimi-yo‘qligi.
- **Joy bo‘shatish** — qancha joy qaytishini hisoblab beradigan reja. Xavfsiz keshlarni bir yo‘la tozalash mumkin.
- **Ko‘chirish** — papkani boshqa diskka ko‘chiradi va uning o‘rnida havola qoldiradi, shuning uchun dasturlar ishlayveradi. Bitta tugma uni qaytarib ko‘chiradi.
- **Yangiliklar** va **Tarix** — oxirgi 7 va 30 kundagi yangi fayllar hamda skanerlashlar orasida nima o‘sgani.
- **Papkalar**, **Katta fayllar** va **Xotira (RAM)**.
- **Soat yonidagi belgi** — yopish tugmasi oynani o‘sha yerga yashiradi, dastur esa ishlashda davom etadi: bo‘sh joyni ko‘rish uchun sichqonchani belgi ustiga olib boring, oynani ochish uchun bosing. Chiqish: belgini o‘ng tugma bilan bosing → “Chiqish”. Yopish tugmasi dasturni yopishini istasangiz, “Yopish tugmasi bildirishnomalar maydoniga yig‘adi” belgisini olib tashlang.

Butun diskni ham, alohida bitta papkani ham skanerlash mumkin.

## Xavfsizlik

- Sizning tasdig‘ingizsiz hech narsa o‘chirilmaydi, to‘liq ro‘yxatni esa har doim avval ko‘rasiz.
- Ilova Windows fayllarini, o‘rnatilgan dasturlarni, butun foydalanuvchi papkangizni va kirish kalitlarini o‘chirishdan yoki ko‘chirishdan bosh tortadi.
- Biror disk uchun Savat o‘chirilgan bo‘lsa, ilova fayllarni qaytarib olish mumkinligini va’da qilmasdan, buni aytadi.
- Keshlarda faqat ichidagilari o‘chiriladi. Ishlatilayotgan fayllar va bir kundan yangi vaqtinchalik fayllar saqlab qolinadi.
- Ko‘chirishda asl nusxa faqat har bir fayl nusxalanib, bayt-baytga solishtirilgandan keyingina o‘chiriladi. Biror narsa xato ketsa, hammasi avvalgi joyiga qaytadi.
- Ilova internetga faqat “Yangilanishlarni tekshirish” tugmasi bosilganda yoki avtomatik tekshirish yoqilgan bo‘lsa (odatda o‘chirilgan) kuniga bir marta va faqat GitHub’ga ulanadi. Har bir yangilanish o‘rnatishdan oldin raqamli imzo orqali tekshiriladi. Sozlamalar, skanerlash tarixi va ko‘chirish jurnali `%USERPROFILE%\.disklens` papkasida saqlanadi.

Maslahatlar taniqli papkalarning o‘rnatilgan ro‘yxatidan olinadi. Biror narsani o‘chirishdan oldin izohni o‘qing: qaror sizniki.

## Manba koddan ishga tushirish

Python 3.12 yoki undan yangisi kerak, boshqa kutubxonalar kerak emas. `app.pyw` ni ishga tushiring.

- Testlar: `python -m unittest`
- Ilova va o‘rnatuvchi: `powershell -File build.ps1` (PyInstaller va Inno Setup 6 kerak)

| Fayl | Ichida nima bor |
|---|---|
| `app.pyw` | oyna |
| `core.py` | skanerlash, reja, tarix, xotira |
| `rules.py` | taniqli papkalar ro‘yxati: ular nima va ular bilan nima qilish kerak |
| `remove.py` | o‘chirish, xatolardan himoya bilan |
| `relocate.py` | papkalarni boshqa diskka ko‘chirish |
| `tray.py` | soat yonidagi belgi, ikkinchi nusxadan himoya |
| `i18n.py`, `lang/` | tillar |

Muallif: Fazilbek (Fazilbek-dev).
