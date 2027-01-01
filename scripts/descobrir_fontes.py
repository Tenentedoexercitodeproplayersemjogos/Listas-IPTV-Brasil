#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Descobre automaticamente novas fontes públicas/legais de canais PT-BR.

Fluxo (executado antes da coleta no workflow):
- Consulta a API de busca do GitHub por repositórios recentes com playlists
  M3U/M3U8 (consultas fixas e conservadoras).
- Só avalia repositórios com licença aberta explícita, não arquivados, não fork,
  atualizados no último ano, tamanho razoável e sem termos de conteúdo pago/VOD.
- Baixa playlists candidatas e aplica critérios estritos: sem credenciais,
  adulto, hosts bloqueados, marcas pagas e VOD; mínimo de canais legais/diretos,
  proporção mínima e pelo menos alguns links novos em relação ao projeto.
- Fontes aprovadas entram em `dados/fontes_descobertas.json` + cache em
  `dados/cache/` e passam a ser coletadas/processadas como fontes mistas.
- Candidatos rejeitados ficam registrados no manifesto (e são documentados em
  FONTES-NAO-INCLUIDAS.md pelo gerador das listas).

Uso:
    python3 scripts/descobrir_fontes.py
    python3 scripts/descobrir_fontes.py --dry-run
    python3 scripts/descobrir_fontes.py --max-repos 4 --timeout-busca 20

Variáveis opcionais:
    GITHUB_TOKEN / GH_TOKEN -> aumenta o limite da API do GitHub (recomendado no CI).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fontes_manifesto as fm  # noqa: E402
import fontes_descobertas as fd  # noqa: E402
import m3u_core as m  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "dados" / "cache"
API = "https://api.github.com"
USER_AGENT = (
    "Listas-IPTV-Brasil/1.0 (descoberta automatica de fontes publicas legais; "
    "+https://github.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil)"
)

CONSULTAS = [
    "iptv brasil legal m3u in:name,description,readme",
    '"canais publicos" m3u brasil in:name,description,readme',
    '"tv aberta" m3u in:name,description,readme',
    '"lista iptv" brasil m3u in:name,description,readme',
]

LICENCAS_ABERTAS = {
    "MIT", "Apache-2.0", "Unlicense", "CC0-1.0", "ISC", "Zlib",
    "BSD-2-Clause", "BSD-3-Clause", "MPL-2.0",
    "GPL-2.0", "GPL-3.0", "LGPL-2.1", "LGPL-3.0", "AGPL-3.0",
    "CC-BY-4.0", "CC-BY-SA-4.0",
}

TERMOS_REJEITADOS = (
    "pago", "paga", "premium", "xtream", "pirat", "hack", "crack",
    "vod", "filmes", "filmes e series", "series", "séries", "movies",
)
_TERMOS_REJEITADOS_RE = re.compile(
    r"(?<![a-z0-9])(?:pago|paga|premium|xtream|pirat\w*|hack\w*|crack\w*|"
    r"vod|filmes?|filmes\s+e\s+s[eé]ries?|s[eé]ries?|movies?)(?![a-z0-9])"
)

MAX_BYTES_REPO_KB = 15000
DIAS_ATUALIZACAO_MAX = 365
MAX_ARQUIVOS_POR_REPO = 3
PER_PAGE_BUSCA = 15


def hoje_brt() -> date:
    return datetime.now(timezone(timedelta(hours=-3))).date()


def iso_agora() -> str:
    return datetime.now(timezone(timedelta(hours=-3))).isoformat(timespec="seconds")


def _headers_api() -> dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _http_get(url: str, timeout: int, api: bool = True, max_bytes: int = 5 * 1024 * 1024) -> bytes:
    headers = _headers_api() if api else {
        "User-Agent": "Mozilla/5.0 (compatible; Listas-IPTV-Brasil/1.0)",
        "Accept": "*/*",
    }
    req = Request(url, headers=headers)
    with urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError(f"conteúdo maior que o limite ({max_bytes} bytes)")
        return data


