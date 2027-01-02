# Relatório das Listas IPTV - Brasil (PT-BR apenas)
**Data de geração:** 2027-01-02
**Diretório base:** `/home/runner/work/Listas-IPTV-Brasil/Listas-IPTV-Brasil`

## Resumo das Listas Prontas

- **Brasil-PT-BR-Oficial-Publico.m3u**: 30 entradas
- **Brasil-PT-BR-Portais-Oficiais.m3u**: 84 entradas
- **Brasil-PT-BR-Completa.m3u**: 2954 entradas
- **Radios-PT-BR.m3u**: 1778 entradas

## Fontes Processadas (apenas Brasil)

| Fonte | Tipo | Entradas originais | Mantidas | Rejeitadas |
|-------|------|-------------------|----------|------------|
| 0uand-brasil | mista | 456 | 282 | 174 |
| barretospti-brasil | mista | 220 | 171 | 49 |
| bitinfinitus-br | estrita | 10 | 10 | 0 |
| curadoria-publicos-br | estrita | 2 | 2 | 0 |
| curadoria-regionais-br | estrita | 6 | 6 | 0 |
| descoberta-josemtocco-m3u-fast-br | mista | 22 | 20 | 2 |
| ezebrdev-portais | portais | 82 | 82 | 0 |
| free-tv-brasil | estrita | 11 | 11 | 0 |
| helenfernanda-brasil | mista | 114 | 100 | 14 |
| iptv-com-brasil | estrita | 14 | 14 | 0 |
| iptv-org-brasil | mista | 214 | 140 | 74 |
| legado-joaoguidugli | legado | 101 | 101 | 0 |
| legado-jrgmayo-pluto | legado | 58 | 58 | 0 |
| nexonic-brasil | mista | 113 | 108 | 5 |
| portais-web-br | mista | 2850 | 2818 | 32 |
| samuelsantos-brasil | mista | 168 | 121 | 47 |

## EPG (Guia de Programação)

- Gerado por `scripts/gerar_epg_br.py` no workflow do GitHub Pages (sem dependências externas).
- XMLTV público: https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml (gzip: https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/brasil.xml.gz).
- Cobertura real e lista de canais sem grade: https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/epg/cobertura.json.
- Lista Completa (`listas-prontas/Brasil-PT-BR-Completa.m3u`): já vem com o EPG embutido no cabeçalho `#EXTM3U url-tvg="..." x-tvg-url="..."` (link principal do README/site).
- Demais listas padrão (Oficial, Portais, `por-categoria/`): cabeçalho `#EXTM3U` sem EPG embutido, para o usuário configurar o guia que preferir; versões com EPG ficam em `listas-prontas/com-epg/`. Os IDs do XMLTV coincidem com os `tvg-id` das listas.
- O EPG não altera as listas nem inclui canais: apenas gera grade para os `tvg-id` já existentes.

## Critérios de Filtragem

- **Blocklist de TV paga**: marcas conhecidas (Globo/Globoplay/Globosat, SporTV, Premiere, Telecine, ESPN, Fox/Star, Disney, Cartoon Network, Nickelodeon, HBO/Max, Warner/TNT/TBS, Discovery, Paramount, AMC, Universal/Syfy, History/A&E, etc.) aplicada **somente a fontes mistas**.
- **Hosts/IPs bloqueados**: 30+ IPs/hosts de restream pirata conhecidos, aplicados **somente a fontes mistas**.
- **Idioma**: remove canais somente em inglês/chinês/espanhol/etc. via padrões (FOREIGN_BR_PATTERNS).
- **Canais de Portugal**: remove entradas com nomes RTP/SIC/TVI/CMTV/Sport TV/Benfica TV ou tvg-id `.pt@`.
- **Credenciais**: detecta URLs com `username=.../password=...` ou paths Xtream.
- **Conteúdo adulto**: detecta por palavras-chave no nome/grupo.
- **Fontes estritas preservadas**: bitinfinitus, iptv-com, Free-TV, EzeBRdev — mantêm suas entradas originais. A curadoria própria também é tratada como estrita, mas passa por uma checagem de sanidade com os filtros de fontes mistas.
- **Portais extraídos (`portais-web-br`)**: streams de TV e rádios extraídos dos 22 portais entram como fonte mista normal (Lista Completa, categorias e rádios). Links de página (`tipo=portal`, 424 entradas) são descartados; adulto, credenciais, hosts bloqueados, marcas pagas e idioma estrangeiro são filtrados. Rádios são isentas do filtro de marcas pagas.
- **Fontes descobertas automaticamente**: repositórios com licença aberta explícita, não arquivados/fork e atualizados no último ano passam por filtro estrito (sem credenciais, adulto, hosts bloqueados, marcas pagas ou VOD; mínimo de canais e de links novos). As aprovadas entram como fontes mistas na Lista Completa/categorias/rádios; as rejeitadas ficam documentadas em `FONTES-NAO-INCLUIDAS.md`.
- **Recuperação automática de links**: quando uma URL falha de forma definitiva, o monitor procura nos caches de fontes legais um link alternativo do mesmo canal (mesma identidade de nome; país compatível no caso internacional), testa os candidatos e troca a URL nas listas ativas se algum responder OK, preservando `#EXTINF`/diretivas e registrando o histórico em `dados/saude_listas.json`.
- **Curadoria própria (streams oficiais verificados)**: TVE Bahia (IRDEB), TVE RS (Procergs), TCM 10 HD (Mossoró/RN), SIC TV (Rondônia), Canal Rural, Canal do Boi e AgroCanal (SBA/Equipea), além do stream oficial da AgroBrasil TV (com `#EXTVLCOPT:http-referrer`). URLs conferidas em 31/12/2026. Na Oficial, a AgroBrasil TV (já listada via Free-TV) tem a URL fora do ar substituída por esse stream oficial; os demais canais regionais/agro entram apenas na Lista Completa.
- **Exceções de filtro**: canais locais gratuitos com nomes parecidos com marcas pagas — TCM Canal 10 / TCM 10 HD (não é o TCM/Turner), PUC TV (Bahia/Goiás etc.), Viva Web TV, Viva e Eduque, TV Terra Viva, Classique TV Séries, TV Diário (Sertão, Macapá, Santa Maria, do Brasil) e TV Sudoeste (Rede TV PR); `SIC TV` é emissora de Rondônia, não a SIC de Portugal. Rádios não passam pelo filtro de marcas pagas.

## Deduplicação

- Prioridade de fonte: curadoria pública > curadoria regional > bitinfinitus > iptv-com > Free-TV > fontes mistas (helen > samuel > barretos > 0uand > nexonic > iptv-org > portais > descobertas automaticamente).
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