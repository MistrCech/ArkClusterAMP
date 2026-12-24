"""AsaApi (pluginy pro ARK: Survival Ascended) - rozhodnuti, cim mapu spustit.

AsaApi potrebuje k presne verzi ArkAscendedServer.exe tabulku offsetu. Hleda ji
podle SHA256 exe na verejnych CDN a kdyz ji nenajde, ceka ve smycce DONEKONECNA
- server by po aktualizaci hry vubec nenabehl, dokud tabulku nekdo nevyda.
Proto se dostupnost overi predem a bez tabulky jede hra radsi bez pluginu.
"""
import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_URLS = ["https://cdn.pelayori.com/cache/", "https://cdn.shadowhunter.co.za/cache/",
                "https://cdn.shadowhunter-systems.co.za/cache/"]
TIMEOUT = 10
MIN_ARCHIVE = 1 << 20                        # skutecna tabulka ma ~23 MB
STUCK_AFTER = 240                            # s bez logu hry = AsaApi ceka na tabulku
_hashes = {}                                 # (cesta, velikost, mtime) -> sha256


def fingerprint(path):
    stat = Path(path).stat()
    return str(path), stat.st_size, stat.st_mtime_ns


def file_sha256(path):
    key = fingerprint(path)
    if key not in _hashes:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        _hashes[key] = digest.hexdigest()
    return _hashes[key]


def cache_urls(config):
    """CDN ve stejnem poradi, v jakem je zkousi AsaApi (config.json u loaderu)."""
    try:
        settings = json.loads(config.read_text(encoding="utf-8-sig"))["settings"]
        section = settings["AutomaticCacheDownload"]
        urls = [section.get("DownloadCacheURL", "")] + section.get("DownloadCacheURLs", [])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        urls = DEFAULT_URLS
    out = []
    for url in urls:
        url = url if url.endswith("/") or not url else url + "/"
        if url and url not in out:
            out.append(url)
    return out


def local_cache_matches(cache_dir, digest):
    """Uz stazena tabulka pro tohle exe (AsaApi pak vystaci i bez site)."""
    try:
        meta = json.loads((cache_dir / "cached_key.cache").read_text(encoding="utf-8-sig"))
        if meta.get("executable_hash", "").lower() != digest:
            return False
        folder = cache_dir / meta.get("cache_directory", "")
        return all((folder / name).stat().st_size > 0
                   for name in ("cached_offsets.cache", "cached_bitfields.cache"))
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def remote_cache_exists(url):
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
            # Nektera CDN vraci 200 (HTML, bez delky) i na neexistujici adresu.
            return (reply.status == 200
                    and int(reply.headers.get("Content-Length") or 0) >= MIN_ARCHIVE)
    except (urllib.error.URLError, OSError, ValueError):
        return False


def choose_binary(binary, exists=remote_cache_exists, stuck=None):
    """(cim spustit, hlaska nebo None). Loader jen kdyz je nainstalovany a pojede."""
    binary = Path(binary)
    loader = binary.parent / "AsaApiLoader.exe"
    if not loader.exists():
        return binary, None
    try:
        if stuck and stuck == fingerprint(binary):
            return binary, "VAROVANI: AsaApi s touhle verzi hry uvizlo - mapa jede BEZ pluginu"
        digest = file_sha256(binary)
    except OSError as exc:
        return binary, f"VAROVANI: AsaApi vynechano, exe nejde precist: {exc}"
    if local_cache_matches(binary.parent / "ArkApi" / "Cache", digest):
        return loader, "AsaApi: tabulka offsetu pro tuhle verzi hry je na disku"
    for url in cache_urls(binary.parent / "config.json"):
        if exists(f"{url}{digest}.zip"):
            return loader, f"AsaApi: tabulka offsetu pro tuhle verzi hry je na {url}"
    return binary, ("VAROVANI: AsaApi jeste nema tabulku offsetu pro tuhle verzi hry - "
                    "mapa jede BEZ pluginu. Az vyjde, staci mapu restartovat.")
