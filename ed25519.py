"""Подписи Ed25519 на чистом Python (только стандартная библиотека).

Эталонный алгоритм из RFC 8032 §6: https://www.rfc-editor.org/rfc/rfc8032
Скорость не важна: проверяется одна подпись на обновление.
Модуль проверяет подписи релизов в приложении, а утилита выпуска ими подписывает.
"""
import hashlib

_P = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _sha512(data: bytes) -> bytes:
    return hashlib.sha512(data).digest()


def _sha512_modq(data: bytes) -> int:
    return int.from_bytes(_sha512(data), "little") % _L


def _point_add(p, q):
    """Сложение точек в расширенных координатах (X, Y, Z, T)."""
    a = (p[1] - p[0]) * (q[1] - q[0]) % _P
    b = (p[1] + p[0]) * (q[1] + q[0]) % _P
    c = 2 * p[3] * q[3] * _D % _P
    d = 2 * p[2] * q[2] % _P
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _point_mul(s: int, p):
    q = (0, 1, 1, 0)  # нейтральный элемент
    while s > 0:
        if s & 1:
            q = _point_add(q, p)
        p = _point_add(p, p)
        s >>= 1
    return q


def _point_equal(p, q) -> bool:
    return ((p[0] * q[2] - q[0] * p[2]) % _P == 0
            and (p[1] * q[2] - q[1] * p[2]) % _P == 0)


def _recover_x(y: int, sign_bit: int):
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    if x2 == 0:
        return None if sign_bit else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _SQRT_M1 % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign_bit:
        x = _P - x
    return x


_G_Y = 4 * pow(5, _P - 2, _P) % _P
_G_X = _recover_x(_G_Y, 0)
_G = (_G_X, _G_Y, 1, _G_X * _G_Y % _P)


def _point_compress(p) -> bytes:
    zinv = pow(p[2], _P - 2, _P)
    x = p[0] * zinv % _P
    y = p[1] * zinv % _P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _point_decompress(s: bytes):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign_bit = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign_bit)
    if x is None:
        return None
    return (x, y, 1, x * y % _P)


def _expand_seed(seed: bytes):
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    h = _sha512(seed)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def public_key(seed: bytes) -> bytes:
    """Открытый ключ (32 байта) по секретному seed (32 байта)."""
    a, _ = _expand_seed(seed)
    return _point_compress(_point_mul(a, _G))


def sign(seed: bytes, message: bytes) -> bytes:
    """Подпись сообщения (64 байта)."""
    a, prefix = _expand_seed(seed)
    pub = _point_compress(_point_mul(a, _G))
    r = _sha512_modq(prefix + message)
    r_enc = _point_compress(_point_mul(r, _G))
    k = _sha512_modq(r_enc + pub + message)
    s = (r + k * a) % _L
    return r_enc + s.to_bytes(32, "little")


def verify(public: bytes, message: bytes, signature: bytes) -> bool:
    """Проверяет подпись. На любых некорректных входах возвращает False, не бросает."""
    try:
        if len(public) != 32 or len(signature) != 64:
            return False
        a_point = _point_decompress(public)
        r_point = _point_decompress(signature[:32])
        if a_point is None or r_point is None:
            return False
        s = int.from_bytes(signature[32:], "little")
        if s >= _L:
            return False
        k = _sha512_modq(signature[:32] + public + message)
        left = _point_mul(s, _G)
        right = _point_add(r_point, _point_mul(k, a_point))
        return _point_equal(left, right)
    except (TypeError, ValueError):
        return False
