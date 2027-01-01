#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Monitor de saúde das listas (TV, rádio, VOD, internacional).

O que faz:
- Testa todas as URLs únicas das listas ativas (Brasil TV/rádio, VOD e internacional).
- Mantém contador de falhas consecutivas por entrada em dados/saude_listas.json.
- Depois de N dias consecutivos com falha definitiva (padrão: 3), remove a entrada
  de todas as listas ativas em que aparece e guarda os blocos originais em
  listas-prontas/arquivadas/ (um M3U por grupo) e no estado JSON.
- Uma vez por semana (data em proxima_revisao_arquivadas; ou --retestar-arquivadas),
  testa as entradas arquivadas e devolve para as mesmas listas as que voltarem a
  responder.
- Entradas arquivadas que reapareçam em listas regeneradas são removidas de novo
  (o arquivo é autoritativo) até a restauração semanal.
- Recalcula dados/vod.json e dados/internacional.json (e o ZIP internacional)
  quando mexe nos respectivos arquivos, para manter a validação do projeto.
- Atualiza dados/manifesto.json (contagens das listas principais do Brasil).
- Quando uma URL apresenta falha definitiva (TV/rádio BR ou internacional), procura
  automaticamente um link alternativo atualizado para o mesmo canal nas fontes em
  cache (incluindo as descobertas automaticamente), testa os candidatos e, se
  algum funcionar, troca a URL nas listas ativas preservando nome/tvg-id/logo/EPG.
  O histórico de substituições fica em dados/saude_listas.json.

Classificação dos testes (para não arquivar canais válidos bloqueados por região
ou com instabilidade momentânea quando o teste roda fora do Brasil):
- falha definitiva: HTTP 404/410, DNS inexistente, conexão recusada, URL inválida;
- inconclusiva: HTTP 401/403/405/429/451/5xx, timeout, reset/SSL, redirecionamento
  inválido, resposta 200 que não parece M3U8/MPD quando a URL é de manifesto;
- ok: 2xx/3xx com resposta esperada (para .m3u8 confere #EXTM3U; .mpd confere MPD).
- Streams /geo da EBC são ignorados (inconclusivo) quando o egresso não é BR.

Uso:
    python3 scripts/monitorar_listas.py
    python3 scripts/monitorar_listas.py --limite-falhas 3 --workers 96
    python3 scripts/monitorar_listas.py --retestar-arquivadas
    python3 scripts/monitorar_listas.py --somente-revisao
    python3 scripts/monitorar_listas.py --grupos br,vod,internacional
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m3u_core as m  # noqa: E402
import recuperar_links as rec_links  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LISTAS_DIR = ROOT / "listas-prontas"
POR_CATEGORIA = LISTAS_DIR / "por-categoria"
COM_EPG = LISTAS_DIR / "com-epg"
COM_EPG_CATEGORIA = COM_EPG / "por-categoria"
VOD_DIR = LISTAS_DIR / "vod"
INTL_DIR = LISTAS_DIR / "internacional"
ARQ_DIR = LISTAS_DIR / "arquivadas"
ESTADO_PATH = ROOT / "dados" / "saude_listas.json"
VOD_INDEX = ROOT / "dados" / "vod.json"
INTL_INDEX = ROOT / "dados" / "internacional.json"
MANIFESTO = ROOT / "dados" / "manifesto.json"

PRINCIPAIS_BR = [
    "Brasil-PT-BR-Oficial-Publico.m3u",
    "Brasil-PT-BR-Portais-Oficiais.m3u",
    "Brasil-PT-BR-Completa.m3u",
    "Radios-PT-BR.m3u",
]
PRINCIPAIS_TV = [n for n in PRINCIPAIS_BR if n != "Radios-PT-BR.m3u"]

GRUPOS = {
    "br": "canais-brasil",
    "canais-brasil": "canais-brasil",
    "vod": "vod",
    "internacional": "internacional",
    "intl": "internacional",
}
GRUPO_ORDEM = ["canais-brasil", "vod", "internacional"]
ARQ_POR_GRUPO = {
    "canais-brasil": "canais-brasil.m3u",
    "vod": "vod.m3u",
    "internacional": "internacional.m3u",
}

UA_BROWSER = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"
)
RE_SUFIXO_EP = re.compile(r"-s\d{2,3}e\d{2,3}$")
LIMITE_PADRAO = 3
DIAS_REVISAO_PADRAO = 7
TIMEOUT_PADRAO = 6.0
WORKERS_PADRAO = 96

try:  # requests é opcional; o workflow instala, mas há fallback com urllib.
    import requests  # type: ignore
    from requests.adapters import HTTPAdapter  # type: ignore

    try:
        import urllib3  # type: ignore

        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    except Exception:
        pass
except Exception:  # pragma: no cover
    requests = None  # type: ignore
    HTTPAdapter = None  # type: ignore

_thread_local = threading.local()


# ---------------------------------------------------------------------------
# Utilidades gerais
# ---------------------------------------------------------------------------
def hoje_brt() -> date:
    return datetime.now(timezone(timedelta(hours=-3))).date()


def iso_agora() -> str:
    return datetime.now(timezone(timedelta(hours=-3))).isoformat(timespec="seconds")


def rel(caminho: Path) -> str:
    return caminho.relative_to(ROOT).as_posix()


def salvar_texto(caminho: Path, texto: str) -> bool:
    """Grava apenas se o conteúdo mudou (escrita atômica)."""
    try:
        if caminho.is_file() and caminho.read_text(encoding="utf-8") == texto:
            return False
    except OSError:
        pass
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(caminho.name + ".tmp-monitor")
    tmp.write_text(texto, encoding="utf-8")
    tmp.replace(caminho)
    return True


def carregar_json(caminho: Path, padrao):
    if not caminho.is_file():
        return padrao
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


# ---------------------------------------------------------------------------
# M3U: leitura por blocos (preserva formatação original ao remover/restaurar)
# ---------------------------------------------------------------------------
def ler_blocos(caminho: Path) -> tuple[str, list[list[str]]]:
    texto = m.read_text_smart(caminho)
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    header = "#EXTM3U"
    for linha in linhas:
        if linha.strip().startswith("#EXTM3U"):
            header = linha.strip()
            break
    blocos: list[list[str]] = []
    atual: list[str] | None = None
    for bruta in linhas:
        linha = bruta.rstrip()
        s = linha.strip()
        if not s:
            continue
        if s.startswith("#EXTM3U"):
            continue
        if s.startswith("#EXTINF"):
            atual = [linha]
        elif atual is not None:
            if s.startswith("#"):
                atual.append(linha)
            else:
                atual.append(linha)
                blocos.append(atual)
                atual = None
    return header, blocos


def bloco_url(bloco: list[str]) -> str:
    for linha in reversed(bloco):
        s = linha.strip()
        if s and not s.startswith("#"):
            return s
    return ""


def texto_de_blocos(header: str, blocos: list[list[str]]) -> str:
    linhas = [header]
    for bloco in blocos:
        linhas.extend(bloco)
    return "\n".join(linhas) + "\n"


