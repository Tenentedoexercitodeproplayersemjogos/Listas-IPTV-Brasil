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

ROOT = Path(__file__).resolve().parent.parent
LISTAS_DIR = ROOT / "listas-prontas"

# Nomes amigáveis para as categorias (os arquivos vieram com acentos removidos).
TITULOS_CATEGORIA = {
    "document-rios-e-natureza": "Documentários e Natureza",
    "entretenimento-e-variedades": "Entretenimento e Variedades",
    "esportes": "Esportes",
    "filmes-e-s-ries": "Filmes e Séries",
    "infantil-e-anima-o": "Infantil e Animação",
    "m-sica": "Música",
    "not-cias": "Notícias",
    "outros": "Outros",
    "religioso": "Religioso",
    "tv-aberta-regional-e-comunit-ria": "TV Aberta, Regional e Comunitária",
    "tv-legislativa-e-justi-a": "TV Legislativa e Justiça",
    "tv-p-blica-educativa-e-cultura": "TV Pública, Educativa e Cultura",
}

TITULOS_PRINCIPAIS = {
    "Brasil-PT-BR-Oficial-Publico.m3u": "Brasil — Canais Públicos/Oficiais",
    "Brasil-PT-BR-Portais-Oficiais.m3u": "Brasil — Portais Oficiais",
    "Brasil-PT-BR-Ampliada.m3u": "Brasil — Lista Ampliada",
    "Portugal-PT-PT.m3u": "Portugal",
    "Outros-Paises-PT-PALOP.m3u": "Outros Países (PT/PALOP)",
    "Radios-PT-BR.m3u": "Rádios PT-BR",
    "Radios-PT-BR-e-PT.m3u": "Rádios PT-BR e Portugal",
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
    return {
        "nome": titulo,
        "arquivo": caminho.name,
        "categoria": categoria,
        "caminho": rel,
        "url_raw": RAW_BASE + quote(rel),
        "url_pagina": PAGES_URL + quote(rel),
        "canais": canais,
        "bytes": len(bruto),
        "playlist": playlist,
    }


def coletar() -> tuple[list[dict], list[dict]]:
    principais = [
        info_arquivo(p)
        for p in sorted(LISTAS_DIR.glob("*.m3u"))
        if p.is_file()
    ]
    principais.sort(key=lambda x: list(TITULOS_PRINCIPAIS).index(x["arquivo"])
                    if x["arquivo"] in TITULOS_PRINCIPAIS else 999)

    categorias = []
    cat_dir = LISTAS_DIR / "por-categoria"
    if cat_dir.is_dir():
        for p in sorted(cat_dir.glob("*.m3u")):
            prefixo = "Brasil-PT-BR-Ampliada-"
            slug = p.stem[len(prefixo):] if p.stem.startswith(prefixo) else p.stem
            categorias.append(info_arquivo(p, categoria=slug))
        ordem = list(TITULOS_CATEGORIA)
        categorias.sort(key=lambda x: ordem.index(x["categoria"])
                        if x["categoria"] in ordem else 999)
    return principais, categorias


def gerar_json(principais: list[dict], categorias: list[dict]) -> None:
    dados = {
        "repositorio": f"https://github.com/{OWNER}/{REPO}",
        "pagina": PAGES_URL,
        "branch": BRANCH,
        "atualizado_em": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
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
    return f"""      <article class="card">
        <div class="card-top">
          <h3>{e(item["nome"])}</h3>
          <span class="badge">{item["canais"]} canais</span>
        </div>
        <p class="file">{e(item["arquivo"])} · {kb(item["bytes"])}</p>
        <div class="actions">
          <button class="btn primary" data-copy="{e(item["url_raw"])}">Copiar link M3U</button>
          <a class="btn" href="{e(item["url_raw"])}" target="_blank" rel="noopener">Abrir .m3u</a>
        </div>
      </article>"""


def gerar_html(principais: list[dict], categorias: list[dict]) -> None:
    total_canais = sum(i["canais"] for i in principais)
    atualizado = datetime.now(timezone.utc).strftime("%d/%m/%Y")
    cards_p = "\n".join(card_html(i) for i in principais)
    cards_c = "\n".join(card_html(i) for i in categorias)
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
    <p>Listas M3U prontas com canais e rádios em português do Brasil. Copie o link direto (raw) e cole no campo <strong>M3U URL / Playlist URL</strong> do seu app de IPTV.</p>
    <div class="pill">
      <span>📡 {total_canais} canais nas listas principais</span>
      <span>🗂️ {len(principais)} listas principais</span>
      <span>🎭 {len(categorias)} categorias</span>
      <span>🔄 Atualizado em {atualizado}</span>
    </div>
  </header>

  <h2>⭐ Listas principais</h2>
  <section class="grid">
{cards_p}
  </section>

  <h2>🎭 Lista ampliada por categoria</h2>
  <section class="grid">
{cards_c}
  </section>

  <section class="como">
    <strong>Como usar</strong>
    <ol>
      <li>Toque em <em>Copiar link M3U</em> na lista desejada.</li>
      <li>No seu player (IPTV Smarters, TiviMate, xCloudTv, VLC etc.), escolha <em>Adicionar playlist</em> → <em>M3U URL / Link</em>.</li>
      <li>Cole o link e aguarde carregar os canais.</li>
      <li>Para listas completas de IPTV, confira as <a href="#tb">listas da comunidade</a> abaixo.</li>
    </ol>
  </section>

  <h2 id="tb">🌍 Fontes e comunidades recomendadas</h2>
  <section class="como">
    <p style="margin-top:0;color:#cbd5e1">As listas acima são curadas em PT-BR. Para mais canais (incluindo outros países), use diretamente as listas públicas da comunidade:</p>
    <ul>
      <li><a href="https://github.com/iptv-org/iptv" target="_blank" rel="noopener">iptv-org/iptv</a> — maior catálogo mundial de canais públicos (tem lista do Brasil em <code>https://iptv-org.github.io/iptv/index.m3u</code>).</li>
      <li><a href="https://github.com/Free-TV/IPTV" target="_blank" rel="noopener">Free-TV/IPTV</a> — canais públicos de vários países.</li>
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
        "## 🔗 Links públicos (M3U)",
        "",
        f"🌐 **Página com todos os links (clone, copie, use):** {PAGES_URL}",
        "",
        "| Lista | Canais | Link direto (raw) |",
        "|---|---:|---|",
    ]
    for item in principais:
        linhas.append(
            f"| {item['nome']} | {item['canais']} | [abrir]({item['url_raw']}) |"
        )
    linhas += [
        "",
        f"- **Por categoria** ({len(categorias)} listas): veja na [página]({PAGES_URL}) ou em [`listas.json`](listas.json).",
        f"- **Índice JSON:** {RAW_BASE}listas.json",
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
    gerar_json(principais, categorias)
    gerar_html(principais, categorias)
    gerar_readme(principais, categorias)
    print(f"OK: {len(principais)} listas principais + {len(categorias)} categorias")
    print(f"Página: {PAGES_URL}")


if __name__ == "__main__":
    main()
