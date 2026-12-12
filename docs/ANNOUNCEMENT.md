# Annonce - ISP AI Swarm Defense

Simulateur de défense réseau anti-essaims d'IA : analyse du graphe de coordination + quarantaine graduée Tiers 0-3.

- Dépôt : <https://github.com/JirA44/isp-ai-swarm-defense> (branche `main`, release publique `v1.0.0`, licence MIT)
- Discussion communautaire : <https://github.com/JirA44/isp-ai-swarm-defense/issues/1> (revue et validation au-delà des données synthétiques)
- Figures : `docs/roc.png`, `docs/benchmark_results.png`, `docs/benchmark_phases.png`
- Chiffres : run canonique du **04/12/2026**, graine 20261203, **mesurés sur cette machine** (Windows 10 10.0.26200, Python 3.11.9, numpy 2.2.6) ; temps = médiane des runs canoniques, plages min–max dans `results/timings.json` et `results/phases_latency.json`
- Règle de rédaction : les chiffres ci-dessous sont des **mesures de simulation** (trafic synthétique). Ne jamais les reformuler en résultats de production.

---

# PARTIE 1 - FRANÇAIS

## 1. Post Hacker News (FR)

### Titre

`Détecter la coordination d'un essaim IA au niveau ISP (MIT)`

### Corps

Les défenses applicatives en amont (WAF, CAPTCHA, limitation de débit par adresse IP) sont contournables par construction : un essaim d'agents IA n'imite pas un humain, il se coordonne. Classer chaque session comme « humain » ou « IA » est une impasse de classification ; ce qui distingue réellement un essaim, c'est la **coordination** entre sessions.

L'idée de `isp-ai-swarm-defense` est de déplacer la défense **au niveau opérateur / edge**. À partir des seules métadonnées de requêtes (timing, chevauchement, entropie, empreinte d'en-têtes, répartition par cohortes), le moteur reconstruit un graphe de coordination entre sessions et applique une réponse graduée Tiers 0 à 3 : observation, ralentissement, limitation de débit, isolement. Le contenu applicatif n'est jamais inspecté : le modèle raisonne sur la forme du trafic, pas sur les données.

Voici les résultats **mesurés** sur le benchmark principal (120 000 sessions / 7,39 M requêtes, graine 20261203, runtime 26,6 s), **mesurés sur cette machine**, run canonique du **04/12/2026 03:48:35 – 03:49:04** (temps = médiane de 3 runs de même graine) :

| Mesure | Valeur mesurée | Détail |
|---|---|---|
| Faux positifs Tier 3 (quarantaine) | **0,004325 %** | **1 humain bloqué sur 23 119** sessions humaines du split de test |
| Faux positifs Tier 2 (limitation de débit) | 0,0735 % | sessions humaines ralenties |
| Taux de détection Tier 3, IA déguisée | 100 % | toutes les sessions IA déguisées en quarantaine |
| Taux de détection Tier 3, IA durcie | 61,64 % | 98,77 % sur l'essaim synchronisé, 0,40 % sur la variante dispersée |
| Aire sous la courbe ROC | 0,9533 | point de fonctionnement à FPR 0,0043 % |
| Latence de décision | 0,0433 ms/session | p99 0,2712 ms, budget visé 5 ms |
| Friction injectée sur trafic humain | 0,0957 ms/requête | 0,89 % des sessions humaines du split de test |
| Tests automatisés | 33 pytest verts | dont 11 sur les phases |

La reproductibilité est prouvée : deux exécutions avec la même graine produisent un hash SHA256 identique (`b9c7ab57...` pour `phases.json`, `91c100d4...` pour `results.json`), une graine différente produit un hash différent.

