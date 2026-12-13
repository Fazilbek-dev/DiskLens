"""Справочник: что это за папка/файл и что с ним можно делать.

Шаблон: "/users/*/downloads" - путь от корня диска, "node_modules" - в любом месте.
verdict: safe   - можно чистить, программы создадут заново
         careful - можно уменьшить, но осторожно: через программу или её настройки
         yours  - ваши данные, решать вам
         system - вручную не удалять
split=True: внутри ищем известные папки и показываем их отдельными строками.
"""
from collections import defaultdict, namedtuple

Rule = namedtuple("Rule", "pattern title verdict text split")

VERDICTS = {
    "safe": "Можно чистить",
    "careful": "Осторожно",
    "yours": "Решать вам",
    "system": "Не удалять вручную",
    "unknown": "Неизвестно",
}

LOCAL = "/users/*/appdata/local/"
ROAM = "/users/*/appdata/roaming/"
CACHE = "Кэш: создаётся заново автоматически. Закройте программу и удалите содержимое папки."


def R(pattern, title, verdict, text, split=False):
    return Rule(pattern, title, verdict, text, split)


RULES = [
    # --- Windows ---
    R("/windows", "Windows (остальные файлы системы)", "system",
      "Сама операционная система. Вручную ничего не удалять.", True),
    R("/windows/winsxs", "Хранилище компонентов Windows (WinSxS)", "system",
      "Нужно для обновлений. Уменьшить можно только штатно: Параметры → Система → Память → "
      "Временные файлы → «Очистка обновлений Windows»."),
    R("/windows/installer", "Установщики программ Windows", "system",
      "Нужны для обновления и удаления программ. Удаление вручную ломает деинсталляцию."),
    R("/windows/temp", "Временные файлы Windows", "safe",
      "Чистится через Параметры → Система → Память → Временные файлы."),
    R("/windows/softwaredistribution", "Загрузки Центра обновления Windows", "careful",
      "Скачанные обновления. Чистить через Параметры → Система → Память → Временные файлы."),
    R("/windows/memory.dmp", "Дамп памяти после синего экрана", "safe",
      "Нужен только для разбора сбоя. Если сбой не расследуете, можно удалить."),
    R("/windows/livekernelreports", "Отчёты о сбоях ядра Windows", "safe",
      "Нужны только для разбора сбоев."),
    R("/windows.old", "Предыдущая версия Windows", "careful",
      "Позволяет откатить обновление. Удалять через Параметры → Система → Память → Временные файлы. "
      "После этого откат невозможен."),
    R("/$windows.~bt", "Файлы обновления Windows", "careful",
      "Удалять через Параметры → Система → Память → Временные файлы."),
    R("/$recycle.bin", "Корзина", "safe",
      "Удалённые файлы продолжают занимать место, пока корзина не очищена. Проверьте содержимое и очистите её."),
    R("/system volume information", "Точки восстановления и служебные данные", "careful",
      "Размер точек восстановления настраивается: Свойства системы → Защита системы → Настроить."),
    R("/hiberfil.sys", "Файл гибернации", "careful",
      "Содержимое ОЗУ при гибернации и быстром запуске. Если они не нужны: команда «powercfg /h off» "
      "в терминале от администратора, файл исчезнет сам."),
    R("/pagefile.sys", "Файл подкачки", "system",
      "Запас для оперативной памяти. Размер меняется в параметрах быстродействия Windows, "
      "файл вручную не удаляется."),
    R("/swapfile.sys", "Файл подкачки приложений", "system", "Управляется Windows."),
    R("/recovery", "Среда восстановления Windows", "system", "Нужна для восстановления системы."),
    R("/programdata/package cache", "Кэш установщиков программ", "system",
      "Нужен для восстановления и удаления программ (Visual Studio, .NET и других)."),
    R("/programdata/microsoft/windows/wer", "Отчёты об ошибках Windows", "safe", "Нужны только для диагностики."),
    R("/programdata/nvidia corporation/downloader", "Скачанные драйверы NVIDIA", "safe",
      "Старые установщики драйверов. Можно удалить."),
    R("/programdata/nvidia/ngx", "Модели NVIDIA DLSS", "careful",
      "Файлы DLSS, которые скачивает драйвер. Старые версии накапливаются, нужные драйвер скачает снова."),
    R("/nvidia", "Распакованные драйверы NVIDIA", "safe", "Остатки установки драйверов. Можно удалить."),
    R("/amd", "Распакованные драйверы AMD", "safe", "Остатки установки драйверов. Можно удалить."),

    # --- Временное и кэши ---
    R(LOCAL + "temp", "Временные файлы программ", "safe",
      "Закройте программы и удалите содержимое папки. Занятые файлы Windows удалить не даст, их пропустите."),
    R(LOCAL + "crashdumps", "Дампы упавших программ", "safe", "Нужны только для разбора сбоев."),
    R(LOCAL + "d3dscache", "Кэш шейдеров DirectX", "safe", CACHE),
    R(LOCAL + "nvidia/dxcache", "Кэш шейдеров NVIDIA", "safe",
      "Создаётся заново. Первый запуск игр после очистки может подтормаживать."),
    R(LOCAL + "nvidia/glcache", "Кэш шейдеров NVIDIA", "safe", CACHE),
    R("/users/*/appdata/locallow/nvidia", "Кэш шейдеров NVIDIA", "safe", CACHE),
    R(LOCAL + "microsoft/windows/inetcache", "Кэш интернета Windows", "safe", CACHE),
    R(LOCAL + "microsoft/windows/explorer", "Кэш миниатюр", "safe", CACHE),
    R("code cache", "Кэш браузера или приложения", "safe", CACHE),
    R("cache_data", "Кэш браузера или приложения", "safe", CACHE),
    R("cachestorage", "Офлайн-кэш сайтов", "safe",
      "Чистится в настройках браузера: «Очистить данные» → «Кэш». Некоторые сайты загрузятся заново."),
    R("gpucache", "Кэш графики приложения", "safe", CACHE),

    # --- Разработка ---
    R(".git", "История Git", "careful", "Вся история проекта. Не удаляйте; немного сжать можно командой «git gc»."),
    R("/users/*/.codex", "Codex: программа и настройки", "careful", "Настройки, плагины и база истории Codex.", True),
    R("/users/*/.codex/sessions", "Codex: история сессий", "careful",
      "Полные записи диалогов, разложены по папкам год\\месяц\\день. Старые месяцы можно удалить, "
      "но вернуться к тем диалогам уже не получится. Перед этим закройте Codex."),
    R("/users/*/.codex/generated_images", "Codex: созданные картинки", "yours",
      "Картинки, которые сделал Codex. Нужные сохраните или перенесите на другой диск."),
    R(LOCAL + "npm-cache", "Кэш npm", "safe", "Очистка: «npm cache clean --force»."),
    R(ROAM + "npm-cache", "Кэш npm", "safe", "Очистка: «npm cache clean --force»."),
    R(LOCAL + "yarn/cache", "Кэш Yarn", "safe", "Очистка: «yarn cache clean»."),
    R(LOCAL + "pnpm", "Хранилище pnpm", "careful", "Очистка неиспользуемого: «pnpm store prune»."),
    R(".pnpm-store", "Хранилище pnpm", "careful", "Очистка неиспользуемого: «pnpm store prune»."),
    R(LOCAL + "pip/cache", "Кэш pip (Python)", "safe", "Очистка: «pip cache purge»."),
    R(LOCAL + "uv/cache", "Кэш uv (Python)", "safe", "Очистка: «uv cache clean»."),
    R("/users/*/.cache", "Кэши программ и моделей ИИ", "careful",
      "Часто здесь лежат скачанные модели (huggingface, whisper). Понадобятся - придётся скачивать снова.", True),
    R("/users/*/.cache/huggingface", "Модели Hugging Face", "careful",
      "Скачанные модели ИИ. При удалении понадобится скачать их снова."),
    R("/users/*/.ollama", "Модели Ollama", "careful", "Список: «ollama list», удаление: «ollama rm имя»."),
    R("/users/*/.gradle/caches", "Кэш Gradle (Android/Java)", "safe", "Создаётся заново при следующей сборке."),
    R("/users/*/.m2/repository", "Кэш Maven (Java)", "safe", "Скачивается заново при следующей сборке."),
    R("/users/*/.nuget/packages", "Пакеты NuGet (.NET)", "safe", "Очистка: «dotnet nuget locals all --clear»."),
    R("/users/*/.cargo", "Rust: пакеты и программы", "careful", "Кэш пакетов лежит в подпапке registry."),
    R("/users/*/.rustup", "Компиляторы Rust", "careful", "Удаление: «rustup toolchain uninstall»."),
    R("/users/*/.android", "Эмуляторы Android", "careful", "Удалять через Android Studio → Device Manager."),
    R(LOCAL + "android", "Android SDK", "careful", "Лишние версии удалять через Android Studio → SDK Manager."),
    R(LOCAL + "docker", "Docker: образы и контейнеры", "careful",
      "Очистка: «docker system prune». Она удалит остановленные контейнеры."),
    R("/users/*/.vscode", "Расширения VS Code", "careful", "Лишние расширения удалять внутри VS Code."),
    R("/users/*/.claude", "Claude Code: программа и настройки", "careful", "Плагины и настройки.", True),
    R("/users/*/.claude/projects", "Claude Code: история сессий", "careful",
      "Записи диалогов по проектам. Срок хранения задаёт cleanupPeriodDays в файле .claude\\settings.json "
      "(обычно 30 дней): меньше дней - меньше места, но старые диалоги нельзя будет продолжить."),
    R(LOCAL + "ms-playwright", "Браузеры Playwright", "safe", "Вернуть можно: «npx playwright install»."),
    R(LOCAL + "puppeteer", "Браузеры Puppeteer", "safe", "Скачиваются заново при необходимости."),
    R(LOCAL + "unity/cache", "Кэш пакетов Unity", "safe", "Закройте Unity и удалите содержимое. Пакеты скачаются снова."),
    R("deriveddatacache", "Кэш Unreal Engine", "safe", "Создаётся заново, но первый запуск проекта будет долгим."),
    R("unity/hub/editor/*", "Редактор Unity {name}", "yours", "Лишние версии удалять через Unity Hub → Installs."),
    R("unity/editor/*", "Редактор Unity {name}", "yours", "Лишние версии удалять через Unity Hub → Installs."),

    # --- Игры ---
    R("steamapps/common/*", "Игра Steam: {name}", "yours", "Удалять через Steam: игра → Управление → Удалить."),
    R("steamapps/workshop", "Моды и обои Steam Workshop", "yours",
      "Сюда попадают и обои Wallpaper Engine. Отпишитесь от ненужных в Мастерской Steam."),
    R("steamapps/shadercache", "Кэш шейдеров Steam", "safe", CACHE),
    R("steamapps/downloading", "Незавершённые загрузки Steam", "careful", "Отмените загрузку в Steam."),
    R("epic games/*", "Epic Games: {name}", "yours", "Удалять через Epic Games Launcher."),
    R("riot games/*", "Riot Games: {name}", "yours", "Удалять через «Установленные приложения»."),
    R("/xboxgames/*", "Игра Xbox: {name}", "yours", "Удалять через приложение Xbox."),
    R(".minecraft", "Minecraft", "yours", "Миры лежат в подпапке saves, не удалите их случайно."),

    R(LOCAL + "larian studios/baldur's gate 3/playerprofiles", "Baldur's Gate 3: сохранения", "yours",
      "Ваши сохранения. Старые удаляйте в самой игре: Загрузить игру → выбрать прохождение → удалить."),
    R(LOCAL + "larian studios/baldur's gate 3/mods", "Baldur's Gate 3: моды", "yours",
      "Если игра уже удалена, моды не нужны. Иначе удаляйте ненужные через менеджер модов."),
    R(LOCAL + "larian studios/baldur's gate 3/levelcache", "Baldur's Gate 3: кэш уровней", "safe", CACHE),
    R(LOCAL + "roblox/rbx-storage", "Roblox: кэш", "safe", CACHE),
    R(LOCAL + "roblox/downloads", "Roblox: скачанные установщики", "safe", CACHE),
    R(ROAM + "vintagestorydata/saves", "Vintage Story: миры", "yours",
      "Ваши миры. Ненужный удаляйте в игре или перенесите файл на другой диск."),

    # --- Приложения ---
    R("/programdata/nvidia corporation/nvidia app/updateframework/ota-artifacts", "Скачанные обновления NVIDIA", "safe",
      "Установщики драйверов, которые уже установлены. Удалите содержимое, Проводник попросит права администратора."),
    R("/programdata/nvidia/ngx/models/nvbcast", "Модели NVIDIA Broadcast", "careful",
      "Шумоподавление и фон для камеры. Если NVIDIA Broadcast не нужен, удалите программу в Параметрах."),
    R("/programdata/microsoft/visualstudio/packages", "Кэш установщика Visual Studio", "careful",
      "Вручную не удалять. Откройте Visual Studio Installer → Изменить и снимите лишние компоненты."),
    R(LOCAL + "capcut/user data/cache", "CapCut: кэш", "safe",
      "Закройте CapCut и удалите содержимое. Черновики лежат в другой папке (Projects)."),
    R(ROAM + "unityhub/templates", "Шаблоны Unity Hub", "safe", "Понадобятся - Unity Hub скачает снова."),
    R("/users/*/.cache/puppeteer", "Браузеры Puppeteer", "safe", "Скачиваются заново при необходимости."),
    R(LOCAL + "google/chrome", "Google Chrome: профиль и кэш", "careful",
      "Кэш чистится в браузере: Ctrl+Shift+Delete. Всю папку не удаляйте: там пароли и закладки.", True),
    R(LOCAL + "microsoft/edge", "Microsoft Edge: профиль и кэш", "careful",
      "Кэш чистится в браузере: Ctrl+Shift+Delete.", True),
    R(LOCAL + "opera software", "Opera: кэш", "careful", "Кэш чистится в браузере: Ctrl+Shift+Delete.", True),
    R(ROAM + "opera software", "Opera: профиль", "careful",
      "Здесь пароли, вкладки и закладки. Чистите через сам браузер: Ctrl+Shift+Delete.", True),
    R(LOCAL + "mozilla", "Firefox: кэш", "careful", "Кэш чистится в браузере: Ctrl+Shift+Delete."),
    R(LOCAL + "yandex", "Яндекс Браузер", "careful", "Кэш чистится в браузере: Ctrl+Shift+Delete.", True),
    R(ROAM + "telegram desktop", "Telegram: программа и данные", "careful",
      "Папку tdata вручную не удаляйте: разлогинит.", True),
    R(ROAM + "telegram desktop/tdata/*/media_cache", "Telegram: кэш фото и видео", "safe",
      "В Telegram: Настройки → Данные и память → Управление памятью → Очистить кэш. Там же можно задать "
      "предельный размер. Всё останется в облаке."),
    R(ROAM + "discord", "Discord", "careful", "Кэш лежит в подпапке Cache.", True),
    R(LOCAL + "packages/*", "Данные приложения Windows: {name}", "careful",
      "Параметры → Приложения → нужное приложение → Дополнительные параметры → Сброс или удаление.", True),
    R(LOCAL + "microsoft/onedrive", "Программа OneDrive", "system", "Файлы самой программы OneDrive."),
    R(ROAM + "apple computer/mobilesync", "Резервные копии iPhone", "yours", "Удалять через iTunes."),
    R("/users/*/apple/mobilesync", "Резервные копии iPhone", "yours", "Удалять через приложение «Устройства Apple»."),
    R(LOCAL + "programs/*", "Программа «{name}»", "yours", "Удалять через Параметры → Приложения."),
    R(LOCAL + "*", "Данные программы «{name}»", "careful",
      "Здесь могут быть и кэш, и настройки. Чистите через саму программу.", True),
    R(ROAM + "*", "Настройки и данные «{name}»", "careful",
      "Здесь могут быть настройки и история. Чистите через саму программу.", True),
    R("/programdata/*", "Общие данные программы «{name}»", "careful",
      "Удаляйте вместе с программой через Параметры → Приложения.", True),
    R("/program files/windowsapps", "Приложения из Microsoft Store", "careful",
      "Удалять через Параметры → Приложения."),
    R("/program files/*", "Программа «{name}»", "yours", "Не нужна - удалите через Параметры → Приложения.", True),
    R("/program files (x86)/*", "Программа «{name}»", "yours",
      "Не нужна - удалите через Параметры → Приложения.", True),

    # --- Личное ---
    R("/users/*/downloads", "Загрузки", "yours", "Первое место для ручной уборки: старые установщики и архивы."),
    R("/users/*/desktop", "Рабочий стол", "yours", "Ваши файлы.", True),
    R("/users/*/documents", "Документы", "yours", "Ваши файлы, а также сохранения и записи программ.", True),
    R("/users/*/videos", "Видео", "yours", "Проверьте записи экрана и игр (OBS, Captures, NVIDIA)."),
    R("/users/*/pictures", "Изображения", "yours", "Ваши файлы."),
    R("/users/*/music", "Музыка", "yours", "Ваши файлы."),
    R("/users/*/onedrive", "OneDrive", "yours",
      "Файлы на этом ПК. Правый клик → «Освободить место» оставит их только в облаке.", True),
]