def _get_json(url: str, timeout: int) -> dict:
    data = _http_get(url, timeout, api=True, max_bytes=8 * 1024 * 1024)
    obj = json.loads(data.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("resposta JSON inesperada")
    return obj


def _data_recente(valor: str, dias: int, hoje: date) -> bool:
    if not valor:
        return False
    try:
        dt = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (hoje - dt.astimezone(timezone(timedelta(hours=-3))).date()).days <= dias
    except ValueError:
        return False


def _data_iso(valor: str) -> str:
    if not valor:
        return ""
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return str(valor)[:10]


def _urls_existentes() -> set[str]:
    """URLs já presentes nas fontes/caches do projeto (para exigir conteúdo novo)."""
    chaves: set[str] = set()
    if CACHE.is_dir():
        for arq in sorted(CACHE.iterdir()):
            if not arq.is_file() or arq.suffix.lower() not in (".m3u", ".m3u8"):
                continue
            try:
                for e in m.parse_m3u_file(arq):
                    if e.url:
                        chaves.add(m.url_dedup_key(e.url))
            except Exception:
                continue
    fontes_dir = ROOT / "fontes" / "brasil"
    if fontes_dir.is_dir():
        for arq in sorted(fontes_dir.glob("*.m3u")):
            try:
                for e in m.parse_m3u_file(arq):
                    if e.url:
                        chaves.add(m.url_dedup_key(e.url))
            except Exception:
                continue
    return chaves


def _repos_conhecidos(manifesto: dict) -> set[str]:
    conhecidos = {str(k).lower() for k in fm.REPOS}
    conhecidos |= {str(f.get("repo", "")).lower() for f in fm.FONTES_EXCLUIDAS}
    conhecidos |= {str(f.get("repo", "")).lower() for f in manifesto.get("fontes", [])}
    conhecidos |= {str(f.get("repo", "")).lower() for f in manifesto.get("rejeitadas", [])}
    return {r for r in conhecidos if r}


def _termo_rejeitado(item: dict) -> str | None:
    texto = " ".join([
        str(item.get("full_name") or ""),
        str(item.get("description") or ""),
        " ".join(str(t) for t in (item.get("topics") or [])),
    ]).lower()
    achado = _TERMOS_REJEITADOS_RE.search(texto)
    return achado.group(0) if achado else None


def _motivo_metadados(item: dict, hoje: date) -> str | None:
    full = str(item.get("full_name") or "")
    if not full:
        return "repositório sem nome"
    if full.lower().startswith("tenentedoexercitodeproplayersemjogos/"):
        return "repositório do próprio projeto"
    if item.get("archived"):
        return "repositório arquivado"
    if item.get("disabled"):
        return "repositório desativado"
    if item.get("fork"):
        return "fork (não é a fonte original)"
    licenca = item.get("license") if isinstance(item.get("license"), dict) else {}
    spdx = str(licenca.get("spdx_id") or "").strip()
    if not spdx or spdx.upper() in ("NOASSERTION", "NONE"):
        return "sem licença aberta explícita no GitHub"
    if spdx not in LICENCAS_ABERTAS:
        return f"licença não permitida para inclusão automática ({spdx})"
    if not _data_recente(str(item.get("pushed_at") or item.get("updated_at") or ""), DIAS_ATUALIZACAO_MAX, hoje):
        return f"sem atualização há mais de {DIAS_ATUALIZACAO_MAX} dias"
    try:
        tamanho = int(item.get("size") or 0)
    except (TypeError, ValueError):
        tamanho = 0
    if tamanho > MAX_BYTES_REPO_KB:
        return f"repositório grande demais ({tamanho} KB; máximo {MAX_BYTES_REPO_KB} KB)"
    termo = _termo_rejeitado(item)
    if termo:
        return f"nome/descrição indica conteúdo pago/VOD ou suspeito ({termo!r})"
    return None


def _listar_candidatos_arquivo(item: dict, timeout: int) -> tuple[list[dict], str]:
    full = str(item.get("full_name") or "")
    branch = str(item.get("default_branch") or "main")
    url = f"{API}/repos/{full}/git/trees/{quote(branch, safe='')}?recursive=1"
    try:
        arvore = _get_json(url, timeout)
    except Exception as exc:  # noqa: BLE001
        return [], f"não foi possível listar arquivos: {exc}"
    blobs = []
    for node in arvore.get("tree") or []:
        if not isinstance(node, dict) or node.get("type") != "blob":
            continue
        caminho = str(node.get("path") or "")
        low = caminho.lower()
        if not low.endswith((".m3u", ".m3u8")):
            continue
        if any(x in low for x in ("vod", "filme", "movie", "serie", "adult", "porn", "xxx")):
            continue
        tamanho = int(node.get("size") or 0)
        if tamanho and tamanho > fd.MAX_BYTES_PLAYLIST:
            continue
        prioridade = 0
        if any(x in low for x in ("brasil", "brazil", "/br.", "_br.", "pt-br", "portug")):
            prioridade -= 4
        if any(x in low for x in ("legal", "public", "abert", "nacional", "oficial", "free", "tv")):
            prioridade -= 2
        if "/." in low or low.startswith("."):
            prioridade += 5
        if "test" in low or "example" in low or "sample" in low:
            prioridade += 10
        blobs.append((prioridade, caminho, tamanho))
    blobs.sort(key=lambda x: (x[0], x[1]))
    candidatos = []
    for _prio, caminho, tamanho in blobs[:MAX_ARQUIVOS_POR_REPO]:
        url_raw = (
            f"https://raw.githubusercontent.com/{full}/{quote(branch, safe='')}/"
            f"{quote(caminho, safe='/')}"
        )
        candidatos.append({
            "arquivo": caminho,
            "url_raw": url_raw,
            "tamanho": tamanho,
        })
    if not candidatos:
        return [], "nenhum arquivo M3U/M3U8 de canais localizado no repositório"
    return candidatos, ""


def _avaliar_repositorio(
    item: dict,
    timeout: int,
    existentes: set[str],
) -> tuple[dict | None, list[dict], str]:
    """Baixa e avalia os arquivos M3U do repositório.

    Devolve (fonte_aceita|None, arquivos_avaliados, motivo_rejeicao).
    """
    full = str(item.get("full_name") or "")
    branch = str(item.get("default_branch") or "main")
    candidatos, erro = _listar_candidatos_arquivo(item, timeout)
    if erro:
        return None, [], erro
    tentativas: list[str] = []
    avaliados: list[dict] = []
    for cand in candidatos:
        try:
            data = _http_get(cand["url_raw"], timeout, api=False, max_bytes=fd.MAX_BYTES_PLAYLIST)
        except Exception as exc:  # noqa: BLE001
            tentativas.append(f"{cand['arquivo']}: falha no download ({exc})")
            continue
        if not data or len(data) < 20:
            tentativas.append(f"{cand['arquivo']}: conteúdo vazio/muito pequeno")
            continue
        texto = data.decode("utf-8-sig", errors="replace")
        if "#EXTM3U" not in texto and "#EXTINF" not in texto:
            tentativas.append(f"{cand['arquivo']}: não parece M3U (#EXTM3U/#EXTINF ausente)")
            continue
        resumo, motivo = fd.avaliar_playlist_texto(texto, existentes)
        avaliados.append({"arquivo": cand["arquivo"], "url_raw": cand["url_raw"],
                          "resumo": resumo, "motivo": motivo})
        if motivo:
            tentativas.append(f"{cand['arquivo']}: {motivo}")
            continue
        licenca = item.get("license") if isinstance(item.get("license"), dict) else {}
        fonte = {
            "chave": "",  # preenchida pelo chamador (precisa do conjunto de chaves usadas)
            "repo": full,
            "url_repo": str(item.get("html_url") or f"https://github.com/{full}"),
            "branch": branch,
            "arquivo": cand["arquivo"],
            "url_raw": cand["url_raw"],
            "cache": "",
            "estrelas": int(item.get("stargazers_count") or 0),
            "licenca": str(licenca.get("spdx_id") or ""),
            "descricao": str(item.get("description") or ""),
            "data_commit": _data_iso(str(item.get("pushed_at") or "")),
            "descoberto_em": hoje_brt().isoformat(),
            "ultima_verificacao": hoje_brt().isoformat(),
            "resumo": resumo,
            "_bytes": data,
        }
        return fonte, avaliados, ""
    motivo_final = "; ".join(tentativas[:3]) if tentativas else "nenhum arquivo M3U aprovado"
    return None, avaliados, motivo_final


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="não grava manifesto/cache")
    ap.add_argument("--max-repos", type=int, default=6,
                    help="máximo de repositórios novos avaliados por execução (padrão: 6)")
    ap.add_argument("--max-fontes", type=int, default=30,
                    help="limite total de fontes descobertas mantidas (padrão: 30)")
    ap.add_argument("--timeout-busca", type=int, default=15,
                    help="timeout (s) das requisições HTTP (padrão: 15)")
    ap.add_argument("--tempo-maximo", type=int, default=180,
                    help="tempo máximo aproximado da execução em segundos (padrão: 180)")
    args = ap.parse_args()

    t0 = time.monotonic()
    hoje = hoje_brt()
    manifesto = fd.carregar_manifesto()
    conhecidos = _repos_conhecidos(manifesto)
    existentes = _urls_existentes()
    chaves_usadas = {str(f.get("chave")) for f in manifesto["fontes"]}
    caches_usados = {str(f.get("cache")) for f in manifesto["fontes"]}

    print("=== Descoberta automática de fontes públicas/legais ===", flush=True)
    print(
        f"Fontes descobertas: {len(manifesto['fontes'])} | candidatos rejeitados: "
        f"{len(manifesto['rejeitadas'])} | URLs conhecidas: {len(existentes)}",
        flush=True,
    )

    vistos: set[str] = set()
    novos_itens: list[dict] = []
    resumo_consultas: list[dict] = []
    erro_api = ""
    for consulta in CONSULTAS:
        if time.monotonic() - t0 > args.tempo_maximo:
            break
        qs = urlencode({"q": consulta, "sort": "updated", "order": "desc", "per_page": PER_PAGE_BUSCA})
        url = f"{API}/search/repositories?{qs}"
        try:
            dados = _get_json(url, args.timeout_busca)
        except HTTPError as exc:
            detalhe = ""
            try:
                corpo = exc.read().decode("utf-8", "replace")
                detalhe = json.loads(corpo).get("message", "")
            except Exception:
                pass
            erro_api = f"HTTP {exc.code} na busca GitHub" + (f": {detalhe}" if detalhe else "")
            print(f"  AVISO: {erro_api}; continuando com o manifesto atual.", flush=True)
            break
        except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
            erro_api = f"falha na busca GitHub ({exc})"
            print(f"  AVISO: {erro_api}; continuando com o manifesto atual.", flush=True)
            break
        itens = dados.get("items") if isinstance(dados.get("items"), list) else []
        resumo_consultas.append({"consulta": consulta, "resultados": len(itens), "em": iso_agora()})
        print(f"  Busca: {consulta!r} -> {len(itens)} resultado(s)", flush=True)
        for item in itens:
            if not isinstance(item, dict):
                continue
            full = str(item.get("full_name") or "").strip()
            if not full or full.lower() in vistos:
                continue
            vistos.add(full.lower())
            if full.lower() in conhecidos:
                continue
            novos_itens.append(item)
            if len(novos_itens) >= max(args.max_repos * 4, 20):
                break
        time.sleep(1.0)  # respeita o limite da API de busca em execuções sem token

    def registrar_rejeicao(item: dict, motivo: str) -> dict:
        licenca = item.get("license") if isinstance(item.get("license"), dict) else {}
        registro = {
            "repo": str(item.get("full_name") or ""),
            "url": str(item.get("html_url") or ""),
            "estrelas": item.get("stargazers_count"),
            "licenca": str(licenca.get("spdx_id") or ""),
            "motivo": motivo,
            "data": hoje.isoformat(),
            "origem": "descoberta-automatica",
        }
        manifesto["rejeitadas"].append(registro)
        conhecidos.add(registro["repo"].lower())
        return registro

    avaliados_total = 0
    aceitos = 0
    rejeitados = 0
    for item in novos_itens:
        if time.monotonic() - t0 > args.tempo_maximo:
            print("  Tempo máximo da descoberta atingido; encerrando avaliação.", flush=True)
            break
        if len(manifesto["fontes"]) >= args.max_fontes:
            print(f"  Limite de {args.max_fontes} fontes descobertas atingido.", flush=True)
            break
        if avaliados_total >= args.max_repos:
            break
        motivo_meta = _motivo_metadados(item, hoje)
        if motivo_meta:
            registrar_rejeicao(item, motivo_meta)
            rejeitados += 1
            continue
        avaliados_total += 1
        full = str(item.get("full_name") or "")
        fonte, _arquivos, motivo = _avaliar_repositorio(item, args.timeout_busca, existentes)
        if not fonte:
            registrar_rejeicao(item, motivo or "playlist não aprovada nos critérios")
            rejeitados += 1
            print(f"  [rejeitado] {full}: {motivo}", flush=True)
            continue
        repo_slug = full.replace("/", "-")
        chave = fd.chave_unica(repo_slug, chaves_usadas)
        cache_nome = f"{chave}.m3u"
        dados_playlist = fonte.pop("_bytes")
        fonte["chave"] = chave
        fonte["cache"] = cache_nome
        fontes_novas_urls = {
            m.url_dedup_key(e.url) for e in m.parse_m3u_text(
                dados_playlist.decode("utf-8-sig", errors="replace")
            ) if e.url
        }
        existentes |= fontes_novas_urls
        manifesto["fontes"].append(fonte)
        chaves_usadas.add(chave)
        caches_usados.add(cache_nome)
        conhecidos.add(full.lower())
        aceitos += 1
        resumo = fonte.get("resumo") or {}
        print(
            f"  [aceita] {full} -> {chave} ({fonte['arquivo']}): "
            f"{resumo.get('mantidas', '?')}/{resumo.get('entradas', '?')} canais mantidos, "
            f"{resumo.get('urls_novas', '?')} URL(s) nova(s)",
            flush=True,
        )
        if not args.dry_run:
            CACHE.mkdir(parents=True, exist_ok=True)
            destino = CACHE / cache_nome
            tmp = destino.with_suffix(destino.suffix + ".tmp")
            tmp.write_bytes(dados_playlist)
            tmp.replace(destino)

    if resumo_consultas:
        anteriores = manifesto.get("consultas") if isinstance(manifesto.get("consultas"), list) else []
        manifesto["consultas"] = (anteriores + resumo_consultas)[-20:]
    manifesto["atualizado_em"] = iso_agora()
    if erro_api:
        manifesto["ultimo_erro_api"] = erro_api
    elif "ultimo_erro_api" in manifesto:
        manifesto.pop("ultimo_erro_api", None)

    if not args.dry_run:
        fd.salvar_manifesto(manifesto)
    print(
        f"Resumo da descoberta: avaliados={avaliados_total}, aceitos={aceitos}, "
        f"rejeitados registrados={rejeitados}, total_fontes={len(manifesto['fontes'])}, "
        f"tempo={time.monotonic() - t0:.1f}s"
        + (" (dry-run)" if args.dry_run else ""),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrompido.", file=sys.stderr)
        raise SystemExit(130)
