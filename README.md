# Listas IPTV - Brasil (PT-BR apenas)

**Última atualização:** 2026-12-31

Coleção organizada de listas M3U com canais em **português do Brasil (PT-BR)**, 
separadas por origem e com listas prontas para uso direto.

<!-- LISTAS:INICIO -->
## 🔗 Links públicos (M3U)

🌐 **Página com todos os links (clone, copie, use):** https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/

| Lista | Canais | Link direto (raw) |
|---|---:|---|
| Brasil — Canais Públicos/Oficiais | 32 | [abrir](https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Oficial-Publico.m3u) |
| Brasil — Portais Oficiais | 84 | [abrir](https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Portais-Oficiais.m3u) |
| Brasil — Lista Ampliada | 364 | [abrir](https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Brasil-PT-BR-Ampliada.m3u) |
| Rádios PT-BR | 5 | [abrir](https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas-prontas/Radios-PT-BR.m3u) |

- **Por categoria** (12 listas): veja na [página](https://tenentedoexercitodeproplayersemjogos.github.io/Listas-IPTV-Brasil/) ou em [`listas.json`](listas.json).
- **Índice JSON:** https://raw.githubusercontent.com/Tenentedoexercitodeproplayersemjogos/Listas-IPTV-Brasil/main/listas.json

<!-- LISTAS:FIM -->

## Estrutura

```
Listas-IPTV-Brasil/
├── fontes/
│   ├── brasil/           # Recortes por projeto (estritas, mistas, portais)
│   └── brasil/legado/    # Projetos antigos/arquivados
├── listas-prontas/
│   ├── Brasil-PT-BR-Oficial-Publico.m3u        # 32 canais públicos/oficiais (streams diretos)
│   ├── Brasil-PT-BR-Portais-Oficiais.m3u       # 84 portais/YouTube oficiais (EzeBRdev + Free-TV)
│   ├── Brasil-PT-BR-Ampliada.m3u               # Oficial + comunitárias/regionais filtradas (364 streams)
│   ├── Radios-PT-BR.m3u                        # Rádios PT-BR
│   └── por-categoria/                          # Listas por gênero (Filmes, Esportes, Notícias, etc.)
├── ferramentas/          # Catálogo de ferramentas de gestão/validação (NÃO players)
├── dados/                # Cache, manifestos, relatórios
├── README.md             # Este arquivo
├── CATALOGO.md           # Catálogo detalhado de fontes e canais
├── FONTES-NAO-INCLUIDAS.md  # Fontes avaliadas e excluídas com motivos
└── RELATORIO-DAS-LISTAS.md # Relatório técnico da geração
```

## Listas Prontas - Resumo

- **Brasil-PT-BR-Oficial-Publico.m3u**: 32 entradas
- **Brasil-PT-BR-Portais-Oficiais.m3u**: 84 entradas
- **Brasil-PT-BR-Ampliada.m3u**: 364 entradas
- **Radios-PT-BR.m3u**: 5 entradas

## Fontes Principais

### Estritas / Curadas
- **Curadoria própria (streams oficiais verificados)**: TVE Bahia (IRDEB), TVE RS (Procergs), TCM 10 HD (Mossoró/RN), SIC TV (Rondônia), Canal Rural, Canal do Boi e AgroCanal (SBA/Equipea). TVE Bahia e TVE RS entram na Oficial e na Ampliada; os canais regionais/agro entram apenas na Ampliada.
- **bitinfinitus/public-domain-catalog**: 10 canais públicos (TV Brasil, Canal Gov, TV Cultura, TV Senado, TV Câmara, TV Justiça, Canal Educação, Futura, TVE RS — original rotulado como TVE Bahia/IRDEB — e TV Cultura Pará).
- **iptv-com/iptv**: 16 canais comunitários/regionais (Canal Sete, Canal UOL, Chroma TV, Cinturão Verde, Conexão TV, Fala Litoral, Fonte TV, MBC Brasil TV, Nova Era TV, TV Clube, TV Comunitária, TV Mais Maricá, TV Passo Fundo, TV Terceiro Anjo, TV Viçosa, Unisul TV).
- **Free-TV/IPTV**: 9 streams diretos BR (COM Brasil, AgroBrasil TV, Futura, Record News, ISTV, Rede Brasil, TV Câmara, TVE RS, TV Cultura) + 2 YouTube (SBT, RBC).
- **EzeBRdev/tv-aberta-legal**: 82 portais oficiais (páginas WebTV/YouTube) — **não são streams diretos**.

### Comunitárias / Mistas (filtradas)
- helenfernanda/gratis, SamuelSantos-R/cattv-playlist, barretospti/iptv-unified-br, 0uand/iptv-mundial, nexonic-technologies/nexonic-iptv, iptv-org/iptv.
- Filtros aplicados: blocklist TV paga, hosts suspeitos, idioma estrangeiro, canais Portugal, credenciais, adulto, remoções manuais.

### Legado
- `joaoguidugli/FTA-IPTV-Brasil` (2021, arquivado) — 101 canais FTA.
- `jrgmayo/m3u_Links/BRASIL_PLUTO.m3u` (2022) — 58 canais Pluto TV (URLs `stitcher-ipv4.pluto.tv` dão 403; `jmp2.uk` funciona).

## ⚠️ Avisos Importantes

- **EzeBRdev = Portais/YouTube**: não são streams M3U diretos; abrem no navegador/app YouTube.
- **Free-TV YouTube**: SBT e RBC existem apenas como links YouTube.
- **Curadoria própria**: os canais TVE Bahia, TVE RS, TCM 10 HD, SIC TV, Canal Rural, Canal do Boi e AgroCanal usam URLs oficiais das emissoras/plataformas (IRDEB, Procergs, TCM, Parecis/Stream, Cloudecast/Canal Rural, Equipea/SBA), conferidas em 31/12/2026. Disponibilidade pode mudar sem aviso.
- **Listas mistas**: canais comunitários/regionais podem ser retransmissões não oficiais; curadoria remove marcas pagas/hosts conhecidos, mas **não garante autorização nem disponibilidade contínua**.
- **Legalidade**: listas excluem canais de TV paga, VOD, adulto e credenciais conhecidos. Fontes mistas filtradas; fontes estritas declaradas como abertas/legais pelos autores; curadoria própria usa os streams oficiais divulgados pelas emissoras. Responsabilidade de uso é do usuário.
- **Atributos M3U**: `tvg-id`, `tvg-name`, `tvg-logo`, `group-title` (PT-BR), `tvg-language`, `tvg-country`, `fonte`, `grupo-original`, `tipo` (`stream` ou `portal`).

## Ferramentas de Apoio

Ver `ferramentas/CATALOGO-FERRAMENTAS.md` para ferramentas de validação, edição, proxy e EPG (não são players/apps de IPTV).

## Licenças das Fontes

- helenfernanda: CC0-1.0
- Free-TV: sem licença declarada
- EzeBRdev: MIT (código) / NOASSERTION
- 0uand: NOASSERTION
- barretospti / SamuelSantos: sem licença
- iptv-com: Unlicense
- nexonic: MIT
- iptv-org: Unlicense
- bitinfinitus: sem licença
- curadoria própria: dados do próprio projeto (Listas-IPTV-Brasil)

---
Gerado em 2026-12-31 pelo pipeline `scripts/atualizar_listas_br.py`.