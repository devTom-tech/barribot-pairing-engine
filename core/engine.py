import json
import os
import random
import unicodedata

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
VINS_FILE = os.path.join(DATA_DIR, "dataset_vinos.json")
CERVESES_FILE = os.path.join(DATA_DIR, "dataset_cerveses.json")
REGLES_FILE = os.path.join(DATA_DIR, "regles.json")

# Tags de pressupost — tractats com a filtre dur, no com a puntuació
_TAGS_PRESSUPOST = frozenset({"alt", "baix"})

# Prioritats per al raonament: ingredient principal > cocció > altres
_TAGS_PROTEINA = frozenset({
    "carn_greixosa", "carn_magra", "peix_blanc", "peix_blau",
    "marisc", "sushi", "ostra", "arros_marisc",
    "pasta_tomaquet", "pasta_formatge", "formatge_curat", "formatge_blau",
    "postres_xocolata", "postres_fruita", "amanida", "menjar_picant",
})
_TAGS_COCCIO = frozenset({"brasa", "forn", "fregit", "rostit"})

# Pesos per a la puntuació: ingredient/plat pesa el doble que la cocció
# Ingredient 2× — Cocció 1×  → diferencia opcions que encaixen pel plat vs. per la cocció
_PESOS_TAG = {tag: 2 for tag in _TAGS_PROTEINA}
_PESOS_TAG.update({tag: 1 for tag in _TAGS_COCCIO})

# Mapa per al boost de DO/origen (+100 punts si l'usuari demana una zona)
DO_MATCHING = {
    "priorat":    ["priorat", "priorato"],
    "penedes":    ["penedes", "penedès", "emporda", "empordà", "montsant"],
    "cava":       ["cava", "corpinnat"],
    "rias_baixas": ["rías baixas", "rias baixas", "albariño"],
    "ribera":     ["ribera del duero", "ribera"],
    "rioja":      ["rioja"],
    "navarra":    ["navarra"],
    "emporda":    ["empordà", "emporda"],
    "montsant":   ["montsant"],
    "jerez":      ["jerez", "xeres"],
    "bierzo":     ["bierzo"],
}

# Frases de raonament per a cada tag de menjar
RAONAMENTS_MENJAR = {
    "carn_greixosa":    "la carn greixosa necessita tanins marcats per netejar el paladar",
    "carn_magra":       "les carns blanques és delicades i s'equilibren bé amb cossos mitjans",
    "peix_blanc":       "el peix blanc requereix frescor i acidesa suau per no tapar-lo",
    "peix_blau":        "el peix blau té sabors intensos que demanen acidesa refrescant",
    "marisc":           "el marisc brilla amb begudes lleugeres i minerals",
    "menjar_picant":    "el picant necessita una mica de dolçor o bombolla per calmar el foc",
    "pasta_tomaquet":   "el tomàquet àcid vol una beguda amb bona acidesa per harmonitzar",
    "pasta_formatge":   "el formatge cremós demana textures sedoses i frescor",
    "sushi":            "el sushi requereix netedat en boca i delicadesa aromàtica",
    "brasa":            "la brasa i el fum potencien begudes amb notes torrades o amargor",
    "fregit":           "el fregit greu necessita bombolles o acidesa que netegi l'oli",
    "amanida":          "les amanides s'ajunten millor amb begudes lleugeres i fresques",
    "arros_marisc":     "la paella demana begudes amb mineralitat i un punt salí",
    "formatge_curat":   "el formatge curat és potent i vol una beguda amb estructura",
    "formatge_blau":    "el formatge blau necessita dolçor per contrarestar la seva intensitat",
    "postres_xocolata": "la xocolata vol la dolçor concentrada d'un vi fortifidat",
    "postres_fruita":   "les postres de fruita demanen frescor i aroma afruitat",
    "ostra":            "les ostres són salines i minerals, ideals amb els vins més purs",
    "rostit":           "el rostit necessita estructura i fusta ben integrada",
    "forn":             "els preparats al forn combinen bé amb vins complexos i elegants",
    "alt":              "encaixa perfectament amb el teu pressupost premium",
    "baix":             "té una excel·lent relació qualitat-preu per al dia a dia",
}


