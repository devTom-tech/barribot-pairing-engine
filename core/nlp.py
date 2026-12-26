import string
import unicodedata
import json
import os

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
SINONIMS_FILE = os.path.join(DATA_DIR, "dataset_sinonims.json")

PATRONS_SORPRESA = [
    "sorprenme", "sorpresa", "no se que", "no se",
    "no em decideixo", "tu decideix", "qualsevol cosa",
    "m es igual", "mes igual", "una sorpresa", "decideix tu",
    "no ho se", "no sé",
]


def _carregar_sinonims():
    """Carrega els diccionaris de sinònims des del JSON extern. Fallback: dicts buits."""
    try:
        with open(SINONIMS_FILE, "r", encoding="utf-8") as f:
            dades = json.load(f)
        return (
            dades.get("plat", {}),
            dades.get("beguda_explicita", {}),
            dades.get("do_origen", {}),
        )
    except (FileNotFoundError, json.JSONDecodeError):
        return {}, {}, {}


def netejar_text(text):
    """Normalitza text: minúscules, sense accents, sense puntuació."""
    text = text.lower()
    text = ''.join(
        c for c in unicodedata.normalize('NFD', text)
        if unicodedata.category(c) != 'Mn'
    )
    for p in string.punctuation + '¿¡':
        text = text.replace(p, ' ')
    return text


def _conte_sinonim(paraules_frase, sinonim_net):
    """
    Comprova si el sinònim apareix com a seqüència de paraules completes.
    Evita falsos positius per substrings ('au' dins 'blau', 'ostres' dins 'postres').
    """
    paraules_sinonim = sinonim_net.split()
    n = len(paraules_sinonim)
    if n == 0:
        return False
    for i in range(len(paraules_frase) - n + 1):
        if paraules_frase[i:i + n] == paraules_sinonim:
            return True
    return False


def extreure_intencions(frase_usuari):
    """
    Extreu totes les intencions de la frase de l'usuari.

    Retorna un dict amb:
      - tags_plat (list): tags de menjar detectats
      - tags_beguda_explicita (list): begudes/DOs concretes (rioja, ribera, cava...)
      - tags_origen (list): DOs/regions per al boost (rioja, priorat...)
      - es_sorpresa (bool): True si l'usuari vol mode sorpresa
    """
    diccionari_plat, diccionari_beguda, diccionari_origen = _carregar_sinonims()

    frase_neta = netejar_text(frase_usuari)
    # Pre-dividir en paraules per al matching exacte
    paraules_frase = frase_neta.split()

    tags_plat = set()
    tags_beguda = set()
    tags_origen = set()

    # 1. Detecció de plats/menjar (matching per paraules completes)
    for tag_ideal, llista_sinonims in diccionari_plat.items():
        for sinonim in llista_sinonims:
            if _conte_sinonim(paraules_frase, netejar_text(sinonim)):
                tags_plat.add(tag_ideal)

    # 2. Detecció de beguda/DO concreta (rioja, ribera, cava, blanc, negre...)
    for tag_beguda, llista_sinonims in diccionari_beguda.items():
        for sinonim in llista_sinonims:
            if _conte_sinonim(paraules_frase, netejar_text(sinonim)):
                tags_beguda.add(tag_beguda)

    # 3. Detecció de DO/origen per al boost de +500 punts
    for do_key, llista_sinonims in diccionari_origen.items():
        for sinonim in llista_sinonims:
            if _conte_sinonim(paraules_frase, netejar_text(sinonim)):
                tags_origen.add(do_key)

    # 4. Detecció del mode Sorprèn-me
    es_sorpresa = any(
        _conte_sinonim(paraules_frase, netejar_text(p)) for p in PATRONS_SORPRESA
    )

    return {
        "tags_plat": list(tags_plat),
        "tags_beguda_explicita": list(tags_beguda),
        "tags_origen": list(tags_origen),
        "es_sorpresa": es_sorpresa,
    }