# ---------------------------------------------------------------------------
# Arquivos/grupos ativos
# ---------------------------------------------------------------------------
def arquivos_ativos(grupos: set[str]) -> list[tuple[Path, str]]:
    arquivos: list[tuple[Path, str]] = []
    if "canais-brasil" in grupos:
        for nome in PRINCIPAIS_BR:
            p = LISTAS_DIR / nome
            if p.is_file():
                arquivos.append((p, "canais-brasil"))
        if POR_CATEGORIA.is_dir():
            for p in sorted(POR_CATEGORIA.glob("*.m3u")):
                arquivos.append((p, "canais-brasil"))
        for nome in PRINCIPAIS_TV:
            p = COM_EPG / nome
            if p.is_file():
                arquivos.append((p, "canais-brasil"))
        if COM_EPG_CATEGORIA.is_dir():
            for p in sorted(COM_EPG_CATEGORIA.glob("*.m3u")):
                arquivos.append((p, "canais-brasil"))
    if "vod" in grupos and VOD_DIR.is_dir():
        for p in sorted(VOD_DIR.rglob("*.m3u")):
            arquivos.append((p, "vod"))
    if "internacional" in grupos and INTL_DIR.is_dir():
        for p in sorted(INTL_DIR.rglob("*.m3u")):
            arquivos.append((p, "internacional"))
    return arquivos


def coletar_ativas(arquivos: list[tuple[Path, str]]) -> dict[str, dict]:
    info: dict[str, dict] = {}
    for caminho, grupo in arquivos:
        r = rel(caminho)
        try:
            entradas = m.parse_m3u_file(caminho)
        except Exception as exc:  # não deixa uma lista corrompida derrubar o monitor
            print(f"  AVISO: falha ao ler {r}: {exc}")
            continue
        for e in entradas:
            url = e.url.strip()
            if not url:
                continue
            rec = info.get(url)
            if rec is None:
                rec = {
                    "grupo": grupo,
                    "nome": e.name,
                    "attrs": dict(e.attrs or {}),
                    "directives": list(e.directives or []),
                    "arquivos": [],
                }
                info[url] = rec
            elif not rec["directives"] and e.directives:
                rec["directives"] = list(e.directives or [])
            if not rec.get("attrs") and e.attrs:
                rec["attrs"] = dict(e.attrs or {})
            if r not in rec["arquivos"]:
                rec["arquivos"].append(r)
    return info


# ---------------------------------------------------------------------------
# Remoção/restauração de blocos
# ---------------------------------------------------------------------------
def remover_urls(
    urls: set[str],
    info_ativas: dict[str, dict],
    entradas_estado: dict[str, dict],
    hoje_iso: str,
    alterados: set[str],
) -> int:
    """Remove URLs das listas ativas e atualiza ocorrências ('variantes'/'arquivos')."""
    if not urls:
        return 0
    por_arquivo: dict[str, set[str]] = defaultdict(set)
    for url in urls:
        rec = info_ativas.get(url)
        if not rec:
            continue
        for r in rec["arquivos"]:
            por_arquivo[r].add(url)

    capturados: dict[str, dict[str, list[str]]] = defaultdict(dict)
    removidos = 0
    for r, urls_no_arquivo in sorted(por_arquivo.items()):
        caminho = ROOT / r
        if not caminho.is_file():
            continue
        header, blocos = ler_blocos(caminho)
        novos: list[list[str]] = []
        mudou = False
        for bloco in blocos:
            u = bloco_url(bloco)
            if u in urls_no_arquivo:
                capturados[u][r] = list(bloco)
                mudou = True
                removidos += 1
            else:
                novos.append(bloco)
        if mudou:
            if salvar_texto(caminho, texto_de_blocos(header, novos)):
                alterados.add(r)

    for url in urls:
        blocos_por_arquivo = capturados.get(url) or {}
        if not blocos_por_arquivo:
            continue
        rec = entradas_estado.setdefault(url, {})
        variantes: list[list[str]] = []
        idx_por_linhas: dict[tuple[str, ...], int] = {}
        arquivos_idx: dict[str, int] = {}
        for r, bloco in sorted(blocos_por_arquivo.items()):
            chave = tuple(bloco)
            idx = idx_por_linhas.get(chave)
            if idx is None:
                idx = len(variantes)
                idx_por_linhas[chave] = idx
                variantes.append(bloco)
            arquivos_idx[r] = idx
        rec["variantes"] = variantes
        rec["arquivos"] = arquivos_idx
        info = info_ativas.get(url)
        if info:
            rec["grupo"] = info.get("grupo") or rec.get("grupo") or "canais-brasil"
            if info.get("nome"):
                rec["nome"] = info["nome"]
    return removidos


def _tvg_id_do_bloco(bloco: list[str]) -> str:
    for linha in bloco:
        s = linha.strip()
        if s.startswith("#EXTINF"):
            mm = re.search(r'tvg-id="([^"]*)"', s)
            return mm.group(1).strip() if mm else ""
    return ""


def restaurar_url(
    url: str,
    rec: dict,
    alterados: set[str],
) -> bool:
    """Recoloca os blocos originais da URL nas listas de onde ela foi arquivada."""
    variantes = rec.get("variantes") or []
    arquivos_idx = rec.get("arquivos") or {}
    if not variantes or not isinstance(arquivos_idx, dict):
        return False
    alvo = url.strip()
    planos: list[tuple[str, Path, str, list[list[str]], list[str]]] = []
    for r, idx in sorted(arquivos_idx.items()):
        if not isinstance(idx, int) or idx < 0 or idx >= len(variantes):
            continue
        bloco = variantes[idx]
        if not isinstance(bloco, list) or not bloco:
            continue
        caminho = ROOT / r
        if not caminho.is_file():
            continue
        header, blocos = ler_blocos(caminho)
        if any(bloco_url(b) == alvo for b in blocos):
            continue
        # Não recria tvg-id duplicado se o gerador já trouxe outro stream
        # para o mesmo canal/conteúdo (ex.: URL renovada pela fonte).
        tvg_id = _tvg_id_do_bloco(bloco)
        if tvg_id:
            ids_existentes = {
                e.get("tvg-id") for e in m.parse_m3u_text(texto_de_blocos(header, blocos))
                if e.get("tvg-id")
            }
            if tvg_id in ids_existentes:
                return False
        planos.append((r, caminho, header, blocos, bloco))
    restaurada = False
    for r, caminho, header, blocos, bloco in planos:
        blocos.append(list(bloco))
        if salvar_texto(caminho, texto_de_blocos(header, blocos)):
            alterados.add(r)
            restaurada = True
    return restaurada


def sincronizar_com_epg(alterados: set[str]) -> None:
    """Mantém com-epg/ idêntico ao corpo das listas padrão (só muda o cabeçalho)."""
    if not COM_EPG.is_dir():
        return
    for nome in PRINCIPAIS_TV:
        origem = LISTAS_DIR / nome
        destino = COM_EPG / nome
        if not origem.is_file():
            continue
        texto = origem.read_text(encoding="utf-8")
        corpo = texto.split("\n", 1)[1] if "\n" in texto else ""
        nova = m.EPG_HEADER + "\n" + corpo
        if salvar_texto(destino, nova):
            alterados.add(rel(destino))
    if POR_CATEGORIA.is_dir():
        destino_dir = COM_EPG_CATEGORIA
        for origem in sorted(POR_CATEGORIA.glob("*.m3u")):
            destino = destino_dir / origem.name
            texto = origem.read_text(encoding="utf-8")
            corpo = texto.split("\n", 1)[1] if "\n" in texto else ""
            nova = m.EPG_HEADER + "\n" + corpo
            if salvar_texto(destino, nova):
                alterados.add(rel(destino))


