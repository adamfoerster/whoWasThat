# Formato de importação (JSON)

Importe pelo admin (**Reality shows → Importar JSON**) ou pela linha de comando:

```bash
python manage.py import_show docs/example_show.json            # baixa fotos de photo_url
python manage.py import_show docs/example_show.json --no-photos
```

```json
{
  "show": {"name": "obrigatório", "slug": "opcional (gerado do nome)", "description": "", "year": 2024},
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
- Reimportar é seguro: show pelo `slug`, episódio pelo `number`, participante pelo `name`. Fotos já existentes não são baixadas de novo.
- Se o JSON tiver erros, nada é gravado e todos os problemas são listados.
- Exemplo completo: `docs/example_show.json`.
