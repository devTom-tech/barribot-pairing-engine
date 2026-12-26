"""
Barribot — Backend Flask
Motor d'inferència 100% propi + datasets locals. Sense APIs externes.

Endpoints:
  GET  /              → serveix templates/index.html (onboarding)
  GET  /chat          → serveix templates/chat.html  (app principal)
  POST /api/login     → {nom, preferencia, celler}   → guarda usuari
  POST /api/chat      → {missatge, usuari, ...}       → NLP + motor → recomanacions
  GET  /api/historial → ?usuari=X                     → últims 5 maridatges
  POST /api/celler    → {usuari, celler}               → actualitza celler
  GET  /api/usuari    → ?usuari=X                     → dades completes de l'usuari
"""

import json
import os
from datetime import datetime
from flask import Flask, request, jsonify, render_template, session


from core.nlp import extreure_intencions
from core.engine import trobar_recomanacions, comprovar_celler, trobar_sorpresa

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)


USERS_FILE = os.path.join("data", "usuaris_db.json")

# Etiquetes llegibles per als tags detectats pel NLP
_ETIQUETES_PLAT = {
    "carn_greixosa": "carn",          "carn_magra": "carn blanca",
    "peix_blanc":    "peix blanc",    "peix_blau":  "peix blau",
    "marisc":        "marisc",        "sushi":      "sushi",
    "ostra":         "ostres",        "menjar_picant": "menjar picant",
    "pasta_tomaquet":"pasta al tomàquet", "pasta_formatge": "pasta cremosa",
    "arros_marisc":  "paella/arròs",  "amanida":    "amanida",
    "formatge_curat":"formatge curat","formatge_blau": "formatge blau",
    "postres_xocolata": "xocolata",   "postres_fruita": "postres de fruita",
}
_ETIQUETES_COCCIO = {
    "brasa": "a la brasa", "forn": "al forn",
    "fregit": "fregit",    "rostit": "rostit",
}


def ordenar_per_preferencia(recomanacions: list, preferencia: str) -> list:
    """
    Garanteix que les recomanacions reflecteixen la preferència de beguda:
    - 'M'és igual': 1r millor vi + 2n millor cervesa (o al revés si la cervesa puntua més),
                    després la resta com a alternatives.
    - 'Només Vi' / 'Només Cervesa': el motor ja ha filtrat, retorna els 4 primers.
    """
    if "igual" not in preferencia.lower():
        return recomanacions[:4]

    vins   = [r for r in recomanacions if r["tipus_beguda"] == "Vi"]
    cerves = [r for r in recomanacions if r["tipus_beguda"] == "Cervesa"]

    # Si no hi ha resultats d'un tipus (ex: pressupost molt restrictiu), no forcem
    if not vins or not cerves:
        return recomanacions[:4]

    best_vi   = vins[0]
    best_cerv = cerves[0]

    # El que puntua més alt va primer; l'altre va segon
    if best_vi["puntuacio"] >= best_cerv["puntuacio"]:
        resultat = [best_vi, best_cerv]
    else:
        resultat = [best_cerv, best_vi]

    # Afegim alternatives (evitem duplicats)
    ids_ja_afegits = {best_vi["item"]["id"], best_cerv["item"]["id"]}
    for r in recomanacions:
        if r["item"]["id"] not in ids_ja_afegits and len(resultat) < 4:
            resultat.append(r)
            ids_ja_afegits.add(r["item"]["id"])

    return resultat


def construir_resposta(tags_plat: list, tags_beguda_exp: list, justificacio_base: str) -> str:
    """
    Construeix un missatge de resposta que menciona tots els criteris detectats:
    ingredient/plat, mètode de cocció, pressupost i beguda explícita.
    """
    _TAGS_PRESSUPOST = {"alt", "baix"}
    tags_menjar = [t for t in tags_plat if t not in _TAGS_PRESSUPOST]
    pressupost  = next((t for t in tags_plat if t in _TAGS_PRESSUPOST), None)

    proteines = [_ETIQUETES_PLAT[t] for t in tags_menjar if t in _ETIQUETES_PLAT]
    coccions  = [_ETIQUETES_COCCIO[t] for t in tags_menjar if t in _ETIQUETES_COCCIO]

    parts = []
    if proteines:
        parts.append(f"**{', '.join(proteines)}**")
    if coccions:
        parts.append(f"**{' i '.join(coccions)}**")
    if pressupost:
        label = "econòmic" if pressupost == "baix" else "premium"
        parts.append(f"pressupost **{label}**")
    if tags_beguda_exp:
        parts.append(f"preferència per **{', '.join(tags_beguda_exp)}**")

    if parts:
        return f"Per a {', '.join(parts)}: {justificacio_base}"
    return justificacio_base