def carregar_json(filepath):
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def construir_raonament(item, tags_plat):
    """
    Construeix una frase dinàmica explicant per què l'item encaixa.
    Prioritat: 1) ingredient/plat  2) cocció  3) pressupost
    """
    tags_menjar = [t for t in tags_plat if t not in _TAGS_PRESSUPOST]
    tags_coincidents = set(item["tags_ideals"]).intersection(set(tags_menjar))
    raons = []

    # Prioritat 1: ingredient principal o plat
    for tag in tags_coincidents:
        if tag in _TAGS_PROTEINA and tag in RAONAMENTS_MENJAR:
            raons.append(RAONAMENTS_MENJAR[tag])
            break

    # Prioritat 2: mètode de cocció (afegeix context addicional)
    for tag in tags_coincidents:
        if tag in _TAGS_COCCIO and tag in RAONAMENTS_MENJAR:
            raons.append(RAONAMENTS_MENJAR[tag])
            break

    # Fallback: qualsevol tag coincident amb raonament
    if not raons:
        for tag in tags_coincidents:
            if tag in RAONAMENTS_MENJAR:
                raons.append(RAONAMENTS_MENJAR[tag])
                if len(raons) == 2:
                    break

    # Mencionar el pressupost si era un criteri de l'usuari
    pres_item = item.get("pressupost", "")
    if "alt" in tags_plat and pres_item == "alt":
        raons.append("s'adapta al teu pressupost premium")
    elif "baix" in tags_plat and pres_item == "baix":
        raons.append("és econòmic però de gran qualitat")

    nom = item["nom"]
    if not raons:
        return f"Recomano **{nom}** per la seva excel·lent compatibilitat amb el teu plat."
    if len(raons) == 1:
        return f"Recomano **{nom}** perquè {raons[0]}."
    return f"Recomano **{nom}** perquè {raons[0]}, i a més {raons[1]}."


def calcular_compatibilitat(item, tags_plat):
    """
    Calcula el % de compatibilitat ponderada entre l'item i la petició de l'usuari.
    Ingredient/plat val 2×, cocció val 1×. Ignora tags de pressupost.
    """
    tags_menjar = [t for t in tags_plat if t not in _TAGS_PRESSUPOST]
    if not tags_menjar:
        return 100 if item.get("pressupost") in tags_plat else 75
    tags_comuns = set(item["tags_ideals"]).intersection(set(tags_menjar))
    pes_total  = sum(_PESOS_TAG.get(t, 1) for t in tags_menjar)
    pes_comuns = sum(_PESOS_TAG.get(t, 1) for t in tags_comuns)
    return round((pes_comuns / pes_total) * 100) if pes_total > 0 else 0


def trobar_recomanacions(
    tags_plat,
    tags_beguda_explicita,
    preferencia="M'és igual (Vi i Cervesa)",
    tags_origen=None,
):
    """
    Motor d'inferència principal basat en regles IF-THEN.
    Avalua vins I cerveses i retorna (justificacio, resultats_ordenats).
    La preferència de beguda prové sempre del perfil de l'onboarding.
    """
    if tags_origen is None:
        tags_origen = []

    dades_vins = carregar_json(VINS_FILE).get("vins", [])
    dades_cerveses = carregar_json(CERVESES_FILE).get("cerveses", [])
    regles = carregar_json(REGLES_FILE).get("regles_base", {})

    resultats = []
    justificacio = "Aquí tens la selecció dissenyada pel nostre algorisme per al teu plat."

    # Justificació principal basada en el menjar
    for tag in tags_plat:
        if tag in regles:
            justificacio = regles[tag]
            break

    # ── Separar pressupost dels tags de menjar/cocció ──
    pressupost_usuari = next((t for t in tags_plat if t in _TAGS_PRESSUPOST), None)
    tags_menjar = [t for t in tags_plat if t not in _TAGS_PRESSUPOST]
    n_menjar = len(tags_menjar)

    def _avaluar_item(item):
        """
        Puntua un item aplicant:
          1. Filtre dur de pressupost (exclou si no coincideix)
          2. Puntuació proporcional a la cobertura de tags de menjar
          3. Boosts opcionals per DO i beguda explícita
        Retorna (puntuacio, exclòs) on exclòs=True si no ha de sortir.
        """
        # 1. FILTRE DUR DE PRESSUPOST
        if pressupost_usuari and item.get("pressupost") != pressupost_usuari:
            return 0, True

        # 2. COBERTURA PONDERADA DE TAGS DE MENJAR
        # Ingredient/plat val 2× — Cocció val 1×
        tags_comuns = set(item["tags_ideals"]).intersection(set(tags_menjar))

        # Si l'usuari ha especificat menjar, l'item ha de cobrir-ne almenys 1 tag
        if n_menjar > 0 and not tags_comuns:
            return 0, True

        if n_menjar > 0:
            pes_total  = sum(_PESOS_TAG.get(t, 1) for t in tags_menjar)
            pes_comuns = sum(_PESOS_TAG.get(t, 1) for t in tags_comuns)
            puntuacio  = round((pes_comuns / pes_total) * 100) if pes_total > 0 else 0
        else:
            # Només s'ha especificat pressupost (i ja ha passat el filtre)
            puntuacio = 50

        return puntuacio, False

    # ---- AVALUAR VINS ----
    if "Vi" in preferencia or "igual" in preferencia.lower():
        for vi in dades_vins:
            puntuacio, exclos = _avaluar_item(vi)
            if exclos:
                continue

            # Boost per DO/origen sol·licitat (+100 pts sobre escala 0-100)
            vi_do = vi.get("do", "").lower()
            for tag_o in tags_origen:
                per_do = DO_MATCHING.get(tag_o, [tag_o])
                if any(ms in vi_do for ms in per_do):
                    puntuacio += 100
                    break

            # Boost per beguda explícita (rioja, ribera, cava...) (+200 pts)
            vi_complet = (vi["nom"] + " " + vi.get("do", "") + " " + vi["tipus"]).lower()
            for tag_b in tags_beguda_explicita:
                if tag_b.lower() in vi_complet:
                    puntuacio += 200
                    justificacio = f"He respectat la teva elecció. {justificacio}"
                    break

            resultats.append({
                "tipus_beguda": "Vi",
                "item": vi,
                "puntuacio": puntuacio,
                "compatibilitat": calcular_compatibilitat(vi, tags_plat),
                "raonament": construir_raonament(vi, tags_plat),
            })

    # ---- AVALUAR CERVESES ----
    if "Cervesa" in preferencia or "igual" in preferencia.lower():
        for cervesa in dades_cerveses:
            puntuacio, exclos = _avaluar_item(cervesa)
            if exclos:
                continue

            resultats.append({
                "tipus_beguda": "Cervesa",
                "item": cervesa,
                "puntuacio": puntuacio,
                "compatibilitat": calcular_compatibilitat(cervesa, tags_plat),
                "raonament": construir_raonament(cervesa, tags_plat),
            })

    resultats_ordenats = sorted(resultats, key=lambda x: x["puntuacio"], reverse=True)
    return justificacio, resultats_ordenats


