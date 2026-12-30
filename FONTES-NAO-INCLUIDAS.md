# Fontes Avaliadas e Não Incluídas
**Data:** 2026-12-30

Repositórios GitHub avaliados durante a coleta e **excluídos** das listas finais, com motivos.

| Repositório | Estrelas | Motivo |
|-------------|----------|--------|
| [Ramys/Iptv-Brasil-2027](https://github.com/Ramys/Iptv-Brasil-2027) | 1581 | Sem playlist M3U no repositório; README com credenciais/listas de terceiros e forte indício de conteúdo pirata (canais pagos, filmes e séries). |
| [Maurovsky/IPTV_BR](https://github.com/Maurovsky/IPTV_BR) | 15 | Listas com credenciais Xtream e canais da Globo (TV paga/retransmissão não autorizada). |
| [xKzin/IPTV-Brazuka](https://github.com/xKzin/IPTV-Brazuka) | 95 | Lista de canais pagos/piratas e VOD; sem declaração de legalidade. |
| [pedrofracassi/lista-iptv](https://github.com/pedrofracassi/lista-iptv) | 42 | Lista antiga com canais pagos/retransmissões sem comprovação de origem; não passou no critério de legalidade. |
| [rogerioronin/Canais-BR](https://github.com/rogerioronin/Canais-BR) | 10 | Canais de TV paga/retransmissão; estrutura sem curadoria de origem. |
| [Lu-a-png/Lista-IPTV](https://github.com/Lu-a-png/Lista-IPTV) | 8 | Lista gratuita sem licença/curadoria clara; não foi possível separar com segurança conteúdo pago em lote. |
| [Rcrodrigues1301/IPTV-Brasil-m3u](https://github.com/Rcrodrigues1301/IPTV-Brasil-m3u) | 7 | Sem licença e sem critérios de origem/legalidade; mistura canais pagos. |
| [arlessonlista/filmeseseries.m3u](https://github.com/arlessonlista/filmeseseries.m3u) | 6 | Foco em filmes/séries (VOD) sem licenciamento; fora do escopo de canais lineares. |
| [walacesssantos-TCX/iptv-brasil](https://github.com/walacesssantos-TCX/iptv-brasil) | 6 | Lista mista sem proveniência; canais pagos/retransmissões. |
| [wiillmk/IPTV_BRASIL_M3U](https://github.com/wiillmk/IPTV_BRASIL_M3U) | 1 | Rede colaborativa sem curadoria de direitos; conteúdo pago/VOD. |
| [galsfw/epg-brasil](https://github.com/galsfw/epg-brasil) | 1 | Apenas EPG/grade de programação, não é playlist. |
| [pertenet/listasSSIPTV](https://github.com/pertenet/listasSSIPTV) | 2 | Listas para SSIPTV com canais pagos/retransmissões, sem licença. |
| [jrgmayo/m3u_Links](https://github.com/jrgmayo/m3u_Links) | 2 | Coletânea antiga (2022) de listas de vários países, majoritariamente sem critério de legalidade. Apenas BRASIL_PLUTO.m3u foi preservado em fontes/brasil/legado/. |
| [miguelps/iptv](https://github.com/miguelps/iptv) | 0 | Lista antiga (2020) sem curadoria nem documentação de origem. |
| [locnvbetasoft/iptv-playlist](https://github.com/locnvbetasoft/iptv-playlist) | None | Repositório contém apenas README com links para o iptv-org; não há playlist própria. |
| [BrazucasPlays (repositório encontrado em buscas)](https://github.com/BrazucasPlays) | None | Sem playlist pública verificável no momento da coleta; descartado. |
| [miki0887 (repositório encontrado em buscas)](https://github.com/miki0887) | None | Sem playlist pública verificável no momento da coleta; descartado. |
| [natan212 (repositório encontrado em buscas)](https://github.com/natan212) | None | Sem playlist pública verificável no momento da coleta; descartado. |
| [ssgerson (repositório encontrado em buscas)](https://github.com/ssgerson) | None | Sem playlist pública verificável no momento da coleta; descartado. |

---

## Critérios de Exclusão

- **Sem playlist M3U própria** (apenas README com links).
- **Credenciais Xtream / M3U com login/senha** embutidos.
- **Canais de TV paga / retransmissão não autorizada** (Globo, SporTV, Premiere, Telecine, HBO, Disney, etc.).
- **Conteúdo VOD / filmes / séries** sem licenciamento (fora do escopo de canais lineares).
- **Sem curadoria de origem / legalidade** (listas colaborativas sem verificação).
- **Projetos abandonados/antigos** sem manutenção (exceto legado documentado).
- **Foco em EPG apenas** (não é playlist).

## Legado (mantido separadamente em `fontes/brasil/legado/`)

- `joaoguidugli/FTA-IPTV-Brasil` (MIT, arquivado 2021) — 101 canais FTA.
- `jrgmayo/m3u_Links/BRASIL_PLUTO.m3u` (2022) — 58 canais Pluto TV (URLs `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).