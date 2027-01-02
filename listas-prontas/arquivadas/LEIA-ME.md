# Listas arquivadas automaticamente

Atualizado em: 2027-01-02
Total de entradas arquivadas: 0

Arquivos (M3U padrão, com os blocos originais das entradas removidas):
- `canais-brasil.m3u`: 0 entrada(s) de TV/rádio do Brasil
- `vod.m3u`: 0 entrada(s) de filmes/séries (VOD)
- `internacional.m3u`: 0 entrada(s) internacionais

Como funciona:
- O monitor `scripts/monitorar_listas.py` testa diariamente as URLs ativas de todas as listas.
- Falhas definitivas (HTTP 404/410, DNS inexistente, conexão recusada) contam por dia;
  após N dias consecutivos com falha (padrão: 3), a entrada vai para o arquivo correspondente
  e é retirada de todas as listas ativas em que aparecia.
- Respostas incertas (HTTP 401/403/429/451/5xx, timeout, reset/SSL, bloqueio geográfico)
  são registradas como inconclusivas e NÃO arquivam a entrada.
- Antes de contar a falha, o monitor procura um link alternativo atualizado do mesmo
  canal nas fontes em cache, testa os candidatos e troca a URL nas listas ativas
  preservando nome, tvg-id, logo, grupo e EPG (se houver link funcionando a entrada
  continua disponível, sem esperar o arquivamento).
- Uma vez por semana as entradas arquivadas são testadas de novo; as que voltarem a
  responder são devolvidas automaticamente às listas de origem.
- Estado e contadores por entrada ficam em `dados/saude_listas.json`.

Revisão manual/forçada:
```bash
python3 scripts/monitorar_listas.py --retestar-arquivadas
```
