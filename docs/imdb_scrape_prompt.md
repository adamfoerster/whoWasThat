# Prompt para o Claude no navegador

Copie tudo abaixo da linha, troque `<NOME DO REALITY SHOW>` (e a temporada) e cole no Claude com acesso ao navegador.

---

Quero montar um arquivo JSON sobre o reality show **<NOME DO REALITY SHOW>**, temporada **<N>**, para importar num app que acompanha participantes episódio a episódio.

## Onde pesquisar
1. Abra o IMDb (imdb.com) e encontre a página do programa. Use:
   - a página principal (título, ano, sinopse);
   - **Episode guide** filtrado pela temporada (número, título e data de exibição de cada episódio, e o resumo de cada um);
   - a imagem principal do título (pôster / arte de divulgação) para a capa;
   - **Full cast & crew** / elenco da temporada (nomes dos participantes).
2. O IMDb normalmente **não** informa quem foi eliminado em cada episódio. Para isso, leia os resumos dos episódios no IMDb e confirme na página da temporada na Wikipedia (em inglês ou na língua do programa), que costuma ter uma tabela de eliminações. Se as duas fontes discordarem, prefira a tabela da Wikipedia e cite a divergência no relatório final.
3. Fotos dos participantes: para **cada** participante, busque no Brave Images
   `https://search.brave.com/images?q=<nome do programa> <nome do participante>` (sem a temporada; acrescente-a só se os resultados misturarem temporadas). Use a URL original da imagem (não a miniatura `imgs.search.brave.com` nem a URL da página), confira na página de origem que é mesmo aquela pessoa e prefira retratos de elenco/divulgação.
4. Não faça login, não aceite nada além dos cookies essenciais e não clique em anúncios.

## Regras de conteúdo
- Use só participantes da temporada pedida (não inclua apresentadores nem jurados).
- `name`: nome como aparece no programa. Use exatamente o mesmo texto em `participants` e nos `eliminated`.
- `short_description`: uma linha curta (profissão, idade, cidade), até 200 caracteres.
- `long_description`: 1 a 3 frases **escritas por você** resumindo quem é a pessoa no programa. Não copie biografias inteiras. **Não revele** como a pessoa terminou o programa (eliminação, vitória): o app existe para evitar spoilers.
- Traduções: preencha também `name_en`/`name_es`/`description_en`/`description_es` do show (e da série, se houver) e `short_description_en`/`short_description_es`/`long_description_en`/`long_description_es` de cada participante. Devem ser traduções fiéis do texto em PT, sem acrescentar nada. Use o título oficial da Netflix no idioma quando existir; senão mantenha o título original e traduza só palavras genéricas ("Temporada 2" -> "Season 2"). Mantenha idades, cidades e números de jogador. Nunca use winner, won the, champion, finalist, finale, eliminated, ganador, campeón, campeona, finalista ou eliminado/a, a não ser que o texto em PT diga exatamente isso. Nomes de participantes não são traduzidos.
- `cover_url` e `photo_url`: URL direta da imagem, começando com `https://`, até 500 caracteres, não a URL da página. Se não achar uma imagem segura, use `null`.
- **Imagens sem spoiler:** recuse imagens de final, reencontro ou de cobertura do vencedor; recuse se a URL, o nome do arquivo, o texto alternativo ou a legenda tiver palavras como winner, champion, finale, final, eliminated, eliminado, vencedor, campeão, trophy, troféu ou elenco da temporada seguinte. Prefira material de divulgação de antes da temporada.
- `eliminated`: quem **saiu** naquele episódio. Lista vazia se ninguém saiu; mais de um nome se houve eliminação dupla. Desistências e expulsões contam como saída no episódio em que aconteceram. Finalistas e vencedor não aparecem em nenhum `eliminated`.
- Datas no formato `AAAA-MM-DD`; se não souber, `null`.
- Se não tiver certeza de algum dado, deixe-o como `null` (ou fora do `eliminated`) e avise no relatório. **Não invente.**

## Formato da resposta
Responda com **um único bloco de código `json`** neste formato exato, sem comentários dentro do JSON:

```json
{
  "overwrite_photos": false,
  "show": {"name": "", "name_en": "", "name_es": "", "slug": "", "description": "", "description_en": "", "description_es": "", "year": 2024, "cover_url": null},
  "participants": [
    {"name": "", "short_description": "", "short_description_en": "", "short_description_es": "", "long_description": "", "long_description_en": "", "long_description_es": "", "photo_url": null}
  ],
  "episodes": [
    {"number": 1, "title": "", "air_date": null, "eliminated": []}
  ]
}
```

- `overwrite_photos`: opcional; numa coleta nova deixe `false` (ou omita). Só `true` faz a reimportação substituir fotos de participantes já gravadas.
- `slug`: nome em minúsculas, sem acentos, com hífens, mais a temporada (ex.: `survivor-45`).
- `description`: 1 a 2 frases suas sobre o formato do programa e da temporada, sem spoilers.

Antes de responder, confira:
- todo nome em `eliminated` existe em `participants`;
- ninguém é eliminado duas vezes;
- os episódios estão numerados a partir de 1, sem repetição.

Depois do bloco JSON, escreva um relatório curto: fontes usadas (URLs), a página de origem de cada imagem escolhida, participantes sem foto, dados que ficaram `null` e qualquer divergência entre IMDb e Wikipedia.
