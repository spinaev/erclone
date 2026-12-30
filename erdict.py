#!/usr/bin/python3
# -*- coding: utf-8 -*-
import base64
import binascii
import gzip
import json
import logging
import os
import socket
import struct
import sys
import time
from typing import List

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad, unpad
except ImportError:
    from Cryptodome.Cipher import AES
    from Cryptodome.Util.Padding import pad, unpad

logger = logging.getLogger(__name__)

HOST = "eruditoffline.ru"
PORT = 2345
KEY = "Мир Труд Май Июнь Июль Август Сё".encode("windows-1251")
IV = b"\x00\x0c\x0e\x0f\x01\xa7\x03\xb7\x17\x02\xf2\x0b\x18N&\x02"

DEFAULT_OUT_FILE = "/home/dfo/erudit_wordlist.txt"
MIN_EXPECTED_WORDS = 10_000


class ErdictError(Exception):
    """Базовое исключение при загрузке или распаковке словаря."""

def encrypt_payload(obj: dict) -> str:
    raw_json = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    raw_bytes = raw_json.encode("utf-8")
    header = struct.pack("<I", len(raw_json))
    gz = gzip.compress(raw_bytes)
    b64_inner = base64.b64encode(header + gz)
    cipher = AES.new(KEY, AES.MODE_CBC, IV)
    enc = cipher.encrypt(pad(b64_inner, AES.block_size))
    return base64.b64encode(enc).decode("ascii")

def unpack_response(raw_line: bytes) -> str:
    line = raw_line.strip()
    if not line:
        raise ErdictError("Сервер вернул пустой ответ")

    # Известные статусные ответы сервера вместо данных
    if line in (b"0060", b"0010", b"OK", b"error"):
        raise ErdictError(f"Сервер вернул статус вместо словаря: {line.decode('ascii', 'replace')}")

    if line.lstrip().startswith(b"<"):
        raise ErdictError("Сервер вернул HTML вместо бинарного пакета")

    try:
        decoded = base64.b64decode(line, validate=True)
    except (binascii.Error, ValueError) as exc:
        server_msg = line.decode("windows-1251", errors="replace").strip()
        raise ErdictError(f"Ответ сервера: {server_msg[:200]}") from exc

    if len(decoded) < 14:  # 4 байта длины + минимум 10 байт заголовка GZIP
        raise ErdictError(f"Слишком короткий пакет после Base64: {len(decoded)} байт")

    expected_len = struct.unpack("<I", decoded[:4])[0]
    gz_payload = decoded[4:]

    if gz_payload[:2] != b"\x1f\x8b":
        raise ErdictError(f"Неверная сигнатура GZIP: {gz_payload[:2].hex()}")

    try:
        unpacked = gzip.decompress(gz_payload)
    except (gzip.BadGzipFile, EOFError, OSError) as exc:
        raise ErdictError(f"Ошибка распаковки GZIP: {exc}") from exc

    try:
        text = unpacked.decode("windows-1251")
    except UnicodeDecodeError as exc:
        raise ErdictError(f"Ошибка декодирования windows-1251: {exc}") from exc

    if expected_len and abs(len(text) - expected_len) > 16:
        logger.warning(
            "Длина текста (%d) не совпадает с заголовком (%d)", len(text), expected_len
        )

    return text