# Эти два правила зависят от соседних файлов, их применяет core.Result.finalize
NODE_MODULES = R("", "Библиотеки Node.js проекта", "safe",
                 "Если проект сейчас не нужен, удалите папку целиком. Вернуть можно командой «npm install».")


UNITY_LIBRARY = R("", "Кэш Unity-проекта «{project}»", "safe",
                  "Unity создаёт папку Library заново при открытии проекта (первый запуск будет долгим). "
                  "Закройте Unity и удалите её у проектов, с которыми сейчас не работаете.")


def texts():
    """Все тексты справочника, чтобы проверить переводы."""
    for r in RULES + [NODE_MODULES, UNITY_LIBRARY]:
        yield from (r.title, r.text)
    for title, _, text in FILE_EXT.values():
        yield from (title, text)
    for _, title, how in ACTIONS.values():
        yield from (title, how)
    yield from VERDICTS.values()
    yield from MOVES.values()
    yield MOVE_HOW


# Что предложить в плане, кроме безопасных кэшей: шаблон -> (сколько освободится, заголовок, как сделать)
# "all" - всё, "move" - всё, переносом на другой диск, "old" - только то, что не менялось 30 дней
# (когда другого диска нет), число - сколько ГБ оставить
MOVE_HOW = ("Нажмите «Перенести на другой диск» внизу. Ничего не теряется: на старом месте останется ссылка, "
            "и программа продолжит работать как раньше. Перед переносом её надо закрыть.")
