"""OpenAI-compatible LLM with Groq key rotation and local Ollama fallback.

- LLM_API_KEYS (comma-separated) or LLM_API_KEY. Keys are never logged: only their index (1, 2, ...).
- 429: switch to the next key at once. x-ratelimit-* / retry-after tell a per-minute limit (key reusable after
  the delay) from a daily one (key exhausted until reset).
- Every key exhausted -> Ollama, mode_llm = "local-fallback", never a raw error.
- LLM_PROVIDER=ollama -> confidential mode (local only).
- Any number of keys. LLM_DEMO_KEY_INDEX (1-based, optional) reserves one key's quota for the pitch:
  LLM_MODE=demo -> demo key first, then the others; LLM_MODE=dev (default) -> the demo key is used only once every
  other key is exhausted for the day (a per-minute limit on the others means wait or local fallback, not the demo key).
- Model per mode (Groq limits are per model: dev work never consumes the demo model's quota):
  LLM_MODE=dev -> LLM_MODEL_DEV (default openai/gpt-oss-20b), LLM_MODE=demo -> LLM_MODEL_DEMO (default
  openai/gpt-oss-120b). Ollama: LLM_MODEL_LOCAL. reasoning_effort is sent to gpt-oss models only.
"""
import json
import os
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

import openai
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[3]
DEFAUTS = {"groq": "https://api.groq.com/openai/v1", "ollama": "http://localhost:11434/v1"}
# Preference by model family for tool calling (substrings, not hard-coded model names); first match wins.
PREFERENCES = ["llama-3.3-70b", "llama-4-maverick", "llama-4-scout", "gpt-oss-120b", "kimi-k2", "qwen3", "qwen-qwq",
               "gpt-oss", "llama-3.1-70b", "qwen2.5", "llama3", "mistral"]
EXCLUS = ("whisper", "guard", "tts", "embed", "playai", "distil", "prompt-guard", "compound", "allam", "orpheus", "safeguard")
MODELES_PAR_MODE = {"dev": "openai/gpt-oss-20b", "demo": "openai/gpt-oss-120b"}
ATTENTE_MAX = 20  # s: wait for a per-minute cooldown rather than falling back to local, if it is that short


class LLMIndisponible(RuntimeError):
    pass


class LLMDelai(LLMIndisponible):
    """The LLM time budget of the request is spent: the caller answers with the deterministic template."""


# Time budget of the LLM work of one request (key rotation, retries and waits included). Never exceeded: each HTTP call
# gets the remaining time as its timeout. Confidential mode (local Ollama on a CPU) has its own, longer budget.
ECHEANCE: ContextVar[float | None] = ContextVar("echeance_llm", default=None)


def duree_budget(local: bool = False) -> float:
    nom, defaut = ("LLM_TIMEOUT_LOCAL_S", 60.0) if local else ("LLM_TIMEOUT_S", 8.0)
    try:
        return max(0.1, float(os.environ.get(nom) or defaut))
    except ValueError:
        return defaut


@contextmanager
def budget(fin: float | None = None, local: bool = False):
    """Deadline (time.time()) of the LLM calls made inside; `fin` reuses the one of an earlier phase of the request."""
    jeton = ECHEANCE.set(fin or time.time() + duree_budget(local))
    try:
        yield ECHEANCE.get()
    finally:
        ECHEANCE.reset(jeton)


def charger_env(path: Path = ROOT / ".env"):
    if path.exists():
        for ligne in path.read_text(encoding="utf-8").splitlines():
            if "=" in ligne and not ligne.lstrip().startswith("#"):
                k, v = ligne.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def choisir_modele(ids: list[str]) -> str:
    candidats = [i for i in ids if not any(x in i.lower() for x in EXCLUS)]
    for pref in PREFERENCES:
        for i in sorted(candidats):
            if pref in i.lower():
                return i
    if not candidats:
        raise LLMIndisponible("aucun modèle de chat disponible sur l'endpoint")
    return sorted(candidats)[0]


def duree(s: str | None) -> float | None:
    """Groq durations: '7.66s', '2m59.56s', '1h2m3s', '120ms'."""
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        pass
    total, trouve = 0.0, False
    for n, u in re.findall(r"([\d.]+)(ms|h|m|s)", s):
        total += float(n) * {"ms": 0.001, "h": 3600, "m": 60, "s": 1}[u]
        trouve = True
    return total if trouve else None