def _fetch_once(lang: str, timeout: float) -> bytes:
    req = {"e": "wordlist", "crc": "0", "lang": lang, "v": 486}
    payload = ("0060" + encrypt_payload(req) + "\n").encode("ascii")

    try:
        with socket.create_connection((HOST, PORT), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(payload)
            chunks = []
            while True:
                data = sock.recv(65536)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
    except socket.timeout as exc:
        raise ErdictError(f"Таймаут соединения с {HOST}:{PORT} ({timeout} с)") from exc
    except OSError as exc:
        raise ErdictError(f"Сетевая ошибка при обращении к {HOST}:{PORT}: {exc}") from exc

    raw = b"".join(chunks)
    if not raw.endswith(b"\n"):
        raise ErdictError(f"Соединение разорвано до конца строки (получено {len(raw)} байт)")
    return raw

def download_description(
    word: str,
    lang: str = "",
    timeout: float = 15.0,
) -> str:
    """Скачивает и форматирует толкование слова с сервера."""
    clean_word = word.strip().lower()
    if not clean_word:
        raise ErdictError("Не указано слово для поиска толкования")

    req = {
        "e": "getdescription",
        "w": clean_word,
        "lang": lang,
        "v": 486,
    }
    payload = ("0060" + encrypt_payload(req) + "\n").encode("ascii")

    try:
        with socket.create_connection((HOST, PORT), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(payload)
            chunks = []
            while True:
                data = sock.recv(65536)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
    except socket.timeout as exc:
        raise ErdictError(f"Таймаут соединения с {HOST}:{PORT} ({timeout} с)") from exc
    except OSError as exc:
        raise ErdictError(f"Сетевая ошибка при обращении к {HOST}:{PORT}: {exc}") from exc

    raw = b"".join(chunks)
    if not raw.endswith(b"\n"):
        raise ErdictError(f"Соединение разорвано до конца строки (получено {len(raw)} байт)")

    text = unpack_response(raw)

    parts = text.split("<~>")
    if len(parts) >= 2:
        # Последний элемент после <~> — служебный счётчик поисков ('0')
        content_parts = [p.strip() for p in parts[:-1] if p.strip()]
    else:
        content_parts = [parts[0].strip()] if parts[0].strip() else []

    if not content_parts:
        return ""

    raw_desc = "\n\n".join(content_parts)
    lines = [line.strip() for line in raw_desc.split("<br>") if line.strip()]
    return "\n".join(lines)

def download_dictionary(
    out_file: str = DEFAULT_OUT_FILE,
    lang: str = "",
    retries: int = 3,
    retry_delay: float = 5.0,
    timeout: float = 20.0,
) -> List[str]:
    """Скачивает, проверяет и атомарно сохраняет словарь на диск."""
    last_err: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            raw_line = _fetch_once(lang=lang, timeout=timeout)
            text = unpack_response(raw_line)
            words = list(
                dict.fromkeys(
                    cleaned
                    for w in text.splitlines()
                    if (cleaned := w.strip().lower().replace("ё", "е"))
                )
            )

            if len(words) < MIN_EXPECTED_WORDS:
                raise ErdictError(
                    f"Получено слишком мало слов ({len(words)} < {MIN_EXPECTED_WORDS})"
                )

            out_dir = os.path.dirname(os.path.abspath(out_file))
            os.makedirs(out_dir, exist_ok=True)
            tmp_file = f"{out_file}.tmp.{os.getpid()}"

            try:
                with open(tmp_file, "w", encoding="utf-8") as out:
                    out.write("\n".join(words) + "\n")
                os.replace(tmp_file, out_file)
            finally:
                if os.path.exists(tmp_file):
                    try:
                        os.remove(tmp_file)
                    except OSError:
                        pass

            return words

        except ErdictError as exc:
            last_err = exc
            logger.warning("Попытка %d/%d не удалась: %s", attempt, retries, exc)
            if attempt < retries:
                time.sleep(retry_delay * attempt)

    raise ErdictError(f"Не удалось обновить словарь после {retries} попыток: {last_err}")

def download_classic_task(
    login: str = "",
    password: str = "",
    lang: str = "",
    timeout: float = 15.0,
) -> dict:
    """Скачивает и разбирает ежедневное задание «Классика» (15x15)."""
    req = {
        "action": "tournament_start",
        "type": "classic",
        "login": login,
        "pass": password,
        "v": 486,
        "lang": lang,
    }
    payload = ("0010" + encrypt_payload(req) + "\n").encode("ascii")

    try:
        with socket.create_connection((HOST, PORT), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(payload)
            chunks = []
            while True:
                data = sock.recv(65536)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
    except socket.timeout as exc:
        raise ErdictError(f"Таймаут соединения с {HOST}:{PORT} ({timeout} с)") from exc
    except OSError as exc:
        raise ErdictError(f"Сетевая ошибка при обращении к {HOST}:{PORT}: {exc}") from exc

    raw = b"".join(chunks).strip()
    if not raw:
        raise ErdictError("Сервер вернул пустой ответ")

    try:
        cipher = AES.new(KEY, AES.MODE_CBC, IV)
        dec_bytes = unpad(cipher.decrypt(base64.b64decode(raw)), AES.block_size)
        inner = base64.b64decode(dec_bytes.strip())
        unpacked = gzip.decompress(inner[4:])
        text = unpacked.decode("utf-8")
    except Exception as exc:
        raise ErdictError(f"Ошибка расшифровки задания «Классика»: {exc}") from exc

    parts = text.split(";")
    if len(parts) < 2:
        raise ErdictError(f"Неожиданный формат ответа: {text[:120]}")

    fields = parts[1].split(",")
    if len(fields) < 4 or len(fields[0]) != 225:
        raise ErdictError(f"Некорректные данные доски: {parts[1][:120]}")

    board_flat = fields[0].replace("0", ".")
    board_rows = [
        "".join(board_flat[c * 15 + r] for c in range(15))
        for r in range(15)
    ]

    return {
        "date": fields[3],
        "rack": fields[1],
        "bag_left": int(fields[2]) if fields[2].isdigit() else fields[2],
        "board": board_rows,
        "raw": text,
    }

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        if len(sys.argv) > 1:
            if "-c" in sys.argv:
                classic = download_classic_task()
                for row in classic["board"]:
                    print(row)
                print(classic["rack"])
            else:
                print(download_description(sys.argv[1]))
        else:
            result = download_dictionary()
            print(f"OK: сохранено {len(result)} слов в {DEFAULT_OUT_FILE}")
    except ErdictError as e:
        print(f"ERROR: {e}")
        raise SystemExit(1)