MOVES = {
    "/users/*/.codex/sessions": "Codex: перенести историю на другой диск",
    "/users/*/.claude/projects": "Claude Code: перенести историю на другой диск",
    "/users/*/.codex/generated_images": "Codex: перенести картинки на другой диск",
    "/users/*/.cache/huggingface": "Hugging Face: перенести модели на другой диск",
}
ACTIONS = {
    "/hiberfil.sys": ("all", "Отключить гибернацию",
        "В терминале от администратора: powercfg /h off. Исчезнут гибернация и быстрый запуск, обычный сон останется. "
        "Вернуть: powercfg /h on."),
    "/pagefile.sys": (4, "Уменьшить файл подкачки",
        "Win+R → sysdm.cpl → Дополнительно → Быстродействие → Параметры → Дополнительно → Виртуальная память. Задайте "
        "размер 4096-8192 МБ, нужен перезапуск. Совсем не отключайте: тяжёлые игры и Unity могут вылетать."),
    "/users/*/.codex/sessions": ("old", "Codex: удалить сессии старше 30 дней",
        "Закройте Codex и удалите папки старых месяцев внутри sessions. Те диалоги вернуть нельзя."),
    "/users/*/.claude/projects": ("old", "Claude Code: удалить сессии старше 30 дней",
        "Уменьшите cleanupPeriodDays в .claude\\settings.json или удалите папки ненужных проектов. Диалоги вернуть нельзя."),
    "/windows.old": ("all", "Удалить предыдущую версию Windows",
        "Параметры → Система → Память → Временные файлы. Откатить обновление после этого нельзя."),
}

