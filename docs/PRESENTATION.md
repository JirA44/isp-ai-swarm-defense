# Plan de présentation en 5 phases / Five-phase presentation plan

Document de pitch pour un public d'ingénieurs réseau, Campus Cyber et SSTIC.
Toutes les valeurs citées ci-dessous proviennent de l'exécution réelle
`python -m swarm_defense.phases --minutes 60 --seed 20261203` (artefacts :
`results/phases.json`, `results/phases_latency.json`) et du benchmark
`python -m swarm_defense.benchmark --sessions 120000 --seed 20261203`
(artefacts : `results/results.json`, `results/timings.json`).

Run canonique : **04/12/2026 03:48:35 – 03:49:04** pour le benchmark (3 runs,
médiane des temps) et **04/12/2026 03:50:41 / 03:50:47** pour la simulation
multi-phases (2 runs, latences médianes), le tout **mesuré sur cette machine**
(Windows 10 10.0.26200, Python 3.11.9, numpy 2.2.6), graine 20261203. Les
métriques de qualité sont identiques d'un run à l'autre (`results.json` SHA256
`91c100d4027a66102b500175a4a365594341c2d99149c783951b93ffb8afeec2`,
`results/phases.json` SHA256
`b9c7ab571851b57c7b767bc1405271d9864d75fab2effc4dbcbdf773e3f2e685`) ; seules les
mesures de temps varient.

Chaque phase est calibrée pour durer 5 à 7 minutes. Les questions anticipées
sont en fin de document.

---

# FRANÇAIS

## Phase 1 — Constat : les défenses d'origine sont contournées

* Les CAPTCHA et les preuves de travail mesurent **le coût CPU d'un humain**,
  pas la coordination d'une machine. Un atelier de bots les résout en série.
* Les bans d'adresses IP sont battus en 5 minutes : proxies résidentiels,
  adresses cloud jetables, botnets peer-to-peer.
* Le CGNAT rend l'IP useless comme identité : des dizaines de milliers
  d'abonnés partagent une seule adresse de sortie. Bannir l'IP, c'est
  bannir des clients légitimes.
* Conséquence : la règle de décision ne peut pas reposer sur l'identité
  réseau. Elle doit reposer sur **le comportement et sur la structure de
  groupe**, tous deux observables au niveau de l'opérateur.

## Phase 2 — Changement d'échelle : la défense remonte à l'opérateur

* Le CDN et le WAF voient la requête ; l'opérateur voit **la session, le
  cohort d'attribution et la fenêtre glissante**. C'est là que naît la
  preuve de coordination.
* Swarm Defense calcule cinq familles de signaux :
  * **A** — structure de session (ratio assets/HTML, taux d'erreur, fan-out,
    navigation arrière) ;
  * **B** — forme temporelle intra-session (entropie des inter-arrivals, CV,
    autocorrélation) ;
  * **C1** — coordination de groupe (densité dans la fenêtre glissante de 5 s,
    part des gaps < 5 s, régularité du débit) ;
  * **C2** — empreinte temporelle commune (corrélation des profils de timing
    inter-sessions) ;
  * **D** — impossibilités protocolaires (absence d'`Accept-Language`, absence
    de cookie, quantification des inter-arrivals sur une grille de 10 ms).
* Réponse graduée : **T0** transparent, **T1** micro-friction (+3 ms/requête,
  type proof-of-work), **T2** plafond de débit, **T3** quarantaine
  (déviation vers un honey sink). Un T3 exige **au moins deux familles
  indépendantes**, dont une preuve (C1, C2 ou D). Jamais un signal unique.

## Phase 3 — Preuve par le test évolutif : la simulation 4 phases

* `python -m swarm_defense.phases --minutes 60 --seed 20261203` rejoue une
  heure de trafic edge minute par minute, sur **un flux de timestamps
  continu** (4 950 sessions, 309 180 requêtes), et utilise la fenêtre P1
  (0–14 min, 790 sessions humaines) pour calibrer la signature normale.