# ---------------------------------------------------------------------------
# Detecção de país e teste HTTP dos streams
# ---------------------------------------------------------------------------
def detectar_pais() -> str:
    try:
        if requests is not None:
            r = requests.get("https://ipinfo.io/json", timeout=6)
            if r.ok:
                return str(r.json().get("country") or "").upper()
        else:
            req = urllib.request.Request("https://ipinfo.io/json", headers={"User-Agent": UA_BROWSER})
            with urllib.request.urlopen(req, timeout=6) as resp:
                return str(json.loads(resp.read().decode("utf-8", "replace")).get("country") or "").upper()
    except Exception:
        pass
    return ""


def headers_de_directivas(directives: list[str] | None) -> dict[str, str]:
    headers: dict[str, str] = {}
    for d in directives or []:
        s = str(d or "").strip()
        if s.startswith("#EXTVLCOPT:"):
            kv = s[len("#EXTVLCOPT:"):]
            if "=" not in kv:
                continue
            k, v = kv.split("=", 1)
            k = k.strip().lower()
            v = v.strip()
            if not v:
                continue
            if k == "http-user-agent":
                headers["User-Agent"] = v
            elif k in ("http-referrer", "http-referer"):
                headers["Referer"] = v
            elif k == "http-origin":
                headers["Origin"] = v
    return headers


def _sessao_thread():
    sess = getattr(_thread_local, "session", None)
    if sess is None:
        if requests is None:
            return None
        sess = requests.Session()
        sess.trust_env = False
        sess.verify = False
        adapter = HTTPAdapter(pool_connections=4, pool_maxsize=4, max_retries=0)
        sess.mount("http://", adapter)
        sess.mount("https://", adapter)
        sess.headers.update({
            "User-Agent": UA_BROWSER,
            "Accept": "*/*",
            "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.7",
        })
        _thread_local.session = sess
    return sess


def _tags_html(body: bytes) -> bool:
    inicio = body[:512].lstrip().lower()
    return inicio.startswith(b"<!doctype html") or inicio.startswith(b"<html") or b"<html" in inicio


def testar_url(
    url: str,
    directives: list[str] | None = None,
    timeout: float = TIMEOUT_PADRAO,
    pais_egresso: str = "",
) -> tuple[str, str, int]:
    """Retorna (estado, motivo, codigo_http). estado: ok | falha | inconclusivo."""
    url = (url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        return "falha", "url_invalida", 0
    if "videos.ebc.com.br/geo/" in url.lower() and pais_egresso.upper() != "BR":
        return "inconclusivo", "geo_nao_testado", 0

    headers = headers_de_directivas(directives)
    headers.setdefault("User-Agent", UA_BROWSER)
    headers["Range"] = "bytes=0-8191"

    if requests is None:
        return _testar_url_urllib(url, headers, timeout)

    sess = _sessao_thread()
    resp = None
    try:
        resp = sess.get(
            url,
            headers=headers,
            timeout=(min(4.0, timeout), timeout),
            allow_redirects=True,
            stream=True,
        )
        code = int(resp.status_code)
        if code in (404, 410):
            return "falha", f"http_{code}", code
        if code >= 400:
            return "inconclusivo", f"http_{code}", code
        if not (200 <= code < 400):
            return "inconclusivo", f"http_{code}", code

        ctype = (resp.headers.get("Content-Type") or "").lower()
        lower_url = url.lower()
        eh_hls = (
            ".m3u8" in lower_url
            or ".m3u" in urlsplit(lower_url).path
            or "mpegurl" in ctype
        )
        eh_mpd = ".mpd" in lower_url or "dash+xml" in ctype
        if eh_hls or eh_mpd:
            body = b""
            inicio_leitura = time.monotonic()
            for chunk in resp.iter_content(4096):
                if not chunk:
                    continue
                body += chunk
                if len(body) >= 8192 or time.monotonic() - inicio_leitura > max(4.0, timeout):
                    break
            if eh_hls:
                inicio = body.lstrip(b"\xef\xbb\xbf \t\r\n")
                if inicio.startswith(b"#EXTM3U"):
                    return "ok", "ok", code
                if _tags_html(body):
                    return "inconclusivo", "html_em_vez_de_m3u8", code
                return "inconclusivo", "resposta_hls_inesperada", code
            xml = body.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
            if b"<mpd" in xml or b":mpd" in xml or (xml.startswith(b"<?xml") and b"mpd" in xml):
                return "ok", "ok", code
            return "inconclusivo", "resposta_mpd_inesperada", code
        return "ok", "ok", code
    except Exception as exc:  # noqa: BLE001
        return _classificar_excecao(exc)
    finally:
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


def _classificar_excecao(exc: Exception) -> tuple[str, str, int]:
    nome = type(exc).__name__
    txt = str(exc).lower()
    if nome in ("InvalidURL", "MissingSchema", "InvalidSchema", "URLRequired"):
        return "falha", "url_invalida", 0
    if nome in ("Timeout", "ConnectTimeout", "ReadTimeout") or "timed out" in txt or "timeout" in txt:
        return "inconclusivo", "timeout", 0
    if "ssl" in nome.lower() or "certificate" in txt:
        return "inconclusivo", "ssl", 0
    if nome == "TooManyRedirects":
        return "inconclusivo", "redirecionamentos", 0
    tokens_dns = (
        "failed to resolve",
        "name or service not known",
        "nodename nor servname",
        "no address associated with hostname",
        "errno -2",
        "errno -3",
        "errno 7",
        "temporary failure in name resolution",
    )
    if any(t in txt for t in tokens_dns):
        return "falha", "dns_inexistente", 0
    tokens_recusa = (
        "connection refused",
        "errno 111",
        "econnrefused",
    )
    if any(t in txt for t in tokens_recusa) or isinstance(exc, ConnectionRefusedError):
        return "falha", "conexao_recusada", 0
    if nome in ("ConnectionError", "ChunkedEncodingError", "ContentDecodingError"):
        return "inconclusivo", "conexao", 0
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "inconclusivo", "timeout", 0
    return "inconclusivo", f"erro_{nome}", 0


def _testar_url_urllib(url: str, headers: dict[str, str], timeout: float) -> tuple[str, str, int]:
    """Fallback sem requests (mesma classificação conservadora)."""
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            code = int(getattr(resp, "status", 200))
            if code in (404, 410):
                return "falha", f"http_{code}", code
            if code >= 400:
                return "inconclusivo", f"http_{code}", code
            ctype = (resp.headers.get("Content-Type") or "").lower()
            lower_url = url.lower()
            eh_hls = ".m3u8" in lower_url or ".m3u" in urlsplit(lower_url).path or "mpegurl" in ctype
            eh_mpd = ".mpd" in lower_url or "dash+xml" in ctype
            if eh_hls or eh_mpd:
                body = resp.read(8192)
                if eh_hls:
                    inicio = body.lstrip(b"\xef\xbb\xbf \t\r\n")
                    if inicio.startswith(b"#EXTM3U"):
                        return "ok", "ok", code
                    if _tags_html(body):
                        return "inconclusivo", "html_em_vez_de_m3u8", code
                    return "inconclusivo", "resposta_hls_inesperada", code
                xml = body.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
                if b"<mpd" in xml or b":mpd" in xml or (xml.startswith(b"<?xml") and b"mpd" in xml):
                    return "ok", "ok", code
                return "inconclusivo", "resposta_mpd_inesperada", code
            return "ok", "ok", code
    except urllib.error.HTTPError as exc:
        code = int(exc.code)
        if code in (404, 410):
            return "falha", f"http_{code}", code
        return "inconclusivo", f"http_{code}", code
    except urllib.error.URLError as exc:
        motivo = exc.reason
        if isinstance(motivo, ConnectionRefusedError):
            return "falha", "conexao_recusada", 0
        if isinstance(motivo, socket.gaierror):
            txt = str(motivo).lower()
            tokens = ("name or service not known", "nodename nor servname", "no address associated", "-2", "-3", "-5")
            if any(t in txt for t in tokens):
                return "falha", "dns_inexistente", 0
        if isinstance(motivo, (TimeoutError, socket.timeout)):
            return "inconclusivo", "timeout", 0
        return "inconclusivo", "conexao", 0
    except (TimeoutError, socket.timeout):
        return "inconclusivo", "timeout", 0
    except ValueError:
        return "falha", "url_invalida", 0
    except Exception as exc:  # noqa: BLE001
        return _classificar_excecao(exc)


def testar_lote(
    itens: list[tuple[str, list[str] | None]],
    workers: int,
    timeout: float,
    pais_egresso: str,
    rotulo: str,
) -> dict[str, tuple[str, str, int]]:
    total = len(itens)
    resultados: dict[str, tuple[str, str, int]] = {}
    if total == 0:
        return resultados
    t0 = time.time()
    ultimo_log = t0
    print(f"  Testando {total} URL(s) {rotulo} (workers={workers}, timeout={timeout:g}s)...", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, total))) as ex:
        futuros = {
            ex.submit(testar_url, url, directives, timeout, pais_egresso): url
            for url, directives in itens
        }
        for i, fut in enumerate(concurrent.futures.as_completed(futuros), 1):
            url = futuros[fut]
            try:
                resultados[url] = fut.result()
            except Exception as exc:  # noqa: BLE001
                resultados[url] = ("inconclusivo", f"erro_{type(exc).__name__}", 0)
            agora = time.time()
            if i == total or i % 2000 == 0 or agora - ultimo_log >= 20:
                print(f"    ... {i}/{total} ({agora - t0:.1f}s)", flush=True)
                ultimo_log = agora
    return resultados


