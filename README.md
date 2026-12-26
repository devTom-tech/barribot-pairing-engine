# Barribot | Food pairing assistant

Barribot is a Catalan-language chatbot that recommends wine and beer for a meal. It matches a description of the dish against a local catalogue of **54 wines and 16 beers**. The recommendation engine runs locally without an external AI service.

## Try a pairing

Enter **Pollastre a la brasa** (grilled chicken) and leave the drink preference open. In a local test, the results included a young oak-aged Ribera del Duero and an American pale ale. Try changing the cooking method or adding a budget to see how the shortlist changes.

## How it works

1. The language parser identifies ingredients, cooking methods and preferences using a local dictionary of synonyms.
2. The engine filters by budget, then gives ingredient matches twice the weight of cooking method matches.
3. The interface explains the recommendations and highlights matches with the user's cellar.

## Run locally

From the repository root, create and activate a Python virtual environment. Then run

```bash
python -m pip install -r requirements.txt
python app_flask.py
```

Open [localhost:5000](http://localhost:5000). Choose a demo name, set a drink preference and enter a dish in Catalan.

## Project structure

| Component | Purpose |
| --- | --- |
| `app_flask.py` | Flask routes and local session handling |
| `core/nlp.py` | Text processing and intent extraction |
| `core/engine.py` | Filtering, scoring and explanations |
| `data/` | Drink catalogues and synonym dictionary |
| `templates/` and `static/` | HTML, CSS and vanilla JavaScript |

## Scope and privacy

Developed as a knowledge-based systems project at La Salle, Universitat Ramon Llull. This version is a local demo. Profiles are identified by name without password authentication. Use fictional data. The app creates `data/usuaris_db.json` locally and excludes it from Git. No saved profiles or chat history are included.