* Résultats mesurés :

  | Phase | Humains | IA agressive | IA caméléon | Fluidité humaine | Faux blocages T3 | T3 IA agressive | T3 IA caméléon | T1+ IA | T3 portés par le graphe | Latence moyenne |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | P1 baseline (humains seuls) | 790 | 0 | 0 | 99,62 % | 0 | – | – | – | – | 0,0453 ms |
  | P2 assaut agressif | 814 | 1 110 | 0 | 100,00 % | 0 | **100,00 %** | – | 100,00 % | 0,00 % | 0,0319 ms |
  | P3 essaim caméléon | 818 | 0 | 600 | 100,00 % | 0 | – | **99,83 %** | 100,00 % | **100,00 %** | 0,0380 ms |
  | P4 réhabilitation | 818 | 0 | 0 | 100,00 % | 0 | – | – | – | – | 0,0319 ms |

* Le point clé n'est pas le taux de détection, c'est **qui** détecte :
  * P2 (scraping, saturation, injections) : 1 110 quarantines sur 1 110, dont
    **100 %** portées par les familles intra-session et transport
    (`intra_session`). Le graphe n'est pas nécessaire.
  * P3 (caméléons : assets complets, erreurs faibles, en-têtes navigateur,
    pauses naturelles, mais essaim coordonné) : 599 quarantines sur 600, dont
    **100 %** portées par le graphe (`consensus` : C1 + C2). Sans le graphe,
    aucune de ces sessions n'aurait été isolée.
  * **Un caméléon non détecté : 1 session sur 600 (0,17 %).** La détection
    caméléon est partielle, elle est mesurée à 99,83 %, pas à 100 %.
* Figure : `docs/benchmark_phases.png` (panneau 1 : courbes temporelles par
  minute avec bandes de phases ; panneau 2 : répartition des niveaux T0–T3
  par phase, humains vs IA).

## Phase 4 — Garantie zéro dommage collatéral

* Sur l'heure simulée : **0 humain bloqué** (0 T3 sur 3 240 sessions
  humaines, 0 requête détournée), fluidité humaine 99,91 % (T0/T1).
* Friction sur trafic humain : **0,0993 ms par requête** (13 981 ms au total
  sur ≈ 140 900 requêtes humaines), 3 sessions humaines à T2, **aucune session
  humaine bloquée**.
* Sur le benchmark de 120 000 sessions : FPR T3 = **0,004325 %**
  (1 humain sur 23 119), TPR IA déguisée **100,00 %**, TPR IA durcie
  **61,64 %**, ROC AUC **0,9533**.
* Réhabilitation automatique : le registre de mitigation par cellule
  d'attribution décroît géométriquement (facteur 0,5 par minute) et libère
  les cellules trois minutes après la dernière preuve. La dernière cellule
  d'attaque est libérée à la minute 47 ; dès la minute 47, **0 cellule
  d'attaque active**, la friction résiduelle se résorbe et la fluidité
  humaine est à **100,00 %** sur toute la phase P4. 7 sessions humaines ont
  reçu une micro-friction résiduelle en fin de phase (516 ms au total).
* Limite honnête à énoncer : l'IA qui randomise son gabarit de timing et
  dissémine ses sorties casse la signature de groupe. Sur le benchmark, ces
  sessions ne sont quarantinées qu'à **0,40 %** : le système y dégrade en
  T1/T2. C'est un angle mort documenté, pas une victoire.

## Phase 5 — Déploiement pragmatique

* Étape 0 — **shadow mode** : le moteur calcule et journalise, aucune action.
  Objectif : mesurer le FPR sur votre trafic réel pendant 7 à 30 jours.
* Étape 1 — observation passive : T0/T1 uniquement sur un canary.
* Étape 2 — intégration edge/CDN : le T3 divertit vers un honey sink, jamais
  vers un blocage dur ; le T2 reste réversible.
* Étape 3 — T3 activé sur les cohortes à forte preuve, avec procédure de
  réclamation (appeal) et liste de réputation d'egress gérés par l'opérateur.
