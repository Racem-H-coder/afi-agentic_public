# Mesures

Toutes les valeurs ci-dessous viennent des journaux de travail du projet (évaluations des 27 et 28/11/2026). Rien n'a
été mesuré de nouveau pour ce document : **aucune évaluation LLM n'a été lancée**. Les jeux de questions et les
résultats détaillés (`backend/eval/`) ne sont pas dans le dépôt, car ils contiennent des questions sur données AFI.

## Évaluation : avant / après

Deux jeux de 30 questions (synthétique et réel, FR / AR / derja / arabizi), modèle Groq `openai/gpt-oss-120b`,
`reasoning_effort=low`, date de référence 27/11/2026, pause de 2 s entre questions. « Avant » : run de l'après-midi du
27/11 ; « Final » : run de la nuit du 27/11, après les corrections (articles attendus resserrés, nombres en lettres,
consigne « à vérifier », gabarits de repli). Valeurs : synthétique / réel.

| Mesure | Avant | Final |
|---|---|---|
| Intention correcte | 100 % / — | 100 % / 100 % |
| Outil attendu appelé | — | 100 % / 100 % |
| Nombres exacts (mesure stricte) | 88 % / 94 % | 94 % / 94 % |
| Article correct **cité dans la réponse** (mesure ajoutée) | — | 83 % / 89 % |
| Article correct dans les sources | 100 % | 100 % |
| Refus corrects | 100 % | 100 % / 100 % |
| Réponses vides | 10 | 0 / 0 |
| Réponses par gabarit de repli | 7 / 2 | 4 / 3 |
| Régénérations | 9 / 6 | 8 / 10 |
| Latence p50 | 2,2 s / 1,8 s | 1,5 s / 2,6 s |
| Latence p95 | 41,3 s / 42,8 s | 50,5 s / 47,1 s |

Contrôle ciblé du 28/11 matin (gpt-oss-120b, questions nommées et 8 démos en FR / AR / derja, 34 questions) : **32/34**.
Les deux échecs : dj_d5 (références de marchés absentes en derja, depuis corrigé par une garde « références
obligatoires ») et ar_d6 (faux négatif de la mesure : date précédée de « و », depuis corrigé).

### Ollama `qwen2.5` 7B → Groq `gpt-oss-120b`

| Mesure | Ollama `qwen2.5` 7B (local) | Groq `gpt-oss-120b` (final) |
|---|---|---|
| Intention / outil | outil attendu **81 %** (intention : non mesuré) | 100 % / 100 % |
| Nombres exacts | **53 %** | 94 % / 94 % |
| Article cité | articles corrects **78 %** | 83 % / 89 % |
| Refus | non mesuré | 100 % |
| Latence | moyenne d'environ **10 s** (p50 / p95 : non mesurés) | p50 / p95 : 1,5 s / 50,5 s (synthétique) et 2,6 s / 47,1 s (réel) |

Éval locale du 27/11 : 30 questions (10 FR, 10 AR, 10 derja), Ollama `qwen2.5` 7B (7,6 B de paramètres d'après
`ollama show`, quantification Q4_K_M). Chiffres repris du journal de l'équipe : le fichier de résultats n'est pas dans le
dépôt (`eval/resultats*.md` est gitignoré) ; les jeux de questions ne sont pas ceux de la colonne gpt-oss-120b : comparaison indicative.
Erreurs graves relevées à l'époque : fractionnement déclaré « permis », mauvaise nature pour 06/2026,
faux « aucun marché », derja à consonance marocaine. Observations de classification par LLM : fr09 et ar05 classées
« alertes », dj05 classée « commission » ; derja médiocre ; non retesté depuis. Pour refaire la mesure :
`python scripts\run_eval.py --models qwen2.5:latest`.

### Latence et free tier

`reasoning_effort=low` ne réduit pas p95. La queue de latence (environ 45 s) correspond aux **attentes du budget de
tokens par minute du free tier Groq** (attente proactive et un ou deux 429), pas à la génération : sur un appel isolé,
environ 1,7 s en `low` contre 2,7 s en `medium`. La médiane reste de 1,5 à 2,6 s. Le quota journalier (tokens par jour)
a été atteint sur deux clés le 27/11 au soir : une évaluation complète et des vérifications le même jour ne tiennent
pas sur `gpt-oss-120b` avec le free tier (trois clés depuis, dont une réservée au pitch).

## Latence de l'API (`scripts/mesure_latence.py`, 28/11/2026)

Mesure **en processus** (TestClient FastAPI : middleware de sécurité, validation, règles, sérialisation ; pas de réseau ni de TLS). Machine de développement Windows, une base copiée des vraies données AFI, date de référence 27/11/2026. Sans LLM (`AFI_LLM=off`) : 20 appels par route, cache du chat vidé avant chaque appel sauf la ligne « cache chaud ». Avec LLM : `LLM_MODE=dev`, 10 questions distinctes (jamais la clé de démo, attentes du free tier incluses). Relancer : `python scripts\mesure_latence.py --llm --docs`.

