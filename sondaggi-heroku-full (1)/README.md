# App sondaggi Flask per Heroku

## Avvio locale
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python app.py init-db
python app.py  # http://127.0.0.1:5000

## Deploy su Heroku (via GitHub dal Dashboard)
- Crea repo su GitHub e carica questi file
- Su Heroku Dashboard: New App -> Deploy -> GitHub -> collega repo -> Deploy Branch
- Resources: aggiungi Heroku Postgres (Mini)
- Settings: Config Vars -> SECRET_KEY=<chiave random> e INIT_CREATE_ALL=true
