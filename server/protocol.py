"""Protocolo de líneas: un mensaje = una línea UTF-8 terminada en \\n."""
import re


class ProtocolError(Exception):
    """El mensaje del cliente no cumple el protocolo; el texto va tras 'ERR '."""


NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")
MAX_AMOUNT = 10**12

# Comando -> cantidad exacta de argumentos
ARITY = {"NICK": 1, "JOIN": 1, "BID": 1, "HIGHEST": 0, "QUIT": 0}


def parse(raw: bytes) -> tuple[str, list[str]]:
    """Convierte una línea cruda en (comando, argumentos) o lanza ProtocolError."""
    try:
        parts = raw.decode("utf-8").split()
    except UnicodeDecodeError:
        raise ProtocolError("bad_encoding") from None
    if not parts:
        raise ProtocolError("empty")
    cmd, args = parts[0].upper(), parts[1:]
    if cmd not in ARITY:
        raise ProtocolError("unknown_command")
    if len(args) != ARITY[cmd]:
        raise ProtocolError("bad_args")
    if cmd in ("NICK", "JOIN") and not NAME_RE.match(args[0]):
        raise ProtocolError("bad_name")
    if cmd == "BID":
        a = args[0]
        if not (a.isascii() and a.isdigit()) or not 0 < int(a) <= MAX_AMOUNT:
            raise ProtocolError("bad_amount")
    return cmd, args
