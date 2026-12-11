# Formato de importação (JSON)

Importe pelo admin (**Reality shows → Importar JSON**) ou pela linha de comando:

```bash
python manage.py import_show docs/example_show.json            # grava cover_url e photo_url
python manage.py import_show docs/example_show.json --no-photos # ignora cover_url e photo_url
python manage.py import_show docs/example_show.json --check     # só valida
```

```json
{
  "overwrite_photos": false,
  "show": {"name": "obrigatório", "slug": "opcional (gerado do nome)", "description": "", "year": 2024, "cover_url": "https://... ou null",
           "name_en": "opcional", "name_es": "opcional", "description_en": "opcional", "description_es": "opcional",
           "series": {"name": "obrigatório", "slug": "opcional", "description": "", "year": 2023, "cover_url": "https://... ou null",
                      "name_en": "", "name_es": "", "description_en": "", "description_es": ""},
           "season": 2},
  "participants": [
    {"name": "obrigatório e único", "short_description": "até 200 caracteres", "long_description": "", "photo_url": "https://... ou null",
     "short_description_en": "", "short_description_es": "", "long_description_en": "", "long_description_es": ""}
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
- Na reimportação, `cover_url` (do show e da série) não vazio substitui a capa atual. Já o `photo_url` de um participante só é gravado se o participante for novo ou ainda não tiver `photo_url`: uma foto já gravada (por exemplo, publicada pela votação da comunidade) é **mantida**, e o resumo informa `Fotos mantidas: N`. Para substituir as fotos gravadas, coloque `"overwrite_photos": true` no topo do JSON (ao lado de `show`). O flag é opcional; `false`, `null` ou ausente valem como `false`, e outro tipo (`"true"`, `1`) é erro. Em todos os casos `null`, `""` ou chave ausente mantém a URL já gravada. Arquivos enviados pelo admin (`capa`/`foto`) nunca são alterados e só aparecem quando não há URL.
- `--no-photos` (ou desmarcar a caixa no admin) ignora as duas chaves de imagem e tem precedência sobre `overwrite_photos`.
- Temporadas: `show.series` (opcional) agrupa o show numa série; `show.season` (inteiro >= 1) é obrigatório quando há `series` e só pode ser usado com ela. Cada temporada é um show próprio (participantes, episódios e progresso separados) e o número da temporada é único dentro da série. A série é criada/atualizada pelo `slug`; reimportar sem `series` mantém o vínculo atual. Usar um número de temporada que já pertence a outro show da série é um erro (também no `--check`), e o slug da série não pode ficar vazio.
- Traduções (opcionais): `name_en`, `name_es`, `description_en`, `description_es` em `show` e em `show.series`; `short_description_en/_es` e `long_description_en/_es` em cada participante. Os campos sem sufixo são o texto em PT-BR. Como as URLs, na reimportação um valor não vazio substitui o atual e `null`, `""` ou chave ausente mantém o já gravado. Nomes são cortados em 150 caracteres e descrições curtas em 200; um valor que não seja texto nem `null` é erro. O `name` em PT e os nomes dos participantes nunca são traduzidos.
- As páginas mostram o texto do idioma ativo: inglês cai para o PT quando está vazio; espanhol cai para o inglês e depois para o PT.
- `python manage.py fill_translations <arquivos ou pastas> [--check] [--overwrite]` preenche só as traduções (e uma descrição PT em branco) de shows e séries já existentes, encontrados pelo slug, e de participantes encontrados pelo nome dentro do show. Uma pasta processa todos os `*.json` dela. Não cria nem apaga nada, não muda nomes, episódios nem eliminações; show, série ou participante desconhecido gera um aviso. Por padrão só preenche campos vazios; `--overwrite` substitui traduções EN/ES já preenchidas (nunca o PT); `--check` não grava nada. Todos os arquivos são validados antes de gravar. No fim lista o que ainda falta (`Faltando tradução: …`), para completar pelo admin.
- Se o JSON tiver erros, nada é gravado e todos os problemas são listados.
- Exemplo completo: `docs/example_show.json`.