* Ce qu'il ne faut **pas** promettre :
  * pas de protection contre une IA qui ne veut pas être coordonnée ;
  * pas de garantie de taux de faux positifs nul sur votre trafic (les
    seuils doivent être recalibrés sur votre population) ;
  * pas de remplacement d'un SOC : c'est une couche de signaux ;
  * pas de protection au niveau applicatif (authentification, logiciel
    métier) ;
  * pas de « zero day » : le modèle repose sur des invariants comportementaux
    et protocolaires documentés.

## Talking points / FAQ anticipée

| Question | Réponse honnête |
| --- | --- |
| **Quel est votre taux de faux positifs ?** | 0,004325 % au T3 sur le benchmark (1 humain sur 23 119) et 0 sur les 3 240 sessions humaines de l'heure simulée. Ces chiffres sont mesurés sur trafic synthétique ; sur du trafic réel, le FPR est à re-mesurer, et le cas difficile documenté est l'egress NAT : des sessions NAT légitime sont denses par construction. |
| **Dépendez-vous des seuils ?** | Oui, et c'est assumé. Les seuils sont des quantiles (99,5 %) calibrés sur la fenêtre humaine observée. Une fenêtre de 15 minutes donne 711 sessions humaines de calibration (474 entraînement + 237 validation), soit environ 0,79 session de calibration par seconde, et 790 sessions humaines au total sur la fenêtre P1 (environ 0,88 session/s) : c'est la densité à laquelle les quantiles ont été calibrés, et donc le point de vigilance. Recalibrer sur son propre trafic n'est pas une option, c'est une obligation. |
| **Les échantillons sont réalistes ?** | Le générateur encode des hypothèses documentées (profils navigateur, scraper, essaim, cas limites humains : accessibilité, NAT, transferts volumineux). Ce n'est **pas** une capture réseau. La matrice de trafic est l'hypothèse à remplacer en priorité par un trace consented ou anonymisé (MAWI, UNSW/NCTU). |
| **Que le modèle ne voit-il pas ?** | Le contenu métier, le TLS/JA3, HTTP/3 et QUIC, la mobilité, la réputation d'egress gérée par l'opérateur. Le signal est comportemental et structurel, pas sémantique. Le cas le plus défavorable est mesuré : 0,40 % de détection sur l'IA à gabarit aléatoire. |
| **Quel coût CPU / GPU ?** | Aucun GPU, aucun modèle appris : numpy pur. Latence de décision mesurée : **0,0358 ms/session** en moyenne (p50 0,0265 ms, p95 0,0704 ms, p99 0,1937 ms) sur 4 950 sessions, et 0,0433 ms/session sur le benchmark de 120 000 sessions (4 512 sessions/s de bout en bout, 112 Mo de pointe mémoire). Mesures faites sur cette machine, graine 20261203, run canonique du 04/12/2026. Le coût est marginal face à une API. |
| **C'est portable ?** | Python 3.10+, numpy et matplotlib, aucune dépendance externe, aucune télémétrie. Le code de détection est portable tel quel ; les **seuils** ne le sont pas : ils doivent être recalibrés sur la population locale. |
| **Pourquoi pas un classifier ML ?** | Pas de labels fiables à l'échelle du trafic edge, risque de dérive silencieuse quand la distribution change, et opacité au moment de l'audit. Les familles de signaux sont auditables et donnent un code de raisonnement (« graph_coordination », « intra_session », « consensus ») qui permet de répondre à un client ou à un auditeur. Un ML peut compléter, pas remplacer. |
| **Comment valider sur du trafic réel ?** | Shadow mode d'abord : mêmes seuils, aucune action, journalisation par session et par code de raison. Mesurer le FPR T3 et la friction par jour, comparer au budget, puis canary T1, puis T2, puis T3 par cohortes à forte preuve, avec procédure d'appel. Un critère de sortie clair : FPR mesuré ≤ 0,01 % et friction < 0,2 ms/requête pendant 14 jours. |