# ──────────────────────────────────────────────
# HELPERS DE PERSISTÈNCIA
# ──────────────────────────────────────────────

def carregar_usuaris() -> dict:
    if not os.path.exists(USERS_FILE):
        return {}
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _desar_usuaris(usuaris: dict) -> None:
    os.makedirs("data", exist_ok=True)
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(usuaris, f, indent=4, ensure_ascii=False)


def guardar_usuari(nom: str, preferencia: str, celler: str) -> None:
    usuaris = carregar_usuaris()
    historial_existent = usuaris.get(nom, {}).get("historial", [])
    usuaris[nom] = {
        "preferencia": preferencia,
        "celler": celler,
        "historial": historial_existent,
    }
    _desar_usuaris(usuaris)


def guardar_historial(nom_usuari: str, nom_beguda: str, tipus_beguda: str, text_plat: str) -> None:
    """Afegeix una entrada a l'historial (màx. 5, sense duplicats consecutius)."""
    usuaris = carregar_usuaris()
    if nom_usuari not in usuaris:
        return
    historial = usuaris[nom_usuari].get("historial", [])
    if historial and historial[0].get("beguda") == nom_beguda:
        return
    historial.insert(0, {
        "beguda": nom_beguda,
        "tipus": tipus_beguda,
        "plat": text_plat[:45],
        "data": datetime.now().strftime("%d/%m/%Y"),
    })
    usuaris[nom_usuari]["historial"] = historial[:5]
    _desar_usuaris(usuaris)


# ──────────────────────────────────────────────
# SERIALITZACIÓ DE RESULTATS
# ──────────────────────────────────────────────

def serialitzar_resultat(resultat: dict) -> dict:
    """Converteix un resultat del motor en un dict JSON-serialitzable."""
    item = resultat["item"]
    return {
        "id":              item.get("id", ""),
        "nom":             item["nom"],
        "tipus":           item.get("tipus", item.get("estil", "")),
        "tipus_beguda":    resultat["tipus_beguda"],
        "do":              item.get("do", ""),
        "estil":           item.get("estil", ""),
        "raim":            item.get("raim", []),
        "caracteristiques": item.get("caracteristiques", ""),
        "pressupost":      item.get("pressupost", "baix"),
        "puntuacio":       resultat["puntuacio"],
        "compatibilitat":  resultat["compatibilitat"],
        "raonament":       resultat["raonament"],
    }


# ──────────────────────────────────────────────
# PÀGINES HTML
# ──────────────────────────────────────────────

@app.get("/")
def index():
    return render_template("index.html")


@app.get("/chat")
def chat():
    return render_template("chat.html")


# ──────────────────────────────────────────────
# API — LOGIN
# ──────────────────────────────────────────────

@app.post("/api/login")
def api_login():
    dades = request.get_json(force=True) or {}
    nom = (dades.get("nom") or "").strip()
    if not nom:
        return jsonify({"ok": False, "error": "Nom obligatori"}), 400

    preferencia = dades.get("preferencia", "M'és igual (Vi i Cervesa)")
    celler = (dades.get("celler") or "").strip()

    guardar_usuari(nom, preferencia, celler)
    session["usuari"] = nom

    return jsonify({"ok": True, "nom": nom})


# ──────────────────────────────────────────────
# API — CHAT (NLP + motor d'inferència)
# ──────────────────────────────────────────────

