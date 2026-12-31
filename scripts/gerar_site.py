#!/usr/bin/env python3
"""Gera listas.json, index.html (GitHub Pages) e o bloco de links no README.

Uso:
    python3 scripts/gerar_site.py
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

OWNER = "Tenentedoexercitodeproplayersemjogos"
REPO = "Listas-IPTV-Brasil"
BRANCH = "main"
RAW_BASE = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{BRANCH}/"
PAGES_URL = f"https://{OWNER.lower()}.github.io/{REPO}/"
EPG_URL = PAGES_URL + "epg/brasil.xml"
EPG_GZ_URL = PAGES_URL + "epg/brasil.xml.gz"
EPG_COBERTURA_URL = PAGES_URL + "epg/cobertura.json"
EPG_DOC_URL = f"https://github.com/{OWNER}/{REPO}/blob/main/ferramentas/EPG-E-RECURSOS.md"

ROOT = Path(__file__).resolve().parent.parent
LISTAS_DIR = ROOT / "listas-prontas"

# Nomes amigáveis para as categorias (slug sem acentos).
TITULOS_CATEGORIA = {
    "documentarios-e-natureza": "Documentários e Natureza",
    "entretenimento-e-variedades": "Entretenimento e Variedades",
    "esportes": "Esportes",
    "filmes-e-series": "Filmes e Séries",
    "infantil-e-animacao": "Infantil e Animação",
    "musica": "Música",
    "noticias": "Notícias",
    "religioso": "Religioso",
    "tv-aberta-regional-e-comunitaria": "TV Aberta, Regional e Comunitária",
    "tv-legislativa-e-justica": "TV Legislativa e Justiça",
    "tv-publica-educativa-e-cultura": "TV Pública, Educativa e Cultura",
    "outros": "Outros",
    "radios": "Rádios",
}

TITULOS_PRINCIPAIS = {
    "Brasil-PT-BR-Oficial-Publico.m3u": "Brasil — Canais Públicos/Oficiais",
    "Brasil-PT-BR-Portais-Oficiais.m3u": "Brasil — Portais Oficiais",
    "Brasil-PT-BR-Completa.m3u": "Brasil — Lista Completa",
    "Radios-PT-BR.m3u": "Rádios PT-BR",
}


def info_arquivo(caminho: Path, categoria: str | None = None) -> dict:
    bruto = caminho.read_bytes()
    texto = bruto.decode("utf-8", errors="replace")
    canais = sum(1 for linha in texto.splitlines() if linha.startswith("#EXTINF"))
    playlist = ""
    for linha in texto.splitlines():
        if linha.startswith("#PLAYLIST:"):
            playlist = linha.split(":", 1)[1].strip()
            break
    rel = caminho.relative_to(ROOT).as_posix()
    if categoria:
        titulo = TITULOS_CATEGORIA.get(categoria, categoria.replace("-", " ").title())
    else:
        titulo = TITULOS_PRINCIPAIS.get(caminho.name, caminho.stem)

    # O arquivo padrão (raiz e por-categoria) vem SEM EPG no cabeçalho.
    # A versão com o EPG do projeto embutido fica em listas-prontas/com-epg/.
    rel_com_epg = None
    url_com_epg = None
    url_com_epg_pagina = None
    if caminho.parent in (LISTAS_DIR, LISTAS_DIR / "por-categoria"):
        candidato = LISTAS_DIR / "com-epg" / caminho.relative_to(LISTAS_DIR)
        if candidato.is_file():
            rel_com_epg = candidato.relative_to(ROOT).as_posix()
            url_com_epg = RAW_BASE + quote(rel_com_epg)
            url_com_epg_pagina = PAGES_URL + quote(rel_com_epg)

    return {
        "nome": titulo,
        "arquivo": caminho.name,
        "categoria": categoria,
        "caminho": rel,
        "url_raw": RAW_BASE + quote(rel),
        "url_pagina": PAGES_URL + quote(rel),
        "url_com_epg_raw": url_com_epg,
        "url_com_epg_pagina": url_com_epg_pagina,
        "caminho_com_epg": rel_com_epg,
        "canais": canais,
        "bytes": len(bruto),
        "playlist": playlist,
    }


def coletar() -> tuple[list[dict], list[dict]]:
    principais = [
        info_arquivo(p)
        for p in sorted(LISTAS_DIR.glob("*.m3u"))
        if p.is_file() and p.name in TITULOS_PRINCIPAIS
    ]
    principais.sort(key=lambda x: list(TITULOS_PRINCIPAIS).index(x["arquivo"]))

    categorias = []
    cat_dir = LISTAS_DIR / "por-categoria"
    if cat_dir.is_dir():
        for p in sorted(cat_dir.glob("*.m3u")):
            prefixo = "Brasil-PT-BR-Completa-"
            slug = p.stem[len(prefixo):] if p.stem.startswith(prefixo) else p.stem
            categorias.append(info_arquivo(p, categoria=slug))
        ordem = list(TITULOS_CATEGORIA)
        categorias.sort(key=lambda x: ordem.index(x["categoria"])
                        if x["categoria"] in ordem else 999)
    return principais, categorias


def info_epg() -> dict:
    info = {
        "url_xml": EPG_URL,
        "url_gzip": EPG_GZ_URL,
        "url_cobertura": EPG_COBERTURA_URL,
        "documentacao": EPG_DOC_URL,
        "atualizado_em": None,
        "canais_com_epg": None,
        "entradas_com_epg": None,
        "total_entradas_lista": None,
        "total_canais_lista": None,
        "total_programas": None,
        "fontes": {},
    }
    cobertura = ROOT / "epg" / "cobertura.json"
    if cobertura.is_file():
        try:
            dados = json.loads(cobertura.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {}
        if dados.get("gerado_em"):
            info["atualizado_em"] = dados["gerado_em"]
        # Aceita também as chaves antigas (total_*_ampliada) de coberturas já publicadas.
        for novo, antigo in (("total_entradas_lista", "total_entradas_ampliada"),
                             ("total_canais_lista", "total_canais_ampliada")):
            if novo in dados:
                info[novo] = dados[novo]
            elif antigo in dados:
                info[novo] = dados[antigo]
        for chave in ("canais_com_epg", "entradas_com_epg", "total_programas", "fontes"):
            if chave in dados:
                info[chave] = dados[chave]
    return info


def gerar_json(principais: list[dict], categorias: list[dict], epg: dict) -> None:
    dados = {
        "repositorio": f"https://github.com/{OWNER}/{REPO}",
        "pagina": PAGES_URL,
        "branch": BRANCH,
        "atualizado_em": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "observacao": "url_raw é a versão padrão (sem EPG no cabeçalho); url_com_epg_raw é a versão com o EPG do projeto embutido.",
        "epg": epg,
        "listas_principais": principais,
        "listas_por_categoria": categorias,
    }
    (ROOT / "listas.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def kb(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n >= 1024 else f"{n} B"


def card_html(item: dict) -> str:
    e = html.escape

    def urlbox(label: str, url: str, primary: bool = False) -> str:
        cls = "btn primary" if primary else "btn"
        tag = f'<span class="urltag">{e(label)}</span>' if label else ""
        return (
            '        <div class="urlbox">\n'
            f'          <div class="urltext">{tag}<code>{e(url)}</code></div>\n'
            f'          <button class="{cls}" data-copy="{e(url)}">Copiar</button>\n'
            '        </div>'
        )

    if item.get("url_com_epg_raw"):
        caixas = "\n".join([
            urlbox("Sem EPG (padrão)", item["url_raw"], primary=True),
            urlbox("Com EPG embutido", item["url_com_epg_raw"]),
        ])
    else:
        caixas = urlbox("", item["url_raw"], primary=True)
    return f"""      <article class="card">
        <div class="card-top">
          <h3>{e(item["nome"])}</h3>
          <span class="badge">{item["canais"]} canais</span>
        </div>
        <p class="file">{e(item["arquivo"])} · {kb(item["bytes"])}</p>
{caixas}
      </article>"""


def gerar_html(principais: list[dict], categorias: list[dict], epg: dict) -> None:
    total_canais = sum(i["canais"] for i in principais)
    n_completa = next(
        (i["canais"] for i in principais if i["arquivo"] == "Brasil-PT-BR-Completa.m3u"),
        total_canais,
    )
    atualizado = datetime.now(timezone.utc).strftime("%d/%m/%Y")
    cards_p = "\n".join(card_html(i) for i in principais)
    cards_c = "\n".join(card_html(i) for i in categorias)
    if epg.get("canais_com_epg"):
        fontes_txt = ", ".join(
            f"{nome} ({qtd})" for nome, qtd in (epg.get("fontes") or {}).items()
        )
        cobertura_html = (
            f'<p style="margin-top:0;color:#cbd5e1"><strong>{epg["entradas_com_epg"]}'
            f'/{epg["total_entradas_lista"]}</strong> entradas de TV da Lista Completa '
            f'({epg["canais_com_epg"]} IDs únicos) têm grade pública, com '
            f'<strong>{epg["total_programas"]}</strong> programas. '
            f'Fontes: {html.escape(fontes_txt)}. Atualizado em '
            f'<code>{html.escape(str(epg.get("atualizado_em") or ""))}</code>.</p>'
        )
    else:
        cobertura_html = (
            '<p style="margin-top:0;color:#cbd5e1">O XMLTV é gerado automaticamente '
            'no deploy do GitHub Pages com fontes públicas/legais, filtradas pelos canais '
            'das listas. A cobertura real fica disponível no arquivo '
            '<a href="' + EPG_COBERTURA_URL + '">cobertura.json</a>.</p>'
        )
    pagina = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Listas IPTV Brasil — M3U em português (PT-BR)</title>
<meta name="description" content="Listas M3U grátis de canais e rádios em português do Brasil, com links diretos para usar em qualquer app de IPTV.">
<style>
  :root {{
    color-scheme: dark;
    --bg: #0b0f17; --card: #121927; --card2: #0f1623; --line: #23304a;
    --txt: #e8eefc; --muted: #94a3b8; --accent: #38bdf8; --accent2: #22c55e;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; background: radial-gradient(1200px 500px at 50% -10%, #16233d 0%, var(--bg) 60%);
    color: var(--txt); font: 16px/1.55 system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  }}
  main {{ max-width: 980px; margin: 0 auto; padding: 32px 18px 56px; }}
  header h1 {{ font-size: clamp(1.6rem, 4vw, 2.3rem); margin: 0 0 8px; letter-spacing: -0.02em; }}
  header p {{ margin: 0; color: var(--muted); max-width: 70ch; }}
  .pill {{ display: inline-flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }}
  .pill span {{ background: var(--card2); border: 1px solid var(--line); color: var(--muted);
    border-radius: 999px; padding: 4px 11px; font-size: 0.82rem; }}
  h2 {{ margin: 34px 0 12px; font-size: 1.15rem; display: flex; align-items: center; gap: 8px; }}
  .grid {{ display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); }}
  .card {{ background: linear-gradient(180deg, var(--card) 0%, var(--card2) 100%);
    border: 1px solid var(--line); border-radius: 14px; padding: 14px 14px 12px; }}
  .card-top {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }}
  .card h3 {{ margin: 0; font-size: 1rem; line-height: 1.3; }}
  .badge {{ white-space: nowrap; font-size: 0.75rem; color: #7dd3fc; background: #0c4a6e33;
    border: 1px solid #0c4a6e88; border-radius: 999px; padding: 2px 8px; }}
  .file {{ margin: 6px 0 12px; color: var(--muted); font-size: 0.78rem; word-break: break-all; }}
  .actions {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .urlbox {{ display: flex; gap: 8px; align-items: center; background: #0b1322;
    border: 1px solid var(--line); border-radius: 9px; padding: 7px 8px 7px 10px; margin-top: 8px; }}
  .urltext {{ flex: 1; min-width: 0; }}
  .urltag {{ display: block; font-size: 0.68rem; text-transform: uppercase; letter-spacing: .04em;
    color: var(--muted); margin-bottom: 2px; }}
  .urlbox code {{ display: block; background: transparent; border: 0; padding: 0;
    font-size: 0.72rem; line-height: 1.35; color: #cbd5e1; word-break: break-all; user-select: all; }}
  .urlbox .btn {{ flex-shrink: 0; padding: 6px 9px; font-size: 0.78rem; }}
  .btn {{ appearance: none; border: 1px solid var(--line); background: #162033; color: var(--txt);
    padding: 8px 11px; border-radius: 9px; font-size: 0.84rem; cursor: pointer; text-decoration: none;
    display: inline-flex; align-items: center; gap: 6px; }}
  .btn:hover {{ border-color: #3b5578; }}
  .btn.primary {{ background: #0e7490; border-color: #0891b2; }}
  .btn.primary:hover {{ background: #0891b2; }}
  .btn.ok {{ background: #166534; border-color: #15803d; }}
  .como {{ background: var(--card2); border: 1px solid var(--line); border-radius: 14px;
    padding: 16px 18px; margin-top: 30px; }}
  .como ol {{ margin: 8px 0 0; padding-left: 20px; color: #cbd5e1; }}
  footer {{ margin-top: 34px; color: var(--muted); font-size: 0.82rem; }}
  footer a, .como a {{ color: var(--accent); }}
  code {{ background: #162033; border: 1px solid var(--line); padding: 1px 6px; border-radius: 6px; }}
  @media (max-width: 520px) {{ .card {{ padding: 12px; }} }}
</style>
</head>
<body>
<main>
  <header>
    <h1>📺 Listas IPTV Brasil <span aria-hidden="true">🇧🇷</span></h1>
    <p>Listas M3U prontas com canais e rádios em português do Brasil. Os links padrão vêm <strong>sem EPG no cabeçalho</strong> para você usar o guia que preferir; cada lista de TV também tem a opção <strong>Com EPG embutido</strong>. Use o botão <strong>Copiar</strong> (ou selecione o link na caixa) e cole no campo <strong>M3U URL / Playlist URL</strong> do seu app de IPTV.</p>
    <div class="pill">
      <span>📡 {n_completa} entradas na Lista Completa (TV + rádios)</span>
      <span>🗂️ {len(principais)} listas principais</span>
      <span>🎭 {len(categorias)} categorias</span>
      <span>🔄 Atualizado em {atualizado}</span>
    </div>
  </header>

  <h2>⭐ Listas principais</h2>
  <p style="margin:-4px 0 12px;color:var(--muted);font-size:.9rem">A <strong>Lista Completa</strong> reúne todos os canais de TV (Oficial + comunitários/regionais filtrados) e as rádios. Os <strong>Portais Oficiais</strong> ficam separados porque são páginas/YouTube, não streams diretos.</p>
  <section class="grid">
{cards_p}
  </section>

  <h2>🎭 Lista Completa por categoria</h2>
  <section class="grid">
{cards_c}
  </section>

  <h2>📺 EPG (guia de programação)</h2>
  <section class="como">
    {cobertura_html}
    <div class="urlbox">
      <div class="urltext"><span class="urltag">XMLTV (URL do EPG)</span><code>{EPG_URL}</code></div>
      <button class="btn primary" data-copy="{EPG_URL}">Copiar</button>
    </div>
    <div class="actions" style="margin-top:12px">
      <a class="btn" href="{EPG_GZ_URL}" target="_blank" rel="noopener">XMLTV .gz</a>
      <a class="btn" href="{EPG_COBERTURA_URL}" target="_blank" rel="noopener">Cobertura JSON</a>
    </div>
    <p style="margin:12px 0 0;color:var(--muted);font-size:.88rem">As listas padrão vêm sem EPG no cabeçalho para o player não ficar preso a um guia. Para usar o EPG do projeto automaticamente, copie a opção <strong>Com EPG embutido</strong> no cartão da lista (as versões em <code>listas-prontas/com-epg/</code> trazem <code>url-tvg</code> e <code>x-tvg-url</code>); para usar o seu próprio guia, use o link padrão e configure a URL do XMLTV no app. Os IDs do guia são exatamente os <code>tvg-id</code> das listas. Detalhes e fontes em <a href="{EPG_DOC_URL}" target="_blank" rel="noopener">EPG-E-RECURSOS.md</a>.</p>
  </section>

  <section class="como">
    <strong>Como usar</strong>
    <ol>
      <li>Os links padrão vêm <em>sem EPG</em> no cabeçalho. Se quiser o EPG do projeto já embutido, use a opção <em>Com EPG embutido</em> no cartão da lista; se preferir o seu próprio guia, use o link padrão e informe a URL do XMLTV no app.</li>
      <li>No seu player (IPTV Smarters, TiviMate, xCloudTv, VLC etc.), escolha <em>Adicionar playlist</em> → <em>M3U URL / Link</em> e cole o link.</li>
      <li>Aguarde carregar os canais. Se o app pedir a URL do EPG, use a URL do XMLTV mostrada na seção de EPG acima (ou a URL do seu guia).</li>
      <li>Para mais listas da comunidade, confira as <a href="#tb">fontes recomendadas</a> abaixo.</li>
    </ol>
  </section>

  <h2 id="tb">🌍 Fontes e comunidades recomendadas</h2>
  <section class="como">
    <p style="margin-top:0;color:#cbd5e1">As listas acima são curadas em PT-BR. Para mais canais brasileiros, use diretamente as listas públicas da comunidade:</p>
    <ul>
      <li><a href="https://iptv-org.github.io/iptv/countries/br.m3u" target="_blank" rel="noopener">iptv-org/iptv — Brasil</a> — canais públicos do Brasil (<code>https://iptv-org.github.io/iptv/countries/br.m3u</code>).</li>
      <li><a href="https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_brazil.m3u8" target="_blank" rel="noopener">Free-TV/IPTV — Brasil</a> — canais públicos brasileiros.</li>
      <li><a href="https://github.com/iptv-com/iptv" target="_blank" rel="noopener">iptv-com/iptv</a> — canais comunitários.</li>
    </ul>
    <p style="margin-bottom:0;color:var(--muted);font-size:.85rem">A curadoria não garante disponibilidade contínua dos streams; canais de terceiros podem sair do ar ou mudar de URL sem aviso.</p>
  </section>

  <footer>
    <p>Índice completo em JSON: <a href="listas.json">listas.json</a> · Código e fontes: <a href="https://github.com/{OWNER}/{REPO}">GitHub</a></p>
    <p>Gerado em {atualizado}. Os canais pertencem aos seus respectivos donos; as listas reúnem apenas fontes públicas declaradas abertas/legais pelos autores. Uso sujeito aos termos de cada fonte.</p>
  </footer>
</main>
<script>
async function copiar(texto, btn) {{
  try {{
    if (navigator.clipboard && window.isSecureContext) {{
      await navigator.clipboard.writeText(texto);
    }} else {{
      const ta = document.createElement('textarea');
      ta.value = texto; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
    }}
    const antes = btn.textContent; btn.textContent = '✓ Copiado!'; btn.classList.add('ok');
    setTimeout(() => {{ btn.textContent = antes; btn.classList.remove('ok'); }}, 1500);
  }} catch (e) {{
    prompt('Copie o link:', texto);
  }}
}}
document.querySelectorAll('[data-copy]').forEach(btn => {{
  btn.addEventListener('click', () => copiar(btn.getAttribute('data-copy'), btn));
}});
</script>
</body>
</html>
"""
    (ROOT / "index.html").write_text(pagina, encoding="utf-8")