---

# ENGLISH

## Phase 1 — Observation: the incumbent defences are bypassed

* CAPTCHAs and proof-of-work measure **the CPU cost of a human**, not the
  coordination of a machine. A bot workshop solves them at scale.
* IP bans fall in minutes: residential proxies, disposable cloud addresses,
  peer-to-peer botnets.
* CGNAT makes the IP useless as an identity: tens of thousands of customers
  share one egress address. Banning the IP bans paying customers.
* Therefore the decision cannot rest on network identity. It must rest on
  **behaviour and group structure**, both observable at the operator level.

## Phase 2 — Scale shift: the defence moves to the operator

* The CDN and the WAF see the request; the operator sees **the session, the
  attribution cohort and the sliding window**. That is where the
  coordination evidence lives.
* Swarm Defense computes five evidence families: **A** session structure,
  **B** intra-session temporal shape, **C1** group coordination inside the
  5 second sliding window, **C2** shared timing fingerprint, **D** transport
  level impossibility.
* Graduated response: **T0** transparent, **T1** micro-friction (+3 ms per
  request, proof-of-work style), **T2** rate ceiling, **T3** quarantine
  (diverted to a honeypot). A quarantine requires **at least two independent
  families**, one of them a proof family (C1, C2 or D). Never a single signal.

## Phase 3 — Proof by the evolving test: the four phase simulation

* `python -m swarm_defense.phases --minutes 60 --seed 20261203` replays one
  hour of edge traffic minute by minute on **one continuous timestamp
  stream** (4 950 sessions, 309 180 requests) and calibrates the normal
  signature on the P1 window (0–14 min, 790 human sessions).

  | Phase | Humans | Aggressive AI | Chameleon AI | Human fluidity | Human T3 false blocks | T3 aggressive AI | T3 chameleon AI | AI T1+ | T3 carried by the graph | Mean latency |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | P1 baseline (humans only) | 790 | 0 | 0 | 99.62 % | 0 | – | – | – | – | 0.0453 ms |
  | P2 aggressive assault | 814 | 1 110 | 0 | 100.00 % | 0 | **100.00 %** | – | 100.00 % | 0.00 % | 0.0319 ms |
  | P3 chameleon swarm | 818 | 0 | 600 | 100.00 % | 0 | – | **99.83 %** | 100.00 % | **100.00 %** | 0.0380 ms |
  | P4 rehabilitation | 818 | 0 | 0 | 100.00 % | 0 | – | – | – | – | 0.0319 ms |

* The point is not the detection rate, it is **who** detects:
  * P2 (scraping, saturation, injections): 1 110 quarantines out of 1 110,
    **100 %** carried by the intra-session and transport families
    (`intra_session`). The graph layer is not needed.
  * P3 (cameleons: complete assets, few errors, browser headers, natural
    pauses, but a coordinated swarm): 599 quarantines out of 600, **100 %**
    carried by the graph (`consensus`: C1 + C2). Without the graph, none of
    these sessions would have been isolated.
  * **One undetected chameleon: 1 session out of 600 (0.17 %).** Chameleon
    detection is partial, measured at 99.83 %, not at 100 %.
* Figure: `docs/benchmark_phases.png`.

## Phase 4 — Guarantee of zero collateral damage

* Over the simulated hour: **zero humans blocked** (0 T3 out of 3 240 human
  sessions, 0 request diverted), human fluidity 99.91 % (T0/T1).
* Friction on human traffic: **0.0993 ms per request**, 3 human sessions at
  T2, no human session blocked.
* On the 120 000 session benchmark: FPR at T3 = **0.004325 %** (1 human out
  of 23 119), TPR disguised AI **100.00 %**, TPR hardened AI **61.64 %**,
  ROC AUC **0.9533**.
