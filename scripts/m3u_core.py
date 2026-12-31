#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Núcleo de leitura, limpeza, normalização e gravação de M3U usado pelo projeto."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


OWNER = "Tenentedoexercitodeproplayersemjogos"
REPO = "Listas-IPTV-Brasil"
BRANCH = "main"
PAGES_URL = f"https://{OWNER.lower()}.github.io/{REPO}/"
EPG_URL = PAGES_URL + "epg/brasil.xml"
EPG_GZ_URL = PAGES_URL + "epg/brasil.xml.gz"
EPG_COBERTURA_URL = PAGES_URL + "epg/cobertura.json"
EPG_HEADER = f'#EXTM3U url-tvg="{EPG_URL}" x-tvg-url="{EPG_URL}"'


ATTR_RE = re.compile(r'([A-Za-z0-9_\-]+)="([^"]*)"')


@dataclass
class Entry:
    name: str
    url: str
    attrs: dict = field(default_factory=dict)
    duration: str = "-1"
    directives: list = field(default_factory=list)
    raw_extinf: str = ""
    line_no: int = 0

    def get(self, key: str, default: str = "") -> str:
        return self.attrs.get(key, default) or default


def _split_extinf(rest: str):
    """Separa duração, atributos e nome; a vírgula separadora é a 1ª fora de aspas."""
    rest = rest.strip()
    m = re.match(r'^([^\s]+)\s*(.*)$', rest)
    if not m:
        return "-1", {}, ""
    duration, tail = m.group(1), m.group(2)
    in_quotes = False
    split_at = -1
    for i, ch in enumerate(tail):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == ',' and not in_quotes:
            split_at = i
            break
    if split_at == -1:
        attr_part, name = tail, ""
    else:
        attr_part, name = tail[:split_at], tail[split_at + 1:]
    attrs = {k.lower(): v for k, v in ATTR_RE.findall(attr_part)}
    return duration, attrs, name.strip()


def parse_m3u_text(text: str) -> list[Entry]:
    entries: list[Entry] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    pending = None
    pending_directives: list[str] = []
    for idx, raw in enumerate(lines, 1):
        line = raw.strip().lstrip("\ufeff")
        if not line:
            continue
        if line.startswith("#EXTINF"):
            rest = line.split(":", 1)[1] if ":" in line else ""
            duration, attrs, name = _split_extinf(rest)
            pending = Entry(name=name, url="", attrs=attrs, duration=duration,
                            directives=[], raw_extinf=line, line_no=idx)
            pending_directives = []
        elif line.startswith("#EXTGRP:"):
            if pending is not None and not pending.get("group-title"):
                pending.attrs["group-title"] = line.split(":", 1)[1].strip()
        elif line.startswith("#") and not line.startswith("#EXTM3U") and not line.startswith("#EXTINF"):
            if pending is not None and line.startswith(("#EXTVLCOPT", "#KODIPROP", "#EXTHTTP")):
                pending_directives.append(line)
        elif not line.startswith("#"):
            if pending is not None:
                pending.url = line
                pending.directives = pending_directives
                entries.append(pending)
                pending = None
                pending_directives = []
    return entries


def read_text_smart(path: str | Path) -> str:
    """Lê UTF-8 (com ou sem BOM) e cai para cp1252/latin-1 em arquivos antigos."""
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_m3u_file(path: str | Path) -> list[Entry]:
    return parse_m3u_text(read_text_smart(path))


def strip_accents(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c))


def norm_text(s: str) -> str:
    s = strip_accents(s).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def slugify(s: str, sep: str = "-") -> str:
    s = strip_accents(s).lower()
    s = re.sub(r"[^a-z0-9]+", sep, s).strip(sep)
    return s or "canal"


