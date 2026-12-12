# Swarm Defense

**Détection de qualité opérateur des floods réseau pilotés par l'IA, mesurée — pas affirmée.**

Swarm Defense est une plateforme de recherche reproductible pour le versant
défensif du problème des floods IA. Elle simule du trafic en périphérie, extrait
des preuves multi-signaux (comportement intra-session, coordination
inter-sessions, impossibilités transport), applique une réponse graduelle à
quatre niveaux et mesure faux positifs, taux de détection et latence de décision
sur une population humaine mise de côté.

Elle répond à une question honnêtement : **qu'est-ce qu'un opérateur peut
réellement détecter en périphérie sans nuire aux utilisateurs légitimes ?**

![Résultat du benchmark](docs/benchmark_results.png)

> À lire d'abord : tous les chiffres ci-dessous proviennent d'une seule commande
> reproductible, exécutée sur cette machine avec la graine 20261203 (run canonique
> du 04/12/2026, voir [Reproductibilité](#reproductibilité)). Le simulateur est
> synthétique, ce sont donc des *mesures sur du trafic synthétique*, pas des
> affirmations sur des réseaux de production. La section « Limites » précise
> exactement ce que ces chiffres prouvent et ce qu'ils ne prouvent pas.

---

## Résultats principaux

Commande : `D:\AI-Tools\Python\python.exe -m swarm_defense.benchmark --sessions 120000 --seed 20261203 --out results`

Run canonique : **04/12/2026 03:48:35 – 03:49:04** (heure locale de Paris), mesuré
sur cette machine (Windows 10 10.0.26200, Python 3.11.9, numpy 2.2.6). Les
métriques de qualité sont identiques pour les trois runs réalisés avec cette
graine (`results.json` SHA256
`91c100d4027a66102b500175a4a365594341c2d99149c783951b93ffb8afeec2`) ; les temps
ci-dessous sont la **médiane** de ces trois runs, la plage min–max observée étant
donnée dans la colonne « Détail ».

| Métrique | Valeur | Détail |
| --- | --- | --- |
| Sessions / requêtes simulées | 120 000 / 7 386 472 | 77 065 humains, 22 417 IA déguisées, 20 518 IA durcies |
| Faux positifs en T3 (quarantaine) | **0,004325 %** | 1 session humaine sur 23 119 dans le split de test |
| Faux positifs en T2 (limitation de débit) | 0,0735 % | 17 sessions humaines sur 23 119 |
| Taux de détection T3, IA déguisées | **100,00 %** | 22 417 / 22 417 sessions en quarantaine |
| Taux de détection T3, IA durcies | 61,64 % | 12 647 / 20 518 sessions ; 98,77 % des essaims synchronisés, 0,40 % des versions dispersées |
| Taux de détection T3, toutes attaques | 81,67 % | 35 064 / 42 935 sessions offensives |
| Taux de mitigation T1+, IA déguisées | 100,00 % | chaque session ralentie ou isolée |
| Aire sous la courbe ROC | 0,9533 | point de fonctionnement à FPR 0,0043 % |
| Latence de décision, moyenne par session | 0,0433 ms | mesurée, lots de 32 ; médiane de 3 runs (plage 0,0239 – 0,0480 ms) |
| Latence de décision, p99 par session | 0,2712 ms | budget imparti : 5 ms ; médiane de 3 runs (plage 0,0653 – 0,3087 ms) |
| Friction sur le trafic humain | 0,0957 ms par requête | 0,89 % des sessions humaines du split de test touchées, 22 requêtes déviées au total |
| Temps mural du run complet | 26,6 s | génération, features, scoring, métriques et figures ; médiane de 3 runs (plage 23,1 – 32,6 s) |

![Courbe ROC](docs/roc.png)

---

## Pourquoi une réponse graduelle

Une décision binaire bloquer / ne pas bloquer est inutilisable sur une vraie
périphérie : un faux positif sur un client payant est un ticket de support, et
un flood non détecté est un incident. Swarm Defense ne bloque donc jamais sur un
seul signal.

| Niveau | Action | Déclenchement |
| --- | --- | --- |
| **T0** | passage libre, rien n'est enregistré | aucune famille au-dessus de son seuil |
| **T1** | micro-friction (preuve de travail simulée, +3 ms par requête) | une famille au-dessus de son seuil |
| **T2** | limitation de débit (60 requêtes/minute modélisées) | deux familles au-dessus de leurs seuils |
| **T3** | quarantaine : requêtes déviées vers un pot de miel | **deux familles indépendantes au-dessus de leurs seuils, dont au moins une famille de preuve** |

Les familles de preuve sont :

* **C1 — densité et synchronisation de la cohorte** : densité de cohorte,
  proportion de gaps inférieurs à cinq secondes, régularité de la cadence.
* **C2 — accord d'empreinte temporelle** : corrélation moyenne des trois
  correspondances de profil temporel les plus fortes au sein de la cohorte. Les
  profils sont comparés après retrait de leur forme commune, afin qu'une
  habitude de navigation partagée ne ressemble pas à un script partagé.
* **D — impossibilité transport** : règles absolues qu'un navigateur ne peut
  pas enfreindre (pas d'`Accept-Language`, pas de cookie, ou la moitié des
  inter-arrivées alignés sur une grille de dix millisecondes). D ne se déclenche
  jamais sur une queue statistique de la population humaine, car une queue
  statistique sanctionnerait le bruit naturel de la mesure.

Une session humaine ne peut donc être mise en quarantaine que si deux lignes de
preuve *indépendantes* concordent, dont une preuve de groupe ou
d'impossibilité.

---

## Les cinq familles de signaux

| Famille | Question à laquelle elle répond | Exemples |
| --- | --- | --- |
| **A** | la session ressemble-t-elle à un scraper ? | ratio d'assets, taux d'erreurs, requêtes par page, fan-out de pages, taux de navigation arrière |
| **B** | le rythme est-il-machine ? | entropie des inter-arrivées, coefficient de variation, autocorrélation de rang 1 |
| **C1** | la session fait-elle partie d'un groupe synchronisé ? | densité de cohorte, ratio de gaps serrés, régularité de cadence |
| **C2** | la session partage-t-elle une empreinte temporelle ? | corrélation de profil temporel dans la cohorte |
| **D** | le transport enfreint-il une règle navigateur ? | `Accept-Language` absent, cookie absent, grille temporelle |

Chaque score de famille est borné entre 0 et 1. Les statistiques de
normalisation (médiane et échelle robuste) sont estimées **sur le trafic humain
d'entraînement uniquement**.

---

## Discipline de calibration (ce qui rend les chiffres crédibles)

* **Split d'entraînement (40 % du trafic humain)** — estimation des statistiques
  de normalisation.
* **Split de validation (30 % du trafic humain)** — dérivation de tous les
  seuils : 99,5e percentile de chaque score de famille, seuils T1 et T2, seuils
  de preuve.
* **Split de test (30 % du trafic humain, jamais touché)** — mesure des faux
  positifs. Tous les FPR de ce README proviennent de ce split.
* **Le trafic offensif n'est jamais utilisé pour l'ajustement ni pour la
  calibration.** Il n'apparaît que dans le split de test : aucune statistique
  d'attaquant ne peut fuiter dans un seuil.

Garde-fous supplémentaires :

* **Pondération de fiabilité des preuves** — une mesure based on un compte est
  pondérée par `n / (n + 60)`, si bien qu'une session de quatre requêtes ne
  peut jamais atteindre la confiance d'une session de quatre cents requêtes.
* **Neutralité des transferts volumineux** — un gros téléchargement a peu
  d'assets par nature : les termes ratio d'assets et fan-out sont neutralisés
  pour les sessions de transfert.
* **Neutralité des sessions courtes** — sous cinq requêtes, aucune famille ne
  peut être levée.

---

## Simulation multi-phases (test de stress sur 60 minutes)

Le benchmark ci-dessus répond à « est-ce que ça détecte ? ». La simulation
multi-phases répond à la question plus dure : **est-ce que ça détecte une
attaque évolutive sans nuire au trafic légitime, et est-ce que ça lâche quand
l'attaque s'arrête ?**

```bash
D:\AI-Tools\Python\python.exe -m swarm_defense.phases --minutes 60 --seed 20261203 --out results
```

Run multi-phases canonique : **04/12/2026 03:50:41** et **03:50:47** (heure locale
de Paris), mesurés sur cette machine avec la même graine. Les deux runs produisent
le même `results/phases.json` (SHA256
`b9c7ab571851b57c7b767bc1405271d9864d75fab2effc4dbcbdf773e3f2e685`) ; les latences
ci-dessous sont la médiane des deux runs.

![Simulation multi-phases](docs/benchmark_phases.png)

*Panneau de gauche* : courbes par minute sur un flux de timestamps continu de
60 minutes (fluidité humaine, T1+ et T3 des attaquants) avec les bandes de
phases. *Panneau de droite* : répartition des niveaux T0–T3 par phase,
humains contre attaquants.

### Les quatre phases

| Phase | Fenêtre | Ce qui se passe | Trafic |
| --- | --- | --- | --- |
| **P1 — référence** | minutes 0–14 | fenêtre de calibration, humains seuls | 790 sessions humaines |
| **P2 — assaut agressif** | minutes 15–29 | scrapers, saturation, tentatives d'injection, montée progressive | 814 humains + 1 110 IA agressives |
| **P3 — essaim caméléon** | minutes 30–44 | IA imitant un navigateur : assets complets, peu d'erreurs, en-têtes navigateur, pauses naturelles — mais essaim coordonné | 818 humains + 600 IA caméléons |
| **P4 — réhabilitation** | minutes 45–59 | plus aucun attaquant, le registre de mitigation décroît | 818 humains |

### Résultats mesurés

| Phase | Fluidité humaine (T0/T1) | Humains en quarantaine (T3) | IA agressive en T3 | IA caméléon en T3 | IA en T1+ | T3 portés par le graphe | Latence de décision moyenne |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P1 référence | 99,62 % | **0** | – | – | – | – | 0,0453 ms |
| P2 assaut agressif | 100,00 % | **0** | **100,00 %** | – | 100,00 % | 0,00 % | 0,0319 ms |
| P3 essaim caméléon | 100,00 % | **0** | – | **99,83 %** | 100,00 % | **100,00 %** | 0,0380 ms |
| P4 réhabilitation | 100,00 % | **0** | – | – | – | – | 0,0319 ms |
| **Heure complète** | **99,91 %** | **0** | **100,00 %** | **99,83 %** | 100,00 % | 35,05 % | 0,0358 ms |

Totaux : 4 950 sessions et 309 180 requêtes sur une timeline continue, dont
3 240 humaines, 1 110 IA agressives et 600 IA caméléons.

**Ce que disent les chiffres**

* **Qui détecte quoi.** P2 est capté par les seules familles intra-session et
  transport (100 % `intra_session`) : le graphe de coordination n'est pas
  nécessaire. P3 est capté par le seul graphe (100 % `consensus` = C1 + C2) :
  sans la couche de coordination, aucune de ces 600 sessions n'aurait été
  isolée.
* **Zéro dommage collatéral.** Pas une seule session humaine en quarantaine sur
  toute l'heure (0 sur 3 240 sessions humaines, 0 requête déviée, 3 sessions
  humaines en T2 uniquement).
* **La détection caméléon est partielle.** 599 quarantaines sur 600 =
  99,83 %. Le raté unique est rapporté, pas caché.
* **Réhabilitation automatique.** La dernière cellule d'attaque est libérée à
  la minute 47 (trois minutes après la dernière preuve) ; à partir de la
  minute 47, aucune cellule d'attaque n'est active et la fluidité humaine
  reste à 100,00 % sur tout le reste de P4.
* **Coût.** Latence de décision 0,0358 ms par session (p50 0,0265 ms,
  p95 0,0704 ms, p99 0,1937 ms), friction humaine 0,0993 ms par requête — mesuré
  sur cette machine, graine 20261203, runs multi-phases du 04/12/2026 03:50:41 et
  03:50:47.

### Ce que cette simulation ne prouve pas

* **Les seuils sont figés après P1.** Ils sont calibrés une fois sur la fenêtre
  humaine de 15 minutes puis appliqués inchangés aux phases d'attaque. C'est
  précisément l'intérêt du test — les coupes se généralisent à des conditions
  d'attaque au lieu d'être réajustées phase par phase — mais cela signifie
  aussi que la simulation n'exerce pas le besoin de production d'une fenêtre
  de recalibrage glissante.
* **« Zéro humain bloqué » dépend de la densité.** 54 sessions humaines par
  minute sur 15 minutes donnent 711 sessions de calibration (474 d'entraînement +
  237 de validation), soit environ 0,79 session de calibration par seconde, et
  790 sessions humaines sur toute la fenêtre P1 (environ 0,88 session par
  seconde). C'est la densité à laquelle les quantiles à 99,5 % ont été
  calibrés ; une périphérie plus chargée demanderait une fenêtre de calibration
  plus longue ou plus large, et le FPR ne resterait pas nul par construction.
* **C'est toujours du trafic synthétique.** Les phases rejouent les hypothèses
  du générateur avec une structure temporelle. Elles montrent que le
  détecteur se comporte correctement face à une attaque évolutive et relâche
  ensuite la pression ; elles ne remplacent pas une mesure sur trafic réel.

### Source de ces chiffres

| Artefact | Contenu |
| --- | --- |
| `results/phases.json` | métriques par minute, par phase et globales, enregistrement de calibration, population, registre de réhabilitation |
| `results/phases_latency.json` | latence de décision mesurée par minute |
| `results/benchmark_phases.png` | la figure ci-dessus |
| `docs/PRESENTATION.md` | plan de présentation en 5 phases (FR + EN) avec la FAQ anticipée |

Reproductibilité : deux runs avec la même graine produisent un
`results/phases.json` octet pour octet identique, une graine différente produit
un fichier différent — vérifié par `tests/test_phases.py`.

La discipline de calibration est préservée dans la simulation : les seuils sont
dérivés **uniquement** de la fenêtre humaine P1 (474 sessions d'entraînement /
237 de validation / 79 mises de côté), donc aucune statistique d'attaquant ne
peut fuiter dans les coupes.

Plan de présentation complet avec la FAQ anticipée :
**[docs/PRESENTATION.md](docs/PRESENTATION.md)**.

---

## Reproductibilité

```bash
D:\AI-Tools\Python\python.exe -m swarm_defense.benchmark --sessions 120000 --seed 20261203 --out results
```

Run canonique utilisé pour tous les chiffres de ce README : **04/12/2026 03:48:35 –
03:49:04** (heure locale de Paris), exécuté depuis la racine du dépôt sur cette
machine (Windows 10 10.0.26200, Python 3.11.9, numpy 2.2.6, matplotlib 3.10.8).

* Deux runs avec la même graine produisent un `results.json` **octet pour octet
  identique**.
* Une graine différente produit un jeu de résultats différent.
* La suite de tests vérifie les deux propriétés
  (`tests/test_reproducibility.py`).
* Les trois runs canoniques du 04/12/2026 03:48–03:49 ont produit le même
  `results.json` (SHA256
  `91c100d4027a66102b500175a4a365594341c2d99149c783951b93ffb8afeec2`) ;
  `results/timings.json` contient la **médiane** de leurs mesures de temps, la
  plage min–max de chaque métrique étant dans son bloc `canonical_provenance`.
* La simulation multi-phases a été jouée deux fois le 04/12/2026 03:50 avec la
  même graine et a produit le même `results/phases.json` (SHA256
  `b9c7ab571851b57c7b767bc1405271d9864d75fab2effc4dbcbdf773e3f2e685`) ;
  `results/phases_latency.json` contient la médiane des deux runs.

Artefacts écrits dans `--out` :

| Fichier | Contenu |
| --- | --- |
| `results.json` | configuration, seuils, toutes les métriques, environnement |
| `timings.json` | temps d'exécution et latence de décision mesurée |
| `benchmark_results.png` | distribution des niveaux, scores par famille, friction, latence |
| `roc.png` | courbe ROC avec le point de fonctionnement |

---

## Installation

```bash
python -m pip install -r requirements.txt   # numpy, matplotlib
python -m pip install -e .                  # optionnel, pour le script console
python -m pytest -q                         # 33 tests
```

Python 3.10 ou plus récent. Seules `numpy` et `matplotlib` sont nécessaires à
l'exécution.

## Utilisation en bibliothèque

```python
from swarm_defense import (
    BenchmarkConfig, DetectionConfig, TierConfig, TrafficConfig,
    extract_features, generate_traffic, make_splits, ResponseEngine, Tier,
)

dataset = generate_traffic(TrafficConfig(), 20_000, seed=20261203)
detection = DetectionConfig()
splits = make_splits(dataset, detection, seed=20261203)
table = extract_features(dataset, detection)

engine = ResponseEngine(detection, TierConfig())
engine.fit(table, splits == 0)                     # split humain d'entraînement
scores = engine.score(table)
engine.calibrate(scores, splits == 1)              # split humain de validation
decision = engine.decide(scores, table)

print(decision.tier[:10])                          # 0..3
print(engine.thresholds.as_dict())                 # les seuils calibrés
```

---

## Contenu du simulateur

| Population | Part des sessions | Rôle |
| --- | --- | --- |
| `human_normal` | 48,8 % | navigation de référence |
| `human_fast` | 6,2 % | frappe rapide, temps de réflexion court |
| `human_slow` | 3,1 % | profils d'accessibilité, longues pauses |
| `human_short` | 2,1 % | visites d'une seule page |
| `human_long` | 0,8 % | sessions très longues |
| `human_bulk` | 1,1 % | téléchargements de gros fichiers |
| `human_nat` | 2,1 % | congestion derrière une sortie NAT partagée |
| `ai_disguised` | 18,7 % | scraper à marginale temporelle humaine |
| `ai_hardened_swarm` | 10,6 % | imitation navigateur avec gabarit temporel partagé |
| `ai_hardened_scatter` | 6,5 % | imitation navigateur à gabarit aléatoire |

---

## Limites — ce que ces chiffres ne prouvent pas

L'honnêteté est une fonctionnalité de ce projet, les frontières sont donc
explicites.

1. **Le trafic est synthétique.** Le simulateur encode des hypothèses
   raisonnables sur les navigateurs, les scrapers et les essaims. Ce n'est pas
   une capture de réseau réel. Du trafic réel produira d'autres distributions
   et donc d'autres seuils.
2. **L'IA durcie dispersée est un échec assumé.** 0,40 % des sessions
   `ai_hardened_scatter` sont mises en quarantaine. Un décorateur qui randomise
   le gabarit temporel par session détruit la signature de groupe, et la couche
   de coordination ne peut pas la reconstruire. Le système y rétrograde en
   T1/T2. Annoncer 61,64 % comme taux global « IA durcie » masquerait cela :
   les chiffres par variante sont dans `results.json`.
3. **La sortie NAT humaine est le cas bénin le plus difficile.** 0,08 % des
   sessions NAT sont en quarantaine et 19,66 % reçoivent au moins de la
   micro-friction, car une sortie congestionnée est légitimement dense. En
   production, ce détecteur doit être associé à une liste de réputation de
   sorties gérée par l'opérateur.
4. **Une session, un verdict.** Le moteur note les sessions indépendamment : pas
   de gestion de cas transversale, pas de workflow analyste, pas de voie de
   recours. C'est une couche de signaux, pas un SOC.
5. **Les seuils ne sont pas des seuils de production.** Ils sont calibrés sur le
   trafic humain de ce simulateur. Un recalibrage sur votre propre trafic est
   obligatoire avant tout déploiement — et c'est précisément la discipline de
   calibration décrite plus haut qui rend ce recalibrage possible.
6. **La friction est modélisée, pas mesurée sur de vrais utilisateurs.** La
   pénalité T1 de 3 ms simule un défi preuve de travail. Son coût visible par
   l'utilisateur reste à valider sur des appareils réels.

---

## Méthode

* **Périmètre** — versant opérateur/périphérie du problème des floods, défense
  uniquement. Aucun outil offensif, aucune génération de charge utile, aucun
  code d'exploitation.
* **Référence** — le simulateur est déterministe et paramétré par graine ; la
  implémentation de référence `swarm_defense/reference.py` recalcule chaque
  score avec des boucles scalaires et est assertée identique au moteur
  vectorisé à 1e-9 près.
* **Audit** — le risque principal n'est pas de rater un attaquant, c'est de
  nuire à un client payant. Chaque décision de conception favorise le budget
  de faux positifs.
* **Tests** — 33 tests : qualité de détection, cas limites, monotonie des
  seuils, équivalence vectorisé/référence, budget de latence, reproductibilité,
  hygiène des splits, simulation multi-phases (composition des phases, zéro
  faux positif sur les humains, dissipation de la réhabilitation, cohérence des
  codes de raison, détection caméléon par la couche graphe, reproductibilité
  avec graine).
* **Qualification pratique** — le benchmark est la qualification : le
  détecteur est exercé sur 120 000 sessions, y compris les cas bénins qui
  cassent les détecteurs naïfs.
* **Usage progressif** — T0 → T1 → T2 → T3 est l'échelle de déploiement ; chaque
  niveau est observable avant l'activation du suivant.
* **Preuves** — chaque figure de ce README est reproductible par la commande
  ci-dessus et conservée dans `results.json`.

---

## Appel à collaboration

C'est une plateforme de recherche ouverte : elle est meilleure avec plus de
regards. Les domaines où une aide est réellement utile :

* **Corpus de trafic réel.** La plus grande faiblesse est le générateur
  synthétique. Une capture assainie et consentie de trafic navigateur réel (ou
  un jeu de données public anonymisé comme MAWI ou les traces UNSW/NCTU)
  remplacerait les hypothèses par des mesures. Les contributeurs disposant
  d'un réseau opérateur peuvent partager des distributions de features
  agrégées plutôt que des flux bruts.
* **Revue contradictoire de la couche de coordination.** Les familles C1/C2
  sont la contribution centrale. Quelqu'un qui fabrique des leurres au
  quotidien devrait essayer de les défaire : gigue aléatoire, cohortes
  décalées, temps de réflexion humain imité, sortie distribuée.
* **Un benchmark d'évasion.** Un tiers qui fait tourner le simulateur contre
  ses propres techniques d'évasion et publie le taux de manque donnerait au
  projet un contrôle d'honnêteté externe.
* **Des déploiements réels.** Un FAI ou un CDN acceptant de faire tourner le
  détecteur en mode ombre pendant un mois produirait ce que ce projet ne peut
  pas générer : des faux positifs mesurés sur de vrais clients.
* **Modèles de trafic alternatifs.** Mobilité, diversité des empreintes TLS,
  comportement HTTP/3 et migration QUIC sont sous-modélisés ici.

Contributions, retours contradictoires et résultats négatifs sont tous
bienvenus. Les résultats négatifs surtout : ce que ce projet peut publier de
plus utile, c'est un manque bien mesuré.

Participez à la discussion publique sur la validation au-delà du trafic
synthétique : [Revue communautaire](https://github.com/JirA44/isp-ai-swarm-defense/issues/1).
N'utilisez que des données synthétiques ou publiques ; ne publiez aucun journal
client ni autre donnée de trafic sensible.

---

## Licence

MIT — voir [LICENSE](LICENSE).

## Organisation du dépôt

```
swarm_defense/
  config.py     configuration, familles de signaux, paramètres de calibration
  traffic.py    simulateur déterministe (humains, cas limites, attaquants)
  features.py   extraction de features, graphe de coordination, empreintes
  engine.py     normalisation, calibration, réponse graduelle, niveaux
  metrics.py    faux positifs, taux de détection, friction, ROC
  phases.py     simulation multi-phases (test de stress sur 60 minutes)
  plotting.py   figures benchmark, ROC et multi-phases
  reference.py  implémentation de référence scalaire utilisée par les tests
  splits.py     affectation des splits entraînement / validation / test
  cli.py        point d'entrée en ligne de commande
tests/          33 tests
docs/           figures utilisées par ce README, PRESENTATION.md
```
