"""Front integration fixes (bloc F): text typed in a browser, explicit format, preparation sheet, voice, labels, typing."""
import re
import unicodedata
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, emplacements, gabarits
from app.marches import llm as llm_mod
from app.marches.schemas import ReponseChat

c = TestClient(app)


@pytest.fixture(autouse=True)
def _vider():
    agent.ETATS.clear()
    api.CACHE_CHAT.update(empreinte=None, items={})


def post(message, **extra):
    r = c.post("/api/marches/chat", json={"message": message, **extra})
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- 1. the jury sentence, as a browser sends it
PHRASES = {
    "fr": "L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.",
    "ar": "الوكالة ترغب في اقتناء 50 حاسوب، ساعدني على إعداد الصفقة",
    "derja_ar": "نحب نشريو 50 حاسوب، حضرلي الصفقة",
    "arabizi": "n7eb nechri 50 ordinateur, 7adharli el marché",
    "en": "AFI would like to acquire 50 computers. Help me prepare this tender.",
}
VARIANTES = {
    "brut": lambda t: t,
    "apostrophe_typographique": lambda t: t.replace("'", "’"),
    "nbsp": lambda t: t.replace(" ", " "),
    "nbsp_fine": lambda t: t.replace(" ", " "),
    "espaces_doubles": lambda t: t.replace(" ", "  "),
    "retour_ligne": lambda t: t.replace(". ", ".\r\n").replace(", ", ",\n"),
    "tabulation": lambda t: t.replace(" ", "\t"),
    "guillemets": lambda t: f"« {t} »",
    "guillemets_droits": lambda t: f'"{t}"',
    "majuscules": lambda t: t.upper(),
    "minuscules": lambda t: t.lower(),
    "tiret_insecable": lambda t: t.replace("-", "‑"),
    "tiret_long": lambda t: t.replace("-", "–"),
    "invisibles": lambda t: "‏​" + t.replace(" ", " ​"),
    "nfd": lambda t: unicodedata.normalize("NFD", t),
    "espaces_autour": lambda t: "  " + t + " \n",
}
EXTRAS = [{}, {"conversation_id": "front-1", "history": [], "format": "standard"},
          {"conversation_id": "front-2", "history": [{"role": "user", "content": "Bonjour"}], "role": "agent_marches"}]


@pytest.mark.parametrize("langue", PHRASES)
@pytest.mark.parametrize("variante", VARIANTES)
def test_phrase_du_jury_toutes_variantes(langue, variante):
    for extra in EXTRAS:
        r = post(VARIANTES[variante](PHRASES[langue]), **extra)
        assert r["intention"] == "preparer_marche", (langue, variante, extra, r["intention"])


def test_typographie_ne_change_pas_les_autres_intentions():
    assert post("Quelle est la pénalité pour 80 jours de retard d’exécution sur 350 000 DT HT ?")["intention"] == "penalites"
    assert post("Quelle  procédure   pour 350 000 DT de travaux ?")["intention"] == "seuil_procedure"
    assert post("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000, 80 jours de retard")["parametres"]["jours_retard"] == 80


def test_apostrophe_typographique_dans_le_lexique():
    # « retard d'exécution » is a lexicon entry written with a straight apostrophe
    assert post("Le marché est à 40 % d’avancement et 65 % du délai est écoulé")["intention"] == "analyse_avancement"


# ---------------------------------------------------------------- 2. explicit format
def test_format_explicite_l_emporte_sur_le_texte():
    q = "Quelle procédure pour 350 000 DT de travaux ?"
    assert post(q)["format"] == "standard"
    assert post(q, format="tableau")["format"] == "tableau"
    assert post(q + " en tableau", format="bref")["format"] == "bref"
    assert post(q + " en tableau")["format"] == "tableau"  # no field: keyword detection unchanged
    assert post(q, format="detaille")["format"] == "detaille"
    assert c.post("/api/marches/chat", json={"message": q, "format": "xml"}).status_code == 422


# ---------------------------------------------------------------- 3. preparation sheet
def test_fiche_montants_tunisiens():
    d = c.post("/api/marches/documents/preparation",
               json={"objet": "50 ordinateurs", "montant_estime_ttc": 180000}).json()
    champs = {ch["libelle"]: ch["valeur"] for s in d["sections"] for ch in s["champs"]}
    assert champs["Valeur estimée TTC (DT)"] == "180 000,000"
    tout = " ".join(str(s.get("texte")) + " ".join(str(ch["valeur"]) for ch in s["champs"]) for s in d["sections"])
    assert not re.search(r"\d\.\d{3}\b", tout)


def test_reponse_preparation_markdown_aere():
    for q in ("L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.",
              "L'AFI souhaite acquérir 50 ordinateurs pour 180 000 DT TTC. Aide-moi à préparer ce marché."):
        lignes = post(q)["reponse"].split("\n")
        for i, l in enumerate(lignes):
            if l.startswith("|") and not lignes[i - 1].startswith("|"):
                assert lignes[i - 1] == "", "table must be preceded by a blank line"
            if l.startswith("|") and i + 1 < len(lignes) and not lignes[i + 1].startswith("|"):
                assert lignes[i + 1] == "", "table must be followed by a blank line"
        derniere = next(i for i, l in enumerate(lignes) if l.startswith("L'agent prépare"))
        assert lignes[derniere - 1] == ""
        assert not any(a == "" and b == "" for a, b in zip(lignes, lignes[1:]))


