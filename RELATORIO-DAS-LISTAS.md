# Relatório das Listas IPTV - Brasil (PT-BR apenas)
**Data de geração:** 2026-12-30
**Diretório base:** `/data/data/com.termux/files/home/Listas-IPTV-Brasil`

## Resumo das Listas Prontas

- **Brasil-PT-BR-Oficial-Publico.m3u**: 31 entradas
- **Brasil-PT-BR-Portais-Oficiais.m3u**: 84 entradas
- **Brasil-PT-BR-Ampliada.m3u**: 360 entradas
- **Radios-PT-BR.m3u**: 5 entradas

## Fontes Processadas (apenas Brasil)

| Fonte | Tipo | Entradas originais | Mantidas | Rejeitadas |
|-------|------|-------------------|----------|------------|
| 0uand-brasil | mista | 456 | 278 | 178 |
| barretospti-brasil | mista | 208 | 165 | 43 |
| bitinfinitus-br | estrita | 10 | 10 | 0 |
| ezebrdev-portais | portais | 82 | 82 | 0 |
| free-tv-brasil | estrita | 11 | 11 | 0 |
| helenfernanda-brasil | mista | 114 | 101 | 13 |
| iptv-com-brasil | estrita | 16 | 16 | 0 |
| iptv-org-brasil | mista | 331 | 197 | 134 |
| legado-joaoguidugli | legado | 101 | 101 | 0 |
| legado-jrgmayo-pluto | legado | 58 | 58 | 0 |
| nexonic-brasil | mista | 119 | 106 | 13 |
| samuelsantos-brasil | mista | 168 | 120 | 48 |

## Critérios de Filtragem

- **Blocklist de TV paga**: marcas conhecidas (Globo/Globoplay/Globosat, SporTV, Premiere, Telecine, ESPN, Fox/Star, Disney, Cartoon Network, Nickelodeon, HBO/Max, Warner/TNT/TBS, Discovery, Paramount, AMC, Universal/Syfy, History/A&E, etc.) aplicada **somente a fontes mistas**.
- **Hosts/IPs bloqueados**: 30+ IPs/hosts de restream pirata conhecidos, aplicados **somente a fontes mistas**.
- **Idioma**: remove canais somente em inglês/chinês/espanhol/etc. via padrões (FOREIGN_BR_PATTERNS).
- **Canais de Portugal**: remove entradas com nomes RTP/SIC/TVI/CMTV/Sport TV/Benfica TV ou tvg-id `.pt@`.
- **Credenciais**: detecta URLs com `username=.../password=...` ou paths Xtream.
- **Conteúdo adulto**: detecta por palavras-chave no nome/grupo.
- **Fontes estritas preservadas**: bitinfinitus, iptv-com, Free-TV, EzeBRdev — mantêm suas entradas originais.

## Deduplicação

- Prioridade de fonte: bitinfinitus > iptv-com > Free-TV > fontes mistas (helen > samuel > barretos > 0uand > nexonic > iptv-org).
- Chave primária: URL normalizada (ignora http/https, www., barra final).
- Chave secundária: identidade de nome limpo (aliases para TV Brasil/TVE RS/Canal Gov/Futura/TV Cultura/Euronews/ARTV/etc.).
- **Override TVE RS**: URL `streaming.procergs.com.br:1935/tve/stve/playlist.m3u8` rotulada como 'TVE Bahia' no bitinfinitus prevalece como 'TVE RS' (Free-TV).

## Categorias PT-BR

Mapeamento automático baseado no nome limpo e grupo original.

## Fontes Excluídas

Ver `FONTES-NAO-INCLUIDAS.md` para lista completa com motivos.

## Ferramentas de Apoio

Ver `ferramentas/CATALOGO-FERRAMENTAS.md` e `ferramentas/catalogo-ferramentas.json`.