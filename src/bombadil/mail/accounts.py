"""Which provider an address belongs to, how Thunderbird reaches it, and where its web page is.

The person types one thing, an email address, and the rest comes from here: the well-known domains
first, then the domain's MX record (a company on Google Workspace or Microsoft 365 has its own
domain but Google's or Microsoft's mail servers), and failing both a guess at `imap.<domain>`.
Nothing here knows whether the person's workplace will let Thunderbird in: that is what the engine
reports once it tries, and the service shows it as the account's state.

The guess is only made when the DNS answered. A network that is slow or dropping questions looks
just like a domain that is neither Google's nor Microsoft's unless the two are told apart, and an
account guessed on no answer points at a server that may not exist: it never syncs and never shows
a sign-in. So no answer is no provider (the person is asked again, or says who handles their mail),
and `host_exists` keeps a guess from naming a server that is not there.

The resolver is a small DNS-over-UDP client on the standard library, because nothing else in
Bombadil's services needs one and a query for one MX record is not much. It never raises: what
could not be asked or read is no answer. A question that went unheard is asked again while there is
time, on a socket that stays open, so that a slow first answer still counts.
"""

import random
import re
import select
import socket
import struct
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from urllib.parse import quote

from . import protocol

MB = 1_000_000


@dataclass(frozen=True)
class Provider:
    key: str            # "google" | "microsoft" | "icloud" | "imap"
    name: str
    imap_host: str
    imap_port: int
    imap_security: str  # "ssl" | "starttls"
    smtp_host: str
    smtp_port: int
    smtp_security: str
    auth: str           # "oauth2" | "password"
    web_name: str       # what "Open in ..." says; empty when there is no web page to open
    web: str            # the mailbox's page; {email} is the address
    size_limit: int     # bytes of one message, as the provider counts them (encoded)
    note: str           # what the person is asked to do while the account signs in


GOOGLE = Provider("google", "Google", "imap.gmail.com", 993, "ssl", "smtp.gmail.com", 465, "ssl", "oauth2",
                  "Gmail", "https://mail.google.com/mail/u/{email}/", 25 * MB,
                  "Google asks you to allow Thunderbird to read and send your mail. Its page opens in the browser.")
MICROSOFT = Provider("microsoft", "Microsoft", "outlook.office365.com", 993, "ssl", "smtp.office365.com", 587,
                     "starttls", "oauth2", "Outlook", "https://outlook.office.com/mail/", 35 * MB,
                     "Microsoft asks you to allow Thunderbird to read and send your mail. Its page opens in the browser.")
ICLOUD = Provider("icloud", "iCloud", "imap.mail.me.com", 993, "ssl", "smtp.mail.me.com", 587, "starttls",
                  "password", "iCloud Mail", "https://www.icloud.com/mail", 20 * MB,
                  "iCloud needs an app-specific password, which you make at appleid.apple.com.")
IMAP = Provider("imap", "Other", "imap.{domain}", 993, "ssl", "smtp.{domain}", 587, "starttls", "password",
                "", "", 20 * MB, "Thunderbird will ask for your mail password.")
PROVIDERS = {p.key: p for p in (GOOGLE, MICROSOFT, ICLOUD, IMAP)}

_KNOWN = {"gmail.com": "google", "googlemail.com": "google", "msn.com": "microsoft",
          "icloud.com": "icloud", "me.com": "icloud", "mac.com": "icloud"}
_CONSUMER_MICROSOFT = re.compile(r"(?:outlook|hotmail|live)\.(?:com|[a-z]{2}|co\.[a-z]{2}|com\.[a-z]{2})")


def valid_email(text) -> bool:
    return protocol.valid_email(text)


def _domain(email: str) -> str:
    return email.rpartition("@")[2].strip().lower()


def consumer_microsoft(email: str) -> bool:
    """Outlook.com, Hotmail and Live addresses, whose web page is not the one a company's Microsoft 365 uses."""
    return _CONSUMER_MICROSOFT.fullmatch(_domain(email)) is not None


def detect(email: str, resolver: Callable[[str], list[str] | None] | None = None) -> Provider | None:
    """The provider for this address, or None when nothing said where its mail is kept.

    `resolver(domain)` returns the domain's MX host names: [] when the DNS answered that there are none,
    None when nothing answered. It is asked only for a domain that is not well known, and one that raises
    counts as no answer."""
    domain = _domain(email)
    key = "microsoft" if _CONSUMER_MICROSOFT.fullmatch(domain) else _KNOWN.get(domain)
    if key is None:
        try:
            hosts = (resolver or mx_hosts)(domain)
        except Exception:  # noqa: BLE001 - a resolver that fails is a resolver with no answer
            hosts = None
        if hosts is None:
            return None
        key = _from_mx(hosts)
    return for_domain(PROVIDERS[key], domain)