# ---------------------------------------------------------------------------
# Metadados derivados (VOD, internacional, manifesto)
# ---------------------------------------------------------------------------
def _stats_vod(caminho: Path, entradas: list) -> dict:
    return {
        "entradas": len(entradas),
        "filmes": sum(1 for e in entradas if e.get("tvg-type") == "movie"),
        "episodios": sum(1 for e in entradas if e.get("tvg-type") == "series"),
        "conteudos": len({
            RE_SUFIXO_EP.sub("", (e.get("tvg-id") or "").strip()) for e in entradas
        }),
        "bytes": caminho.stat().st_size if caminho.is_file() else 0,
    }


def recalcular_indice_vod() -> bool:
    if not VOD_INDEX.is_file():
        return False
    indice = carregar_json(VOD_INDEX, None)
    if not isinstance(indice, dict):
        return False
    antes = json.dumps(indice, ensure_ascii=False, sort_keys=True)
    cache: dict[str, list] = {}

    def entradas_de(caminho_rel: str) -> list:
        if caminho_rel not in cache:
            caminho = ROOT / caminho_rel
            cache[caminho_rel] = m.parse_m3u_file(caminho) if caminho.is_file() else []
        return cache[caminho_rel]

    def aplicar_stats(destino: dict, caminho_rel: str) -> dict:
        caminho = ROOT / caminho_rel
        stats = _stats_vod(caminho, entradas_de(caminho_rel))
        for k, v in stats.items():
            destino[k] = v
        return stats

    for fonte in indice.get("fontes") or []:
        if not isinstance(fonte, dict) or not fonte.get("caminho"):
            continue
        aplicar_stats(fonte, fonte["caminho"])
        for cat in fonte.get("categorias") or []:
            if isinstance(cat, dict) and cat.get("caminho"):
                aplicar_stats(cat, cat["caminho"])
    completa = indice.get("completa")
    stats_completa = None
    if isinstance(completa, dict) and completa.get("caminho"):
        stats_completa = aplicar_stats(completa, completa["caminho"])
        for campo, chave in (
            ("total_entradas", "entradas"),
            ("total_filmes", "filmes"),
            ("total_episodios", "episodios"),
            ("total_conteudos", "conteudos"),
        ):
            indice[campo] = stats_completa[chave]
    for cat in indice.get("categorias") or []:
        if not isinstance(cat, dict) or not cat.get("caminho"):
            continue
        stats = aplicar_stats(cat, cat["caminho"])
        contagem: Counter[str] = Counter()
        for e in entradas_de(cat["caminho"]):
            mm = re.match(r"^([a-z]+)-vod-", (e.get("tvg-id") or "").strip())
            if mm:
                contagem[mm.group(1)] += 1
        ordem = [f.get("id") for f in (indice.get("fontes") or []) if isinstance(f, dict)]
        ids = [sid for sid in ordem if sid in contagem] + sorted(
            sid for sid in contagem if sid not in ordem
        )
        cat["por_fonte"] = [{"id": sid, "entradas": contagem[sid]} for sid in ids]
        for sub in cat.get("subcategorias") or []:
            if not isinstance(sub, dict) or not sub.get("caminho"):
                continue
            aplicar_stats(sub, sub["caminho"])
            contagem_sub: Counter[str] = Counter()
            for e in entradas_de(sub["caminho"]):
                mm = re.match(r"^([a-z]+)-vod-", (e.get("tvg-id") or "").strip())
                if mm:
                    contagem_sub[mm.group(1)] += 1
            ids_sub = [sid for sid in ordem if sid in contagem_sub] + sorted(
                sid for sid in contagem_sub if sid not in ordem
            )
            sub["por_fonte"] = [{"id": sid, "entradas": contagem_sub[sid]} for sid in ids_sub]
    depois = json.dumps(indice, ensure_ascii=False, sort_keys=True)
    if depois == antes:
        return False
    salvar_texto(VOD_INDEX, json.dumps(indice, ensure_ascii=False, indent=2) + "\n")
    return True