SYSTEM_FILES = ("pagefile.sys", "hiberfil.sys", "swapfile.sys")


def is_program_area(segs):
    return segs[0] in ("windows", "program files", "program files (x86)", "programdata") or \
        (len(segs) >= 3 and segs[0] == "users" and segs[2] == "appdata")


# Файлы по расширению
FILE_EXT = {
    ".vhdx": ("Виртуальный диск (WSL, Docker, Hyper-V)", "careful",
              "Внутри данные Linux или контейнеров. Не удалять: сначала очистите внутри, затем сожмите диск."),
    ".vdi": ("Виртуальный диск VirtualBox", "careful", "Удалять через VirtualBox."),
    ".vmdk": ("Виртуальный диск VMware", "careful", "Удалять через программу виртуализации."),
    ".iso": ("Образ диска", "yours", "Если уже установлено, образ обычно больше не нужен."),
    ".zip": ("Архив", "yours", "Если уже распакован, обычно не нужен."),
    ".rar": ("Архив", "yours", "Если уже распакован, обычно не нужен."),
    ".7z": ("Архив", "yours", "Если уже распакован, обычно не нужен."),
    ".mp4": ("Видео", "yours", "Ваш файл."),
    ".mkv": ("Видео", "yours", "Ваш файл."),
    ".mov": ("Видео", "yours", "Ваш файл."),
    ".dmp": ("Дамп памяти после сбоя", "safe", "Нужен только для разбора сбоя."),
    ".gguf": ("Модель ИИ", "careful", "Понадобится - придётся скачать снова."),
    ".safetensors": ("Модель ИИ", "careful", "Понадобится - придётся скачать снова."),
}

