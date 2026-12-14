# Swarm Defense

**DÃ©tection de qualitÃ© opÃ©rateur des floods rÃ©seau pilotÃ©s par l'IA, mesurÃ©e â€” pas affirmÃ©e.**

Swarm Defense est une plateforme de recherche reproductible pour le versant
dÃ©fensif du problÃ¨me des floods IA. Elle simule du trafic en pÃ©riphÃ©rie, extrait
des preuves multi-signaux (comportement intra-session, coordination
inter-sessions, impossibilitÃ©s transport), applique une rÃ©ponse graduelle Ã 
quatre niveaux et mesure faux positifs, taux de dÃ©tection et latence de dÃ©cision
sur une population humaine mise de cÃ´tÃ©.

Elle rÃ©pond Ã  une question honnÃªtement : **qu'est-ce qu'un opÃ©rateur peut
rÃ©ellement dÃ©tecter en pÃ©riphÃ©rie sans nuire aux utilisateurs lÃ©gitimes ?**

![RÃ©sultat du benchmark](docs/benchmark_results.png)

> Ã€ lire d'abord : tous les chiffres ci-dessous proviennent d'une seule commande
> reproductible, exÃ©cutÃ©e sur cette machine avec la graine 20261203 (run canonique
> du 04/12/2026, voir [ReproductibilitÃ©](#reproductibilitÃ©)). Le simulateur est
> synthÃ©tique, ce sont donc des *mesures sur du trafic synthÃ©tique*, pas des
> affirmations sur des rÃ©seaux de production. La section Â« Limites Â» prÃ©cise
> exactement ce que ces chiffres prouvent et ce qu'ils ne prouvent pas.

---

## RÃ©sultats principaux

Commande : `python -m swarm_defense.benchmark --sessions 120000 --seed 20261203 --out results`

Run canonique : **04/12/2026 03:48:35 â€“ 03:49:04** (heure locale de Paris), mesurÃ©
sur cette machine (Windows 10 10.0.26200, Python 3.11.9, numpy 2.2.6). Les
mÃ©triques de qualitÃ© sont identiques pour les trois runs rÃ©alisÃ©s avec cette
graine (`results.json` SHA256
`91c100d4027a66102b500175a4a365594341c2d99149c783951b93ffb8afeec2`) ; les temps
ci-dessous sont la **mÃ©diane** de ces trois runs, la plage minâ€“max observÃ©e Ã©tant
donnÃ©e dans la colonne Â« DÃ©tail Â».

| MÃ©trique | Valeur | DÃ©tail |
| --- | --- | --- |
| Sessions / requÃªtes simulÃ©es | 120 000 / 7 386 472 | 77 065 humains, 22 417 IA dÃ©guisÃ©es, 20 518 IA durcies |
| Faux positifs en T3 (quarantaine) | **0,004325 %** | 1 session humaine sur 23 119 dans le split de test |
| Faux positifs en T2 (limitation de dÃ©bit) | 0,0735 % | 17 sessions humaines sur 23 119 |
| Taux de dÃ©tection T3, IA dÃ©guisÃ©es | **100,00 %** | 22 417 / 22 417 sessions en quarantaine |
| Taux de dÃ©tection T3, IA durcies | 61,64 % | 12 647 / 20 518 sessions ; 98,77 % des essaims synchronisÃ©s, 0,40 % des versions dispersÃ©es |
| Taux de dÃ©tection T3, toutes attaques | 81,67 % | 35 064 / 42 935 sessions offensives |
| Taux de mitigation T1+, IA dÃ©guisÃ©es | 100,00 % | chaque session ralentie ou isolÃ©e |
| Aire sous la courbe ROC | 0,9533 | point de fonctionnement Ã  FPR 0,0043 % |
| Latence de dÃ©cision, moyenne par session | 0,0433 ms | mesurÃ©e, lots de 32 ; mÃ©diane de 3 runs (plage 0,0239 â€“ 0,0480 ms) |
| Latence de dÃ©cision, p99 par session | 0,2712 ms | budget imparti : 5 ms ; mÃ©diane de 3 runs (plage 0,0653 â€“ 0,3087 ms) |
| Friction sur le trafic humain | 0,0957 ms par requÃªte | 0,89 % des sessions humaines du split de test touchÃ©es, 22 requÃªtes dÃ©viÃ©es au total |
| Temps mural du run complet | 26,6 s | gÃ©nÃ©ration, features, scoring, mÃ©triques et figures ; mÃ©diane de 3 runs (plage 23,1 â€“ 32,6 s) |

![Courbe ROC](docs/roc.png)

---

## Pourquoi une rÃ©ponse graduelle

Une dÃ©cision binaire bloquer / ne pas bloquer est inutilisable sur une vraie
pÃ©riphÃ©rie : un faux positif sur un client payant est un ticket de support, et
un flood non dÃ©tectÃ© est un incident. Swarm Defense ne bloque donc jamais sur un
seul signal.

| Niveau | Action | DÃ©clenchement |
| --- | --- | --- |
| **T0** | passage libre, rien n'est enregistrÃ© | aucune famille au-dessus de son seuil |
| **T1** | micro-friction (preuve de travail simulÃ©e, +3 ms par requÃªte) | une famille au-dessus de son seuil |
| **T2** | limitation de dÃ©bit (60 requÃªtes/minute modÃ©lisÃ©es) | deux familles au-dessus de leurs seuils |
| **T3** | quarantaine : requÃªtes dÃ©viÃ©es vers un pot de miel | **deux familles indÃ©pendantes au-dessus de leurs seuils, dont au moins une famille de preuve** |

Les familles de preuve sont :

* **C1 â€” densitÃ© et synchronisation de la cohorte** : densitÃ© de cohorte,
  proportion de gaps infÃ©rieurs Ã  cinq secondes, rÃ©gularitÃ© de la cadence.
* **C2 â€” accord d'empreinte temporelle** : corrÃ©lation moyenne des trois
  correspondances de profil temporel les plus fortes au sein de la cohorte. Les
  profils sont comparÃ©s aprÃ¨s retrait de leur forme commune, afin qu'une
  habitude de navigation partagÃ©e ne ressemble pas Ã  un script partagÃ©.
* **D â€” impossibilitÃ© transport** : rÃ¨gles absolues qu'un navigateur ne peut
  pas enfreindre (pas d'`Accept-Language`, pas de cookie, ou la moitiÃ© des
  inter-arrivÃ©es alignÃ©s sur une grille de dix millisecondes). D ne se dÃ©clenche
  jamais sur une queue statistique de la population humaine, car une queue
  statistique sanctionnerait le bruit naturel de la mesure.

Une session humaine ne peut donc Ãªtre mise en quarantaine que si deux lignes de
preuve *indÃ©pendantes* concordent, dont une preuve de groupe ou
d'impossibilitÃ©.

---

## Les cinq familles de signaux

| Famille | Question Ã  laquelle elle rÃ©pond | Exemples |
| --- | --- | --- |
| **A** | la session ressemble-t-elle Ã  un scraper ? | ratio d'assets, taux d'erreurs, requÃªtes par page, fan-out de pages, taux de navigation arriÃ¨re |
| **B** | le rythme est-il-machine ? | entropie des inter-arrivÃ©es, coefficient de variation, autocorrÃ©lation de rang 1 |
| **C1** | la session fait-elle partie d'un groupe synchronisÃ© ? | densitÃ© de cohorte, ratio de gaps serrÃ©s, rÃ©gularitÃ© de cadence |
| **C2** | la session partage-t-elle une empreinte temporelle ? | corrÃ©lation de profil temporel dans la cohorte |
| **D** | le transport enfreint-il une rÃ¨gle navigateur ? | `Accept-Language` absent, cookie absent, grille temporelle |

Chaque score de famille est bornÃ© entre 0 et 1. Les statistiques de
normalisation (mÃ©diane et Ã©chelle robuste) sont estimÃ©es **sur le trafic humain
d'entraÃ®nement uniquement**.

---

## Discipline de calibration (ce qui rend les chiffres crÃ©dibles)

* **Split d'entraÃ®nement (40 % du trafic humain)** â€” estimation des statistiques
  de normalisation.
* **Split de validation (30 % du trafic humain)** â€” dÃ©rivation de tous les
  seuils : 99,5e percentile de chaque score de famille, seuils T1 et T2, seuils
  de preuve.
* **Split de test (30 % du trafic humain, jamais touchÃ©)** â€” mesure des faux
  positifs. Tous les FPR de ce README proviennent de ce split.
* **Le trafic offensif n'est jamais utilisÃ© pour l'ajustement ni pour la
  calibration.** Il n'apparaÃ®t que dans le split de test : aucune statistique
  d'attaquant ne peut fuiter dans un seuil.

Garde-fous supplÃ©mentaires :

* **PondÃ©ration de fiabilitÃ© des preuves** â€” une mesure based on un compte est
  pondÃ©rÃ©e par `n / (n + 60)`, si bien qu'une session de quatre requÃªtes ne
  peut jamais atteindre la confiance d'une session de quatre cents requÃªtes.
* **NeutralitÃ© des transferts volumineux** â€” un gros tÃ©lÃ©chargement a peu
  d'assets par nature : les termes ratio d'assets et fan-out sont neutralisÃ©s
  pour les sessions de transfert.
* **NeutralitÃ© des sessions courtes** â€” sous cinq requÃªtes, aucune famille ne
  peut Ãªtre levÃ©e.

---

## Simulation multi-phases (test de stress sur 60 minutes)

Le benchmark ci-dessus rÃ©pond Ã  Â« est-ce que Ã§a dÃ©tecte ? Â». La simulation
multi-phases rÃ©pond Ã  la question plus dure : **est-ce que Ã§a dÃ©tecte une
attaque Ã©volutive sans nuire au trafic lÃ©gitime, et est-ce que Ã§a lÃ¢che quand
l'attaque s'arrÃªte ?**

```bash
python -m swarm_defense.phases --minutes 60 --seed 20261203 --out results
```

Run multi-phases canonique : **04/12/2026 03:50:41** et **03:50:47** (heure locale
de Paris), mesurÃ©s sur cette machine avec la mÃªme graine. Les deux runs produisent
le mÃªme `results/phases.json` (SHA256
`b9c7ab571851b57c7b767bc1405271d9864d75fab2effc4dbcbdf773e3f2e685`) ; les latences
ci-dessous sont la mÃ©diane des deux runs.

![Simulation multi-phases](docs/benchmark_phases.png)

*Panneau de gauche* : courbes par minute sur un flux de timestamps continu de
60 minutes (fluiditÃ© humaine, T1+ et T3 des attaquants) avec les bandes de
phases. *Panneau de droite* : rÃ©partition des niveaux T0â€“T3 par phase,
humains contre attaquants.

### Les quatre phases

| Phase | FenÃªtre | Ce qui se passe | Trafic |
| --- | --- | --- | --- |
| **P1 â€” rÃ©fÃ©rence** | minutes 0â€“14 | fenÃªtre de calibration, humains seuls | 790 sessions humaines |
| **P2 â€” assaut agressif** | minutes 15â€“29 | scrapers, saturation, tentatives d'injection, montÃ©e progressive | 814 humains + 1 110 IA agressives |
| **P3 â€” essaim camÃ©lÃ©on** | minutes 30â€“44 | IA imitant un navigateur : assets complets, peu d'erreurs, en-tÃªtes navigateur, pauses naturelles â€” mais essaim coordonnÃ© | 818 humains + 600 IA camÃ©lÃ©ons |
| **P4 â€” rÃ©habilitation** | minutes 45â€“59 | plus aucun attaquant, le registre de mitigation dÃ©croÃ®t | 818 humains |

### RÃ©sultats mesurÃ©s

| Phase | FluiditÃ© humaine (T0/T1) | Humains en quarantaine (T3) | IA agressive en T3 | IA camÃ©lÃ©on en T3 | IA en T1+ | T3 portÃ©s par le graphe | Latence de dÃ©cision moyenne |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P1 rÃ©fÃ©rence | 99,62 % | **0** | â€“ | â€“ | â€“ | â€“ | 0,0453 ms |
| P2 assaut agressif | 100,00 % | **0** | **100,00 %** | â€“ | 100,00 % | 0,00 % | 0,0319 ms |
| P3 essaim camÃ©lÃ©on | 100,00 % | **0** | â€“ | **99,83 %** | 100,00 % | **100,00 %** | 0,0380 ms |
| P4 rÃ©habilitation | 100,00 % | **0** | â€“ | â€“ | â€“ | â€“ | 0,0319 ms |
| **Heure complÃ¨te** | **99,91 %** | **0** | **100,00 %** | **99,83 %** | 100,00 % | 35,05 % | 0,0358 ms |

Totaux : 4 950 sessions et 309 180 requÃªtes sur une timeline continue, dont
3 240 humaines, 1 110 IA agressives et 600 IA camÃ©lÃ©ons.

**Ce que disent les chiffres**

* **Qui dÃ©tecte quoi.** P2 est captÃ© par les seules familles intra-session et
  transport (100 % `intra_session`) : le graphe de coordination n'est pas
  nÃ©cessaire. P3 est captÃ© par le seul graphe (100 % `consensus` = C1 + C2) :
  sans la couche de coordination, aucune de ces 600 sessions n'aurait Ã©tÃ©
  isolÃ©e.
* **ZÃ©ro dommage collatÃ©ral.** Pas une seule session humaine en quarantaine sur
  toute l'heure (0 sur 3 240 sessions humaines, 0 requÃªte dÃ©viÃ©e, 3 sessions
  humaines en T2 uniquement).
* **La dÃ©tection camÃ©lÃ©on est partielle.** 599 quarantaines sur 600 =
  99,83 %. Le ratÃ© unique est rapportÃ©, pas cachÃ©.
* **RÃ©habilitation automatique.** La derniÃ¨re cellule d'attaque est libÃ©rÃ©e Ã 
  la minute 47 (trois minutes aprÃ¨s la derniÃ¨re preuve) ; Ã  partir de la
  minute 47, aucune cellule d'attaque n'est active et la fluiditÃ© humaine
  reste Ã  100,00 % sur tout le reste de P4.
* **CoÃ»t.** Latence de dÃ©cision 0,0358 ms par session (p50 0,0265 ms,
  p95 0,0704 ms, p99 0,1937 ms), friction humaine 0,0993 ms par requÃªte â€” mesurÃ©
  sur cette machine, graine 20261203, runs multi-phases du 04/12/2026 03:50:41 et
  03:50:47.

### Ce que cette simulation ne prouve pas

* **Les seuils sont figÃ©s aprÃ¨s P1.** Ils sont calibrÃ©s une fois sur la fenÃªtre
  humaine de 15 minutes puis appliquÃ©s inchangÃ©s aux phases d'attaque. C'est
  prÃ©cisÃ©ment l'intÃ©rÃªt du test â€” les coupes se gÃ©nÃ©ralisent Ã  des conditions
  d'attaque au lieu d'Ãªtre rÃ©ajustÃ©es phase par phase â€” mais cela signifie
  aussi que la simulation n'exerce pas le besoin de production d'une fenÃªtre
  de recalibrage glissante.
* **Â« ZÃ©ro humain bloquÃ© Â» dÃ©pend de la densitÃ©.** 54 sessions humaines par
  minute sur 15 minutes donnent 711 sessions de calibration (474 d'entraÃ®nement +
  237 de validation), soit environ 0,79 session de calibration par seconde, et
  790 sessions humaines sur toute la fenÃªtre P1 (environ 0,88 session par
  seconde). C'est la densitÃ© Ã  laquelle les quantiles Ã  99,5 % ont Ã©tÃ©
  calibrÃ©s ; une pÃ©riphÃ©rie plus chargÃ©e demanderait une fenÃªtre de calibration
  plus longue ou plus large, et le FPR ne resterait pas nul par construction.
* **C'est toujours du trafic synthÃ©tique.** Les phases rejouent les hypothÃ¨ses
  du gÃ©nÃ©rateur avec une structure temporelle. Elles montrent que le
  dÃ©tecteur se comporte correctement face Ã  une attaque Ã©volutive et relÃ¢che
  ensuite la pression ; elles ne remplacent pas une mesure sur trafic rÃ©el.

### Source de ces chiffres

| Artefact | Contenu |
| --- | --- |
| `results/phases.json` | mÃ©triques par minute, par phase et globales, enregistrement de calibration, population, registre de rÃ©habilitation |
| `results/phases_latency.json` | latence de dÃ©cision mesurÃ©e par minute |
| `results/benchmark_phases.png` | la figure ci-dessus |
| `docs/PRESENTATION.md` | plan de prÃ©sentation en 5 phases (FR + EN) avec la FAQ anticipÃ©e |

ReproductibilitÃ© : deux runs avec la mÃªme graine produisent un
`results/phases.json` octet pour octet identique, une graine diffÃ©rente produit
un fichier diffÃ©rent â€” vÃ©rifiÃ© par `tests/test_phases.py`.

La discipline de calibration est prÃ©servÃ©e dans la simulation : les seuils sont
dÃ©rivÃ©s **uniquement** de la fenÃªtre humaine P1 (474 sessions d'entraÃ®nement /
237 de validation / 79 mises de cÃ´tÃ©), donc aucune statistique d'attaquant ne
peut fuiter dans les coupes.

Plan de prÃ©sentation complet avec la FAQ anticipÃ©e :
**[docs/PRESENTATION.md](docs/PRESENTATION.md)**.

---

## ReproductibilitÃ©

```bash
python -m swarm_defense.benchmark --sessions 120000 --seed 20261203 --out results
```

Run canonique utilisÃ© pour tous les chiffres de ce README : **04/12/2026 03:48:35 â€“
03:49:04** (heure locale de Paris), exÃ©cutÃ© depuis la racine du dÃ©pÃ´t sur cette
machine (Windows 10 10.0.26200, Python 3.11.9, numpy 2.2.6, matplotlib 3.10.8).

* Deux runs avec la mÃªme graine produisent un `results.json` **octet pour octet
  identique**.
* Une graine diffÃ©rente produit un jeu de rÃ©sultats diffÃ©rent.
* La suite de tests vÃ©rifie les deux propriÃ©tÃ©s
  (`tests/test_reproducibility.py`).
* Les trois runs canoniques du 04/12/2026 03:48â€“03:49 ont produit le mÃªme
  `results.json` (SHA256
  `91c100d4027a66102b500175a4a365594341c2d99149c783951b93ffb8afeec2`) ;
  `results/timings.json` contient la **mÃ©diane** de leurs mesures de temps, la
  plage minâ€“max de chaque mÃ©trique Ã©tant dans son bloc `canonical_provenance`.
* La simulation multi-phases a Ã©tÃ© jouÃ©e deux fois le 04/12/2026 03:50 avec la
  mÃªme graine et a produit le mÃªme `results/phases.json` (SHA256
  `b9c7ab571851b57c7b767bc1405271d9864d75fab2effc4dbcbdf773e3f2e685`) ;
  `results/phases_latency.json` contient la mÃ©diane des deux runs.

Artefacts Ã©crits dans `--out` :

| Fichier | Contenu |
| --- | --- |
| `results.json` | configuration, seuils, toutes les mÃ©triques, environnement |
| `timings.json` | temps d'exÃ©cution et latence de dÃ©cision mesurÃ©e |
| `benchmark_results.png` | distribution des niveaux, scores par famille, friction, latence |
| `roc.png` | courbe ROC avec le point de fonctionnement |

---

## Installation

Multiplateforme (Linux, macOS, Windows) — nécessite Python 3.10+, uniquement numpy et matplotlib (aucune dépendance spécifique au système). La CI exécute toute la suite de tests sur les trois plateformes.

```bash
python -m pip install -r requirements.txt   # numpy, matplotlib
python -m pip install -e .                  # optionnel, pour le script console
python -m pytest -q                         # 33 tests
```

Python 3.10 ou plus rÃ©cent. Seules `numpy` et `matplotlib` sont nÃ©cessaires Ã 
l'exÃ©cution.

## Utilisation en bibliothÃ¨que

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
engine.fit(table, splits == 0)                     # split humain d'entraÃ®nement
scores = engine.score(table)
engine.calibrate(scores, splits == 1)              # split humain de validation
decision = engine.decide(scores, table)

print(decision.tier[:10])                          # 0..3
print(engine.thresholds.as_dict())                 # les seuils calibrÃ©s
```

---

## Contenu du simulateur

| Population | Part des sessions | RÃ´le |
| --- | --- | --- |
| `human_normal` | 48,8 % | navigation de rÃ©fÃ©rence |
| `human_fast` | 6,2 % | frappe rapide, temps de rÃ©flexion court |
| `human_slow` | 3,1 % | profils d'accessibilitÃ©, longues pauses |
| `human_short` | 2,1 % | visites d'une seule page |
| `human_long` | 0,8 % | sessions trÃ¨s longues |
| `human_bulk` | 1,1 % | tÃ©lÃ©chargements de gros fichiers |
| `human_nat` | 2,1 % | congestion derriÃ¨re une sortie NAT partagÃ©e |
| `ai_disguised` | 18,7 % | scraper Ã  marginale temporelle humaine |
| `ai_hardened_swarm` | 10,6 % | imitation navigateur avec gabarit temporel partagÃ© |
| `ai_hardened_scatter` | 6,5 % | imitation navigateur Ã  gabarit alÃ©atoire |

---

## Limites â€” ce que ces chiffres ne prouvent pas

L'honnÃªtetÃ© est une fonctionnalitÃ© de ce projet, les frontiÃ¨res sont donc
explicites.

1. **Le trafic est synthÃ©tique.** Le simulateur encode des hypothÃ¨ses
   raisonnables sur les navigateurs, les scrapers et les essaims. Ce n'est pas
   une capture de rÃ©seau rÃ©el. Du trafic rÃ©el produira d'autres distributions
   et donc d'autres seuils.
2. **L'IA durcie dispersÃ©e est un Ã©chec assumÃ©.** 0,40 % des sessions
   `ai_hardened_scatter` sont mises en quarantaine. Un dÃ©corateur qui randomise
   le gabarit temporel par session dÃ©truit la signature de groupe, et la couche
   de coordination ne peut pas la reconstruire. Le systÃ¨me y rÃ©trograde en
   T1/T2. Annoncer 61,64 % comme taux global Â« IA durcie Â» masquerait cela :
   les chiffres par variante sont dans `results.json`.
3. **La sortie NAT humaine est le cas bÃ©nin le plus difficile.** 0,08 % des
   sessions NAT sont en quarantaine et 19,66 % reÃ§oivent au moins de la
   micro-friction, car une sortie congestionnÃ©e est lÃ©gitimement dense. En
   production, ce dÃ©tecteur doit Ãªtre associÃ© Ã  une liste de rÃ©putation de
   sorties gÃ©rÃ©e par l'opÃ©rateur.
4. **Une session, un verdict.** Le moteur note les sessions indÃ©pendamment : pas
   de gestion de cas transversale, pas de workflow analyste, pas de voie de
   recours. C'est une couche de signaux, pas un SOC.
5. **Les seuils ne sont pas des seuils de production.** Ils sont calibrÃ©s sur le
   trafic humain de ce simulateur. Un recalibrage sur votre propre trafic est
   obligatoire avant tout dÃ©ploiement â€” et c'est prÃ©cisÃ©ment la discipline de
   calibration dÃ©crite plus haut qui rend ce recalibrage possible.
6. **La friction est modÃ©lisÃ©e, pas mesurÃ©e sur de vrais utilisateurs.** La
   pÃ©nalitÃ© T1 de 3 ms simule un dÃ©fi preuve de travail. Son coÃ»t visible par
   l'utilisateur reste Ã  valider sur des appareils rÃ©els.

---

## MÃ©thode

* **PÃ©rimÃ¨tre** â€” versant opÃ©rateur/pÃ©riphÃ©rie du problÃ¨me des floods, dÃ©fense
  uniquement. Aucun outil offensif, aucune gÃ©nÃ©ration de charge utile, aucun
  code d'exploitation.
* **RÃ©fÃ©rence** â€” le simulateur est dÃ©terministe et paramÃ©trÃ© par graine ; la
  implÃ©mentation de rÃ©fÃ©rence `swarm_defense/reference.py` recalcule chaque
  score avec des boucles scalaires et est assertÃ©e identique au moteur
  vectorisÃ© Ã  1e-9 prÃ¨s.
* **Audit** â€” le risque principal n'est pas de rater un attaquant, c'est de
  nuire Ã  un client payant. Chaque dÃ©cision de conception favorise le budget
  de faux positifs.
* **Tests** â€” 33 tests : qualitÃ© de dÃ©tection, cas limites, monotonie des
  seuils, Ã©quivalence vectorisÃ©/rÃ©fÃ©rence, budget de latence, reproductibilitÃ©,
  hygiÃ¨ne des splits, simulation multi-phases (composition des phases, zÃ©ro
  faux positif sur les humains, dissipation de la rÃ©habilitation, cohÃ©rence des
  codes de raison, dÃ©tection camÃ©lÃ©on par la couche graphe, reproductibilitÃ©
  avec graine).
* **Qualification pratique** â€” le benchmark est la qualification : le
  dÃ©tecteur est exercÃ© sur 120 000 sessions, y compris les cas bÃ©nins qui
  cassent les dÃ©tecteurs naÃ¯fs.
* **Usage progressif** â€” T0 â†’ T1 â†’ T2 â†’ T3 est l'Ã©chelle de dÃ©ploiement ; chaque
  niveau est observable avant l'activation du suivant.
* **Preuves** â€” chaque figure de ce README est reproductible par la commande
  ci-dessus et conservÃ©e dans `results.json`.

---

## Appel Ã  collaboration

C'est une plateforme de recherche ouverte : elle est meilleure avec plus de
regards. Les domaines oÃ¹ une aide est rÃ©ellement utile :

* **Corpus de trafic rÃ©el.** La plus grande faiblesse est le gÃ©nÃ©rateur
  synthÃ©tique. Une capture assainie et consentie de trafic navigateur rÃ©el (ou
  un jeu de donnÃ©es public anonymisÃ© comme MAWI ou les traces UNSW/NCTU)
  remplacerait les hypothÃ¨ses par des mesures. Les contributeurs disposant
  d'un rÃ©seau opÃ©rateur peuvent partager des distributions de features
  agrÃ©gÃ©es plutÃ´t que des flux bruts.
* **Revue contradictoire de la couche de coordination.** Les familles C1/C2
  sont la contribution centrale. Quelqu'un qui fabrique des leurres au
  quotidien devrait essayer de les dÃ©faire : gigue alÃ©atoire, cohortes
  dÃ©calÃ©es, temps de rÃ©flexion humain imitÃ©, sortie distribuÃ©e.
* **Un benchmark d'Ã©vasion.** Un tiers qui fait tourner le simulateur contre
  ses propres techniques d'Ã©vasion et publie le taux de manque donnerait au
  projet un contrÃ´le d'honnÃªtetÃ© externe.
* **Des dÃ©ploiements rÃ©els.** Un FAI ou un CDN acceptant de faire tourner le
  dÃ©tecteur en mode ombre pendant un mois produirait ce que ce projet ne peut
  pas gÃ©nÃ©rer : des faux positifs mesurÃ©s sur de vrais clients.
* **ModÃ¨les de trafic alternatifs.** MobilitÃ©, diversitÃ© des empreintes TLS,
  comportement HTTP/3 et migration QUIC sont sous-modÃ©lisÃ©s ici.

Contributions, retours contradictoires et rÃ©sultats nÃ©gatifs sont tous
bienvenus. Les rÃ©sultats nÃ©gatifs surtout : ce que ce projet peut publier de
plus utile, c'est un manque bien mesurÃ©.

Participez Ã  la discussion publique sur la validation au-delÃ  du trafic
synthÃ©tique : [Revue communautaire](https://github.com/JirA44/isp-ai-swarm-defense/issues/1).
N'utilisez que des donnÃ©es synthÃ©tiques ou publiques ; ne publiez aucun journal
client ni autre donnÃ©e de trafic sensible.

---

## Licence

MIT â€” voir [LICENSE](LICENSE).

## Organisation du dÃ©pÃ´t

```
swarm_defense/
  config.py     configuration, familles de signaux, paramÃ¨tres de calibration
  traffic.py    simulateur dÃ©terministe (humains, cas limites, attaquants)
  features.py   extraction de features, graphe de coordination, empreintes
  engine.py     normalisation, calibration, rÃ©ponse graduelle, niveaux
  metrics.py    faux positifs, taux de dÃ©tection, friction, ROC
  phases.py     simulation multi-phases (test de stress sur 60 minutes)
  plotting.py   figures benchmark, ROC et multi-phases
  reference.py  implÃ©mentation de rÃ©fÃ©rence scalaire utilisÃ©e par les tests
  splits.py     affectation des splits entraÃ®nement / validation / test
  cli.py        point d'entrÃ©e en ligne de commande
tests/          33 tests
docs/           figures utilisÃ©es par ce README, PRESENTATION.md
```