def nature_limite(headers, message: str) -> tuple[str, float]:
    """-> ("jour" | "minute", seconds until reusable)."""
    msg = (message or "").lower()
    retry = duree(headers.get("retry-after"))
    if "per day" in msg or "(rpd)" in msg or "(tpd)" in msg or headers.get("x-ratelimit-remaining-requests") == "0":
        return "jour", duree(headers.get("x-ratelimit-reset-requests")) or retry or 3600.0
    return "minute", retry or duree(headers.get("x-ratelimit-reset-tokens")) or 10.0


class Cle:
    def __init__(self, index: int, valeur: str):
        self.index, self._valeur = index, valeur
        self.disponible_a, self.epuisee_jour = 0.0, False
        self.tokens: list[tuple[float, int]] = []  # (t, tokens) over the last minute
        self.limite_tpm: int | None = None

    def tokens_minute(self) -> int:
        maintenant = time.time()
        self.tokens = [(t, n) for t, n in self.tokens if maintenant - t < 60]
        return sum(n for _, n in self.tokens)

    def __repr__(self):  # never expose the value
        return f"Cle(index={self.index})"


class LLM:
    def __init__(self, provider: str, base: str, cles: list[str], modele: str | None = None,
                 cle_demo: int | None = None, usage: str = "dev"):
        self.provider, self.base = provider, base
        self.cles = [Cle(i + 1, v) for i, v in enumerate(cles)]
        self.cle_demo = cle_demo if cle_demo and 1 <= cle_demo <= len(self.cles) else None  # out of range: ignored
        self.cle_demo_demandee, self.usage = cle_demo, "demo" if usage == "demo" else "dev"
        self._clients: dict[int, OpenAI] = {}
        self.journal: list[dict] = []  # per request: key index, tokens, provider — never the key
        self.modele = modele or choisir_modele(self.modeles())
        self._local = None

    def modeles(self) -> list[str]:
        for c in self.cles:
            try:
                return [m.id for m in self._client(c).models.list().data]
            except openai.RateLimitError:
                continue
            except Exception as e:
                raise LLMIndisponible(f"liste des modèles inaccessible ({type(e).__name__})") from e
        raise LLMIndisponible("liste des modèles inaccessible (429 sur toutes les clés)")

    @property
    def mode(self) -> str:
        return f"{self.provider}:{self.modele}" + (" (confidentiel, local)" if self.provider == "ollama" else "")

    def _client(self, cle: Cle) -> OpenAI:
        if cle.index not in self._clients:
            self._clients[cle.index] = OpenAI(base_url=self.base, api_key=cle._valeur, timeout=90, max_retries=0)
        return self._clients[cle.index]

    def _libre_a(self, c: Cle, estimation: int) -> float:
        """When this key can take the request (now if <= time.time())."""
        t = c.disponible_a
        if c.limite_tpm and c.tokens_minute() + estimation > c.limite_tpm and c.tokens:
            t = max(t, c.tokens[0][0] + 60)  # proactive: wait until the tokens-per-minute budget frees up
        return t

    @staticmethod
    def _epuisee(c: Cle, maintenant: float) -> bool:
        return c.epuisee_jour and c.disponible_a > maintenant

    def ordre(self) -> list[Cle]:
        """Keys in the order they may be used (see module docstring for the demo key)."""
        demo = next((c for c in self.cles if c.index == self.cle_demo), None)
        if demo is None:
            return self.cles
        autres = [c for c in self.cles if c is not demo]
        if self.usage == "demo":
            return [demo] + autres
        maintenant = time.time()
        return autres + [demo] if all(self._epuisee(c, maintenant) for c in autres) else autres

    def _choisir_cle(self, estimation: int) -> Cle | None:
        maintenant = time.time()
        return next((c for c in self.ordre() if self._libre_a(c, estimation) <= maintenant), None)

    def _local_fallback(self):
        if self._local is None:
            try:
                self._local = LLM("ollama", DEFAUTS["ollama"], ["ollama"], os.environ.get("LLM_MODEL_LOCAL"))
            except Exception as e:
                raise LLMIndisponible(f"clés épuisées et Ollama injoignable ({type(e).__name__})") from e
        return self._local

    def complete(self, **kw):
        if ECHEANCE.get() is None:  # direct caller (not inside a request budget): one budget for this call
            with budget(local=self.provider == "ollama"):
                return self._complete(**kw)
        return self._complete(**kw)

    def _complete(self, **kw):
        fin = ECHEANCE.get()
        kw.setdefault("model", self.modele)
        if self.provider == "groq" and "gpt-oss" in kw["model"]:  # Groq docs: low | medium | high, gpt-oss only
            kw.setdefault("reasoning_effort", os.environ.get("LLM_REASONING_EFFORT", "low"))
        estimation = len(json.dumps(kw.get("messages", []), ensure_ascii=False, default=str)) // 3 + kw.get("max_tokens", 700)
        for _ in range(len(self.cles) * 3 + 2):
            reste = fin - time.time()
            if reste <= 0:
                raise LLMDelai("budget de temps LLM dépassé")
            cle = self._choisir_cle(estimation)
            if cle is None:
                attente = min((self._libre_a(c, estimation) for c in self.ordre() if not c.epuisee_jour), default=None)
                if attente is not None and attente - time.time() <= min(float(os.environ.get("LLM_ATTENTE_MAX", ATTENTE_MAX)),
                                                                         reste - 0.5):
                    time.sleep(max(0.0, attente - time.time()) + 0.2)
                    continue
                if self.provider == "ollama":
                    raise LLMIndisponible("Ollama indisponible")
                local = self._local_fallback()
                # gpt-oss-only parameter: Ollama answers 400 "does not support thinking"
                r = local.complete(**{**{k: v for k, v in kw.items() if k != "reasoning_effort"}, "model": local.modele})
                self.journal.append({"cle": None, "provider": "local-fallback", "tokens": _tokens(r)})
                return r
            try:
                brut = self._client(cle).chat.completions.with_raw_response.create(**kw, timeout=reste)
            except openai.RateLimitError as e:
                quoi, delai = nature_limite(e.response.headers, str(e))
                cle.epuisee_jour = quoi == "jour"
                cle.disponible_a = time.time() + delai
                self.journal.append({"cle": cle.index, "provider": self.provider, "erreur": f"429 {quoi}",
                                     "delai_s": round(delai, 1)})
                continue
            except (openai.APIConnectionError, openai.APITimeoutError, openai.InternalServerError) as e:
                if self.provider == "ollama":
                    raise (LLMDelai if isinstance(e, openai.APITimeoutError) else LLMIndisponible)(f"{type(e).__name__}") from e
                cle.disponible_a = time.time() + 5
                continue
            except (openai.AuthenticationError, openai.PermissionDeniedError):  # revoked / invalid key: set it aside, never a 500
                cle.disponible_a = time.time() + 3600
                self.journal.append({"cle": cle.index, "provider": self.provider, "erreur": "401"})
                continue
            r = brut.parse()
            lim = brut.headers.get("x-ratelimit-limit-tokens")
            if lim and lim.isdigit():
                cle.limite_tpm = int(lim)
            n = _tokens(r)
            cle.epuisee_jour = False  # the daily quota came back
            cle.tokens.append((time.time(), n))
            self.journal.append({"cle": cle.index, "provider": self.provider, "tokens": n})
            return r
        raise LLMIndisponible("trop de tentatives")

    def transcrire(self, audio: bytes, nom: str, prompt: str, langue: str | None = None) -> tuple[str, str]:
        """Speech -> text with Groq Whisper (same key rotation as chat). -> (text, model). The audio stays in memory."""
        if self.provider != "groq":
            raise LLMIndisponible("transcription disponible avec Groq uniquement")
        modele = os.environ.get("LLM_MODEL_STT", "whisper-large-v3-turbo")
        for cle in self.ordre():
            if self._epuisee(cle, time.time()):
                continue
            try:
                r = self._client(cle).audio.transcriptions.create(model=modele, file=(nom, audio), prompt=prompt,
                                                                  response_format="verbose_json",
                                                                  **({"language": langue} if langue else {}))
            except openai.RateLimitError as e:
                quoi, delai = nature_limite(e.response.headers, str(e))
                cle.epuisee_jour, cle.disponible_a = quoi == "jour", time.time() + delai
                self.journal.append({"cle": cle.index, "provider": "groq-stt", "erreur": f"429 {quoi}"})
                continue
            except openai.APIError as e:
                raise LLMIndisponible(type(e).__name__) from e
            self.journal.append({"cle": cle.index, "provider": "groq-stt"})
            return ("" if silence(r) else r.text), modele
        raise LLMIndisponible("toutes les clés sont limitées")

    def dernier_mode(self, depuis: int = 0) -> str:
        """'local-fallback' if any request since index `depuis` went to Ollama after the keys ran out."""
        return "local-fallback" if any(j.get("provider") == "local-fallback" for j in self.journal[depuis:]) else self.mode

    def cles_utilisees(self, depuis: int = 0) -> list[int]:
        return sorted({j["cle"] for j in self.journal[depuis:] if j.get("cle") and "erreur" not in j})

    def etat(self) -> dict:
        """Key status for /llm-status: indexes and counters only, never a key value."""
        t = time.time()
        return {"actif": True, "provider": self.provider, "modele": self.modele, "usage": self.usage,
                "cle_demo": self.cle_demo, "cle_demo_invalide": self.cle_demo_demandee is not None and self.cle_demo is None,
                "ordre": [c.index for c in self.ordre()],
                "cles": [{"index": c.index, "demo": c.index == self.cle_demo, "epuisee_jour": self._epuisee(c, t),
                          "disponible_dans_s": max(0, round(c.disponible_a - t)), "tokens_minute": c.tokens_minute(),
                          "limite_tpm": c.limite_tpm, "appels_ok": sum(1 for j in self.journal
                                                                     if j.get("cle") == c.index and "erreur" not in j)}
                         for c in self.cles]}


