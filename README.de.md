[English](README.md) · [Русский](README.ru.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · **Deutsch** · [Türkçe](README.tr.md) · [Українська](README.uk.md) · [O‘zbekcha](README.uz.md) · [简体中文](README.zh.md) · [日本語](README.ja.md)

# DiskLens

Zeigt, was Ihr Laufwerk füllt, erklärt in einfachen Worten, worum es sich handelt, und hilft Ihnen, Platz freizugeben. Für Windows 10/11 (x64), in 11 Sprachen.

![DiskLens](docs/screenshot.en.png)

## Installation

1. Laden Sie `DiskLens-Setup-<version>.exe` von der Seite [Releases](https://github.com/Fazilbek-dev/DiskLens/releases/latest) herunter und führen Sie sie aus.
2. Wenn Windows „Der Computer wurde durch Windows geschützt“ meldet, klicken Sie auf „Weitere Informationen“ und dann auf „Trotzdem ausführen“. Das passiert, weil das Installationsprogramm keine digitale Signatur hat.

Administratorrechte sind nicht nötig. So entfernen Sie die App: Windows-Einstellungen → „Apps“ → „DiskLens“.

## Was die App kann

- **Was belegt Platz** — eine übersichtliche Liste statt eines Ordner-Labyrinths: was jeder Eintrag ist und ob er gelöscht werden darf.
- **Platz freigeben** — ein Plan, der berechnet, wie viel Platz Sie zurückbekommen. Unbedenkliche Caches lassen sich in einem Zug bereinigen.
- **Verschieben** — verschiebt einen Ordner auf ein anderes Laufwerk und lässt an seiner Stelle einen Verweis zurück, sodass Programme weiterarbeiten. Ein Klick verschiebt ihn zurück.
- **Was ist neu** und **Verlauf** — neue Dateien der letzten 7 und 30 Tage und was zwischen Scans gewachsen ist.
- **Ordner**, **Große Dateien** und **Arbeitsspeicher (RAM)**.
- **Symbol neben der Uhr** — beim Schließen verschwindet das Fenster dorthin, und das Programm läuft weiter: Zeigen Sie mit der Maus darauf, um den freien Speicherplatz zu sehen, und klicken Sie, um das Fenster zu öffnen. Beenden: Rechtsklick auf das Symbol → „Beenden“. Soll das Programm beim Schließen beendet werden, deaktivieren Sie „Beim Schließen in den Infobereich minimieren“.

Sie können ein ganzes Laufwerk oder nur einen einzelnen Ordner scannen.

## Sicherheit

- Ohne Ihre Bestätigung wird nichts gelöscht, und Sie sehen vorher immer die vollständige Liste.
- Die App weigert sich, Windows-Dateien, installierte Programme, Ihren gesamten Benutzerordner und Anmeldeschlüssel zu löschen oder zu verschieben.
- Ist der Papierkorb für ein Laufwerk ausgeschaltet, sagt die App das, statt zu versprechen, dass sich Dateien wiederherstellen lassen.
- Bei Caches wird nur der Inhalt gelöscht. Dateien in Benutzung und temporäre Dateien, die weniger als einen Tag alt sind, bleiben erhalten.
- Beim Verschieben wird das Original erst gelöscht, nachdem jede Datei kopiert und Byte für Byte verglichen wurde. Geht etwas schief, kehrt alles an seinen Platz zurück.
- Die App verbindet sich nur dann mit dem Internet, wenn Sie auf „Nach Updates suchen“ klicken oder einmal täglich, falls Sie die automatische Suche einschalten (standardmäßig aus), und nur mit GitHub. Jedes Update wird vor der Installation anhand einer digitalen Signatur geprüft. Einstellungen, Scan-Verlauf und das Verschiebeprotokoll werden in `%USERPROFILE%\.disklens` gespeichert.

Die Hinweise stammen aus einer eingebauten Liste bekannter Ordner. Lesen Sie die Erklärung, bevor Sie etwas löschen: Sie entscheiden.

## Ausführen aus dem Quellcode

Sie brauchen Python 3.12 oder neuer, sonst keine Bibliotheken. Starten Sie `app.pyw`.

- Tests: `python -m unittest`
- App und Installationsprogramm: `powershell -File build.ps1` (benötigt PyInstaller und Inno Setup 6)

| Datei | Was drin ist |
|---|---|
| `app.pyw` | das Fenster |
| `core.py` | Scannen, Plan, Verlauf, Arbeitsspeicher |
| `rules.py` | die Liste bekannter Ordner: was sie sind und was man damit tun sollte |
| `remove.py` | Löschen, mit Schutz vor Fehlern |
| `relocate.py` | Verschieben von Ordnern auf ein anderes Laufwerk |
| `tray.py` | das Symbol neben der Uhr, nur eine laufende Instanz |
| `i18n.py`, `lang/` | Sprachen |

Autor: Fazilbek (Fazilbek-dev).