_NO_SUCH_HOST = {socket.EAI_NONAME, getattr(socket, "EAI_NODATA", socket.EAI_NONAME)}


def host_exists(host: str) -> bool | None:
    """Is there a host of this name? False only when the DNS says there is not, None when it could not be
    asked: a network that is down must not make a good server look like a missing one."""
    try:
        # The trailing dot keeps resolv.conf's search domains (and a wildcard under one of them) out of it.
        socket.getaddrinfo(host.rstrip(".") + ".", None, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        return False if e.errno in _NO_SUCH_HOST else None
    except (OSError, UnicodeError):
        return None
    return True


def for_domain(provider: Provider, domain: str) -> Provider:
    """The generic guess has its host names made from the domain; the others are what they are."""
    return replace(provider, imap_host=provider.imap_host.format(domain=domain),
                   smtp_host=provider.smtp_host.format(domain=domain))


def _from_mx(hosts: list[str]) -> str:
    for host in hosts:
        host = str(host).lower().rstrip(".")
        if host in ("google.com", "googlemail.com") or host.endswith((".google.com", ".googlemail.com")):
            return "google"
        if host.endswith((".mail.protection.outlook.com", ".mx.microsoft")):   # the second: Exchange Online with DNSSEC
            return "microsoft"
    return "imap"


def web_link(provider: Provider | str, email: str, message_id: str | None = None) -> str | None:
    """The page that opens this mailbox on the web, and Gmail's can open one message by its Message-ID.
    None when the provider has no web page we know."""
    if isinstance(provider, str):
        provider = PROVIDERS[provider]
    if not provider.web:
        return None
    url = provider.web.format(email=quote(email, safe="@"))
    if provider.key == "microsoft" and consumer_microsoft(email):
        url = url.replace("outlook.office.com", "outlook.live.com")
    if provider.key == "google" and message_id:
        url += "#search/rfc822msgid%3A" + quote(message_id, safe="")
    return url


# -- MX records --

MX = 15
MAX_NAMES = 64   # pointers followed while reading one name: a loop of them is an answer that cannot be read
LOOKUP_S = 8.0   # all of one lookup
WAITS_S = (1.0, 2.0, 4.0)   # what each round of asking waits, per server, before the question goes again
_CANNOT = object()   # a server that answered and will not say (SERVFAIL, REFUSED, or what cannot be read)


def mx_hosts(domain: str, timeout: float = LOOKUP_S, *, resolv_conf: str = "/etc/resolv.conf",
             port: int = 53) -> list[str] | None:
    """The domain's mail servers, best first, from the nameservers in resolv.conf. [] when one of them answered
    that there are none (or that there is no such domain), None when none answered within `timeout`: the two are
    not the same thing, and only the first says anything about the domain."""
    try:
        name = domain.strip(".").encode("idna")
        query_id = random.randrange(1 << 16)
        packet = struct.pack(">HHHHHH", query_id, 0x0100, 1, 0, 0, 0) + _encode(name) + struct.pack(">HH", MX, 1)
    except (ValueError, struct.error):   # UnicodeError is a ValueError
        return None
    return _ask_servers(_nameservers(resolv_conf)[:3], port, packet, query_id, time.monotonic() + timeout)


def _nameservers(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            rows = [line.split() for line in f]
    except OSError:
        return []
    return [r[1] for r in rows if len(r) >= 2 and r[0] == "nameserver"]


def _encode(name: bytes) -> bytes:
    out = b""
    for label in name.split(b"."):
        if not 0 < len(label) < 64:
            raise ValueError("not a domain name")
        out += bytes([len(label)]) + label
    return out + b"\0"


def _socket(server: str, port: int, kind: int) -> tuple[socket.socket, tuple]:
    """A socket for this server and the address to connect it to. getaddrinfo reads the zone of a link-local
    one (fe80::1%wlan0), which connect() does not."""
    family, kind, proto, _, address = socket.getaddrinfo(server, port, type=kind, flags=socket.AI_NUMERICHOST)[0]
    return socket.socket(family, kind, proto), address


def _ask_servers(servers: list[str], port: int, packet: bytes, query_id: int, deadline: float) -> list[str] | None:
    """The first answer that says something, from any of the servers: each is asked in turn, and all of them
    again while there is time, since a lost packet, a slow first lookup, a SERVFAIL while the server's own
    server is slow or a network that is not up yet is common. Sockets stay open, so a late answer to an earlier
    question is heard. One that refuses, cannot be read or has nothing listening is not asked again."""
    heard: dict[socket.socket, str] = {}
    gone: set[str] = set()

    def drop(sock: socket.socket) -> None:
        gone.add(heard.pop(sock))
        sock.close()

    try:
        for rounds in range(1 << 16):
            if time.monotonic() >= deadline or all(s in gone for s in servers):
                return None
            wait = WAITS_S[min(rounds, len(WAITS_S) - 1)]
            for server in servers:
                if server in gone or time.monotonic() >= deadline:
                    continue
                sock = next((s for s, of in heard.items() if of == server), None)
                try:
                    if sock is None:
                        sock, address = _socket(server, port, socket.SOCK_DGRAM)
                        heard[sock] = server
                        sock.connect(address)
                    sock.send(packet)
                except OSError:   # no route just now (roaming, waking up): tried again next round
                    if sock is not None:
                        heard.pop(sock, None)
                        sock.close()
                until = min(deadline, time.monotonic() + wait)
                while server not in gone and (left := until - time.monotonic()) > 0:
                    for ready in select.select(list(heard), [], [], left)[0]:
                        try:
                            answer = ready.recv(4096)
                        except OSError:   # nothing listens there (port unreachable), or the link went
                            drop(ready)
                            continue
                        got = _read_answer(answer, heard[ready], port, packet, query_id, deadline)
                        if got is _CANNOT:
                            drop(ready)
                        elif got is not None:
                            return got
        return None
    finally:
        for sock in heard:
            sock.close()


def _read_answer(answer: bytes, server: str, port: int, packet: bytes, query_id: int, deadline: float):
    """The mail servers an answer names ([] for none), _CANNOT for one that will not say, or None for what is
    not the answer to our question."""
    try:
        ident, flags = struct.unpack(">HH", answer[:4])
        if ident != query_id or not flags & 0x8000:
            return None
        if flags & 0x0200:   # TC: it did not fit, ask again over TCP
            answer = _ask_tcp(server, port, packet, max(0.5, deadline - time.monotonic()))
            if answer is None:
                return _CANNOT
            ident, flags = struct.unpack(">HH", answer[:4])
            if ident != query_id or not flags & 0x8000:
                return _CANNOT
        if flags & 0x000F == 2:   # SERVFAIL: its own lookup failed this time; the next may not
            return None
        if flags & 0x000F == 3:   # no such domain: an answer, and there are none
            return []
        if flags & 0x000F:
            return _CANNOT
        return _mx_answer(answer)
    except (struct.error, IndexError, ValueError):
        return _CANNOT


def _ask_tcp(server: str, port: int, packet: bytes, timeout: float) -> bytes | None:
    try:
        sock, address = _socket(server, port, socket.SOCK_STREAM)
        with sock:
            sock.settimeout(timeout)
            sock.connect(address)
            sock.sendall(struct.pack(">H", len(packet)) + packet)
            head = _recv(sock, 2)
            return _recv(sock, struct.unpack(">H", head)[0])
    except (OSError, struct.error):
        return None


def _recv(s: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise OSError("closed")
        buf += chunk
    return buf


def _name(msg: bytes, pos: int) -> tuple[str, int]:
    """The name at `pos` (labels, possibly ending in a pointer), and where the next field starts."""
    labels, end, hops = [], None, 0
    while True:
        n = msg[pos]
        if n == 0:
            pos += 1
            break
        if n & 0xC0 == 0xC0:
            if end is None:
                end = pos + 2
            pos = ((n & 0x3F) << 8) | msg[pos + 1]
            hops += 1
            if hops > MAX_NAMES:
                raise ValueError("a name that points at itself")
            continue
        labels.append(msg[pos + 1:pos + 1 + n].decode("ascii", "replace"))
        pos += 1 + n
    return ".".join(labels), (pos if end is None else end)


def _mx_answer(msg: bytes) -> list[str]:
    _ident, _flags, qd, an, _ns, _ar = struct.unpack(">HHHHHH", msg[:12])
    pos = 12
    for _ in range(qd):
        _, pos = _name(msg, pos)
        pos += 4
    found = []
    for _ in range(an):
        _, pos = _name(msg, pos)
        rtype, _cls, _ttl, size = struct.unpack(">HHIH", msg[pos:pos + 10])
        pos += 10
        if rtype == MX:
            (pref,) = struct.unpack(">H", msg[pos:pos + 2])
            host, _ = _name(msg, pos + 2)
            found.append((pref, host))
        pos += size
    return [host for _, host in sorted(found)]
