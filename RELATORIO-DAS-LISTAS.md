# Relatório das Listas IPTV - Brasil (PT-BR apenas)
**Data de geração:** 2026-12-31
**Diretório base:** `/home/runner/work/Listas-IPTV-Brasil/Listas-IPTV-Brasil`

## Resumo das Listas Prontas

- **Brasil-PT-BR-Oficial-Publico.m3u**: 32 entradas
- **Brasil-PT-BR-Portais-Oficiais.m3u**: 84 entradas
- **Brasil-PT-BR-Completa.m3u**: 366 entradas
- **Radios-PT-BR.m3u**: 5 entradas

## Fontes Processadas (apenas Brasil)

| Fonte | Tipo | Entradas originais | Mantidas | Rejeitadas |
|-------|------|-------------------|----------|------------|
| 0uand-brasil | mista | 456 | 280 | 176 |
| barretospti-brasil | mista | 224 | 174 | 50 |
| bitinfinitus-br | estrita | 10 | 10 | 0 |
| curadoria-publicos-br | estrita | 2 | 2 | 0 |
| curadoria-regionais-br | estrita | 6 | 6 | 0 |
| ezebrdev-portais | portais | 82 | 82 | 0 |
| free-tv-brasil | estrita | 11 | 11 | 0 |
| helenfernanda-brasil | mista | 114 | 100 | 14 |
| iptv-com-brasil | estrita | 16 | 16 | 0 |
| iptv-org-brasil | mista | 324 | 199 | 125 |
| legado-joaoguidugli | legado | 101 | 101 | 0 |
| legado-jrgmayo-pluto | legado | 58 | 58 | 0 |
| nexonic-brasil | mista | 114 | 108 | 6 |
| samuelsantos-brasil | mista | 168 | 121 | 47 |

## EPG (Guia de Programação)

- Gerado por `scripts/gerar_epg_br.py` no workflow do GitHub Pages (sem dependências externas).
- XMLTV público: https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml (gzip: https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml.gz).
- Cobertura real e lista de canais sem grade: https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/cobertura.json.
- Listas padrão (raiz de `listas-prontas/` e `por-categoria/`): cabeçalho `#EXTM3U` sem EPG embutido, para o usuário configurar o guia que preferir.
- Versões com EPG (`listas-prontas/com-epg/`): cabeçalho `#EXTM3U url-tvg="..." x-tvg-url="..."`; os IDs do XMLTV coincidem com os `tvg-id` das listas.
- O EPG não altera as listas nem inclui canais: apenas gera grade para os `tvg-id` já existentes.

## Critérios de Filtragem

- **Blocklist de TV paga**: marcas conhecidas (Globo/Globoplay/Globosat, SporTV, Premiere, Telecine, ESPN, Fox/Star, Disney, Cartoon Network, Nickelodeon, HBO/Max, Warner/TNT/TBS, Discovery, Paramount, AMC, Universal/Syfy, History/A&E, etc.) aplicada **somente a fontes mistas**.
- **Hosts/IPs bloqueados**: 30+ IPs/hosts de restream pirata conhecidos, aplicados **somente a fontes mistas**.
- **Idioma**: remove canais somente em inglês/chinês/espanhol/etc. via padrões (FOREIGN_BR_PATTERNS).
- **Canais de Portugal**: remove entradas com nomes RTP/SIC/TVI/CMTV/Sport TV/Benfica TV ou tvg-id `.pt@`.
- **Credenciais**: detecta URLs com `username=.../password=...` ou paths Xtream.
- **Conteúdo adulto**: detecta por palavras-chave no nome/grupo.
- **Fontes estritas preservadas**: bitinfinitus, iptv-com, Free-TV, EzeBRdev — mantêm suas entradas originais. A curadoria própria também é tratada como estrita, mas passa por uma checagem de sanidade com os filtros de fontes mistas.
- **Curadoria própria (streams oficiais verificados)**: TVE Bahia (IRDEB), TVE RS (Procergs), TCM 10 HD (Mossoró/RN), SIC TV (Rondônia), Canal Rural, Canal do Boi e AgroCanal (SBA/Equipea), além do stream oficial da AgroBrasil TV (com `#EXTVLCOPT:http-referrer`). URLs conferidas em 31/12/2026. Na Oficial, a AgroBrasil TV (já listada via Free-TV) tem a URL fora do ar substituída por esse stream oficial; os demais canais regionais/agro entram apenas na Lista Completa.
- **Exceções de filtro**: `TCM 10 HD` não é o canal pago TCM/Turner; `SIC TV` é a emissora de Rondônia, não a SIC de Portugal.

## Deduplicação