# Папки-«коробки»: сами по себе ничего не значат, всегда смотрим внутрь
CONTAINERS = [
    "/", "/users", "/users/*", "/users/*/appdata", LOCAL.rstrip("/"), ROAM.rstrip("/"),
    "/users/*/appdata/locallow", LOCAL + "programs", LOCAL + "packages", "/programdata",
    "/program files", "/program files (x86)", "steamapps", "steamapps/common", "steamlibrary",
]


def _split(pattern):
    return pattern.startswith("/"), tuple(p for p in pattern.split("/") if p)


def _fits(pat, anchored, segs):
    if len(pat) > len(segs) or (anchored and len(pat) != len(segs)):
        return False
    return all(a == "*" or a == b for a, b in zip(reversed(pat), reversed(segs)))


_exact, _wild = defaultdict(list), defaultdict(list)
for _r in RULES:
    _a, _p = _split(_r.pattern)
    if _p[-1] == "*":
        _wild[_p[-2]].append((_p, _a, _r))
    else:
        _exact[_p[-1]].append((_p, _a, _r))
_containers = [(_split(c)[1], _split(c)[0]) for c in CONTAINERS]
_container_names = {p[-1] if p else "" for p, _ in _containers}


def match(segs):
    """segs: путь от корня диска, в нижнем регистре. Точное имя важнее «*»."""
    if not segs:
        return None
    for pat, anchored, rule in _exact.get(segs[-1], ()):
        if _fits(pat, anchored, segs):
            return rule
    if len(segs) > 1:
        for pat, anchored, rule in _wild.get(segs[-2], ()):
            if _fits(pat, anchored, segs):
                return rule
    return None


def is_container(segs):
    if segs and segs[-1] not in _container_names and not (len(segs) == 2 and segs[0] == "users"):
        return False
    return any(_fits(p, a, segs) for p, a in _containers if p or not segs)


def match_file(segs):
    rule = match(segs)
    if rule:
        return rule
    dot = segs[-1].rfind(".")
    info = FILE_EXT.get(segs[-1][dot:]) if dot > 0 else None
    return Rule("", info[0], info[1], info[2], False) if info else None
