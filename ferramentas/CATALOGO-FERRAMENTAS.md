# Catálogo de Ferramentas de Apoio a Listas IPTV
**Data:** 2026-12-30

> **Nota**: Estas são ferramentas para **gerenciar, validar, editar, proxy e gerar EPG** de listas M3U. 
> **Não são players/apps de reprodução de IPTV**.

## Validação de Links

### iptv-checker (freearhey)
- **Repo**: [freearhey/iptv-checker](https://github.com/freearhey/iptv-checker) | ★639 | MIT
- **Stack**: Node.js (CLI)
- **Comando**: `npm install -g iptv-checker && iptv-checker playlist.m3u`
- **Descrição**: Verifica disponibilidade e metadados dos canais de uma playlist M3U. Requer ffprobe (ffmpeg) instalado.
- **Ressalva**: Testa links um a um; playlists grandes demoram. Não hospeda nem distribui canais.

### IPTV Checker (zhimin-dev)
- **Repo**: [zhimin-dev/iptv-checker](https://github.com/zhimin-dev/iptv-checker) | ★2092 | MIT
- **Stack**: Docker (Go)
- **Comando**: `docker run -d -p 8081:8089 --name iptv-checker zmisgod/iptvchecker`
- **Descrição**: Interface web para colar/importar lista M3U, testar canais, filtrar por status/velocidade e exportar resultados.
- **Ressalva**: Interface em contêiner; acesse http://localhost:8081.

## Gestão/Edição de Listas + EPG

### M3U Editor (m3ue)
- **Repo**: [m3ue/m3u-editor](https://github.com/m3ue/m3u-editor) | ★930 | CC BY-NC-SA 4.0
- **Stack**: Docker (Laravel/PHP)
- **Comando**: `docker run -d -p 36400:36400 ... (ver README do projeto)`
- **Descrição**: Editor auto-hospedado de playlists M3U, canais, grupos e EPG; importa, edita, organiza e exporta listas.
- **Ressalva**: Licença não comercial (CC BY-NC-SA 4.0).

### Dispatcharr
- **Repo**: [Dispatcharr/Dispatcharr](https://github.com/Dispatcharr/Dispatcharr) | ★4705 | AGPL-3.0
- **Stack**: Docker (Django/React)
- **Comando**: `docker compose up -d (ver README do projeto)`
- **Descrição**: Gerenciador de fontes M3U/EPG, mapeamento de canais, proxy e saída para clientes (Jellyfin/Emby/Plex etc.).
- **Ressalva**: AGPL-3.0; projeto grande e em evolução — leia os requisitos de hardware.

### Threadfin
- **Repo**: [Threadfin/Threadfin](https://github.com/Threadfin/Threadfin) | ★1797 | MIT
- **Stack**: Docker (Go)
- **Comando**: `docker run -d ... (ver README do projeto)`
- **Descrição**: Proxy M3U derivado do xTeVe: recebe listas M3U/XMLTV, filtra canais e expõe como sintonizador virtual para Plex/Jellyfin/Emby.
- **Ressalva**: Mantido pela comunidade; verifique compatibilidade com seu servidor de mídia.

### m3u-epg-editor (bebo-dot-dev)
- **Repo**: [bebo-dot-dev/m3u-epg-editor](https://github.com/bebo-dot-dev/m3u-epg-editor) | ★142 | Unlicense
- **Stack**: Python
- **Comando**: `ver README do projeto`
- **Descrição**: Ferramenta para editar/otimizar listas M3U e associar EPG.
- **Ressalva**: Projeto pequeno; teste antes de usar em produção.

## Geração de EPG (XMLTV)

### M3U Editor (m3ue)
- **Repo**: [m3ue/m3u-editor](https://github.com/m3ue/m3u-editor) | ★930 | CC BY-NC-SA 4.0
- **Stack**: Docker (Laravel/PHP)
- **Comando**: `docker run -d -p 36400:36400 ... (ver README do projeto)`
- **Descrição**: Editor auto-hospedado de playlists M3U, canais, grupos e EPG; importa, edita, organiza e exporta listas.
- **Ressalva**: Licença não comercial (CC BY-NC-SA 4.0).

### Dispatcharr
- **Repo**: [Dispatcharr/Dispatcharr](https://github.com/Dispatcharr/Dispatcharr) | ★4705 | AGPL-3.0
- **Stack**: Docker (Django/React)
- **Comando**: `docker compose up -d (ver README do projeto)`
- **Descrição**: Gerenciador de fontes M3U/EPG, mapeamento de canais, proxy e saída para clientes (Jellyfin/Emby/Plex etc.).
- **Ressalva**: AGPL-3.0; projeto grande e em evolução — leia os requisitos de hardware.

### iptv-org/epg
- **Repo**: [iptv-org/epg](https://github.com/iptv-org/epg) | ★3649 | Unlicense
- **Stack**: Node.js
- **Comando**: `npm run grab --- --sites=...`
- **Descrição**: Baixa e monta grades XMLTV para milhares de canais a partir de sites de programação; usado com listas M3U.
- **Ressalva**: Cada site pode ter termos de uso próprios; confira antes de raspar.

### m3u-epg-editor (bebo-dot-dev)
- **Repo**: [bebo-dot-dev/m3u-epg-editor](https://github.com/bebo-dot-dev/m3u-epg-editor) | ★142 | Unlicense
- **Stack**: Python
- **Comando**: `ver README do projeto`
- **Descrição**: Ferramenta para editar/otimizar listas M3U e associar EPG.
- **Ressalva**: Projeto pequeno; teste antes de usar em produção.

### Tempest-EPG-Generator
- **Repo**: [K-vanc/Tempest-EPG-Generator](https://github.com/K-vanc/Tempest-EPG-Generator) | ★198 | CC BY-NC-ND (não comercial, sem derivados)
- **Stack**: Windows (GUI)
- **Comando**: `Baixar release para Windows`
- **Descrição**: Gera grades XMLTV para canais dos EUA e de outros países.
- **Ressalva**: Licença restritiva (sem derivados/venda); somente Windows.

## Bibliotecas / Utilitários

### ipytv (m3u-ipytv)
- **Repo**: [Beer4Ever83/ipytv](https://github.com/Beer4Ever83/ipytv) | ★47 | MIT
- **Stack**: Python
- **Comando**: `pip install m3u-ipytv`
- **Descrição**: Biblioteca Python para ler, editar, filtrar e salvar playlists M3U/M3U Plus (atributos, grupos, ordenação).
- **Ressalva**: Biblioteca, não CLI; útil para scripts próprios.

### iptv_playlist_browser (PhunkyBob)
- **Repo**: [PhunkyBob/iptv_playlist_browser](https://github.com/PhunkyBob/iptv_playlist_browser) | ★89 | GPL-3.0
- **Stack**: Windows (aplicativo desktop)
- **Comando**: `Baixar release para Windows (sem reprodução embutida)`
- **Descrição**: Navega e pesquisa playlists M3U grandes, com filtros e visualização de atributos; não é player.
- **Ressalva**: Somente Windows; projeto sem atualizações recentes.

### m3u_playlist_browser (EMRD95)
- **Repo**: [EMRD95/m3u_playlist_browser](https://github.com/EMRD95/m3u_playlist_browser) | ★1 | Sem licença declarada
- **Stack**: Python
- **Comando**: `python ... (ver README)`
- **Descrição**: Programa simples para navegar e buscar em playlists M3U muito grandes.
- **Ressalva**: Projeto experimental, 1 estrela e sem licença clara.