def gerar_readme(principais: list[dict], categorias: list[dict]) -> None:
    readme = ROOT / "README.md"
    if not readme.exists():
        return
    conteudo = readme.read_text(encoding="utf-8")
    linhas = [
        "<!-- LISTAS:INICIO -->",
        "## 🔗 Links prontos para copiar",
        "",
        "Copie o link da lista e cole no campo **M3U URL / Playlist URL** do seu player. Os links abaixo são a versão **padrão (sem EPG no cabeçalho)** — assim você usa o guia que preferir, sem ficar preso ao guia do projeto.",
        "",
        f"🌐 **Página com todos os links, botões de copiar e a opção “Com EPG embutido”:** {PAGES_URL}",
        "",
    ]
    for item in principais:
        linhas += [
            f"### {item['nome']} ({item['canais']} canais)",
            "",
            "```text",
            item["url_raw"],
            "```",
            "",
        ]
    linhas += [
        f"### Por categoria ({len(categorias)} listas)",
        "",
        "As versões por categoria (também sem EPG no cabeçalho) e as versões com EPG embutido estão na página acima e no índice JSON:",
        "",
        "```text",
        f"{PAGES_URL}listas.json",
        "```",
        "",
        "<!-- LISTAS:FIM -->",
    ]
    bloco = "\n".join(linhas) + "\n"
    padrao = re.compile(r"<!-- LISTAS:INICIO -->.*?<!-- LISTAS:FIM -->\n?", re.S)
    if padrao.search(conteudo):
        conteudo = padrao.sub(bloco, conteudo)
    else:
        # Insere depois do primeiro parágrafo (antes de "## Estrutura").
        marcador = "\n## Estrutura"
        if marcador in conteudo:
            conteudo = conteudo.replace(marcador, "\n" + bloco + marcador, 1)
        else:
            conteudo = conteudo.rstrip() + "\n\n" + bloco
    readme.write_text(conteudo, encoding="utf-8")


def main() -> None:
    principais, categorias = coletar()
    epg = info_epg()
    gerar_json(principais, categorias, epg)
    gerar_html(principais, categorias, epg)
    gerar_readme(principais, categorias)
    print(f"OK: {len(principais)} listas principais + {len(categorias)} categorias")
    print(f"Página: {PAGES_URL}")
    if epg.get("canais_com_epg"):
        print(f"EPG: {epg['entradas_com_epg']}/{epg['total_entradas_lista']} entradas de TV, {epg['total_programas']} programas")


if __name__ == "__main__":
    main()