# ---------------------------------------------------------------------------
# Limpeza de nomes
# ---------------------------------------------------------------------------
_QUALITY_WORD = (
    r"(?:fhd|uhd|hd|sd|4k|8k|1080p?|720p?|576p?|504p?|480p?|360p?|240p?|"
    r"fonte\s*\d+|backup|alt(?:ernativo)?|geo(?:-?blocked)?|"
    r"leg(?:endado)?|dub(?:lado)?|not\s*24\s*/\s*7)"
)
QUALITY_RE = re.compile(r"\s*[\(\[\{]\s*" + _QUALITY_WORD + r"\s*[\)\]\}]", re.I)
# Rótulos de país/região usados apenas para desambiguar metadados de origem.
NOISE_PARENS_RE = re.compile(
    r"\s*\((?:united states|us|mozambique|moçambique|portugal|brazil|brasil|"
    r"united kingdom|uk|france|frança|tv|rádio|radio)\)",
    re.I,
)
LINK_SUFFIX_RE = re.compile(r"\s*(?:[~|\-–—]\s*)?link\s*\d+\s*$", re.I)
SYMBOL_SUFFIX_RE = re.compile(r"\s*[ⓎⒼⓈⓉ]\s*$")
FLAG_RE = re.compile(r"[\U0001F1E6-\U0001F1FF]{2}")

# Tags de provedor/país que aparecem depois de "|" e não fazem parte do nome do canal.
PROVIDER_TAGS = {
    "brasil", "brazil", "br",
    "pluto tv", "pluto tv brasil", "pluto tv br",
    "samsung", "samsung tv plus", "xiaomi",
    "runtime", "runtime brasil", "runtime tv",
    "soul tv", "soul tv brasil",
}

# Correções de exibição (nome normalizado -> nome apresentável).
DISPLAY_CORRECTIONS_NORM = {
    "tv brasil ebc": "TV Brasil",
    "tv brasil web": "TV Brasil",
    "canal gov ebc": "Canal Gov",
    "canal educacao mec ebc": "Canal Educação",
    "tve bahia irdeb": "TVE Bahia",
    "tv cultura do para funtelpa": "TV Cultura do Pará",
    "artv canal parlamento": "ARTV",
    "euronews edicao em portugues": "Euronews em Português",
    "euronews pt": "Euronews em Português",
    "euronews portugues": "Euronews em Português",
    "cinturao verde": "Cinturão Verde",
    "conexao tv": "Conexão TV",
    "tv comunitaria": "TV Comunitária",
    "tv mais marica": "TV Mais Maricá",
    "tv vicosa": "TV Viçosa",
    "canal educacao": "Canal Educação",
    "tv camara": "TV Câmara",
    "cultura fast": "Cultura Fast",
    "record": "RecordTV",
    "rtp noticias": "RTP Notícias",
    "rtp memoria": "RTP Memória",
    "rtp acores": "RTP Açores",
    "rtp africa": "RTP África",
    "rtp mundo": "RTP Mundo",
    "rtp madeira": "RTP Madeira",
    "rtp desporto 1": "RTP Desporto 1",
    "rtp desporto 2": "RTP Desporto 2",
    "sic noticias": "SIC Notícias",
    "sic alta definicao": "SIC Alta Definição",
    "tvi ficcao": "TVI Ficção",
    "assim e portugal": "Assim é Portugal",
    "conectv algarve": "ConecTV Algarve",
    "tv assembleia piaui": "TV Assembleia Piauí",
    "tv assembleia ceara": "TV Assembleia Ceará",
    "tv sao raimundo": "TV São Raimundo",
    "canal saude": "Canal Saúde",
    "tve rs": "TVE RS",
    "tv brasil tve rs": "TVE RS",
    "tv mana 1": "TV Maná 1",
    "tv mana 2": "TV Maná 2",
    "tv mana brasil": "TV Maná Brasil",
    "tv mana mocambique": "TV Maná Moçambique",
    "canal macau": "Canal Macau",
    "tdm teledifusao de macau pt": "TDM Macau (PT)",
    "times brasil cnbc": "Times Brasil",
    "bob esponja calca quadrada": "Bob Esponja Calça Quadrada",
    "detetives medicos": "Detetives Médicos",
    "o encantador de caes": "O Encantador de Cães",
    "pronto socorro historias de emergencia": "Pronto-socorro: Histórias de Emergência",
    "turma da monica": "Turma da Mônica",
    "pluto tv cine classicos": "Pluto TV Cine Clássicos",
    "pluto tv cine comedia": "Pluto TV Cine Comédia",
    "pluto tv cine comedia romantica": "Pluto TV Cine Comédia Romântica",
    "pluto tv cine familia": "Pluto TV Cine Família",
    "pluto tv cine inspiracao": "Pluto TV Cine Inspiração",
    "pluto tv ficcao cientifica": "Pluto TV Ficção Científica",
    "pluto tv filmes acao": "Pluto TV Filmes Ação",
    "pluto tv historia": "Pluto TV História",
    "pluto tv investigacao": "Pluto TV Investigação",
    "pluto tv misterios": "Pluto TV Mistérios",
    "pluto tv negocio fechado": "Pluto TV Negócio Fechado",
    "pluto tv novelas br": "Pluto TV Novelas",
    "pluto tv retro": "Pluto TV Retrô",
    "pluto tv series acao": "Pluto TV Séries Ação",
    "pluto tv series comedia": "Pluto TV Séries Comédia",
    "pluto tv series criminais": "Pluto TV Séries Criminais",
    "pluto tv series drama": "Pluto TV Séries Drama",
    "pluto tv series novelescas": "Pluto TV Séries Novelas",
    "pluto tv series sci fi": "Pluto TV Séries Ficção",
    "pluto tv anime acao": "Pluto TV Anime Ação",
    "pluto tv desenhos classicos": "Pluto TV Desenhos Clássicos",
    "pluto tv junior": "Pluto TV Júnior",
    "pluto tv cine comedia br": "Pluto TV Cine Comédia",
}