| Route | n | p50 | p95 | max |
|---|---|---|---|---|
| GET / | 20 | 6.6 ms | 7.9 ms | 9.0 ms |
| GET /alertes?aujourdhui=2026-11-27 | 20 | 32.5 ms | 89.5 ms | 250 ms |
| GET /kpis?aujourdhui=2026-11-27 | 20 | 20.1 ms | 65.9 ms | 520 ms |
| GET /echeances?aujourdhui=2026-11-27 | 20 | 19.1 ms | 26.2 ms | 49.1 ms |
| GET /criticite?aujourdhui=2026-11-27 | 20 | 26.0 ms | 54.6 ms | 68.9 ms |
| GET /qualite | 20 | 21.5 ms | 40.4 ms | 81.1 ms |
| GET /articles/51 | 20 | 7.9 ms | 39.6 ms | 394 ms |
| GET /llm-status | 20 | 16.1 ms | 30.2 ms | 36.2 ms |
| GET /demo-scenarios | 20 | 29.6 ms | 67.9 ms | 113 ms |
| GET /api/health | 20 | 21.4 ms | 46.6 ms | 52.7 ms |
| GET /{ref} (fiche marché) | 20 | 33.9 ms | 94.0 ms | 104 ms |
| POST /simuler-seuil | 20 | 10.6 ms | 16.0 ms | 16.6 ms |
| POST /penalites | 20 | 10.3 ms | 14.4 ms | 16.4 ms |
| POST /avenant | 20 | 19.2 ms | 31.2 ms | 38.7 ms |
| POST /documents/avenant | 20 | 10.6 ms | 19.1 ms | 27.4 ms |
| POST /documents/preparation | 20 | 122 ms | 152 ms | 165 ms |
| POST /documents/synthese-dg | 20 | 39.6 ms | 78.4 ms | 86.7 ms |
| POST /documents/analyser | 20 | 53.6 ms | 134 ms | 953 ms |
| POST /offres/comparer | 20 | 7.8 ms | 15.7 ms | 20.1 ms |
| POST /chat (sans LLM) « Quelle procédure pour des travaux … » | 20 | 62.2 ms | 124 ms | 137 ms |
| POST /chat (sans LLM) « Quels marchés sont en alerte rouge… » | 20 | 92.4 ms | 186 ms | 190 ms |
| POST /chat (sans LLM) « Calcule les pénalités : 1 000 000 … » | 20 | 36.8 ms | 90.5 ms | 100 ms |
| POST /chat (sans LLM, cache chaud) | 20 | 36.0 ms | 84.7 ms | 116 ms |
| POST /chat (LLM `openai/gpt-oss-20b`, LLM_MODE=dev, questions distinctes) | 10 | 1 583 ms | 33 287 ms | 58 884 ms |

Les lignes `/kpis` à `synthese-dg` ci-dessus sont **après** le cache du rapprochement (voir plus bas). La ligne LLM date de
la mesure précédente (28/11, avant le budget de temps) : non relancée, pour ne pas consommer le quota Groq.

### Cache du rapprochement plan / suivi (avant / après)