# ---------------------------------------------------------------- 4. voice: silence and Whisper hallucinations
class FauxSTT:
    def __init__(self, texte):
        self.texte = texte

    def transcrire(self, audio, nom, prompt, langue=None):
        return self.texte, "whisper-large-v3-turbo"


@pytest.mark.parametrize("texte", ["", "  ", " . ", "...", "؟", "Thank you.", "Thank you for watching!",
                                   "Thanks for watching", "Merci.", "Merci !", "Sous-titrage ST' 501",
                                   "Sous-titres réalisés par la communauté d'Amara.org",
                                   "ترجمة نانسي قنقر",
                                   "ترجمة", "Thank you very much"])
def test_voix_aucune_parole(monkeypatch, texte):
    monkeypatch.setattr(llm_mod, "client", lambda provider=None: FauxSTT(texte))
    r = c.post("/api/marches/voix/transcrire", content=b"x", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 200
    assert r.json() == {"texte": "", "langue": None, "modele": "whisper-large-v3-turbo", "raison": "aucune_parole"}


def test_voix_vraie_phrase_gardee(monkeypatch):
    q = "Merci de me dire quelle procédure s'applique à 350 000 DT"
    monkeypatch.setattr(llm_mod, "client", lambda provider=None: FauxSTT(q))
    r = c.post("/api/marches/voix/transcrire", content=b"x", headers={"Content-Type": "audio/webm"}).json()
    assert r["texte"] == q and r["raison"] is None and r["langue"] == "fr"


class FauxGroq:
    """openai-like client: records the call, returns a verbose_json answer."""

    def __init__(self, segments, texte):
        self.appel = None
        rep = SimpleNamespace(text=texte, segments=segments)

        def create(**kw):
            self.appel = kw
            return rep
        self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=create))


def stt(segments, texte):
    llm = llm_mod.LLM("groq", "http://x", ["k1"], modele="m")
    llm._clients[1] = FauxGroq(segments, texte)
    return llm, llm._clients[1]


def test_groq_verbose_json_et_silence():
    llm, faux = stt([{"no_speech_prob": 0.9}, SimpleNamespace(no_speech_prob=0.7)], "Quelle procédure ?")
    assert llm.transcrire(b"a", "audio.webm", "p")[0] == ""  # every segment above 0.6: not speech
    assert faux.appel["response_format"] == "verbose_json"
    llm, _ = stt([{"no_speech_prob": 0.9}, {"no_speech_prob": 0.1}], "Quelle procédure ?")
    assert llm.transcrire(b"a", "audio.webm", "p")[0] == "Quelle procédure ?"
    llm, _ = stt([{"no_speech_prob": 0.6}], "Quelle procédure ?")  # 0.6 is not > 0.6
    assert llm.transcrire(b"a", "audio.webm", "p")[0] == "Quelle procédure ?"
    llm, _ = stt([], "Quelle procédure ?")  # no segment information: keep the text
    assert llm.transcrire(b"a", "audio.webm", "p")[0] == "Quelle procédure ?"


def test_voix_silence_de_bout_en_bout(monkeypatch):
    llm, _ = stt([{"no_speech_prob": 0.95}], "Quelle procédure pour 350 000 DT ?")
    monkeypatch.setattr(llm_mod, "client", lambda provider=None: llm)
    r = c.post("/api/marches/voix/transcrire", content=b"x", headers={"Content-Type": "audio/webm"}).json()
    assert r["texte"] == "" and r["raison"] == "aucune_parole"


# ---------------------------------------------------------------- 5. labels and mixed scripts
ARABE = "ء-يٱ-ۓ"
MIXTE = re.compile(rf"\S*(?:[{ARABE}][A-Za-zÀ-ÿ]|[A-Za-zÀ-ÿ][{ARABE}])\S*")


def _textes(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _textes(v)
    elif isinstance(o, list):
        for v in o:
            yield from _textes(v)


@pytest.mark.parametrize("langue", ["ar", "derja_ar"])
def test_gabarits_sans_lettres_latines_collees_aux_arabes(langue):
    mixtes = [m for t in _textes(gabarits.charger(langue)) for m in MIXTE.findall(re.sub(r"\{\{[^}]*\}\}", "", t))]
    assert mixtes == []


@pytest.mark.parametrize("t", ["الفصل 51 [رéglementaire] يقول",
                               "(الفصل 5) [رeglementaire].", "x [Réglementaire] y",
                               "x [رégléementaire] y"])
def test_etiquette_deformee_par_le_llm_supprimee(t):
    assert "[" not in emplacements.sans_etiquettes(t)
    assert emplacements.sans_etiquettes("voir [CSM] et [1]") == "voir [CSM] et [1]"


# ---------------------------------------------------------------- 6. typing of `correction`
def test_correction_typee():
    assert "Correction" in str(ReponseChat.model_json_schema()["properties"]["correction"])
    cid = "typage"
    post("Pénalités pour un marché de 1 000 000 DT HT, taux 1/1000, 80 jours de retard", conversation_id=cid)
    r = post("non, 90 jours", conversation_id=cid)
    corr = r["correction"]
    assert [{k: x[k] for k in ("parametre", "ancien", "nouveau")} for x in corr] == [
        {"parametre": "jours_retard", "ancien": "80", "nouveau": "90"}]
    assert corr[0]["affichage"]["nouveau"] == {"fr": "90 jours", "ar": "90 يوماً", "tn": "90 يوم"}  # bloc L: formatted text