- Prioridade de fonte: curadoria pública > curadoria regional > bitinfinitus > iptv-com > Free-TV > fontes mistas (helen > samuel > barretos > 0uand > nexonic > iptv-org).
- Chave primária: URL normalizada (ignora http/https, www., barra final).
- Chave secundária: identidade de nome limpo (aliases para TV Brasil/TVE RS/Canal Gov/Futura/TV Cultura/Euronews/ARTV/etc.).
- **Override TVE RS**: URL `streaming.procergs.com.br:1935/tve/stve/playlist.m3u8` rotulada como 'TVE Bahia' no bitinfinitus prevalece como 'TVE RS' (Free-TV). A curadoria própria usa a URL oficial HTTPS de TVE RS e o stream oficial distinto de TVE Bahia (IRDEB).
- **Override AgroBrasil TV**: o antigo IP `45.162.230.234:1935` (fora do ar) é substituído pelo stream oficial `live.agrobrasiltv.com.br/memfs/...m3u8`, que exige `Referer` do site; a diretiva `#EXTVLCOPT:http-referrer=https://live.agrobrasiltv.com.br/ao-vivo.html` vai antes da URL (compatível com VLC, Kodi, OTT Navigator e players que leem `#EXTVLCOPT`).

## Categorias PT-BR

Mapeamento automático baseado no nome limpo e grupo original.

## Fontes Excluídas

Ver `FONTES-NAO-INCLUIDAS.md` para lista completa com motivos.

## Ferramentas de Apoio

Ver `ferramentas/CATALOGO-FERRAMENTAS.md` e `ferramentas/catalogo-ferramentas.json`.

<!-- PORTAIS:INICIO -->
## Portais e Diretórios (22 fontes)

- **Portais processados**: 22 (snapshots em `dados/portais/*.json`, coleta de 2026-12-31)
- **Entradas brutas nos snapshots**: 4759
- **Entradas após filtros**: 4634 (1718 TV, 2155 rádios, 761 links)
- **Entradas únicas no M3U geral**: 3274

| Portal | Tipo | Entradas | TV | Rádios | Links | Filtrados |
|--------|------|----------|----|--------|-------|-----------|
| KETV | agregador | 282 | 282 | 0 | 0 | pago: 28 |
| SoulTV | agregador | 77 | 77 | 0 | 0 | — |
| VidKS TV | agregador | 35 | 1 | 0 | 34 | — |
| Clube Canais | agregador | 71 | 71 | 0 | 0 | — |
| Olhos na TV | agregador | 784 | 722 | 0 | 62 | pago: 6 |
| CXTv | agregador | 708 | 75 | 0 | 633 | pago: 10 |
| Runtime | oficial | 10 | 10 | 0 | 0 | — |
| TV Cultura | oficial | 4 | 2 | 2 | 0 | — |
| TV Garden | agregador | 906 | 127 | 755 | 24 | adulto: 1, pago: 7 |
| SBT | oficial | 1 | 0 | 0 | 1 | — |
| Rede Central TV | agregador | 80 | 80 | 0 | 0 | — |
| MinasPlay | oficial | 2 | 0 | 0 | 2 | — |
| Rede Super | oficial | 2 | 1 | 1 | 0 | — |
| DW | oficial | 1 | 1 | 0 | 0 | — |
| France 24 | oficial | 5 | 5 | 0 | 0 | — |
| WowTV | agregador | 264 | 264 | 0 | 0 | pago: 7 |
| myTuner Radio | agregador | 865 | 0 | 865 | 0 | — |
| Streema | agregador | 531 | 0 | 531 | 0 | — |
| LG Channels | oficial | 1 | 0 | 0 | 1 | — |
| A12 / TV Aparecida | oficial | 2 | 0 | 0 | 2 | — |
| Canção Nova | oficial | 1 | 0 | 0 | 1 | — |
| Rede Vida | oficial | 2 | 0 | 1 | 1 | — |

### Critérios e deduplicação

- **Fontes públicas/legais**: portais e diretórios com streams/players públicos; entradas sem stream direto entram como link oficial (`tipo=portal`).
- **Filtros**: conteúdo adulto (`ADULT_RE`, ignorando formatos musicais como Adult Contemporary), credenciais (`CRED_RE`), hosts bloqueados (`BLOCKED_HOSTS`, inclusive `nxplay.com.br`) e marcas pagas (`paid_hit`) aplicadas a TV/links dos portais do tipo `agregador` (rádios ficam fora do filtro de TV paga; canais locais gratuitos homônimos têm exceção explícita).
- **Runtime**: removidos parâmetros de IP (`ip=`) e metadados de dispositivo/região das URLs AMAGI/OTTera.
- **Deduplicação por portal**: URL normalizada + identidade (`channel_identity`), preferindo streams a links do mesmo canal.
- **Deduplicação combinada**: URL normalizada + identidade, com streams antes de links; o M3U único tem 3274 entradas únicas.
- **Sem EPG embutido**: todas as listas de portais usam `#EXTM3U` puro.
<!-- PORTAIS:FIM -->