def atualizar_indice_internacional() -> bool:
    """Recalcula contagens e recria o ZIP após remoções/restaurações internacionais."""
    if not INTL_INDEX.is_file():
        return False
    indice = carregar_json(INTL_INDEX, None)
    if not isinstance(indice, dict):
        return False
    antes = json.dumps(indice, ensure_ascii=False, sort_keys=True)
    cache: dict[str, list] = {}

    def entradas_de(caminho_rel: str) -> list:
        if caminho_rel not in cache:
            caminho = ROOT / caminho_rel
            cache[caminho_rel] = m.parse_m3u_file(caminho) if caminho.is_file() else []
        return cache[caminho_rel]

    total_listas = total_canais = 0
    for lang in indice.get("idiomas") or []:
        if not isinstance(lang, dict):
            continue
        soma_lang = 0
        paises = lang.get("paises") or []
        for pais in paises:
            if not isinstance(pais, dict) or not pais.get("caminho"):
                continue
            entradas = entradas_de(pais["caminho"])
            tipos = Counter((e.get("tipo") or "") for e in entradas)
            fontes = Counter((e.get("fonte") or "") for e in entradas if e.get("fonte"))
            pais["canais"] = len(entradas)
            pais["publicos"] = tipos.get("publico", 0)
            pais["comunitarios"] = tipos.get("comunitario", 0)
            pais["fontes"] = dict(sorted(fontes.items()))
            soma_lang += len(entradas)
        lang["total_listas"] = len(paises)
        lang["total_canais"] = soma_lang
        if lang.get("caminho_completo"):
            lang["total_canais_completo"] = len(entradas_de(lang["caminho_completo"]))
        total_listas += len(paises)
        total_canais += soma_lang
    indice["total_idiomas"] = len(indice.get("idiomas") or [])
    indice["total_listas"] = total_listas
    indice["total_canais"] = total_canais
    if indice.get("caminho_todas"):
        indice["total_canais_todas"] = len(entradas_de(indice["caminho_todas"]))
    # Só reconstrói o ZIP se os M3Us/índice mudaram de fato.
    mudou_conteudo = json.dumps(indice, ensure_ascii=False, sort_keys=True) != antes
    arquivos_intl = sorted(INTL_DIR.rglob("*.m3u")) if INTL_DIR.is_dir() else []
    import atualizar_internacional as ai  # import tardio: reutiliza o gerador do ZIP

    zip_info = None
    try:
        zip_info = (ai.ZIP_PATH.stat().st_size, ai.ZIP_PATH.stat().st_mtime)
    except OSError:
        pass
    precisa_zip = mudou_conteudo or not ai.ZIP_PATH.is_file() or zip_info is None
    if not precisa_zip and arquivos_intl:
        # Se algum M3U for mais novo que o ZIP, recria.
        mtime_zip = ai.ZIP_PATH.stat().st_mtime
        precisa_zip = any(p.stat().st_mtime > mtime_zip for p in arquivos_intl)
    if not mudou_conteudo and not precisa_zip:
        return False
    indice_sem_tam = dict(indice)
    indice_sem_tam.pop("tamanho_zip_bytes", None)
    indice_bytes = (json.dumps(indice_sem_tam, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    tamanho = ai.criar_pacote_zip(
        indice_bytes,
        len(indice.get("idiomas") or []),
        total_listas,
        total_canais,
        int(indice.get("total_canais_todas") or 0),
    )
    indice["tamanho_zip_bytes"] = tamanho
    salvar_texto(INTL_INDEX, json.dumps(indice, ensure_ascii=False, indent=2) + "\n")
    return True


def atualizar_manifesto_br() -> bool:
    if not MANIFESTO.is_file():
        return False
    manifesto = carregar_json(MANIFESTO, None)
    if not isinstance(manifesto, dict):
        return False
    antes = json.dumps(manifesto, ensure_ascii=False, sort_keys=True)
    listas_geradas = manifesto.get("listas_geradas")
    if not isinstance(listas_geradas, dict):
        listas_geradas = {}
        manifesto["listas_geradas"] = listas_geradas
    for nome in PRINCIPAIS_BR:
        caminho = LISTAS_DIR / nome
        base = nome[:-4]
        if caminho.is_file():
            listas_geradas[base] = len(m.parse_m3u_file(caminho))
    if json.dumps(manifesto, ensure_ascii=False, sort_keys=True) == antes:
        return False
    salvar_texto(MANIFESTO, json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n")
    return True


# ---------------------------------------------------------------------------
# Estado, arquivos arquivados e LEIA-ME
# ---------------------------------------------------------------------------
def carregar_estado() -> dict:
    dados = carregar_json(ESTADO_PATH, None)
    if not isinstance(dados, dict):
        dados = {}
    entradas = dados.get("entradas")
    if not isinstance(entradas, dict):
        entradas = {}
    dados["schema"] = 1
    dados["entradas"] = entradas
    return dados


def gerar_arquivos_arquivadas(entradas: dict[str, dict], hoje_iso: str) -> None:
    ARQ_DIR.mkdir(parents=True, exist_ok=True)
    blocos_por_grupo: dict[str, list[tuple[str, str, list[str]]]] = defaultdict(list)
    contagem_grupo: Counter[str] = Counter()
    for url, rec in entradas.items():
        if not isinstance(rec, dict) or not rec.get("arquivada"):
            continue
        grupo = rec.get("grupo") if rec.get("grupo") in ARQ_POR_GRUPO else "canais-brasil"
        variantes = rec.get("variantes") or []
        if not variantes or not isinstance(variantes[0], list):
            continue
        blocos_por_grupo[grupo].append((str(rec.get("nome") or ""), url, variantes[0]))
        contagem_grupo[grupo] += 1
    for grupo in GRUPO_ORDEM:
        itens = sorted(
            blocos_por_grupo.get(grupo, []),
            key=lambda x: (m.norm_text(x[0]), x[1]),
        )
        linhas = ["#EXTM3U"]
        for _nome, _url, bloco in itens:
            linhas.extend(bloco)
        salvar_texto(ARQ_DIR / ARQ_POR_GRUPO[grupo], "\n".join(linhas) + "\n")

    total = sum(contagem_grupo.values())
    leia_me = "\n".join([
        "# Listas arquivadas automaticamente",
        "",
        f"Atualizado em: {hoje_iso}",
        f"Total de entradas arquivadas: {total}",
        "",
        "Arquivos (M3U padrão, com os blocos originais das entradas removidas):",
        f"- `canais-brasil.m3u`: {contagem_grupo.get('canais-brasil', 0)} entrada(s) de TV/rádio do Brasil",
        f"- `vod.m3u`: {contagem_grupo.get('vod', 0)} entrada(s) de filmes/séries (VOD)",
        f"- `internacional.m3u`: {contagem_grupo.get('internacional', 0)} entrada(s) internacionais",
        "",
        "Como funciona:",
        "- O monitor `scripts/monitorar_listas.py` testa diariamente as URLs ativas de todas as listas.",
        "- Falhas definitivas (HTTP 404/410, DNS inexistente, conexão recusada) contam por dia;",
        "  após N dias consecutivos com falha (padrão: 3), a entrada vai para o arquivo correspondente",
        "  e é retirada de todas as listas ativas em que aparecia.",
        "- Respostas incertas (HTTP 401/403/429/451/5xx, timeout, reset/SSL, bloqueio geográfico)",
        "  são registradas como inconclusivas e NÃO arquivam a entrada.",
        "- Antes de contar a falha, o monitor procura um link alternativo atualizado do mesmo",
        "  canal nas fontes em cache, testa os candidatos e troca a URL nas listas ativas",
        "  preservando nome, tvg-id, logo, grupo e EPG (se houver link funcionando a entrada",
        "  continua disponível, sem esperar o arquivamento).",
        "- Uma vez por semana as entradas arquivadas são testadas de novo; as que voltarem a",
        "  responder são devolvidas automaticamente às listas de origem.",
        "- Estado e contadores por entrada ficam em `dados/saude_listas.json`.",
        "",
        "Revisão manual/forçada:",
        "```bash",
        "python3 scripts/monitorar_listas.py --retestar-arquivadas",
        "```",
        "",
    ])
    salvar_texto(ARQ_DIR / "LEIA-ME.md", leia_me)


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------
def parse_grupos(valor: str) -> set[str]:
    if not valor or valor.strip().lower() in ("todos", "all"):
        return set(GRUPO_ORDEM)
    grupos: set[str] = set()
    for parte in valor.split(","):
        chave = parte.strip().lower()
        if not chave:
            continue
        if chave in ("todos", "all"):
            return set(GRUPO_ORDEM)
        if chave not in GRUPOS:
            raise SystemExit(f"Grupo desconhecido: {parte!r} (use br, vod, internacional ou todos)")
        grupos.add(GRUPOS[chave])
    return grupos or set(GRUPO_ORDEM)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limite-falhas", type=int, default=None,
                    help=f"Dias consecutivos com falha definitiva para arquivar (padrão: {LIMITE_PADRAO}).")
    ap.add_argument("--workers", type=int, default=WORKERS_PADRAO,
                    help=f"Conexões simultâneas nos testes (padrão: {WORKERS_PADRAO}).")
    ap.add_argument("--timeout", type=float, default=TIMEOUT_PADRAO,
                    help=f"Timeout de leitura por URL em segundos (padrão: {TIMEOUT_PADRAO:g}).")
    ap.add_argument("--pais", default="",
                    help="País do egresso (ex.: BR). Detectado automaticamente se vazio.")
    ap.add_argument("--grupos", default="todos",
                    help="Grupos a processar: todos (padrão), br, vod, internacional (aceita lista com vírgulas).")
    ap.add_argument("--retestar-arquivadas", action="store_true",
                    help="Força agora a revisão semanal das entradas arquivadas.")
    ap.add_argument("--somente-revisao", action="store_true",
                    help="Não testa as listas ativas; faz apenas a revisão das arquivadas (com --retestar-arquivadas).")
    ap.add_argument("--limitar-testes", type=int, default=0,
                    help="Limita a quantidade de URLs ativas testadas (0 = todas). Útil para diagnóstico.")
    ap.add_argument("--sem-recuperar-links", action="store_true",
                    help="Não procura links alternativos para as URLs com falha definitiva.")
    ap.add_argument("--limite-candidatos-recuperacao", type=int, default=0,
                    help="Limita os links alternativos testados por execução (0 = sem limite).")
    ap.add_argument("--verbose", action="store_true", help="Mostra exemplos de falhas/arquivamentos.")
    args = ap.parse_args()

    t0 = time.time()
    hoje = hoje_brt()
    hoje_iso = hoje.isoformat()
    grupos = parse_grupos(args.grupos)
    estado = carregar_estado()
    entradas_estado: dict[str, dict] = estado["entradas"]
    limite = int(args.limite_falhas if args.limite_falhas is not None
                 else estado.get("limite_falhas") or LIMITE_PADRAO)
    if limite < 1:
        raise SystemExit("--limite-falhas deve ser >= 1")
    pais = (args.pais or "").strip().upper()
    if not pais:
        pais = detectar_pais()

    print("=== Monitor de saúde das listas ===", flush=True)
    print(f"Data (BRT): {hoje_iso} | Egresso: {pais or 'desconhecido'} | Limite de falhas: {limite} dia(s)", flush=True)
    print(f"Grupos: {', '.join(g for g in GRUPO_ORDEM if g in grupos)}", flush=True)

    arquivos = arquivos_ativos(grupos)
    info_ativas = coletar_ativas(arquivos)
    n_arquivadas_antes = sum(1 for r in entradas_estado.values() if isinstance(r, dict) and r.get("arquivada"))
    print(f"Listas ativas: {len(arquivos)} arquivo(s), {len(info_ativas)} URL(s) única(s) (arquivadas no estado: {n_arquivadas_antes})", flush=True)

    alterados: set[str] = set()
    # 0) Entradas restauradas (fixadas): se o gerador deixou de incluí-las nas
    # listas novas, recoloca os blocos originais para que a restauração persista.
    fixadas_reinseridas = 0
    for url, rec in list(entradas_estado.items()):
        if not isinstance(rec, dict) or rec.get("arquivada") or not rec.get("fixada"):
            continue
        if url in info_ativas:
            continue
        if restaurar_url(url, rec, alterados):
            arquivos_rec = [r for r in (rec.get("arquivos") or {}) if (ROOT / r).is_file()]
            info_ativas[url] = {
                "grupo": rec.get("grupo") if rec.get("grupo") in GRUPO_ORDEM else "canais-brasil",
                "nome": rec.get("nome") or "",
                "attrs": dict(rec.get("attrs") or {}) if isinstance(rec.get("attrs"), dict) else {},
                "directives": _directivas_da_variante(rec),
                "arquivos": arquivos_rec,
            }
            fixadas_reinseridas += 1
        else:
            # Arquivo de origem sumiu ou o tvg-id já foi ocupado por outro stream:
            # a fixação antiga não faz mais sentido.
            del entradas_estado[url]
    if fixadas_reinseridas:
        print(f"Entradas restauradas recolocadas nas listas (não vieram do gerador): {fixadas_reinseridas}", flush=True)

    # 1) URLs arquivadas que reapareceram em listas regeneradas: remover de novo,
    # atualizando as ocorrências atuais quando existirem.
    reaparecidas = [
        u for u in info_ativas
        if isinstance(entradas_estado.get(u), dict) and entradas_estado[u].get("arquivada")
    ]
    if reaparecidas:
        removidos_reap = remover_urls(set(reaparecidas), info_ativas, entradas_estado, hoje_iso, alterados)
        print(f"Entradas arquivadas que reapareceram nas listas: {len(reaparecidas)} removida(s) de novo", flush=True)
        if args.verbose and reaparecidas[:5]:
            print(f"  Exemplos: {', '.join(reaparecidas[:5])}", flush=True)

    # 2) Teste das URLs ativas (exceto arquivadas)
    def chaves_ativas() -> list[str]:
        return [
            u for u in info_ativas
            if not (isinstance(entradas_estado.get(u), dict) and entradas_estado[u].get("arquivada"))
        ]

    ativas = chaves_ativas()
    if args.somente_revisao:
        ativas = []
    if args.limitar_testes > 0:
        ativas = ativas[:args.limitar_testes]
    itens_ativos = [(u, info_ativas[u].get("directives")) for u in ativas]
    resultados_ativos = testar_lote(itens_ativos, args.workers, args.timeout, pais, "ativas")

    # 2b) Recuperação automática de links alternativos para falhas definitivas
    substituicoes_aplicadas: dict[str, dict] = {}
    escolhas_recuperacao: dict[str, dict] = {}
    registros_recuperacao: list[dict] = []
    recuperacao_testadas = 0
    if not args.sem_recuperar_links and ativas:
        falhas_recuperaveis = [
            u for u in ativas
            if (resultados_ativos.get(u) or ("", "", 0))[0] == "falha"
            and (info_ativas.get(u) or {}).get("grupo") in ("canais-brasil", "internacional")
        ]
        if falhas_recuperaveis:
            bloqueadas = {
                u for u, r in entradas_estado.items()
                if isinstance(r, dict) and r.get("arquivada")
            }
            bloqueadas.update(falhas_recuperaveis)
            planos = rec_links.planejar_candidatos(falhas_recuperaveis, info_ativas, bloqueadas)
            itens_candidatos = rec_links.itens_de_teste(planos)
            if args.limite_candidatos_recuperacao > 0:
                itens_candidatos = itens_candidatos[:args.limite_candidatos_recuperacao]
            if itens_candidatos:
                print(
                    f"  Buscando links alternativos: {len(planos)} canal(is) com falha, "
                    f"{len(itens_candidatos)} candidato(s) para testar...",
                    flush=True,
                )
                resultados_candidatos = testar_lote(
                    itens_candidatos, args.workers, args.timeout, pais, "candidatos alternativos"
                )
                recuperacao_testadas = len(itens_candidatos)
                escolhas_recuperacao = rec_links.escolher_substituicoes(planos, resultados_candidatos)
                if escolhas_recuperacao:
                    substituicoes_aplicadas = rec_links.aplicar_substituicoes(
                        escolhas_recuperacao, info_ativas, alterados
                    )
                    for antiga, info_sub in substituicoes_aplicadas.items():
                        cand = escolhas_recuperacao[antiga]
                        info_antiga = info_ativas.get(antiga) or {}
                        registros_recuperacao.append({
                            "data": hoje_iso,
                            "url_antiga": antiga,
                            "url_nova": cand["url"],
                            "nome": info_antiga.get("nome") or cand.get("nome") or "",
                            "grupo": info_antiga.get("grupo") or "canais-brasil",
                            "origem": cand.get("origem") or "",
                            "origem_arquivo": cand.get("origem_arquivo") or "",
                            "arquivos": info_sub.get("arquivos") or [],
                            "ocorrencias": info_sub.get("ocorrencias") or 0,
                        })
                    rec_links.registrar_historico(estado, registros_recuperacao)
                    print(
                        f"Links substituídos automaticamente: {len(substituicoes_aplicadas)}",
                        flush=True,
                    )
                    if args.verbose:
                        for r in registros_recuperacao[:10]:
                            print(
                                f"  - [{r['grupo']}] {r['nome']}: {r['url_antiga'][:80]} -> "
                                f"{r['url_nova'][:80]} ({r['origem']})",
                                flush=True,
                            )
                else:
                    print("Links alternativos funcionando encontrados: 0", flush=True)

    contagem_estado = Counter()
    por_grupo: dict[str, Counter] = defaultdict(Counter)
    recuperadas_por_grupo: Counter[str] = Counter()
    for u in ativas:
        res = resultados_ativos.get(u)
        if res is None:
            continue
        estado_res, motivo, code = res
        contagem_estado[estado_res] += 1
        grupo = info_ativas[u].get("grupo") or "canais-brasil"
        por_grupo[grupo][estado_res] += 1
        if u in substituicoes_aplicadas:
            # A URL antiga foi trocada por um link testado e funcionando; não conta falha.
            entradas_estado.pop(u, None)
            recuperadas_por_grupo[grupo] += 1
            continue
        rec_existente = entradas_estado.get(u)
        if estado_res == "ok":
            if isinstance(rec_existente, dict) and not rec_existente.get("arquivada"):
                if rec_existente.get("fixada"):
                    rec_existente["status"] = "ok"
                    rec_existente["codigo"] = code
                    rec_existente["ultima_verificacao"] = hoje_iso
                    rec_existente["falhas"] = 0
                    rec_existente.pop("ultima_falha", None)
                else:
                    del entradas_estado[u]
        elif estado_res == "falha":
            rec_est = rec_existente if isinstance(rec_existente, dict) else {}
            rec_est["grupo"] = grupo
            rec_est["nome"] = info_ativas[u].get("nome") or rec_est.get("nome") or ""
            attrs_atuais = info_ativas[u].get("attrs")
            if isinstance(attrs_atuais, dict) and attrs_atuais:
                rec_est["attrs"] = dict(attrs_atuais)
            rec_est["status"] = motivo
            rec_est["codigo"] = code
            rec_est["ultima_verificacao"] = hoje_iso
            falhas = int(rec_est.get("falhas") or 0)
            if rec_est.get("ultima_falha") != hoje_iso:
                falhas += 1
                rec_est["ultima_falha"] = hoje_iso
            rec_est["falhas"] = falhas
            entradas_estado[u] = rec_est
        else:  # inconclusivo
            if isinstance(rec_existente, dict) and not rec_existente.get("arquivada"):
                rec_existente["status"] = motivo
                rec_existente["codigo"] = code
                rec_existente["ultima_verificacao"] = hoje_iso

    novas_arquivadas = sorted(
        u for u in ativas
        if isinstance(entradas_estado.get(u), dict)
        and not entradas_estado[u].get("arquivada")
        and int(entradas_estado[u].get("falhas") or 0) >= limite
    )
    if novas_arquivadas:
        for u in novas_arquivadas:
            rec = entradas_estado[u]
            rec["arquivada"] = True
            rec["arquivada_em"] = hoje_iso
            rec.pop("fixada", None)
        remover_urls(set(novas_arquivadas), info_ativas, entradas_estado, hoje_iso, alterados)
        print(f"Novas entradas arquivadas: {len(novas_arquivadas)}", flush=True)
        if args.verbose:
            for u in novas_arquivadas[:10]:
                rec = entradas_estado.get(u) or {}
                print(f"  - [{rec.get('grupo')}] {rec.get('nome')} ({rec.get('falhas')} falha(s), {rec.get('status')}) {u[:100]}", flush=True)
    else:
        print("Novas entradas arquivadas: 0", flush=True)

    # 3) Revisão semanal das entradas já arquivadas
    arquivadas_existentes = [
        u for u, r in entradas_estado.items()
        if isinstance(r, dict) and r.get("arquivada")
    ]
    proxima = str(estado.get("proxima_revisao_arquivadas") or "")
    revisao_devida = False
    if args.retestar_arquivadas:
        revisao_devida = True
    elif arquivadas_existentes:
        if not proxima:
            revisao_devida = True
        else:
            try:
                revisao_devida = date.fromisoformat(proxima) <= hoje
            except ValueError:
                revisao_devida = True

    restauradas: list[str] = []
    contagem_revisao = Counter()
    if revisao_devida:
        novas_set = set(novas_arquivadas)
        para_revisar = [
            u for u in arquivadas_existentes
            if u not in novas_set and isinstance(entradas_estado.get(u), dict)
        ]
        itens_revisao = [
            (u, _directivas_da_variante(entradas_estado[u]))
            for u in para_revisar
        ]
        resultados_revisao = testar_lote(
            itens_revisao, args.workers, args.timeout, pais, "arquivadas (revisão semanal)"
        )
        for u, res in resultados_revisao.items():
            estado_res, motivo, code = res
            contagem_revisao[estado_res] += 1
            rec = entradas_estado.get(u)
            if not isinstance(rec, dict):
                continue
            if estado_res == "ok":
                if restaurar_url(u, rec, alterados):
                    restauradas.append(u)
                    # Fica "fixada": se o gerador não trouxer mais a URL, o monitor
                    # recoloca o bloco original nas listas nas próximas execuções.
                    rec["arquivada"] = False
                    rec["fixada"] = True
                    rec.pop("arquivada_em", None)
                    rec["restaurada_em"] = hoje_iso
                    rec["falhas"] = 0
                    rec.pop("ultima_falha", None)
                    rec["status"] = "ok"
                    rec["codigo"] = code
                    rec["ultima_verificacao"] = hoje_iso
                else:
                    # já existe outro stream com o mesmo tvg-id ou o arquivo
                    # de origem não existe mais: entrada antiga fica obsoleta.
                    del entradas_estado[u]
            elif estado_res == "falha":
                rec["status"] = motivo
                rec["codigo"] = code
                rec["ultima_verificacao"] = hoje_iso
                falhas = int(rec.get("falhas") or 0)
                if rec.get("ultima_falha") != hoje_iso:
                    falhas += 1
                    rec["ultima_falha"] = hoje_iso
                rec["falhas"] = falhas
            else:
                rec["status"] = motivo
                rec["codigo"] = code
                rec["ultima_verificacao"] = hoje_iso
        print(
            f"Revisão semanal das arquivadas: testadas={len(para_revisar)}, "
            f"ok={contagem_revisao.get('ok', 0)}, restauradas={len(restauradas)}, "
            f"falhas={contagem_revisao.get('falha', 0)}, "
            f"inconclusivas={contagem_revisao.get('inconclusivo', 0)}",
            flush=True,
        )
        if args.verbose:
            for u in restauradas[:10]:
                print(f"  Restaurada: {u[:120]}", flush=True)
        estado["ultima_revisao_arquivadas"] = hoje_iso
        estado["proxima_revisao_arquivadas"] = (hoje + timedelta(days=DIAS_REVISAO_PADRAO)).isoformat()
    elif not arquivadas_existentes:
        # mantém a próxima revisão "rolante" quando não há arquivadas
        if not proxima or proxima < hoje_iso:
            estado["proxima_revisao_arquivadas"] = (hoje + timedelta(days=DIAS_REVISAO_PADRAO)).isoformat()
    else:
        print(f"Revisão semanal das arquivadas: agendada para {proxima or '?'}", flush=True)

    # 4) Sincronização e metadados derivados
    if any(r.startswith("listas-prontas/") for r in alterados):
        sincronizar_com_epg(alterados)
    if any(r.startswith("listas-prontas/vod/") for r in alterados):
        if recalcular_indice_vod():
            print("Índice VOD (dados/vod.json) recalculado.", flush=True)
    if any(r.startswith("listas-prontas/internacional/") for r in alterados):
        if atualizar_indice_internacional():
            print("Índice internacional (dados/internacional.json + ZIP) recalculado.", flush=True)
    if any(
        r in {f"listas-prontas/{n}" for n in PRINCIPAIS_BR}
        or r.startswith("listas-prontas/por-categoria/")
        for r in alterados
    ):
        if atualizar_manifesto_br():
            print("Manifesto Brasil (dados/manifesto.json) atualizado.", flush=True)

    gerar_arquivos_arquivadas(entradas_estado, hoje_iso)

    # 5) Estado final
    por_grupo_estat = {}
    for grupo in GRUPO_ORDEM:
        ativas_grupo = [u for u in ativas if (info_ativas.get(u) or {}).get("grupo") == grupo]
        c = por_grupo.get(grupo) or Counter()
        arquivadas_grupo = sum(
            1 for r in entradas_estado.values()
            if isinstance(r, dict) and r.get("arquivada") and r.get("grupo") == grupo
        )
        por_grupo_estat[grupo] = {
            "urls_testadas": len(ativas_grupo),
            "ok": c.get("ok", 0),
            "falhas": c.get("falha", 0),
            "inconclusivas": c.get("inconclusivo", 0),
            "recuperadas": recuperadas_por_grupo.get(grupo, 0),
            "arquivadas": arquivadas_grupo,
        }
    total_arquivadas = sum(
        1 for r in entradas_estado.values() if isinstance(r, dict) and r.get("arquivada")
    )
    total_fixadas = sum(
        1 for r in entradas_estado.values()
        if isinstance(r, dict) and r.get("fixada") and not r.get("arquivada")
    )
    estado.update({
        "schema": 1,
        "atualizado_em": iso_agora(),
        "limite_falhas": limite,
        "pais_egresso": pais,
        "observacao": (
            "Contadores de falhas consecutivas por URL. Entradas saudáveis (0 falhas) não "
            "ficam listadas. 'falha' = erro definitivo (HTTP 404/410, DNS inexistente, "
            "conexão recusada, URL inválida); respostas incertas/geo são 'inconclusivas' e "
            "não incrementam o contador. Antes de contar a falha, o monitor procura um link "
            "alternativo atualizado nas fontes em cache e troca a URL nas listas ativas se "
            "algum candidato responder OK (histórico em 'substituicoes'). Após atingir "
            "limite_falhas sem alternativa viável a entrada é arquivada em "
            "listas-prontas/arquivadas/ e passa por revisão semanal."
        ),
        "estatisticas": {
            "arquivos_ativos": len(arquivos),
            "urls_ativas_encontradas": len(info_ativas) - len(reaparecidas),
            "urls_testadas": len(ativas),
            "ok": contagem_estado.get("ok", 0),
            "falhas": contagem_estado.get("falha", 0),
            "inconclusivas": contagem_estado.get("inconclusivo", 0),
            "candidatos_recuperacao_testados": recuperacao_testadas,
            "links_recuperados": len(substituicoes_aplicadas),
            "reaparecidas_removidas": len(reaparecidas),
            "novas_arquivadas": len(novas_arquivadas),
            "restauradas": len(restauradas),
            "total_arquivadas": total_arquivadas,
            "total_fixadas": total_fixadas,
            "fixadas_reinseridas": fixadas_reinseridas,
            "revisao_realizada": revisao_devida,
            "revisao_testadas": sum(contagem_revisao.values()) if revisao_devida else 0,
            "revisao_ok": contagem_revisao.get("ok", 0) if revisao_devida else 0,
            "revisao_falhas": contagem_revisao.get("falha", 0) if revisao_devida else 0,
            "revisao_inconclusivas": contagem_revisao.get("inconclusivo", 0) if revisao_devida else 0,
            "por_grupo": por_grupo_estat,
        },
        "entradas": dict(sorted(entradas_estado.items())),
    })
    salvar_texto(ESTADO_PATH, json.dumps(estado, ensure_ascii=False, indent=2) + "\n")

    print(
        f"Concluído em {time.time() - t0:.1f}s: ativas ok={contagem_estado.get('ok', 0)}, "
        f"falhas={contagem_estado.get('falha', 0)}, inconclusivas={contagem_estado.get('inconclusivo', 0)}, "
        f"links recuperados={len(substituicoes_aplicadas)}; "
        f"arquivadas agora={total_arquivadas} (novas={len(novas_arquivadas)}, restauradas={len(restauradas)}), "
        f"fixadas={total_fixadas}; "
        f"falhas acumuladas={sum(1 for r in entradas_estado.values() if isinstance(r, dict) and not r.get('arquivada') and int(r.get('falhas') or 0) > 0)}",
        flush=True,
    )
    return 0


def _directivas_da_variante(rec: dict) -> list[str]:
    variantes = rec.get("variantes") or []
    if not variantes or not isinstance(variantes[0], list):
        return []
    return [
        linha.strip()
        for linha in variantes[0]
        if isinstance(linha, str) and linha.strip().startswith(("#EXTVLCOPT", "#KODIPROP", "#EXTHTTP"))
    ]


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrompido.", file=sys.stderr)
        raise SystemExit(130)