# Aliases de identidade (nome normalizado/espaçado -> identidade canônica espaçada).
IDENTITY_ALIASES_NORM = {
    "tv brasil ebc": "tv brasil",
    "tv brasil web": "tv brasil",
    "canal gov ebc": "canal gov",
    "canalgov": "canal gov",
    "canal educacao mec ebc": "canal educacao",
    "tve bahia irdeb": "tve bahia",
    "tv cultura do para funtelpa": "tv cultura do para",
    "tv cultura sao paulo": "tv cultura",
    "artv canal parlamento": "artv",
    "artv canal parlamento portugal": "artv",
    "futura": "canal futura",
    "euronews pt": "euronews portugues",
    "euronews em portugues": "euronews portugues",
    "euronews edicao em portugues": "euronews portugues",
    "euronews portuguese": "euronews portugues",
    "euronews portugal": "euronews portugues",
    "moviesphere brazil": "moviesphere",
    "moviesphere by lionsgate": "moviesphere",
    "movie sphere brazil": "moviesphere",
    "movie sphere": "moviesphere",
    "toon goggles em portugues": "toon goggles",
    "toon googles tg brasil": "toon goggles",
    "trace brasil": "trace brazuca",
    "tv brasil tve rs": "tve rs",
    "tdm teledifusao de macau pt": "canal macau",
    "record": "recordtv",
    "times brasil cnbc": "times brasil",
    "euronews portugues": "euronews portugues",
    "pluto tv cine comedia br": "pluto tv cine comedia",
}


def _strip_provider_suffix(text: str) -> str:
    s = re.sub(r"\s+", " ", text).strip(" -|~")
    while "|" in s:
        head, tail = s.rsplit("|", 1)
        if norm_text(tail) in PROVIDER_TAGS:
            s = head.strip(" -|~")
        else:
            break
    return s


