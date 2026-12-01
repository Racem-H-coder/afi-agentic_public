# Limites connues et passage en production

AFI-Pilot est un prototype de hackathon. Cette note liste ce qui ne tient pas en production en l'état et ce qu'il
faut décider avant un déploiement. Elle ne remplace pas une validation par l'AFI.

## Limites connues

**Langues**
- Les réponses en anglais, derja et arabizi reposent sur des gabarits ; ceux des blocs récents (analyse de document,
  comparatif des offres, certains textes de documents, analyse d'avancement) n'ont pas tous été relus par un locuteur.
  En arabizi, le repli déterministe est du derja en écriture arabe (choix assumé).
- La détection de l'anglais par mots-outils lit comme du français une question sans mot (« 2x+5=15 »).
- Une question hors sujet sans mot du lexique (« capitale de l'Australie ») part en juridique libre en mode sans LLM ;
  seule la classification LLM la refuse. Les listes noires de dialectes non tunisiens sont incomplètes.
- Le modèle local `qwen2.5` écrit une derja médiocre et a été évalué sur 30 questions le 27/11 (voir `MESURES.md`).

**Règles et données**
- Seuils, délais et pénalités sont codés d'après le texte consolidé du décret ; les hypothèses sont affichées (jours
  calendaires sauf « ouvrables » écrit, HT/TTC inconnu, fêtes religieuses estimées). La divergence FR/AR sur le quorum de
  la commission d'achats (Art. 51) est signalée : le texte arabe fait foi.
- Contrôles de garanties : l'Art. 110 mêle deux bases (acomptes, montant du marché) et l'Art. 105 porte sur le montant
  initial augmenté des avenants ; le code reste prudent (« à vérifier ») sans modéliser toutes les bases.
- Le délai interne de 15 jours ouvrables du rapport d'évaluation est un paramètre interne (note DG non versée) : « à
  valider », jamais présenté comme légal. Les pondérations de criticité et les repères de risque sont `[Indicatif]`.
- Pas d'OCR : un PDF scanné est signalé, non lu. L'extraction d'un document est confirmée par Python (passage cité
  retrouvé dans le texte) mais ne couvre que les champs prévus.
- Les données AFI viennent de deux fichiers Excel ; coquilles et dates mixtes sont traitées à l'ingestion, d'autres
  peuvent subsister (constats dans `/qualite`). Le rapprochement plan / suivi est flou : une partie reste « à vérifier ».

**Technique**
- L'état de dialogue, le cache de `/chat` et les rapports d'analyse sont **en mémoire du processus** (un seul worker) ;
  ils sont perdus au redémarrage.
- `role` filtre l'affichage mais **n'authentifie personne** ; aucun contrôle d'accès.
- Free tier Groq : quotas par modèle, par minute et par jour (latence p95 d'environ 47-50 s mesurée, quota journalier
  atteint le 27/11). Rotation de clés en cas de 429, repli sur Ollama.
- **Demande de précision (score BM25)** : le score BM25 ne sépare pas une question hors domaine d'une vraie question
  (mesuré : « novembre » 6,5 contre « performance bond » 6,0, seuil 7,0). Ce sont les termes du domaine (liste
  `DOMAINE`) qui protègent les vraies questions : une question juridique sur un concept du décret absent de cette liste
  et sans article cité peut partir en demande de précision au lieu d'être traitée. À corriger en élargissant la liste
  au fil des essais (aucune mesure chiffrée du taux d'erreur).
- Voix : testée seulement sur des audios synthétiques ; microservice voix (TTS, STT derja) hors de ce dépôt.
- Réponse vocale (TTS) : non intégrée, car les services en ligne (dont edge-tts) enverraient des données AFI à un tiers ; en production, évaluer une synthèse vocale locale, désactivée en mode confidentiel tant qu'elle n'est pas locale.
- Transcription (STT) en mode confidentiel : indisponible (`/voix/transcrire?confidentiel=true` répond 503), car Groq Whisper est un service en ligne ; il faudrait un modèle de transcription local.
- Saisies par l'assistant (rôle `admin_juridique`) : le rôle reste un **sélecteur** (champ `role` du chat, en-tête `X-Role`) protégé par **un seul code PIN partagé** (`ADMIN_PIN` du `.env`, comparaison à temps constant, blocage de 5 minutes après 5 essais ratés, compteur en mémoire du processus). Ce n'est pas une authentification : on ne sait pas *qui* a confirmé, seulement le rôle déclaré (c'est ce que l'audit enregistre). En production : SSO de l'AFI, droits par utilisateur, confirmation liée à l'identité, et PIN ou second facteur propre à chaque administrateur.
- Saisies : extraction par expressions régulières sans LLM (objet entre guillemets « … » ou après « objet : », montants, dates jj/mm/aaaa, mots-clés de date) ; une formulation libre sans guillemets peut donner un objet incomplet, visible dans la proposition avant confirmation. Les champs de décision (statut attribué / signé / approuvé / infructueux, titulaire, montant attribué, date de signature, conformité, élimination) sont refusés par lexique : une formulation absente du lexique et sans verbe d'écriture en tête de phrase n'est pas reconnue comme demande d'écriture (elle suit alors le routage normal, sans rien écrire).
- TODO AFI ouverts : seuils de compétence CM/CSM, manuel de procédures (Art. 51), note DG des 15 jours
  (`config.yaml`), calendrier officiel des fériés, calendrier des séances du CA.

## Passage en production

1. **Moteur LLM** : choisir avec l'AFI un moteur autorisé à traiter ses données (fournisseur cloud contractualisé, ou
   modèle hébergé en interne). Le mode confidentiel local existe (Ollama) ; son évaluation du 27/11 (30 questions) est dans `MESURES.md`, à refaire sur le jeu final.
   Vérifier les licences des modèles (voir `APIS_ET_LICENCES.md`, plusieurs lignes « à vérifier »).
2. **Persistance** : base serveur à la place de SQLite local ; état de dialogue et cache partagés (plusieurs workers) ;
   sauvegarde et durée de conservation du journal d'audit.
3. **Authentification et rôles** : identité réelle (SSO de l'AFI), rôles appliqués côté serveur (agent, DG,
   administrateur juridique) et non plus un filtre d'affichage ; journal d'accès.
4. **Validation des seuils par l'AFI** : revue ligne à ligne par le service juridique des règles codées, des
   pondérations de criticité et des repères indicatifs ; versionner la configuration validée.
5. **Veille réglementaire** : un processus pour intégrer toute modification du décret (corpus et règles versionnés, tests
   de non-régression), avec la version affichée dans chaque source.
6. **Audit et supervision** : le journal d'audit existe (question, outils, sources, réponse, signalements) ; ajouter
   supervision, alertes sur les erreurs, suivi des quotas et revue périodique des réponses signalées.
7. **Sécurité** : secrets hors fichier `.env`, chiffrement des données au repos, politique sur les documents importés
   (leur contenu reste une donnée, jamais une instruction).
8. **Non-substitution** : conserver les garde-fous (aucune élimination, attribution, approbation, signature,
   notification ni paiement par l'agent ; documents « PROJET À VALIDER »).
