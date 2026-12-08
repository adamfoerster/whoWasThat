# Formato de importação (JSON)

Importe pelo admin (**Reality shows → Importar JSON**) ou pela linha de comando:

```bash
python manage.py import_show docs/example_show.json            # grava cover_url e photo_url
python manage.py import_show docs/example_show.json --no-photos # ignora cover_url e photo_url
python manage.py import_show docs/example_show.json --check     # só valida
```

```json
{
  "show": {"name": "obrigatório", "slug": "opcional (gerado do nome)", "description": "", "year": 2024, "cover_url": "https://... ou null",
           "series": {"name": "obrigatório", "slug": "opcional", "description": "", "year": 2023, "cover_url": "https://... ou null"},
           "season": 2},
  "participants": [
    {"name": "obrigatório e único", "short_description": "até 200 caracteres", "long_description": "", "photo_url": "https://... ou null"}
  ],
  "episodes": [
    {"number": 1, "title": "", "air_date": "AAAA-MM-DD ou null", "eliminated": ["nomes exatamente como em participants"]}
  ]
}
```

Regras:
- `eliminated` lista quem **sai** naquele episódio (pode ser vazio ou ter mais de um nome). No app, a pessoa aparece como eliminada a partir do episódio seguinte.
- Cada participante pode ser eliminado no máximo uma vez; quem não aparece em nenhum `eliminated` está no jogo (finalistas/vencedor).
- Reimportar é seguro: show pelo `slug`, episódio pelo `number`, participante pelo `name`.
- Imagens (`show.cover_url`, `participants[].photo_url`) são **URLs externas**: o importador grava a URL como está e não baixa nada; quem carrega a imagem é o navegador do visitante. Precisam começar com `https://` e ter no máximo 500 caracteres.
- Na reimportação, uma URL não vazia substitui a atual; `null`, `""` ou chave ausente mantém a URL já gravada. Arquivos enviados pelo admin (`capa`/`foto`) nunca são alterados e só aparecem quando não há URL.
- `--no-photos` (ou desmarcar a caixa no admin) ignora as duas chaves de imagem.
- Temporadas: `show.series` (opcional) agrupa o show numa série; `show.season` (inteiro >= 1) é obrigatório quando há `series` e só pode ser usado com ela. Cada temporada é um show próprio (participantes, episódios e progresso separados) e o número da temporada é único dentro da série. A série é criada/atualizada pelo `slug`; reimportar sem `series` mantém o vínculo atual. Usar um número de temporada que já pertence a outro show da série é um erro (também no `--check`), e o slug da série não pode ficar vazio.
- Se o JSON tiver erros, nada é gravado e todos os problemas são listados.
- Exemplo completo: `docs/example_show.json`.