@app.post("/api/chat")
def api_chat():
    dades = request.get_json(force=True) or {}
    missatge = (dades.get("missatge") or "").strip()
    nom_usuari = (dades.get("usuari") or "").strip() or session.get("usuari", "")

    if not nom_usuari:
        return jsonify({"error": "Sessió no iniciada"}), 401
    if not missatge:
        return jsonify({"error": "Missatge buit"}), 400

    usuaris = carregar_usuaris()
    dades_usuari = usuaris.get(nom_usuari, {
        "preferencia": "M'és igual (Vi i Cervesa)",
        "celler": "",
        "historial": [],
    })

    # ── NLP ──
    intencions = extreure_intencions(missatge)
    tags_plat       = intencions["tags_plat"]
    tags_beguda_exp = intencions["tags_beguda_explicita"]
    tags_origen     = intencions["tags_origen"]
    es_sorpresa     = intencions["es_sorpresa"]

    # ── MODE SORPRÈN-ME ──
    if es_sorpresa:
        ultima_id = dades.get("ultima_sorpresa_id")
        sorpresa = trobar_sorpresa(tags_plat, excloure_id=ultima_id)
        if sorpresa:
            guardar_historial(
                nom_usuari,
                sorpresa["item"]["nom"],
                sorpresa["tipus_beguda"],
                missatge,
            )
            return jsonify({
                "resposta": f"✨ El sommelier tria per tu: **{sorpresa['item']['nom']}**!",
                "recomanacions": [serialitzar_resultat(sorpresa)],
                "celler_match": None,
                "es_sorpresa": True,
                "ultima_sorpresa_id": sorpresa["item"].get("id"),
                "tags_origen": [],
            })
        return jsonify({
            "resposta": "No he trobat cap sorpresa. Digue'm un plat!",
            "recomanacions": [],
        })

    # ── SENSE INTENCIONS CLARES ──
    if not tags_plat and not tags_beguda_exp:
        return jsonify({
            "resposta": (
                "🤔 No he detectat cap ingredient clar. Prova amb frases com:\n"
                "- «Avui faré carn a la brasa»\n"
                "- «Tinc sushi per sopar»\n"
                "- «Paella de marisc, pressupost alt»\n\n"
                "O diga'm **«Sorprèn-me!»** per una recomanació especial 🎲"
            ),
            "recomanacions": [],
            "celler_match": None,
            "es_sorpresa": False,
        })

    # ── MOTOR D'INFERÈNCIA ──
    justificacio, recomanacions = trobar_recomanacions(
        tags_plat=tags_plat,
        tags_beguda_explicita=tags_beguda_exp,
        preferencia=dades_usuari["preferencia"],
        tags_origen=tags_origen,
    )

    if not recomanacions:
        return jsonify({
            "resposta": "No tinc res al catàleg que s'ajusti. Prova a ser més específic!",
            "recomanacions": [],
            "celler_match": None,
            "es_sorpresa": False,
        })

    # ── ORDENACIÓ FINAL SEGONS PREFERÈNCIA ──
    recomanacions_final = ordenar_per_preferencia(recomanacions, dades_usuari["preferencia"])

    # ── CELLER ──
    match_celler = comprovar_celler(recomanacions_final, dades_usuari.get("celler", ""))
    millor = recomanacions_final[0]
    guardar_historial(nom_usuari, millor["item"]["nom"], millor["tipus_beguda"], missatge)

    return jsonify({
        "resposta": construir_resposta(tags_plat, tags_beguda_exp, justificacio),
        "recomanacions": [serialitzar_resultat(r) for r in recomanacions_final],
        "celler_match": match_celler["item"]["nom"] if match_celler else None,
        "es_sorpresa": False,
        "ultima_sorpresa_id": None,
        "tags_origen": tags_origen,
    })


# ──────────────────────────────────────────────
# API — HISTORIAL
# ──────────────────────────────────────────────

@app.get("/api/historial")
def api_historial():
    nom_usuari = request.args.get("usuari", "").strip() or session.get("usuari", "")
    if not nom_usuari:
        return jsonify({"error": "Sessió no iniciada"}), 401
    usuaris = carregar_usuaris()
    historial = usuaris.get(nom_usuari, {}).get("historial", [])
    return jsonify({"historial": historial})


# ──────────────────────────────────────────────
# API — ACTUALITZAR CELLER
# ──────────────────────────────────────────────

@app.post("/api/celler")
def api_celler():
    dades = request.get_json(force=True) or {}
    nom_usuari = (dades.get("usuari") or "").strip() or session.get("usuari", "")
    if not nom_usuari:
        return jsonify({"error": "Sessió no iniciada"}), 401

    nou_celler = (dades.get("celler") or "").strip()
    usuaris = carregar_usuaris()
    if nom_usuari in usuaris:
        usuaris[nom_usuari]["celler"] = nou_celler
        _desar_usuaris(usuaris)
    return jsonify({"ok": True})


# ──────────────────────────────────────────────
# API — DADES D'USUARI
# ──────────────────────────────────────────────

@app.get("/api/usuari")
def api_usuari():
    nom_usuari = request.args.get("usuari", "").strip() or session.get("usuari", "")
    if not nom_usuari:
        return jsonify({"error": "Sessió no iniciada"}), 401
    usuaris = carregar_usuaris()
    dades = usuaris.get(nom_usuari)
    if not dades:
        return jsonify({"error": "Usuari no trobat"}), 404
    return jsonify({
        "nom": nom_usuari,
        "preferencia": dades.get("preferencia", "M'és igual (Vi i Cervesa)"),
        "celler": dades.get("celler", ""),
        "historial": dades.get("historial", []),
    })


# ──────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=False, port=5000, host="127.0.0.1")
