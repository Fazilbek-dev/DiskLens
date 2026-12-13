"""Обновление программы. Единственное место, где DiskLens выходит в сеть: только https, только GitHub,
по нажатию кнопки или раз в сутки, если включена автоматическая проверка. Ставится лишь то, что подписано ключом выпусков."""
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request
from collections import namedtuple
from urllib.parse import urlsplit

import ed25519
from update_key import PUBLIC_KEY

# Без API GitHub: оно ограничивает число запросов с одного адреса, а файлы выпуска нет
RELEASES = "https://github.com/Fazilbek-dev/DiskLens/releases"
SWITCHES = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/UPDATE"]
TIMEOUT, CHUNK = 30, 64 * 1024
SMALL, MAX_SETUP = 64 * 1024, 300 * 2 ** 20
VERSION_RE = re.compile(r"[0-9]+(\.[0-9]+){1,3}")
NET_ERRORS = (urllib.error.URLError, http.client.HTTPException, OSError, UnicodeError)

Manifest = namedtuple("Manifest", "version file sha256 size")
Update = namedtuple("Update", "version notes manifest url")


class NetworkError(Exception):
    """Нет связи или сервер ответил не то."""


class IntegrityError(Exception):
    """Подпись, формат или контрольная сумма не сошлись."""


class Cancelled(Exception):
    pass


DAY = 86400


def due(enabled, last, now):
    """Пора ли проверять самой. Часы перевели назад (last в будущем) - тоже пора, иначе проверка застрянет."""
    if not isinstance(last, (int, float)) or isinstance(last, bool):
        last = 0
    return enabled is True and not 0 <= now - last < DAY


# ---------- манифест ----------

def parse_version(text):
    if not isinstance(text, str) or not VERSION_RE.fullmatch(text):
        raise IntegrityError(f"Bad version: {text!r}")
    parts = tuple(int(x) for x in text.split("."))
    return parts + (0,) * (4 - len(parts))


def _fields(data):
    try:
        fields = json.loads(data.decode("utf-8"))
    except ValueError as e:
        raise IntegrityError("Broken manifest") from e
    if not isinstance(fields, dict) or set(fields) != set(Manifest._fields):
        raise IntegrityError("Bad manifest fields")
    parse_version(fields["version"])
    return fields


def verify_manifest(data, signature, public=PUBLIC_KEY):
    """Сначала подпись, потом содержимое."""
    if not ed25519.verify(public, data, signature):
        raise IntegrityError("Bad signature")
    m = Manifest(**_fields(data))
    if m.file != f"DiskLens-Setup-{m.version}.exe":
        raise IntegrityError("Bad file name")
    if not isinstance(m.sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", m.sha256):
        raise IntegrityError("Bad checksum")
    if type(m.size) is not int or not 1 <= m.size <= MAX_SETUP:
        raise IntegrityError("Bad size")
    return m


# ---------- сеть ----------

def check_url(url):
    """Пропускает только https-адреса GitHub, в том числе после перенаправления."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname or "", parts.port
    except ValueError as e:
        raise NetworkError(f"Bad URL: {url!r}") from e
    good_host = host == "github.com" or (host.endswith(".githubusercontent.com") and ".." not in host)
    if parts.scheme != "https" or port not in (None, 443) or not good_host or any(c in parts.netloc for c in "@\\%"):
        raise NetworkError(f"URL not allowed: {url!r}")


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Http:
    def __init__(self):
        self.opener = urllib.request.build_opener(
            _Redirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))

    def read(self, url, limit, progress=None):
        """Куски ответа. Нет файла - FileNotFoundError, больше limit - IntegrityError."""
        check_url(url)
        try:
            with self.opener.open(urllib.request.Request(url, headers={"User-Agent": "DiskLens-updater"}),
                                  timeout=TIMEOUT) as resp:
                expected, done = int(resp.headers.get("Content-Length") or 0), 0
                while block := resp.read(CHUNK):
                    done += len(block)
                    if done > limit:
                        raise IntegrityError("Response is too large")
                    yield block
                if expected and done != expected:
                    raise NetworkError("Connection closed too early")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise FileNotFoundError(url) from e
            raise NetworkError(f"Server responded {e.code}") from e
        except NET_ERRORS as e:
            raise NetworkError(str(e)) from e


def _get(http_, url, limit=SMALL):
    return b"".join(http_.read(url, limit))


def _notes(http_, base, language):
    """Что нового - только для показа. Не вышло - просто пусто."""
    for code in dict.fromkeys((language, "en")):
        try:
            return _get(http_, f"{base}/release-notes.{code}.md").decode("utf-8", "replace")
        except FileNotFoundError:
            continue
        except (NetworkError, IntegrityError):
            break
    return ""


def check(current, language="en", http_=None, public=PUBLIC_KEY):
    """Проверенное обновление или None, если новее ничего нет."""
    http_ = http_ or Http()
    try:
        data = _get(http_, RELEASES + "/latest/download/update.json")
    except FileNotFoundError:
        return None
    # До проверки подписи версия нужна только чтобы решить, качать ли дальше
    version = _fields(data)["version"]
    if parse_version(version) <= parse_version(current):
        return None
    base = f"{RELEASES}/download/v{version}"
    try:
        signature = _get(http_, base + "/update.json.sig", 1024)
    except FileNotFoundError as e:
        raise IntegrityError("No signature") from e
    m = verify_manifest(data, signature, public)
    return Update(m.version, _notes(http_, base, language), m, f"{base}/{m.file}")


def download(update, folder, progress=lambda done, total: None, cancelled=lambda: False, http_=None):
    """Качает установщик и сверяет размер и SHA-256. Возвращает путь к нему."""
    http_ = http_ or Http()
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    path, part = os.path.join(folder, update.manifest.file), os.path.join(folder, "download.part")
    digest, done = hashlib.sha256(), 0
    try:
        with open(part, "wb") as f:
            for block in http_.read(update.url, update.manifest.size):
                if cancelled():
                    raise Cancelled()
                f.write(block)
                digest.update(block)
                done += len(block)
                progress(done, update.manifest.size)
        if done != update.manifest.size or digest.hexdigest() != update.manifest.sha256:
            raise IntegrityError("Checksum mismatch")
        os.replace(part, path)
    except FileNotFoundError as e:
        raise NetworkError("Installer not found") from e
    finally:
        if os.path.exists(part):
            os.remove(part)
    return path


def launch(path):
    """Запускает установщик отдельно: он дождётся закрытия программы, обновит её и откроет снова."""
    # Иначе новая программа унаследует служебные переменные PyInstaller от старой
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([path, *SWITCHES], env=env, close_fds=True, cwd=os.path.dirname(path),
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