* Automatic rehabilitation: the per-cell mitigation ledger decays
  geometrically (factor 0.5 per minute) and releases the cells three minutes
  after the last evidence. The last attack cell is released at minute 47;
  from minute 47 on, **no attack cell is active**, the residual friction
  dissipates and human fluidity is **100.00 %** across the whole P4 phase.
  7 human sessions received a residual micro-friction at the end of the
  phase (516 ms in total).
* Honest limit: an AI that randomises its timing template and spreads its
  egress breaks the group signature. On the benchmark those sessions are
  quarantined at **0.40 %** only: the system degrades to T1/T2 there. That is
  a documented blind spot, not a victory.

## Phase 5 — Pragmatic deployment

* Step 0 — **shadow mode**: the engine scores and logs, it never acts.
  Objective: measure the FPR on your own traffic for 7 to 30 days.
* Step 1 — passive observation: T0/T1 only, on a canary.
* Step 2 — edge/CDN integration: T3 diverts to a honeypot, never a hard
  block; T2 stays reversible.
* Step 3 — T3 enabled on high proof cohorts, with an appeal procedure and an
  operator managed egress reputation list.
* What must **not** be promised:
  * no protection against an AI that does not want to be coordinated;
  * no guarantee of a zero false positive rate on your traffic (thresholds
    must be recalibrated on your population);
  * no replacement for a SOC: this is a signal layer;
  * no application level protection (authentication, business logic);
  * no zero days: the model rests on documented behavioural and protocol
    invariants.

## Talking points / Anticipated FAQ

| Question | Honest answer |
| --- | --- |
| **What is your false positive rate?** | 0.004325 % at T3 on the benchmark (1 human out of 23 119) and 0 out of the 3 240 human sessions of the simulated hour. Both are measured on synthetic traffic; on real traffic the FPR has to be measured again, and the documented hard case is NAT egress, where legitimate sessions are dense by construction. |
| **Do you depend on thresholds?** | Yes, and it is deliberate. The thresholds are 99.5 % quantiles calibrated on the observed human window. A 15 minute window gives 711 human calibration sessions (474 train + 237 validation), that is about 0.79 calibration session per second, and 790 human sessions on the whole P1 window (about 0.88 session/s): that is the density at which the quantiles were calibrated, and therefore the watch item. Recalibrating on your own traffic is not optional. |
| **Are the samples realistic?** | The generator encodes documented hypotheses (browser, scraper and swarm profiles, human edge cases: accessibility, NAT, bulk transfers). It is **not** a network capture. The traffic matrix is the first assumption to replace with a consented or anonymised trace (MAWI, UNSW/NCTU). |
| **What does the model not see?** | Business content, TLS/JA3, HTTP/3 and QUIC, mobility, operator managed egress reputation. The signal is behavioural and structural, not semantic. The worst measured case is 0.40 % detection on the template randomising AI. |
| **What is the CPU / GPU cost?** | No GPU, no learned model: plain numpy. Measured decision latency: **0.0358 ms per session** on average (p50 0.0265 ms, p95 0.0704 ms, p99 0.1937 ms) over 4 950 sessions, and 0.0433 ms per session on the 120 000 session benchmark (4 512 sessions/s end to end, 112 MB memory hint). Measured on this machine, seed 20261203, canonical run of 04/12/2026. The cost is marginal against an API. |
| **Is it portable?** | Python 3.10+, numpy and matplotlib, no external dependency, no telemetry. The detection code is portable as is; the **thresholds** are not: they must be recalibrated on the local population. |
| **Why not an ML classifier?** | No reliable labels at edge scale, silent drift when the distribution moves, and no answer at audit time. The evidence families are auditable and expose a reason code (`graph_coordination`, `intra_session`, `consensus`) that lets you answer a customer or an auditor. ML can complement, not replace. |
| **How do you validate on real traffic?** | Shadow mode first: same thresholds, no action, per session and per reason code logging. Measure the daily T3 FPR and the friction, compare to the budget, then canary T1, then T2, then T3 on high proof cohorts with an appeal path. Clear exit criterion: measured FPR ≤ 0.01 % and friction below 0.2 ms per request for 14 days. |