def clean_channel_name(name: str) -> str:
    """Devolve o nome do canal limpo, sem tags de qualidade/provedor."""
    s = (name or "").replace("\u00a0", " ").strip()
    s = LINK_SUFFIX_RE.sub("", s)
    s = SYMBOL_SUFFIX_RE.sub("", s)
    s = FLAG_RE.sub("", s)
    prev = None
    while prev != s:
        prev = s
        s = QUALITY_RE.sub("", s)
        s = NOISE_PARENS_RE.sub("", s)
    s = _strip_provider_suffix(s)
    s = re.sub(r"\s+", " ", s).strip(" -|~,")
    corrected = DISPLAY_CORRECTIONS_NORM.get(norm_text(s))
    if corrected:
        s = corrected
    return s


def channel_identity(name: str, radio: bool = False) -> str:
    """Identidade aproximada por nome limpo, para deduplicar entre fontes.

    Não usa tvg-id (varia entre projetos). Aliases cobrem apenas casos conhecidos;
    afiliadas com nomes distintos permanecem separadas.
    """
    s = clean_channel_name(name)
    s = _strip_provider_suffix(s)
    if radio:
        s = re.sub(r"^r[áa]dio\s+", "", s, flags=re.I)
    n = norm_text(s)
    n = IDENTITY_ALIASES_NORM.get(n, n)
    return re.sub(r"\s+", "", n)


# ---------------------------------------------------------------------------
# URL / tipo de mídia
# ---------------------------------------------------------------------------
def url_host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except Exception:
        return ""


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    try:
        p = urlsplit(url)
        scheme = p.scheme.lower()
        host = (p.hostname or "").lower()
        port = p.port
        if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
            port = None
        netloc = host + (f":{port}" if port else "")
        if p.username:
            netloc = f"{p.username}:{p.password or ''}@{netloc}"
        return urlunsplit((scheme, netloc, p.path or "", p.query, ""))
    except Exception:
        return url


def url_dedup_key(url: str) -> str:
    """Chave de deduplicação: ignora http/https, www. inicial e barra final."""
    n = normalize_url(url)
    n = re.sub(r"^https?://", "", n, flags=re.I)
    if n.startswith("www."):
        n = n[4:]
    if "/" in n:
        base, query = (n.split("?", 1) + [""])[:2]
        base = base.rstrip("/")
        n = base + (("?" + query) if query else "")
    return n.lower()


def is_direct_stream(url: str) -> bool:
    u = (url or "").lower()
    return any(
        x in u for x in (".m3u8", ".mpd", ".ts", ".mp4", ".flv", ":1935/", "/hls/", "/live/", "mpegts")
    )


def is_youtube(url: str) -> bool:
    u = (url or "").lower()
    return "youtube.com" in u or "youtu.be" in u or "youtube-nocookie.com" in u


def is_http_url(url: str) -> bool:
    return (url or "").lower().startswith(("http://", "https://"))


# ---------------------------------------------------------------------------
# Sanitização / gravação
# ---------------------------------------------------------------------------
def sanitize_attr(value: str) -> str:
    s = (value or "").replace('"', "'").replace("\r", " ").replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def sanitize_name(value: str) -> str:
    s = (value or "").replace("\r", " ").replace("\n", " ").strip()
    return re.sub(r"\s+", " ", s)


def format_extinf(attrs: dict, name: str) -> str:
    parts = []
    for k, v in attrs.items():
        if v is None:
            continue
        parts.append(f'{k}="{sanitize_attr(str(v))}"')
    return f'#EXTINF:-1 {" ".join(parts)},{sanitize_name(name)}'


def write_m3u(path: str | Path, rows, header: str = "#EXTM3U") -> int:
    """Grava linhas M3U. Cada linha é um dict com name, url e attrs (opcional)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    out = [header]
    count = 0
    for row in rows:
        name = row["name"]
        url = row["url"]
        attrs = row.get("attrs", {})
        out.append(format_extinf(attrs, name))
        for directive in row.get("directives", []) or []:
            out.append(directive)
        out.append(url.strip())
        count += 1
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return count
