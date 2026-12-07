# Who Was That?

App Django para acompanhar os participantes de reality shows episódio a episódio, sem spoilers.

## Funcionalidades
- **Admin** (`/admin`): cadastro de reality shows, episódios e participantes (foto, nome, descrição curta e longa, episódio em que foi eliminado).
- **Público**: lista de shows → participantes do episódio + lista de episódios. Avançar além do episódio já visto pede confirmação (spoilers); voltar não pergunta.
- **Progresso** = episódio em que o usuário está (voltar diminui). Salvo no `localStorage` (`wwt_progress`); logado, também na conta (`UserShowProgress`). Ao entrar, o que foi visto no navegador é copiado para a conta (shows que a conta já acompanha mantêm o progresso da conta).
- **Importação JSON**: admin → Reality shows → *Importar JSON*, ou `python manage.py import_show arquivo.json`. Formato em [docs/import_format.md](docs/import_format.md); prompt para gerar o JSON a partir do IMDb em [docs/imdb_scrape_prompt.md](docs/imdb_scrape_prompt.md).
- **Idiomas**: PT / EN / ES via i18n do Django (`locale/`). Depois de mudar textos: `python manage.py makemessages -l pt_BR -l es --ignore=.venv` e `python manage.py compilemessages --ignore=.venv` (precisa do gettext).

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # preencha os dados do MySQL
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Os testes criam um banco `test_<DB_NAME>`, então o usuário MySQL precisa de permissão `CREATE`/`DROP`:
```bash
python manage.py test
```

## Arquitetura
- `shows/models.py` — `RealityShow`, `Episode`, `Participant` (`eliminated_in` → `Episode`), `UserShowProgress`. `RealityShow.participants_at(ep)` lista todos, com `is_out` para quem já saiu (eliminado no ep N aparece como eliminado a partir do N+1, como no design).
- `shows/views.py` — páginas públicas e a API de progresso.
- `shows/static/shows/js/progress.js` — modal de spoiler, modal de participante, localStorage e sincronização (`POST /api/progress/` e `/api/progress/sync/`). A view do episódio não grava progresso; o JS só grava depois que o usuário confirma, por isso um único caminho atende anônimos e logados. Ao abrir por URL um episódio à frente do progresso, um script no `<head>` esconde o conteúdo até a confirmação.
- `shows/static/shows/css/app.css` — tema do design (tokens de cor em `:root`).
- Banco via PyMySQL (`pymysql.install_as_MySQLdb()` em `config/__init__.py`), sem precisar das libs C do MySQL.