def silence(r, seuil: float = 0.6) -> bool:
    """verbose_json: every segment is probably not speech (Whisper then invents « Thank you »). No segment = unknown."""
    segments = getattr(r, "segments", None) or (getattr(r, "model_extra", None) or {}).get("segments") or []
    prob = [s.get("no_speech_prob") if isinstance(s, dict) else getattr(s, "no_speech_prob", None) for s in segments]
    return bool(prob) and all(p is not None and p > seuil for p in prob)


def _tokens(r) -> int:
    return getattr(getattr(r, "usage", None), "total_tokens", 0) or 0


def _boucle_locale(base: str | None) -> bool:
    """Confidential mode stays on this machine: an LLM_BASE_URL meant for the cloud is never used for Ollama."""
    return urlparse(base or "").hostname in ("localhost", "127.0.0.1", "::1")


def construire(provider: str | None = None, modele: str | None = None) -> LLM:
    charger_env()
    if os.environ.get("AFI_LLM") == "off":  # tests / offline demo: deterministic mode, no network
        raise LLMIndisponible("désactivé (AFI_LLM=off)")
    provider = (provider or os.environ.get("LLM_PROVIDER", "groq")).lower()
    base = os.environ.get("LLM_BASE_URL") or DEFAUTS.get(provider)
    if provider == "ollama":
        return LLM("ollama", base if _boucle_locale(base) else DEFAUTS["ollama"], ["ollama"],
                   modele or os.environ.get("LLM_MODEL_LOCAL") or None)
    cles = [c.strip() for c in (os.environ.get("LLM_API_KEYS") or os.environ.get("LLM_API_KEY") or "").split(",") if c.strip()]
    if not cles:
        raise LLMIndisponible("LLM_API_KEYS manquant dans .env (ou LLM_PROVIDER=ollama pour le mode local)")
    demo = os.environ.get("LLM_DEMO_KEY_INDEX", "").strip()
    usage = "demo" if os.environ.get("LLM_MODE", "dev").strip().lower() == "demo" else "dev"
    modele = modele or os.environ.get(f"LLM_MODEL_{usage.upper()}", "").strip() or MODELES_PAR_MODE[usage]
    return LLM(provider, base, cles, modele,
               cle_demo=int(demo) if demo.isdigit() else None, usage=usage)


@lru_cache
def client(provider: str | None = None) -> LLM:
    return construire(provider)
