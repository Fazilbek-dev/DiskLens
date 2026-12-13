[English](README.md) · [Русский](README.ru.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [Українська](README.uk.md) · [O‘zbekcha](README.uz.md) · **简体中文** · [日本語](README.ja.md)

# DiskLens

显示是什么占满了你的磁盘，用通俗的语言解释它是什么，并帮助你释放空间。适用于 Windows 10/11（x64），支持 11 种语言。

![DiskLens](docs/screenshot.en.png)

## 安装

1. 从 [Releases](https://github.com/Fazilbek-dev/DiskLens/releases/latest) 页面下载 `DiskLens-Setup-<version>.exe` 并运行。
2. 如果 Windows 提示“Windows 已保护你的电脑”，请点击“更多信息”，然后点击“仍要运行”。出现这种情况是因为安装程序没有数字签名。

无需管理员权限。卸载本应用：Windows 设置 → “应用” → “DiskLens”。

## 功能

- **空间占用** — 用清晰的列表取代迷宫般的文件夹：每一项是什么，以及能否删除。
- **释放空间** — 一份会计算你能收回多少空间的计划。安全的缓存可以一次性清理。
- **迁移** — 把文件夹迁移到其他驱动器，并在原位置留下一个链接，因此程序仍能正常工作。一个按钮即可迁回。
- **新增内容**和**历史记录** — 最近 7 天和 30 天的新文件，以及两次扫描之间增长了什么。
- **文件夹**、**大文件**和**内存（RAM）**。

你可以扫描整个驱动器，也可以只扫描一个文件夹。

## 安全

- 未经你确认，不会删除任何内容，而且你总会先看到完整的列表。
- 本应用拒绝删除或迁移 Windows 文件、已安装的程序、你的整个用户文件夹以及登录密钥。
- 如果某个驱动器的回收站已关闭，本应用会如实告知，而不是承诺文件可以恢复。
- 对于缓存，只会删除其中的内容。正在使用的文件以及不足一天的临时文件会被保留。
- 迁移时，只有在每个文件都已复制并逐字节比对之后，才会删除原文件。如果出现任何问题，一切都会恢复原状。
- 只有在你点击“检查更新”时，或开启自动检查（默认关闭）后每天一次，本应用才会连接互联网，并且只连接 GitHub。每个更新在安装前都会通过数字签名验证。设置、扫描历史和迁移日志保存在 `%USERPROFILE%\.disklens` 中。

提示来自内置的常见文件夹列表。删除任何内容之前请先阅读说明：由你来决定。

## 从源代码运行

你需要 Python 3.12 或更高版本，不需要其他库。运行 `app.pyw`。

- 测试：`python -m unittest`
- 应用和安装程序：`powershell -File build.ps1`（需要 PyInstaller 和 Inno Setup 6）

| 文件 | 内容 |
|---|---|
| `app.pyw` | 窗口 |
| `core.py` | 扫描、计划、历史记录、内存 |
| `rules.py` | 已知文件夹列表：它们是什么，以及该如何处理 |
| `remove.py` | 删除，并带有防误操作保护 |
| `relocate.py` | 把文件夹迁移到其他驱动器 |
| `i18n.py`、`lang/` | 语言 |

作者：Fazilbek（Fazilbek-dev）。
