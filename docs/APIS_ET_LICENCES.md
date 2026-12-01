# APIs, modèles et licences

Consigne des organisateurs : APIs gratuites et/ou open source. Ce document sépare ce qui a été **lu dans les
métadonnées installées** (dépendances Python), ce qui a été **vérifié sur une source** (liens) et ce qui reste
**à vérifier**. Aucune licence n'est déduite de mémoire.

## Dépendances Python (`backend/requirements.txt`)

Version et licence lues le 28/11/2026 avec `importlib.metadata` dans le venv du projet (Python 3.13.1). La colonne
Licence reprend le champ `License-Expression` ou `License` ; à défaut, les classifiers du paquet.

| Paquet | Version installée | Licence (métadonnées) | Rôle |
|---|---|---|---|
| fastapi | 0.165.0 | MIT | API HTTP |
| uvicorn | 0.54.0 | BSD-3-Clause | serveur ASGI |
| pydantic | 2.14.4 | MIT | schémas et validation |
| pandas | 3.1.1 | BSD-3-Clause | lecture de tableaux |
| openpyxl | 3.1.5 | MIT | lecture des Excel AFI et des offres XLSX |
| python-docx | 1.2.0 | MIT | lecture des cahiers des charges DOCX |
| pypdf | 7.2.0 | BSD-3-Clause | lecture des PDF (pas d'OCR) |
| rank_bm25 | 0.2.2 | Apache2.0 (champ libre du paquet) | recherche BM25 dans le décret |
| openai | 3.60.0 | Apache-2.0 | client d'un endpoint OpenAI-compatible (Groq, Ollama) |
| pytest | 9.2.0 | MIT | tests |
| python-dateutil | 2.9.0.post0 | « Dual License » ; classifiers : BSD et Apache | dates |
| httpx | 0.29.0 | BSD-3-Clause | client HTTP (tests, appels) |
| holidays | 0.109 | MIT | jours fériés tunisiens (fêtes religieuses estimées) |
| pyyaml | 6.0.4 | MIT | gabarits et thèmes |

Les dépendances transitives ne sont pas listées ici (à vérifier avec `pip-licenses` avant une diffusion).
Dépendances du front (`frontend/package.json`) : licences à vérifier (liste à produire par Racem).

## Modèles et services

| Élément | Rôle | Licence | Coût | Source / statut |
|---|---|---|---|---|
| Groq, `openai/gpt-oss-20b` | LLM de développement (classification de secours, extraction JSON, rédaction sur emplacements) | Apache 2.0, assortie de la politique d'usage gpt-oss d'OpenAI | free tier Groq (quotas par modèle, par minute et par jour) | [fiche Hugging Face gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b), [annonce OpenAI](https://openai.com/index/introducing-gpt-oss/) ; la fiche du 20b n'a pas été ouverte séparément, même annonce |
| Groq, `openai/gpt-oss-120b` | LLM de démonstration (modèle retenu après évaluation) | idem | free tier ; le quota journalier a été atteint le 27/11 avec deux clés | idem |
| Groq, `whisper-large-v3-turbo` | transcription (route `/voix/transcrire`) | MIT (fiche Hugging Face `openai/whisper-large-v3-turbo`) | free tier ; limites officielles lues : 20 requêtes/min, 2 000/jour pour ce modèle (à revérifier, elles changent) | [limites Groq](https://console.groq.com/docs/rate-limits) |
| Groq, limites des modèles gpt-oss | — | — | limites exactes du free tier à vérifier sur la page des limites | [limites Groq](https://console.groq.com/docs/rate-limits) |
| Ollama | exécution locale : mode confidentiel et repli | MIT (dépôt `ollama/ollama`) | gratuit, local | [github.com/ollama/ollama](https://github.com/ollama/ollama) |
| Ollama `qwen2.5:latest` | modèle local (mode confidentiel, repli) | Qwen2.5-7B-Instruct : Apache 2.0 (fiche Hugging Face). L'étiquette Ollama `latest` désigne la variante de **7,6 B de paramètres** (`ollama show qwen2.5` du 28/11 : architecture qwen2, Q4_K_M, contexte 32 768, licence Apache 2.0 affichée) : c'est bien le 7B | gratuit, local | [fiche Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) |
| `TheBiggyBang/whisper-small-tunisian-derja-ct2` | STT derja, microservice voix partagé avec Dalila (P1, non intégré à ce dépôt) | à vérifier | gratuit, local | à vérifier sur la fiche du modèle |
| `edge-tts` (voix `ar-TN-ReemNeural`) | synthèse vocale, microservice voix (non intégré à ce dépôt) | GPL-3.0 (dépôt d'origine `rany2/edge-tts` ; un miroir affiche MIT, on retient la licence du dépôt d'origine). **Service en ligne** : le paquet appelle le service de synthèse non officiel de Microsoft Edge, sans clé ; conditions d'utilisation à vérifier ; à remplacer en production | gratuit | [PyPI edge-tts](https://pypi.org/project/edge-tts/) |
| Corpus du décret 2014-1039 (consolidé 2018-416) | base juridique, 194 articles FR et AR dans `backend/app/marches/legal/corpus/` | texte réglementaire public (corpus legislation-securite.tn) ; conditions de réutilisation du site : à vérifier | — | à vérifier |

## Rappels de configuration

- Aucune clé dans le code ni dans le dépôt : `.env` est ignoré par git, `.env.example` ne contient que les noms.
- Pas de Gemini ni de service tiers sur les données AFI. Le mode confidentiel (Ollama) garde les questions en local.
- Les données AFI (`data/raw/`) sont confidentielles et ne sont jamais envoyées à un service autre que le LLM choisi
  par la configuration ; en mode confidentiel, aucune ne sort de la machine.
