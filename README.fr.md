[English](README.md) · [Русский](README.ru.md) · [Español](README.es.md) · [Português](README.pt.md) · **Français** · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [Українська](README.uk.md) · [O‘zbekcha](README.uz.md) · [简体中文](README.zh.md) · [日本語](README.ja.md)

# DiskLens

Montre ce qui remplit votre disque, explique en termes simples de quoi il s'agit et vous aide à libérer de l'espace. Pour Windows 10/11 (x64), en 11 langues.

![DiskLens](docs/screenshot.en.png)

## Installation

1. Téléchargez `DiskLens-Setup-<version>.exe` depuis la page [Releases](https://github.com/Fazilbek-dev/DiskLens/releases/latest) et lancez-le.
2. Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur « Informations complémentaires », puis sur « Exécuter quand même ». Cela vient du fait que le programme d'installation n'a pas de signature numérique.

Les droits d'administrateur ne sont pas nécessaires. Pour désinstaller l'application : Paramètres de Windows → « Applications » → « DiskLens ».

## Ce qu'elle sait faire

- **Ce qui prend de la place** : une liste claire au lieu d'un labyrinthe de dossiers : de quoi il s'agit et si cela peut être supprimé.
- **Libérer de l'espace** : un plan qui calcule l'espace que vous allez récupérer. Les caches sûrs peuvent être nettoyés d'un coup.
- **Déplacer** : déplace un dossier vers un autre lecteur et laisse un lien à sa place, pour que les programmes continuent de fonctionner. Un bouton le remet en place.
- **Nouveautés** et **Historique** : les nouveaux fichiers des 7 et 30 derniers jours, et ce qui a grossi entre deux analyses.
- **Dossiers**, **Gros fichiers** et **Mémoire (RAM)**.
- **Icône près de l’horloge** — le bouton de fermeture y masque la fenêtre et le programme continue de fonctionner : survolez l’icône pour voir l’espace libre, cliquez pour ouvrir la fenêtre. Pour quitter : clic droit sur l’icône → « Quitter ». Si vous préférez que le bouton ferme le programme, décochez « Réduire dans la zone de notification à la fermeture ».

Vous pouvez analyser un lecteur entier ou un seul dossier.

## Sécurité

- Rien n'est supprimé sans votre confirmation, et vous voyez toujours la liste complète au préalable.
- L'application refuse de supprimer ou de déplacer les fichiers de Windows, les programmes installés, tout votre dossier utilisateur et les clés de connexion.
- Si la Corbeille est désactivée pour un lecteur, l'application le signale au lieu de promettre que les fichiers pourront être restaurés.
- Pour les caches, seul le contenu est supprimé. Les fichiers en cours d'utilisation et les fichiers temporaires de moins d'un jour sont conservés.
- Lors d'un déplacement, l'original n'est supprimé qu'une fois tous les fichiers copiés et comparés octet par octet. Si quelque chose se passe mal, tout revient où c'était.
- L'application ne se connecte à Internet que lorsque vous cliquez sur « Rechercher les mises à jour », ou une fois par jour si vous activez la recherche automatique (désactivée par défaut), et uniquement à GitHub. Chaque mise à jour est vérifiée par une signature numérique avant d'être installée. Les paramètres, l'historique des analyses et le journal des déplacements sont stockés dans `%USERPROFILE%\.disklens`.

Les indications proviennent d'une liste intégrée de dossiers connus. Lisez l'explication avant de supprimer quoi que ce soit : c'est vous qui décidez.

## Lancer depuis les sources

Il faut Python 3.12 ou plus récent, sans autre bibliothèque. Lancez `app.pyw`.

- Tests : `python -m unittest`
- Application et programme d'installation : `powershell -File build.ps1` (nécessite PyInstaller et Inno Setup 6)

| Fichier | Contenu |
|---|---|
| `app.pyw` | la fenêtre |
| `core.py` | analyse, plan, historique, mémoire |
| `rules.py` | la liste des dossiers connus : ce qu'ils sont et quoi en faire |
| `remove.py` | suppression, avec protection contre les erreurs |
| `relocate.py` | déplacement de dossiers vers un autre lecteur |
| `tray.py` | l’icône près de l’horloge, une seule instance |
| `i18n.py`, `lang/` | langues |

Auteur : Fazilbek (Fazilbek-dev).