def trobar_sorpresa(tags_plat=None, excloure_id=None):
    """
    Retorna una recomanació aleatòria per al mode Sorprèn-me.
    excloure_id: id de l'item de l'última sorpresa per evitar repeticions.
    """
    if tags_plat is None:
        tags_plat = []

    dades_vins = carregar_json(VINS_FILE).get("vins", [])
    dades_cerveses = carregar_json(CERVESES_FILE).get("cerveses", [])
    tots = []

    for vi in dades_vins:
        tags_comuns = set(vi["tags_ideals"]).intersection(set(tags_plat)) if tags_plat else set()
        puntuacio = len(tags_comuns) * 10 if tags_plat else 10
        tots.append({
            "tipus_beguda": "Vi",
            "item": vi,
            "puntuacio": puntuacio,
            "compatibilitat": calcular_compatibilitat(vi, tags_plat) if tags_plat else 50,
            "raonament": construir_raonament(vi, tags_plat) if tags_plat
                         else f"El sommelier et recomana avui el **{vi['nom']}**.",
        })

    for cervesa in dades_cerveses:
        tags_comuns = set(cervesa["tags_ideals"]).intersection(set(tags_plat)) if tags_plat else set()
        puntuacio = len(tags_comuns) * 10 if tags_plat else 10
        tots.append({
            "tipus_beguda": "Cervesa",
            "item": cervesa,
            "puntuacio": puntuacio,
            "compatibilitat": calcular_compatibilitat(cervesa, tags_plat) if tags_plat else 50,
            "raonament": construir_raonament(cervesa, tags_plat) if tags_plat
                         else f"El sommelier et recomana avui la **{cervesa['nom']}**.",
        })

    # Preferir els ben puntuats i excloure l'última sorpresa per evitar repeticions
    bons = [r for r in tots if r["puntuacio"] >= 10]
    pool = bons if bons else tots
    pool_sense_repeticio = [r for r in pool if r["item"].get("id") != excloure_id]
    pool_final = pool_sense_repeticio if pool_sense_repeticio else pool
    return random.choice(pool_final) if pool_final else None


def _normalitzar(text):
    """Minúscules + sense accents per a comparació robusta."""
    text = text.lower()
    return ''.join(
        c for c in unicodedata.normalize('NFD', text)
        if unicodedata.category(c) != 'Mn'
    )


_STOP_CELLER = {"tinc", "tenim", "tens", "vull", "molt", "una", "este", "esta", "para"}


def comprovar_celler(resultats, text_celler):
    """
    Cerca al celler privat de l'usuari si té alguna beguda que marida bé.
    Retorna la beguda amb MÉS paraules coincidents (no la primera que en té).
    Normalitza accents per evitar que 'albarino' no trobi 'Albariño'.
    """
    if not text_celler:
        return None

    celler_norm = _normalitzar(text_celler)
    paraules_celler = [
        p for p in celler_norm.split()
        if len(p) > 3 and p not in _STOP_CELLER
    ]

    # Primer: cerca per nom exacte (màxima prioritat)
    for resultat in resultats:
        nom_norm = _normalitzar(resultat["item"]["nom"])
        if nom_norm in celler_norm:
            return resultat

    # Segon: retornar la beguda amb el MÀXIM nombre de paraules coincidents
    millor = None
    millor_count = 0

    for resultat in resultats:
        item = resultat["item"]
        camps_cerca = _normalitzar(" ".join(filter(None, [
            item.get("nom", ""),
            item.get("do", ""),
            item.get("tipus", ""),
            item.get("estil", ""),
            " ".join(item.get("raim", [])),
        ])))
        count = sum(1 for p in paraules_celler if p in camps_cerca)
        if count > millor_count:
            millor_count = count
            millor = resultat

    return millor if millor_count > 0 else None