![Courbe ROC et point de fonctionnement](https://raw.githubusercontent.com/JirA44/isp-ai-swarm-defense/main/docs/roc.png)

Une simulation multi-phases de 60 minutes (4 950 sessions / 309 180 requêtes) montre la séquence complète : P1 (0-15 min, 100 % humains) 0 faux blocage, fluidité humaine 99,62 % ; P2 (15-30 min, IA agressive) 100 % des IA en Tier 3, raison `intra_session` ; P3 (30-45 min, IA caméléon imitant l'humain) 99,83 % en Tier 3, déclenchée par le **consensus de coordination de graphe**, raison `consensus` ; P4 (45-60 min, fin d'attaque) 0 attaquant, 0 faux blocage, fluidité humaine 100 %, réhabilitation automatique. Au global : 0 humain bloqué sur 3 240 sessions humaines, 0 requête déviée, friction 0,099253 ms/requête, latence 0,0358 ms/session (p99 0,1937), run canonique du 04/12/2026 03:50 (médiane de 2 runs de même graine). Figure : `docs/benchmark_phases.png`.

Ce que cette simulation **ne prouve pas** : les seuils sont figés sur du trafic simulé, la performance dépend de la densité de coordination observée, aucune donnée réelle n'a été utilisée (trafic 100 % synthétique), la variante d'IA dispersée échappe à la détection (0,40 %), et le modèle ne voit pas le contenu applicatif. Aucune revue externe n'a été réalisée pour cette version.

Le code est sous licence MIT, dépôt public : <https://github.com/JirA44/isp-ai-swarm-defense> (`pip install -r requirements.txt`, `python -m swarm_defense.benchmark`).

La release publique `v1.0.0` est disponible ici : <https://github.com/JirA44/isp-ai-swarm-defense/releases/tag/v1.0.0>. Revue communautaire : <https://github.com/JirA44/isp-ai-swarm-defense/issues/1>.

Appel à contribution, trois pistes concrete : (1) **seuils** - les seuils de calibration sont figés sur une fenêtre humaine de référence, nous cherchons des moyens de les recalibrer en continu sans dérive ; (2) **trafic réel** - valider le moteur sur une trace consentie (MAWI, UNSW-NCTU) pour remplacer la matrice synthétique ; (3) **mode ombre (shadow)** - rejouer un flux réel en lecture seule et mesurer le taux de faux positifs Tier 3 par jour. Contributions bienvenues sur les seuils, les datasets, et le mode ombre.

## 2. Trois messages LinkedIn (FR)

### Message 1 - Cible : architectures réseau Cloudflare

Un pare-feu applicatif ne voit pas un essaim : il voit des sessions. Ce qui distingue une population d'agents IA d'un trafic humain, c'est leur synchronisation.

`isp-ai-swarm-defense` (MIT) déplace la défense au niveau edge et raisonne sur la **coordination** plutôt que sur une classification humain/IA. Sur 120 000 sessions simulées (7,39 M requêtes), la latence de décision est de **0,0433 ms par session** (p99 0,2712 ms), pour un budget visé de 5 ms : le calcul tient dans le chemin critique d'une requête edge, sans agent externe ni appel réseau.

L'enjeu pour une architecture edge : le faux positif est un client payant bloqué. Ici, le taux de faux positifs Tier 3 mesuré est de **0,004325 %**, soit 1 humain bloqué sur 23 119 sessions humaines du split de test, avec 0,89 % des sessions humaines du split de test touchées au total (friction 0,0957 ms/requête).

Le moteur ne lit jamais le contenu applicatif : uniquement timing, chevauchement, entropie, empreinte d'en-têtes et répartition par cohortes, puis un graphe de coordination et une quarantaine graduée T0-T3.

Limites assumées : trafic synthétique, seuils figés sur la simulation, la variante d'IA dispersée échappe à la détection (0,40 %).

Dépôt public MIT : https://github.com/JirA44/isp-ai-swarm-defense

Question ouverte aux équipes edge et CDN : quelle métrique de coordination vous manque-t-il aujourd'hui pour brancher ce type de détection en amont de vos règles WAF ?

### Message 2 - Cible : Google Cloud Armor et protections L7 managérées

Une règle de blocage par IP ne peut pas représenter un essaim : le signal utile est la **coordination** entre sessions, pas l'identité d'une adresse.

`isp-ai-swarm-defense` (MIT) teste ce que donnerait une défense pilotée par la coordination : le moteur reconstruit un graphe entre sessions à partir des métadonnées de requêtes (timing, chevauchement, entropie, en-têtes, cohortes) et applique une quarantaine graduée T0-T3, sans inspecter le contenu applicatif.

Sur 120 000 sessions simulées (7,39 M requêtes, graine 20261203, runtime 26,6 s), le chiffre clé pour un exploitant L7 : **1 seul faux positif Tier 3 sur 23 119 sessions humaines** du split de test, soit 0,004325 %. Le Tier 2 (limitation de débit) touche 0,0735 %. La détection atteint 100 % sur IA déguisée et 61,64 % sur IA durcie (98,77 % essaim synchronisé, 0,40 % variante dispersée), AUC ROC 0,9533.

Côté exploitation : latence de décision 0,0433 ms/session (p99 0,2712 ms) et friction injectée de 0,0957 ms/requête sur 0,89 % des sessions humaines du split de test - les deux sont des ordres de grandeur compatibles avec une insertion dans une stack L7 managérée.

33 tests automatisés sont verts et la reproductibilité est prouvée (même graine -> hash SHA256 identique).

Limites : seuils figés sur trafic simulé, dépendance à la densité de coordination, aucune donnée réelle, variante dispersée non détectée.

Dépôt : https://github.com/JirA44/isp-ai-swarm-defense

Aux équipes Cloud Armor / Edge Security : quel signal de coordination manque à vos règles actuelles pour attraper un essaim sans bloquer un client légitime ?

### Message 3 - Cible : Orange Cyberdefense / Campus Cyber

Sur une heure de trafic simulé en quatre phases, avec une attaque qui change en cours de route, la question n'est pas « combien d'IA détectons-nous » mais « combien de clients légitimes bloqués ».

Réponse mesurée : **0 humain bloqué sur 3 240 sessions humaines**, et 0 requête déviée. La fluidité humaine reste à 99,62 % en référence et 100 % en réhabilitation, pendant que l'attaque est arrêtée : 100 % des IA agressives en Tier 3 (raison `intra_session`), puis 99,83 % des IA caméléon en Tier 3, déclenchées par le consensus de coordination de graphe.

`isp-ai-swarm-defense` (MIT) déplace la défense au niveau opérateur/edge : reconstruction d'un graphe de coordination à partir des métadonnées de requêtes, puis quarantaine graduée Tiers 0 à 3 (observation, ralentissement, limitation de débit, isolement). Le contenu applicatif n'est pas inspecté : seule la forme du trafic est traitée, ce qui simplifie la discussion juridique et RGPD.

Sur le benchmark de référence (120 000 sessions / 7,39 M requêtes), faux positifs Tier 3 : 0,004325 %, soit 1 humain bloqué sur 23 119 sessions humaines du split de test. Latence de décision : 0,0433 ms/session (p99 0,2712 ms) ; friction injectée : 0,0957 ms/requête.

Limites : seuils figés sur trafic simulé, dépendance à la densité de coordination, trafic synthétique, variante d'IA dispersée échappée (0,40 %).

Dépôt public MIT : https://github.com/JirA44/isp-ai-swarm-defense

Aux équipes Campus Cyber / Orange Cyberdefense : quel est votre critère d'acceptation pour déployer une détection d'essaim chez un opérateur ?

## 3. Email court (FR)

### 3.1 Version contact (Campus Cyber / SSTIC / ANSSI)

**Objet :** Simulateur open source de détection d'essaims IA au niveau opérateur - chiffres mesurés et appel à contribution

Bonjour [Nom],

Je vous contacte au sujet de `isp-ai-swarm-defense`, un simulateur open source sous licence MIT (dépôt public : https://github.com/JirA44/isp-ai-swarm-defense) qui déplace la défense anti-essaims d'IA au niveau opérateur/edge. L'approche ne cherche pas à classer chaque session comme humaine ou IA, mais à détecter la **coordination** entre sessions (graphe de coordination sur métadonnées de requêtes), puis à appliquer une quarantaine graduée Tiers 0 à 3.

Les résultats sont des mesures sur trafic simulé, et je les présente comme telles :

- 120 000 sessions / 7,39 M requêtes, graine 20261203, runtime 26,6 s, mesurés sur cette machine (run canonique du 04/12/2026) ;
- faux positifs Tier 3 : 0,004325 %, soit 1 humain bloqué sur 23 119 sessions humaines du split de test ; Tier 2 : 0,0735 % ;
- détection Tier 3 : 100 % sur IA déguisée, 61,64 % sur IA durcie (98,77 % sur essaim synchronisé, 0,40 % sur la variante dispersée) ; AUC ROC 0,9533 ;
- latence de décision 0,0433 ms/session (p99 0,2712 ms), friction sur trafic humain 0,0957 ms/requête ;
- simulation 60 min / 4 phases : 0 humain bloqué sur 3 240 sessions humaines, 0 requête déviée, latence 0,0358 ms/session (p99 0,1937) ;
- 33 tests automatisés verts, reproductibilité prouvée par hash SHA256.

Limites explicites : seuils figés sur trafic simulé, dépendance à la densité de coordination, aucune donnée réelle utilisée, la variante d'IA dispersée échappe à la détection (0,40 %), le contenu applicatif n'est pas inspecté, et aucune revue externe n'a été réalisée sur cette version.

Seriez-vous disponible pour un échange de 20 minutes, et pour m'orienter vers le bon interlocuteur sur ce sujet ? Trois questions précises prépareront l'échange :

1. Sur un flux opérateur réel, quel volume de sessions par jour et quelle latence de décision restent compatibles avec un budget de 5 ms par session sur votre architecture ?
2. Quel taux de faux positifs sur sessions humaines est considéré comme acceptable pour une mise en quarantaine automatique, et quel niveau de graduation (T1, T2, T3) serait acceptable en première étape ?
3. Sur quel type de trace anonymisée et consentie (ou sur quel environnement de test) pourrions-nous valider un mode ombre en lecture seule, sans impact sur le service ?

Bien cordialement,
[Prénom Nom]
[Coordonnées]

### 3.2 Variante « inscription événement »

**Objet :** Invitation - session technique sur la détection d'essaims IA au niveau opérateur (simulateur open source MIT)

Bonjour [Nom],

Nous préparons une session technique de 30 minutes consacrée à la détection d'essaims d'agents IA au niveau opérateur/edge, à partir d'un simulateur open source sous licence MIT (https://github.com/JirA44/isp-ai-swarm-defense).

La démonstration partira de mesures réelles issues du simulateur : 1 faux positif Tier 3 sur 23 119 sessions humaines (0,004325 %), latence de décision 0,0433 ms/session pour un budget visé de 5 ms, et une simulation de 60 minutes en 4 phases où 0 humain est bloqué sur 3 240 sessions humaines pendant que l'attaque est stoppée.

Les limites seront présentées au même niveau que les résultats : trafic synthétique, seuils figés sur la simulation, dépendance à la densité de coordination, variante d'IA dispersée non détectée (0,40 %).

Seriez-vous disponible pour un créneau de 30 minutes lors du prochain forum / de la prochaine journée sécurité ? Je peux m'adapter à votre format (présentation, table ronde, démonstration en direct).

Bien cordialement,
[Prénom Nom]
[Coordonnées]

## 4. Ce qu'il ne faut PAS dire (FR)

| Formulation interdite | Formulation honnête à utiliser |
|---|---|
| « 0 faux positif » | « 0,004325 % de faux positifs Tier 3, soit 1 humain bloqué sur 23 119 sessions humaines du split de test » |
| « 0 faux blocage sur toute la simulation » | « 0 humain bloqué sur 3 240 sessions humaines dans la simulation multi-phases de 60 minutes » (le benchmark de 120 000 sessions en compte 1) |
| « Détection infaillible » | « 100 % de détection sur IA déguisée, 61,64 % sur IA durcie ; la variante dispersée échappe à la détection (0,40 %) » |
| « Latence < 0,01 ms » | « Latence de décision mesurée : 0,0433 ms/session (p99 0,2712 ms), budget visé 5 ms » |
| « Prêt pour la production » | « Validé en simulation sur trafic synthétique ; non validé sur trafic réel, mode ombre et seuils en cours de discussion » |
| « Bloque les IA » | « Applique une quarantaine graduée T0-T3 à la coordination d'essaim détectée » |
| « Zéro impact sur les utilisateurs » | « Friction injectée mesurée : 0,0957 ms/requête, 0,89 % des sessions humaines du split de test touchées ; 1 humain bloqué sur 23 119 dans le split de test » |
| « Détection en temps réel » | « Décision en 0,0433 ms/session en simulation ; latence réelle non mesurée en production » |
| « détecte n'importe quelle IA » (formulation vague) | « Détecte la coordination d'essaim (essaim synchronisé 98,77 %) ; ne voit pas le contenu applicatif et rate la variante dispersée » |

Règle générale : chaque chiffre publié doit pouvoir être relié à un artefact (run, seed, hash, fichier de résultats). Si un artefact n'existe pas, le chiffre ne doit pas être publié.

## 5. Checklist avant publication (FR)

- [ ] Rejouer le benchmark principal (`python -m swarm_defense.benchmark --sessions 120000 --seed 20261203`) et la simulation multi-phases (`python -m swarm_defense.phases --minutes 60 --seed 20261203`) ; consigner la sortie console et les hash SHA256.
- [ ] Vérifier que les chiffres publiés correspondent aux artefacts : `results/results.json` (faux positifs, TPR, AUC), `results/timings.json` (latence, runtime), `results/phases.json` (phases, friction, latence), `results/phases_latency.json`.
- [ ] Confirmer la reproductibilité : 2 runs même seed -> hash identique ; 1 run autre seed -> hash différent.
- [ ] Contrôler la coherence des chiffres entre `docs/ANNOUNCEMENT.md`, `README.md`, `README.fr.md`, `docs/PRESENTATION.md` et ce rapport (latence/runtime en particulier).
- [ ] Vérifier la licence : `LICENSE` présent, MIT, cohérent avec `README` et `pyproject.toml`.
- [ ] Vérifier les figures : `docs/roc.png`, `docs/benchmark_results.png`, `docs/benchmark_phases.png` lisibles, issues des runs de référence, tailles de fichier sanees.
- [ ] Vérifier les liens : dépôt, release `v1.0.0`, issue de revue communautaire, images servies en `raw.githubusercontent.com`.
- [ ] Relire la section 4 (« Ce qu'il ne faut PAS dire ») ligne par ligne sur chaque texte publié (HN, LinkedIn, email).
- [ ] Cocher que chaque limite est mentionnée : seuils figés, densité de coordination, trafic synthétique, variante dispersée 0,40 %, contenu applicatif non vu, aucune revue externe.
- [ ] Vérifier l'absence de données réelles, de secrets, de noms de clients et de traces personnelles dans les textes et les figures.

---

# PART 2 - ENGLISH

## 1. Hacker News post (EN)

### Title

`Detect AI swarm coordination at the ISP layer (MIT simulator)`

### Body

Application-layer defenses (WAF, CAPTCHA, per-IP rate limiting) are bypassable by construction: a swarm of AI agents does not impersonate a human, it coordinates. Classifying each session as "human" or "AI" is a classification dead end; what actually separates a swarm is the **coordination** between sessions.

`isp-ai-swarm-defense` moves the defense **to the operator / edge layer**. From request metadata only (timing, overlap, entropy, header fingerprint, cohort distribution), the engine rebuilds a coordination graph across sessions and applies a graduated response from Tier 0 to Tier 3: observe, slow down, rate limit, isolate. Application content is never inspected - the model reasons about the shape of traffic, not the payload.

Here are the **measured** results of the main benchmark (120,000 sessions / 7.39 M requests, seed 20261203, runtime 26.6 s), **measured on this machine**, canonical run of **04/12/2026 03:48:35 - 03:49:04** (times = median of 3 runs with the same seed):

| Metric | Measured value | Detail |
|---|---|---|
| Tier 3 false positives (quarantine) | **0.004325 %** | **1 human blocked out of 23,119** human sessions in the test split |
| Tier 2 false positives (rate limiting) | 0.0735 % | human sessions slowed down |
| Tier 3 detection rate, disguised AI | 100 % | every disguised AI session quarantined |
| Tier 3 detection rate, hardened AI | 61.64 % | 98.77 % on the synchronized swarm, 0.40 % on the dispersed variant |
| ROC area under curve | 0.9533 | operating point at FPR 0.0043 % |
| Decision latency | 0.0433 ms/session | p99 0.2712 ms, target budget 5 ms |
| Friction injected on human traffic | 0.0957 ms/request | 0.89 % of human test-split sessions |
| Automated tests | 33 green pytest tests | 11 of them covering the phases |

Reproducibility is proven: two runs with the same seed produce an identical SHA256 hash (`b9c7ab57...` for `phases.json`, `91c100d4...` for `results.json`), a different seed produces a different hash.

![ROC curve and operating point](https://raw.githubusercontent.com/JirA44/isp-ai-swarm-defense/main/docs/roc.png)

A 60-minute multi-phase simulation (4,950 sessions / 309,180 requests) shows the full sequence: P1 (0-15 min, 100 % human) 0 false blocks, human fluidity 99.62 % ; P2 (15-30 min, aggressive AI) 100 % of AI in Tier 3, reason `intra_session` ; P3 (30-45 min, chameleon AI imitating a human) 99.83 % in Tier 3, triggered by the graph coordination **consensus**, reason `consensus` ; P4 (45-60 min, attack over) 0 attackers, 0 false blocks, human fluidity 100 %, automatic rehabilitation. Overall: 0 humans blocked out of 3,240 human sessions, 0 requests diverted, friction 0.099253 ms/request, latency 0.0358 ms/session (p99 0.1937), canonical run of 04/12/2026 03:50 (median of 2 runs with the same seed). Figure: `docs/benchmark_phases.png`.

What this simulation **does not prove**: thresholds are frozen on simulated traffic, performance depends on the observed coordination density, no real data was used (traffic is 100 % synthetic), the dispersed AI variant escapes detection (0.40 %), and the model never sees application content. No external review was performed for this release.

The code is MIT licensed, public repository: <https://github.com/JirA44/isp-ai-swarm-defense> (`pip install -r requirements.txt`, `python -m swarm_defense.benchmark`).

The public `v1.0.0` release is here: <https://github.com/JirA44/isp-ai-swarm-defense/releases/tag/v1.0.0>. Community review: <https://github.com/JirA44/isp-ai-swarm-defense/issues/1>.

Three concrete ways to contribute: (1) **thresholds** - calibration thresholds are frozen on a reference human window, we need ways to recalibrate them continuously without drift; (2) **real traffic** - validate the engine on a consented trace (MAWI, UNSW-NCTU) to replace the synthetic matrix; (3) **shadow mode** - replay a real stream read-only and measure the daily Tier 3 false positive rate. Contributions welcome on thresholds, datasets and shadow mode.

## 2. Three LinkedIn posts (EN)

### Post 1 - Target: Cloudflare network architectures

An application firewall does not see a swarm: it sees sessions. What separates a population of AI agents from human traffic is not their content, it is their synchronization.

`isp-ai-swarm-defense` (MIT) moves the defense to the edge layer and reasons about **coordination** instead of trying to guess whether a session is human. Over 120,000 simulated sessions (7.39 M requests), decision latency is **0.0433 ms per session** (p99 0.2712 ms) against a 5 ms target budget: the computation fits the critical path of an edge request, with no external agent and no network call.

For an edge architecture the failure mode that matters is the false positive: a blocked paying customer. Measured here, the Tier 3 false positive rate is **0.004325 %**, that is 1 human blocked out of 23,119 human sessions in the test split, with 0.89 % of human test-split sessions touched overall (0.0957 ms/request of injected friction).

The engine never reads application content: only timing, overlap, entropy, header fingerprint and cohort distribution, then a coordination graph and a graduated T0-T3 quarantine.

Stated limits: synthetic traffic, thresholds frozen on simulation, the dispersed AI variant escapes detection (0.40 %).

Public MIT repository: https://github.com/JirA44/isp-ai-swarm-defense

Question for edge and CDN teams: which coordination signal is missing today from your stack to plug this kind of detection in front of your WAF rules?

### Post 2 - Target: Google Cloud Armor and managed L7 protections

A per-IP blocking rule cannot represent a swarm: the useful signal is **coordination** between sessions, not the identity of an address.

`isp-ai-swarm-defense` (MIT) tests what a coordination-driven defense would look like: the engine rebuilds a graph across sessions from request metadata (timing, overlap, entropy, header fingerprint, cohorts) and applies a graduated T0-T3 quarantine, without ever inspecting application content.

Over 120,000 simulated sessions (7.39 M requests, seed 20261203, runtime 26.6 s), the most operationally relevant measured number for an L7 operator: **exactly 1 Tier 3 false positive out of 23,119 human sessions** in the test split, that is 0.004325 %. Tier 2 (rate limiting) touches 0.0735 %. Detection reaches 100 % on disguised AI and 61.64 % on hardened AI (98.77 % on the synchronized swarm, 0.40 % on the dispersed variant), with an ROC AUC of 0.9533.

On the operational side: decision latency 0.0433 ms/session (p99 0.2712 ms) and injected friction of 0.0957 ms/request on 0.89 % of human test-split sessions - both magnitudes are compatible with insertion into a managed L7 stack.

33 automated tests are green and reproducibility is proven (same seed -> identical SHA256 hash).

Limits: thresholds frozen on simulated traffic, dependence on coordination density, no real data, the dispersed variant is not detected.

Repository: https://github.com/JirA44/isp-ai-swarm-defense

To Cloud Armor / Edge Security teams: which coordination signal is missing from your current rules to catch a swarm without blocking a legitimate customer?

### Post 3 - Target: Orange Cyberdefense / Campus Cyber

Over one hour of simulated traffic in four phases, with an attack that changes behaviour mid-run, the question is not "how much AI did we detect" but "how many legitimate human users did we block".

Measured answer: **0 humans blocked out of 3,240 human sessions**, and 0 requests diverted. Human fluidity stays at 99.62 % during the baseline phase and 100 % during the rehabilitation phase, while the attack is stopped: 100 % of aggressive AI in Tier 3 (reason `intra_session`), then 99.83 % of chameleon AI imitating a human in Tier 3, triggered by the graph coordination consensus.

`isp-ai-swarm-defense` (MIT) moves the defense to the operator/edge layer: rebuild a coordination graph from request metadata, then apply a graduated Tier 0 to Tier 3 quarantine (observe, slow down, rate limit, isolate). Application content is not inspected, which keeps the legal and GDPR discussion simple: only the shape of traffic is processed.

On the reference benchmark (120,000 sessions / 7.39 M requests), the measured Tier 3 false positive rate is 0.004325 %, that is 1 human blocked out of 23,119 human sessions in the test split. Decision latency is 0.0433 ms/session (p99 0.2712 ms) and injected friction is 0.0957 ms/request.

Limits: thresholds frozen on simulated traffic, dependence on coordination density, synthetic traffic, the dispersed AI variant escapes detection (0.40 %).

Public MIT repository: https://github.com/JirA44/isp-ai-swarm-defense

To Campus Cyber / Orange Cyberdefense teams: what is your acceptance criterion before a swarm detection becomes deployable at an operator?

## 3. Short email (EN)

### 3.1 Contact version (Campus Cyber / SSTIC / ANSSI)

**Subject:** Open source simulator for AI swarm detection at the operator layer - measured results and call for contributions

Dear [Name],

I am reaching out about `isp-ai-swarm-defense`, an MIT-licensed open source simulator (public repository: https://github.com/JirA44/isp-ai-swarm-defense) that moves anti-AI-swarm defense to the operator/edge layer. The approach does not try to label each session as human or AI; it detects the **coordination** between sessions (coordination graph built on request metadata) and then applies a graduated Tier 0-3 quarantine.

The numbers below are measurements on simulated traffic, and I present them as such:

- 120,000 sessions / 7.39 M requests, seed 20261203, runtime 26.6 s, measured on this machine (canonical run of 04/12/2026) ;
- Tier 3 false positives: 0.004325 %, that is 1 human blocked out of 23,119 human sessions in the test split ; Tier 2: 0.0735 % ;
- Tier 3 detection: 100 % on disguised AI, 61.64 % on hardened AI (98.77 % on the synchronized swarm, 0.40 % on the dispersed variant) ; ROC AUC 0.9533 ;
- decision latency 0.0433 ms/session (p99 0.2712 ms), friction on human traffic 0.0957 ms/request ;
- 60-minute / 4-phase simulation: 0 humans blocked out of 3,240 human sessions, 0 requests diverted, latency 0.0358 ms/session (p99 0.1937) ;
- 33 green automated tests, reproducibility proven by SHA256 hash.

Explicit limits: thresholds frozen on simulated traffic, dependence on coordination density, no real data used, the dispersed AI variant escapes detection (0.40 %), application content is not inspected, and no external review was performed on this release.

Would you be open to a 20-minute exchange, and could you point me to the right contact on this topic? Three precise questions would help us prepare:

1. On a real operator stream, what daily session volume and what decision latency remain compatible with a 5 ms per-session budget on your architecture?
2. What false positive rate on human sessions is acceptable for automatic quarantine, and which tier (T1, T2, T3) would you accept as a first step?
3. On which anonymized consented trace (or which test environment) could we validate a read-only shadow mode with no impact on service?

Kind regards,
[First name Last name]
[Contact details]

### 3.2 "Event registration" variant

**Subject:** Invitation - technical session on AI swarm detection at the operator layer (MIT open source simulator)

Dear [Name],

We are running a 30-minute technical session on detecting AI agent swarms at the operator/edge layer, based on an MIT open source simulator (https://github.com/JirA44/isp-ai-swarm-defense).

The demo starts from real measurements of the simulator: 1 Tier 3 false positive out of 23,119 human sessions (0.004325 %), decision latency 0.0433 ms/session against a 5 ms target budget, and a 60-minute four-phase simulation where 0 humans are blocked out of 3,240 human sessions while the attack is stopped.

Limits are presented at the same level as the results: synthetic traffic, thresholds frozen on the simulation, dependence on coordination density, dispersed AI variant not detected (0.40 %).

Would you be available for a 30-minute slot during the next forum or security day? I can adapt to your format (talk, round table, live demo).

Kind regards,
[First name Last name]
[Contact details]

## 4. What not to say (EN)

| Forbidden wording | Honest wording to use |
|---|---|
| "zero false positives" | "0.004325 % Tier 3 false positive rate, that is 1 human blocked out of 23,119 human sessions in the test split" |
| "no false blocks across the whole simulation" | "0 humans blocked out of 3,240 human sessions in the 60-minute multi-phase simulation" (the 120,000-session benchmark counts 1) |
| "infallible detection" | "100 % detection on disguised AI, 61.64 % on hardened AI; the dispersed variant escapes detection (0.40 %)" |
| "latency under 0.01 ms" | "measured decision latency: 0.0433 ms/session (p99 0.2712 ms), target budget 5 ms" |
| "production ready" | "validated in simulation on synthetic traffic; not validated on real traffic, shadow mode and threshold recalibration are open" |
| "blocks AI" | "applies a graduated T0-T3 quarantine to detected swarm coordination" |
| "zero impact on users" | "measured injected friction: 0.0957 ms/request, 0.89 % of human test-split sessions touched; 1 human blocked out of 23,119 in the test split" |
| "real-time detection" | "decision in 0.0433 ms/session in simulation; real production latency not measured" |
| "detects any AI" | "detects swarm coordination (synchronized swarm 98.77 %); does not see application content and misses the dispersed variant" |

General rule: every published number must be traceable to an artifact (run, seed, hash, results file). If the artifact does not exist, the number must not be published.

## 5. Pre-publication checklist (EN)

- [ ] Re-run the main benchmark (`python -m swarm_defense.benchmark --sessions 120000 --seed 20261203`) and the multi-phase simulation (`python -m swarm_defense.phases --minutes 60 --seed 20261203`); keep the console output and the SHA256 hashes.
- [ ] Cross-check published numbers against artifacts: `results/results.json` (false positives, TPR, AUC), `results/timings.json` (latency, runtime), `results/phases.json` (phases, friction, latency), `results/phases_latency.json`.
- [ ] Confirm reproducibility: 2 runs, same seed -> identical hash ; 1 run, different seed -> different hash.
- [ ] Check number consistency across `docs/ANNOUNCEMENT.md`, `README.md`, `README.fr.md`, `docs/PRESENTATION.md` and the report (latency and runtime in particular).
- [ ] Verify licensing: `LICENSE` present, MIT, consistent with `README` and `pyproject.toml`.
- [ ] Verify figures: `docs/roc.png`, `docs/benchmark_results.png`, `docs/benchmark_phases.png` readable, produced by the reference runs, sane file sizes.
- [ ] Verify links: repository, `v1.0.0` release, community review issue, images served from `raw.githubusercontent.com`.
- [ ] Re-read section 4 ("What not to say") line by line against every published text (HN, LinkedIn, email).
- [ ] Tick that every limit is mentioned: frozen thresholds, coordination density, synthetic traffic, dispersed variant 0.40 %, application content not seen, no external review.
- [ ] Verify that no real customer data, secrets, client names or personal traces appear in the texts or the figures.