Le rapprochement flou plan ↔ suivi (`difflib`, 175 ms) était recalculé à chaque requête de `/kpis`, `/criticite`,
`/qualite`, de la fiche marché et de `synthese-dg` (qui l'appelle deux fois). Il est maintenant mémorisé sur le **contenu**
des données (plan, suivi, saisies de l'assistant) : une réingestion qui change un fichier change la clé, donc le cache
est invalidé par l'ingestion elle-même. Deux séries successives, même machine, mêmes 20 appels (p50 / p95) :

| Route | Avant | Après (machine au repos) |
|---|---|---|
| GET /kpis | 190 / 205 ms | 9,3 / 20 ms |
| GET /criticite | 190 / 214 ms | 13,2 / 14,4 ms |
| GET /qualite | 186 / 199 ms | 10,7 / 12,7 ms |
| GET /{ref} (fiche marché) | 190 / 218 ms | 14,2 / 15,3 ms |
| POST /documents/synthese-dg | 375 / 420 ms | 20,3 / 27 ms |

La série du tableau complet ci-dessus a été prise juste après, la machine étant plus chargée (kpis 20 ms, synthese-dg 40 ms) :
les mesures en processus varient d'un facteur deux d'une série à l'autre, l'ordre de grandeur (÷ 10 à ÷ 20) est stable.
Le chat sans LLM (20-90 ms) ne dépend pas de ce cache et reste dominé par le routage et les gabarits.

### Budget de temps LLM (`LLM_TIMEOUT_S`, défaut 8 s)

La génération (clés en rotation, attentes de quota et nouvelles tentatives comprises) ne dépasse jamais le budget : chaque
appel HTTP reçoit le temps restant comme délai, et une attente de quota qui n'y tient pas n'a pas lieu. Au-delà, la réponse est
le gabarit déterministe (mêmes chiffres, mêmes sources), signalée dans `avertissements`, jamais mise en cache. Le mode
confidentiel (Ollama sur le poste, plus lent) a son propre budget, `LLM_TIMEOUT_LOCAL_S` (défaut 60 s). Conséquence attendue :
la queue p95 de 33-50 s due aux attentes du free tier disparaît (remplacée par une réponse-gabarit en 8 s au plus).

**Essai réel (29/11/2026)** : Groq, `LLM_MODE=dev` (`openai/gpt-oss-20b`), budget par défaut de 8 s, base copiée, 3 clés hors clé
de démo (la clé de démo n'a servi à aucun appel), 5 questions distinctes sur `POST /chat` (cache vide), une seule passe :

| Question | Intention | Latence | Clés utilisées | Budget dépassé |
|---|---|---|---|---|
| Procédure pour des travaux à 350 000 DT TTC | seuil_procedure | 2,21 s | 1 | non |
| Pénalités : 1 000 000 DT HT, 1/1000, 80 jours | penalites | 1,27 s | 1 | non |
| Marchés en alerte rouge | alertes_delais | 0,54 s | 1 | non |
| Avenant de 25 % sur 400 000 DT | avenant | 2,21 s | 1, 2 | non |
| Qui peut ouvrir les plis en procédure simplifiée | juridique_libre | 1,85 s | 1, 2, 3 | non |

Aucune réponse n'est tombée en gabarit à cause du budget. La première est tombée en gabarit pour une autre raison : la garde
« convocation de la commission d'achats sans étiquette [Interne AFI] » a rejeté deux rédactions successives du LLM ; les autres
régénérations (citation d'article manquante, nombre écrit en dur) ont abouti au deuxième essai. **Limite** : 5 questions, une
passe, un jour où le quota des clés n'était pas saturé ; ce n'est pas un p95. La queue due aux attentes du free tier n'a pas été
provoquée (elle suppose un quota épuisé) : le comportement sous quota saturé reste vérifié seulement avec un LLM simulé lent
(`tests/test_budget_llm.py`).

## Tests automatisés

- **735 tests** passent au 28/11/2026 (`cd backend ; ..\.venv\Scripts\python -m pytest -q`, 0 sauté avec `data/raw`
  présent). Les tests commités utilisent des données synthétiques et un LLM mocké ou désactivé (`AFI_LLM=off`).
- Sans `data/raw`, les tests sur données réelles sont sautés (8 sautés mesurés le 28/11 avec 692 tests, avant les
  correctifs de ce jour : à revérifier).
- Ajouts du 28/11 (correctifs front) : 26 tests sur le suivi de format et les salutations, 17 sur la commission selon
  la procédure choisie.

## Voix

Route `POST /api/marches/voix/transcrire` : corps audio brut, Groq Whisper `whisper-large-v3-turbo`, prompt de
vocabulaire métier FR / AR, réponse `{texte, langue, modele, raison}`. L'audio n'est ni conservé ni journalisé.
`raison = "aucune_parole"` et `texte = ""` quand tous les segments ont une probabilité de non-parole supérieure à 0,6
ou que la transcription est un texte parasite connu de Whisper.

### Deux tests de synthèse vocale (28/11, audios synthétiques, 2 appels STT)

| Audio | Source | Texte attendu | Transcription | Langue détectée | Durée |
|---|---|---|---|---|---|
| FR, WAV | voix SAPI Hortense | « Appel d'offres pour 50 ordinateurs » | identique | `fr` | 1,1 s |
| derja, MP3 | `edge-tts` `ar-TN-ReemNeural` | « نحب نعرف شكون يحل العروض في الإجراءات المبسطة » | identique | `derja_ar` | 0,6 s |

Limite : ce sont des voix **synthétiques**, propres et sans bruit. Aucun test sur une vraie voix au micro (accent,
bruit, derja spontanée) à ce jour : ces deux résultats ne disent rien du taux d'erreur réel.

### WER sur voix réelle (à remplir)

Protocole : 10 phrases lues au micro (5 FR, 5 derja) par au moins un locuteur ; WER = (substitutions + suppressions +
insertions) / nombre de mots de la référence, après normalisation de la ponctuation. Tableau vide à ce jour.

| N° | Langue | Phrase de référence | Transcription obtenue | Mots (réf.) | Erreurs | WER |
|---|---|---|---|---|---|---|
| 1 | FR | | | | | |
| 2 | FR | | | | | |
| 3 | FR | | | | | |
| 4 | FR | | | | | |
| 5 | FR | | | | | |
| 6 | derja | | | | | |
| 7 | derja | | | | | |
| 8 | derja | | | | | |
| 9 | derja | | | | | |
| 10 | derja | | | | | |
| | **Moyenne FR / derja** | | | | | |
