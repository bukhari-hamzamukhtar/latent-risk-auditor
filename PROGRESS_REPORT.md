# Progress report: Latent Risk Auditor (PID 52)

What was built and measured, last updated 11 November 2026 against scope document v3.0. Every
number here comes from a script in `src/` and can be regenerated; the commands are in
`README.md`.

## Status against the scope (v3.0)

| objective | status | where |
|---|---|---|
| BO-1 common track format | done for FLUID, pNEUMA, DhaTraX, inD, Delhi NCR and Songdo, and for any CSV of tracks in metres (the app's "tracks you already have") | `tracks.py`, `convert_*.py` |
| BO-1 perception for own footage | built and tested: YOLO + ByteTrack + homography, recorded video or live stream, about 7 frames a second on this laptop's CPU; the homography's position error is measured from held-out marked points (known-answer test passes). An optional South Asian detector (UVH-26 merged with COCO) names 34% of CNG three-wheelers right on Dhaka photos, where COCO names none (section 5c). The real error figure needs the team's footage | `perception.py`, `mark_points.py`, `test_perception.py`, `docs/FILMING_GUIDE.md` |
| BO-2 smoothing, heading limit, footprints, quality gates | done | `kinematics.py`, `analyze_margins.py` |
| BO-3 replay, IDM per type and city, bicycle steering | done; IDM refitted on all six cities; steering enters twice: as the bicycle model's turning limit on every heading, and as a what-if (drifting up to 1 m sideways, only as far as that limit allows). A world model now runs a whole scene again with a change, every road user reacting and steering within the bicycle model's limits (sections 5b, 5c) | `margin.py`, `scene_audit.py`, `fit_idm.py`, `world.py`, `scenario.py` |
| BO-4 margin search, continuous contact, evidence | done | `margin.py`, `run_margins.py` |
| BO-5 ranked report, animated replay, plain-English what-if | done; the report also shows where and when each site came closest to crashes (a sweep of up to 120 what-ifs per encounter, steering included, section 4b), and one command runs the whole audit; the what-if uses a language model when a Groq key is set and an offline rule reader otherwise. A local web app puts it all in one place: a control room that replays recordings as camera feeds with an alert at each near miss, a review page with a what-if lab, the hand review by keyboard, Add footage (videos of any length, a live camera, or tracks) and What if (a whole scene run again with part of its traffic slowed, compared with the same scene unchanged); every site page now opens with "What to look at first", a plain-words action sheet, and the audit flags possible crashes for review (sections 4e, 5b, 5c) | `audit.py`, `scene_audit.py`, `make_report.py`, `make_replay.py`, `whatif.py`, `webapp/` |
| BO-6 baselines vs FLUID labels, comparison on six datasets, known answers, transfer, hand review | done on all six, every recording converted; inD and Songdo are also checked against the conflicts FLUID's authors labelled on them (sections 4c and 4d; in Songdo 66% of those labels turn out to sit on a frozen clock in the source data); near misses compared with police-recorded crashes at the four Aachen junctions (section 5c); hand review sheet ready, a first pass done, the team's review runs in the web app | `compare_fluid.py`, `compare_ind.py`, `analyze_margins.py`, `test_*.py`, `fit_idm.py`, `make_review.py` |
| BO-7 Pakistani junction, 30 to 60 minutes | **needs the team to film** (with permission); the whole pipeline is ready and documented | `docs/FILMING_GUIDE.md` |
| BO-8 paper draft | first full draft; every number generated from the results | `paper/main.tex`, `paper/make_numbers.py` |

## In one paragraph

Six open traffic datasets are converted into one track format: drone video of Chinese
junctions full of mopeds (FLUID), CCTV of Dhaka roads full of rickshaws, CNGs and motorcycles
(DhaTraX), a drone swarm over Athens (pNEUMA), drone video of four German junctions with
cyclists and pedestrians (inD), lane-less mixed traffic on six roads of Delhi and Noida (Delhi
NCR), and two intersections of Songdo, South Korea. On top of them sit
the TTC and PET baselines, checked against FLUID's own labelled conflicts, a Kalman
smoother that turns jittery CCTV points into clean motion, the margin search itself, and a
first fit of the car-following physics per road-user type and per city.

**Where it stands.** The audit has run on every recording of all six datasets: 60 hours
of video at 28 sites, 26,607 near misses. That is 3,338 in FLUID's 305 minutes, 7,451 in fourteen
Athens drone flights (203 minutes), 9,984 in all 35 Dhaka hours, 633 in 9.8 hours at four
Aachen junctions, 4,567 in 5.7 hours on six Delhi roads and 634 in one hour at two Songdo
intersections. On all six datasets the margin agrees with PET on crossings (rank
correlation 0.92 to 0.98), it is far stricter than TTC (most pairs TTC flags cannot be made to
touch by any small change), and 4% of its near misses are flagged by neither standard measure,
87% of those road users who braked just in time. It also agrees with conflicts labelled by other
people: on inD our TTC is within 0.2 s of theirs for 98% of their pairs, and on Songdo, once the
labels that sit on a frozen clock in the source data are set aside, our positions match theirs to
3 cm. Each site gets a
report that opens with one sentence of the kind promised at the title defense ("in 11.9 hours
this site came within half a second of a collision 5,176 times, about 435 an hour"), maps
where on the ground the what-ifs end in crashes, ranks the riskiest 2-second moments, and
draws the worst near misses; `results/index.html` ranks the sites against each other. The
car-following physics is fitted per city and road-user type: pooled constants work about as well
as a city's own where traffic keeps to lanes, but in Delhi the other cities' constants do worse
than no reaction at all for motorcycles and autos, and Delhi's motorcycles follow at a 0.14 s
headway, the closest of any city. A world model now runs a whole scene again with part of its
traffic slowed down, every road user reacting and steering within its turning limit, and compares
the near misses of the two worlds (sections 5b, 5c). At the four Aachen junctions the near misses
were set beside seven years of police-recorded crashes: 20 of 32 crashes fall in the quarter of the
ground with the most near misses, where chance would put 8, though traffic volume alone does
almost as well. New footage can use a detector that knows South Asian three-wheelers, every site
page opens with a plain-words action sheet, and a possible-crash flag picks out boxes that met like
a real collision (one case in 60 hours) for a person to check (section 5c).

## 1. Data

| dataset | where, how | what we have | for |
|---|---|---|---|
| FLUID | Xuancheng, China; drone; 10 fps | 14 recordings, 305 min, 20,860 road users: 9,736 mopeds, 8,865 cars, 1,638 pedestrians, 154 tricycles; 855 labelled conflicts | the baseline, and the first margins |
| DhaTraX | Dhaka; fixed CCTV; 12 fps | 3 roads, about 11 hours each; rickshaws, CNGs, motorcycles, buses, cars | South Asian traffic, the panel's request |
| pNEUMA | Athens; drone swarm; 25 Hz | drone 1, 24 Oct 2018, 08:30 to 11:00: about 4,900 vehicles, a quarter of them motorcycles | motorcycle behaviour |
| inD | Aachen, Germany; drone; 25 Hz | all 33 recordings, 9.8 hours at four junctions: cars, trucks and buses, cyclists and pedestrians, each with its measured size; 165 conflicts labelled by FLUID's authors | a second labelled set, and orderly traffic to set against the rest |
| Delhi NCR MVT | Delhi and Noida, India; drone | 6 mid-block roads, 5.7 hours: cars, two-wheelers, autos, buses, goods vehicles, no lanes | the closest open match to Pakistani traffic |
| Songdo Traffic | Songdo, South Korea; drone swarm | 7 sessions at intersections B and H, 1.0 hour of footage (the sessions have long breaks), 6,283 vehicles; 1,189 conflicts labelled by FLUID's authors | a third labelled set |

No public trajectory dataset from Pakistan was found, so footage from a Pakistani junction
remains our own job. DhaTraX is the closest stand-in: the same vehicle mix, filmed from
the kind of pole camera the Safe City programmes use.

What the data needed:
- **FLUID** is clean but not perfect. Its published velocity runs one to two frames ahead
  of its own positions (0.18 m/s apart on a typical frame), and its positions jump on about
  1.7% of frames (a "true" acceleration above 10 m/s^2, which no road user can produce).
- **DhaTraX** gives only a ground point per box: no heading, speed or size, and the point
  jitters. The converter smooths it, takes heading from the motion (turning no faster than
  the vehicle can, see section 6), gives each class a nominal footprint, and moves the point
  from the bottom of the box to the centre of the vehicle along the camera's line of sight.
  That last step cut impossible overlaps between neighbouring vehicles from **8.5% to 5.2%**
  in the rush hour.
- **pNEUMA** is 98 GB unpacked, so files are read straight out of the zip, projected from
  latitude and longitude to metres, and downsampled to 12.5 Hz.
- **Delhi NCR** samples each vehicle every 0.1 s, but at its own offset from the others, so
  the tracks are put on one shared clock before anything else (read at 30 Hz they looked jumpy).
- **Songdo** has a clock that stops: in two sessions the time column stops advancing about
  1001 s in, and every vehicle after that carries one timestamp on every row. Those vehicles
  cannot be placed in time and are left out (section 4d).

## 2. Kinematic state (BO-2): the smoother

Tested on FLUID tracks damaged the way a CCTV tracker damages them (position jitter, missed
frames), scored against the clean truth, with settings chosen on one half of the tracks and
reported on the other:

| damage | velocity error, smoothed | velocity error, plain differencing |
|---|---|---|
| 0.1 m jitter, no missed frames | 0.43 m/s (median 0.09) | 1.00 m/s |
| 0.3 m jitter, 10% missed | 0.45 m/s (median 0.15) | 3.12 m/s |
| 0.5 m jitter, 20% missed | 0.49 m/s (median 0.22) | 5.36 m/s |

On real data the smoothed Dhaka and Athens tracks are physically plausible: 99% of
accelerations are below 3.7 m/s^2, and only 0.1 to 0.3% exceed 6 m/s^2.

## 3. The baseline (BO-6): TTC and PET, checked against FLUID's own labels

`ssm.py` computes two-dimensional TTC between oriented rectangles, the same measure FLUID
uses. Tested first: on 2,000 random pairs it agrees with brute-force stepping on every
hit-or-miss verdict, and within the 1 ms step on timing.

Against FLUID's 855 labelled conflicts (849 of them are in the published tracks):

| check | result |
|---|---|
| our TTC at their frame vs theirs | median difference 0.09 s, 93% within 0.5 s, rank correlation 0.90 |
| conflict type | the same in 95.7% |
| their conflicts our TTC finds at all (TTC <= 2 s) | **90.2%** |
| their DGT | cannot be reproduced (correlation 0.01): the paper describes it in one paragraph and the code is not published |

So the TTC baseline is the same measure as theirs, and PET (which has a standard
definition) is the second baseline instead of their DGT.

**The finding that matters for Pakistan.** FLUID counts motor vehicles only. Applying its
own rule to every road user turns 855 conflicts into **5,101, and 66% of them involve a
moped or motorcycle**; 11% involve a pedestrian. A car-only safety measure misses two thirds
of the near misses, in the group Pakistan loses the most people from.

## 4. The risk margin (BO-4)

For every close encounter, one road user is replayed with one change while the other does
exactly what it did, and the change is shrunk until the two footprints stop touching. There
are three changes: arriving earlier or later, braking later (only where the road user really
braked), and going faster or slower. Contact between the two rectangles is checked in
continuous time. `test_margin.py` checks it against answers known in advance: on a
hand-solved crossing the timing margin equals PET (0.40 s and 0.40 s), a grazing contact
gives the exact 17.39%, and a road user whose track has ended cannot cause a collision after
it has gone.

**What counts as a near miss.** Arriving at most 0.5 s earlier or later, or braking at most
0.5 s later, would have made the two touch. The speed change is shown for every case, but on
its own it does not count. It is held for several seconds, so its effect builds up: on FLUID
a change of at most 5 km/h had, by the moment of contact, the same effect as arriving about
1 s early (median), twice the timing line. A first version counted it, and that more than
tripled the number of near misses, mostly with slow road users (median 11 km/h), half of
them following each other.

**Run on** every recording: all 14 of FLUID (84,242 close encounters, every one replayed),
five drone flights over the same Athens blocks (68 minutes) and all 35 Dhaka hours. For
Athens and Dhaka the 4,000 most critical pairs per recording were replayed, leaving out pairs
whose boxes already overlap in the scan. It takes 0.1 to 0.3 s per pair on this laptop.

| | FLUID (Xuancheng) | pNEUMA (Athens) | DhaTraX (Dhaka) |
|---|---|---|---|
| recordings | 14 | 5 | 35 |
| hours of video | 5.1 | 1.1 | 34.9 |
| close encounters found by the scan | 84,242 | 37,788 | 468,520 |
| replayed by the margin search | 84,242 | 20,000 | 133,592 |
| set aside: boxes already overlap (*) | 4,785 | 3,913 | 74,058 |
| set aside: a track runs backwards | 1,440 | 52 | 8,360 |
| set aside: a road user tracked under 2 s | 724 | 6 | 15,713 |
| too close to call (0.2 m drone, 0.5 m CCTV) | 2,950 | 1,713 | 46,913 |
| resolvable | 74,343 | 18,152 | 60,323 |
| **near misses** | **3,338** | **2,042** | **9,984** |
| near misses per hour of video | 656 | 1,807 | 286 |
| of them, TTC flags (TTC at most 2 s) | 60% | 74% | 73% |
| only PET flags (PET at most 1 s) | 36% | 21% | 23% |
| neither flags | 5% (161) | 5% (93) | 5% (455) |
| ... of which braked in time | 149 | 87 | 386 |
| involve a motorcycle, moped or bicycle | 70% | 46% | 45% |
| involve a three-wheeler | 2% | 0% | 50% |
| involve a pedestrian | 6% | 0% | 0% |
| crossings: timing margin vs PET (rank correlation, pairs) | 0.96 (3,325) | 0.92 (454) | 0.97 (658) |
| pairs with TTC at most 2 s | 12,114 | 4,974 | 20,410 |
| ... that no change up to 3 s makes touch | 59% | 48% | 30% |
| ... that are near misses | 16% | 30% | 35% |

(*) For Athens and Dhaka this is mostly pairs left out before the replay (3,836 and 71,775),
so the budget went to pairs that can be measured. Every number is printed by
`analyze_margins.py`; the ranked lists are in `results/latent_risk_report_<dataset>_<site>.csv`.
Neither Athens nor Dhaka records pedestrians, so their 0% there comes from the data.

What this shows:

1. **It agrees with the standard measures where it should.** On crossings, where PET is
   well defined, the timing margin and PET rank encounters in much the same way (rank
   correlation 0.96 over 3,325 FLUID crossings, 0.97 over 658 in Dhaka, and 0.92 over the 454
   in Athens; 0.92 to 0.98 across all six datasets; the margin is about 0.91 of PET). Of FLUID's own labelled conflicts, 76% are
   within a 1 s timing change of a collision (median 0.58 s).
2. **It is far more selective than TTC.** 12,114 FLUID pairs have a TTC of 2 s or less, yet
   59% of them cannot be made to touch by any change of up to 3 s in timing or braking (48% in
   Athens, 30% in Dhaka). TTC projects both road users along straight lines, and their real
   paths never meet. Only 16 to 35% of TTC's list are near misses.
3. **It adds a small set that no standard measure lists**: 161 near misses on FLUID, 93 in
   Athens and 455 in Dhaka, 5% everywhere. 88% of them are "braked in time" encounters (149,
   87 and 386): braking 0.5 s later would have caused a collision, and because the braking
   worked, neither TTC nor PET lists them. That question, what would have happened with a
   later brake, is one only the margin asks.
4. **Every near miss comes with a sentence an engineer can act on**: which road user, which
   change, how big, with a drawing from above (`results/report_<dataset>_<site>.html`).

**Dhaka is harder to measure, and that is a finding in itself.** On the drone datasets 88 to
91% of replayed pairs can be measured; on Dhaka's pole cameras only 45% (60,323 of 133,592).
The rest have boxes that overlap, tracks that jump backwards, tracks lost after a second, or
gaps below the 0.5 m the camera can resolve. Distance from the camera matters too
(`camera_range.py`): within 40 m of it 16% of replayed encounters are set aside, beyond 40 m
32%, so one pole camera audits roughly the first 40 m of road well. (On these cameras the
bottom half of the image covers only the first ten metres of road.) Where Dhaka can be
measured, its near misses look like its traffic: 45% involve a motorcycle and 50% a CNG or
rickshaw, and the most common pairs are a car and a three-wheeler (1,938), two motorcycles
(1,658) and two cars (1,400). For a Pakistani junction filmed the same way, the lessons are
that better footprints from our own detector matter more than more hours of video, and that a
camera should look along the stretch that matters, within about 40 m.

**Probabilities and crash rates (BO-6).** `prob_conflict.py` lets every encounter count as a
conflict with the probability that its true gap or timing falls inside the lines, given the
sensor's position error (0.1 m on drones, 0.3 m on CCTV), after Jiao et al. 2024. That gives
4,833 expected conflicts in Xuancheng, 2,719 in Athens and 28,868 in Dhaka, against 3,338,
2,042 and 9,984 hard-line near misses: on CCTV the uncertain encounters that the hard line
drops add up to nearly three times its count. `evt_risk.py` tries the step from near misses to
crashes per year with extreme value theory (peaks over threshold on the negated margin) and
fails: the fitted tails are bounded (shape about -0.9), the estimates run from 0 to 3,193
crashes a year for a single drone view, and the 90% interval includes zero at 5 of 7 sites.
With no crash record to check against, the audit reports near misses and margins and makes no
crash prediction.

**Limits to state openly.** The changed road user keeps its recorded path and the other one
does not react, so a margin measures how close an encounter came; it does not predict what
would really have happened next. The near-miss lines are choices; `results/margins_summary.txt`
shows the counts at 0.25, 0.5 and 1 s, and the "too close to call" line depends on the
camera (0.2 m for drones, 0.5 m for Dhaka's pole cameras). FLUID's sizes are measured; Athens and Dhaka use nominal
sizes per class, because neither dataset measures them.

## 4b. Where and when it nearly happened: the audit per site (BO-5)

A ranked list of pairs is not yet an audit. An engineer asks where on the ground and at what
time, and which behaviour to design against. So every encounter the margin search replayed is
replayed again under a fixed sweep of what-ifs (`scene_audit.py`), up to 120 per encounter:

- the pair's timing shifted by 0.1 to 1.0 s either way (20),
- each road user 1 to 10 km/h faster or slower, from 3 s before the riskiest moment (40),
- each road user drifting 0.1 to 1.0 m to either side, eased in over 2 s, and never turning
  tighter than its class can at its speed, the kinematic bicycle model's limit (40). A car
  crawling at 1 m/s cannot move a metre sideways in 2 s, so that what-if is not tried,
- each road user that braked, braking 0.1 to 1.0 s later (up to 20).

Every what-if that ends in contact is kept with its place and moment, and weighted by how
ordinary the change is: a normal curve of 0.5 s for timing and braking, 2.5 km/h for speed
(5 km/h held for seconds had the effect of about 1 s of timing on FLUID), and 0.3 m for a
drift, about how much a road user sways within its lane. The weighted sum is a **risk
score**. It ranks places and moments against each other; it is not a number of crashes.

Per site, the audit report opens with one sentence of the kind the title defense promised
("In 2.8 hours of video this site came within half a second of a collision 2,677 times, about
943 an hour"), then shows a map of the riskiest squares of ground (5 m squares, smaller on a
narrow road), the riskiest 2-second moments, which change produces the crashes, and between
which road users. `results/index.html` ranks every site against the others. The steering
what-if is checked against answers known in advance in `test_margin.py` (two cars side by side
with 0.45 m of air: a 0.5 m drift touches, 0.4 m does not, and at 1 m/s a car cannot make it).

The audit per site, every recording, sites ranked by near misses per hour:

| site | hours | near misses | per hour | encounters with a crash what-if | risk score per hour | risk share: timing / speed / drift / braking (%) |
|---|---|---|---|---|---|---|
| Athens d1 | 1.1 | 2,042 | 1,811 | 64% | 27,882 | 19 / 35 / 28 / 18 |
| Xuancheng FI | 2.8 | 2,677 | 944 | 38% | 18,624 | 26 / 46 / 21 / 8 |
| Xuancheng FIDRT | 0.9 | 577 | 610 | 35% | 10,425 | 28 / 46 / 19 / 8 |
| Dhaka BS | 11.9 | 5,176 | 435 | 67% | 8,545 | 32 / 37 / 24 / 8 |
| Dhaka BM | 11.2 | 2,620 | 234 | 79% | 12,137 | 28 / 42 / 25 / 5 |
| Dhaka INT | 11.8 | 2,188 | 185 | 62% | 5,212 | 23 / 43 / 24 / 10 |
| Aachen Frankenburg | 4.0 | 344 | 85 | 28% | 2,145 | 12 / 37 / 42 / 10 |
| Xuancheng TI | 1.3 | 84 | 65 | 38% | 810 | 28 / 37 / 19 / 17 |
| Aachen Heckstrasse | 0.8 | 55 | 65 | 10% | 584 | 12 / 27 / 25 / 36 |
| Aachen Bendplatz | 3.1 | 162 | 52 | 29% | 788 | 12 / 44 / 24 / 20 |
| Aachen ASEAG depot | 1.8 | 72 | 39 | 11% | 369 | 26 / 35 / 11 / 28 |

What it shows:
- **Speed changes carry the largest share of the risk at 9 of the 11 sites (35 to 46% there),
  and a drift of under a metre about a quarter.** The exceptions: at Frankenburg drifting leads (42%); at Heckstrasse braking later leads (36%). Timing, the change the near-miss line is
  built on, carries 12 to 32%. A speed what-if counts toward the score but never toward the
  near-miss count, for the reason in section 4.
- **Athens' downtown drone view is the densest place in the data**: 1,811 near misses an hour,
  twice Xuancheng's busiest junction. Dhaka's counts per hour are lower partly because a pole
  camera can measure only 45% of what it sees; compare Dhaka with Dhaka.
- **The share of encounters with a crash what-if is not a danger ranking on its own.** BM's
  79% is the highest, but BM also has the most pairs too close to call (they are swept, and
  being that close they collide under almost any change). Per hour, BS comes closest most
  often. The report shows both and says which is which.
- **Aachen's four junctions are the calmest places in the data** (39 to 85 near misses an
  hour), and more of their risk comes from braking later: 20 to 36% of the score at 3 of them,
  against 5 to 18% everywhere else. That is the yielding described in section 4c.
- **The risk is concentrated.** On every map a handful of squares carry most of the score
  (Xuancheng FI: a few squares at the junction's entries), and on the Dhaka roads they lie in
  the first 10 to 15 m from the camera.

## 4c. Aachen (inD): a second set of labels, and near misses that were yielded away

inD (Bock et al. 2020) is drone video of four junctions in Aachen: Bendplatz, Frankenburg (next
to a car park), Heckstrasse and the ASEAG depot. Every road user comes with its measured length
and width. All 33 recordings are audited (9.8 hours).

**Labels made by someone else.** FLUID's authors also extracted 165 conflicts from inD with their
rule (motor vehicles, minimum TTC at most 2 s and DGT at most 4 s). That is a second, independent
check of the baseline on a dataset from another country (`compare_ind.py`,
`results/compare_ind.txt`). On the 165 of their conflicts in our recordings, our TTC at their
frame is within 0.2 s of theirs for 98% of pairs (median difference 0.01 s, rank correlation 0.99),
the conflict type agrees for 93%, and the scan finds 90% of them. The margin then ranks them as
it should: of the 137 that pass the data-quality gates, 51% are near misses, and one of their
conflicts has a smaller margin than another motor-vehicle encounter with probability 0.95.

**What Aachen adds.** 633 near misses in 9.8 hours, 64 an hour, far fewer than Xuancheng, Athens or
Dhaka. But 24% of them are flagged by neither TTC nor PET (at most 5% at the other sites), and
152 of those 153 are braked in time. Looking at them on the picture shows why: typically one road
user crept up to the edge of the junction at about 3 km/h and stopped just short of the path of
another passing at about 15 km/h. Straight-line TTC never saw a collision course (the first one
stopped) and PET is over a second, so both measures miss it; braking a fraction of a second later
would have hit (the clearest case, recording 10 at 04:14, stopped 0.87 m from a car passing at
49 km/h, 0.22 s from contact). That is what orderly, yielding traffic looks like to the auditor.
At Frankenburg the rest are slow manoeuvres with both road users under 10 km/h beside the car
park (84% of the slow ones are there), which an engineer would read differently.

## 4d. Songdo: a third set of labels, and a clock that stops

FLUID's authors labelled 11,224 conflicts in Songdo Traffic with the same rule they used on inD.
We converted the 7 sessions at intersections B and H that hold most of them (1,189 labels) and
checked the audit against them (`compare_songdo.py`, `results/compare_songdo.txt`).

The first pass looked bad: positions 59 m apart at the 90th percentile, and only 6% of their
conflicts found. The cause was in the source data, not in the audit. In 2022-10-04_H_PM3 and
2022-10-05_H_PM4 the time column stops advancing about 1001 s in, and 59 and 55 vehicles carry
that one timestamp on every row (vehicle 441: 2,316 rows, all at 16:47:03.640). **782 of the
1,189 labels (66%) sit on that frozen instant**, so they pair vehicles that were on the road
minutes apart. They are set aside and counted.

On the other 407: our positions of the labelled vehicles at their time match theirs to 3 cm
(median, 15 cm at the 90th percentile); our TTC at their moment is within 0.5 s of theirs for 72%
of pairs (rank correlation 0.65, weaker than inD's 0.99, because their TTC is computed on their own
speed column); the conflict type agrees for 65%; and the scan finds 86.5% of their conflicts
when boxes may touch (FLUID's rule allows it). Of the 164 that pass the data-quality gates, 27%
are near misses.

## 4e. The web app (BO-5)

`run_webapp.bat` opens the auditor as an application on this computer (`webapp/README.md`):

- **Overview**: every site ranked by near misses per hour, with its picture.
- **Site**: the risk map and every near miss drawn on the real picture of the place. For FLUID
  that is the dataset's georeferenced aerial photo, for inD its aerial photo, and for DhaTraX the
  CCTV camera's own view: road users are projected through the inverse of the published
  homography, so a Dhaka risk map lies on the road as the camera sees it. pNEUMA has no photo, so
  its map is drawn from where road users drove.
- **Control room**: the treatment of the clips as an inspector's CCTV feeds. Every camera of a
  city plays at once at 1x to 16x, and the moment a near miss happens a ring appears on that
  camera and an alert drops into a list. One click opens the near miss.
- **Near miss**: what happened beside the smallest change that makes it a crash, the distance
  between the two over time in both worlds, every change that collides, and a what-if lab: pick
  who, timing, braking, speed or drift, and how much, and the replay updates from the audit's own
  engine (about 0.05 s per change). Plain English works too ("what if the cyclist came half a
  second earlier").
- **Review**: the team's hand review with keyboard verdicts (1 real, 2 tracking error, 3 unsure,
  N next), written back into `results/review_sheet.csv` with one button.
- **Clips**: every recording received and how far the audit has got, following a running audit
  live.
- **Find, Compare, Incident report**: every near miss of every site in one filterable table with
  a CSV export, up to four sites side by side, and a printable one-page report of any near miss.
- **Add footage**: a four-step wizard for the people who bring their own recordings. Video files
  of any length are uploaded in pieces, ground points are marked on a frame so pixels become
  metres, and the audit runs as a background job (one at a time, each in its own process, so it
  survives closing the page). Checked end to end: a 54-second street video uploaded through the
  app was found, tracked, audited and shown as a new place 290 s later. A live camera address
  and a CSV of tracks go the same way.
- **What if**: section 5b.

No video is shown anywhere: road users are drawn from their tracks. inD's licence does not allow
passing the data on, so `--public` leaves it out for a hosted copy. 49 end-to-end checks (a
browser driving every page, the what-if lab, plain English, verdicts, keyboard walking, the
What-if pages on a wide screen and on a phone) pass.

## 5. Car-following physics (BO-3)

The simulator has to know how each kind of road user follows the one ahead. `fit_idm.py`
finds every stretch where one road user follows another for 5 to 15 s (181,639 stretches in
the six cities) and fits the five constants of the Intelligent Driver Model per city and
per class. It does this by simulating the follower behind its real leader and matching the
real gap over the whole stretch. Each city's earlier stretches are used for fitting and its
later ones for scoring.

| city | follower | stretches | time headway T | gap at standstill | gap error, IDM | gap error, no reaction |
|---|---|---|---|---|---|---|
| Dhaka | motorcycle | 3,861 | **0.19 s** | 0.42 m | 2.48 m | 15.01 m |
| Dhaka | CNG and rickshaw | 10,225 | 0.52 s | 0.87 m | 3.01 m | 13.11 m |
| Dhaka | car | 22,641 | 0.63 s | 1.31 m | 3.37 m | 14.22 m |
| Dhaka | bus | 2,796 | 0.62 s | 2.28 m | 4.55 m | 13.00 m |
| Delhi | motorcycle | 8,698 | **0.14 s** | 0.20 m | 4.07 m | 5.85 m |
| Delhi | auto | 5,041 | 0.42 s | 0.20 m | 4.89 m | 6.37 m |
| Delhi | car | 15,920 | 0.39 s | 0.29 m | 4.73 m | 10.83 m |
| Xuancheng | moped | 3,466 | 0.66 s | 0.43 m | 2.62 m | 8.88 m |
| Xuancheng | car | 6,079 | 0.91 s | 2.16 m | 5.20 m | 15.59 m |
| Athens | motorcycle | 19,772 | 0.29 s | 0.20 m | 4.12 m | 13.36 m |
| Athens | car | 61,854 | 0.89 s | 0.32 m | 3.33 m | 17.78 m |
| Songdo | car | 3,414 | 1.06 s | 2.77 m | 3.26 m | 22.53 m |
| Aachen | car | 2,587 | 0.95 s | 2.18 m | 4.06 m | 15.83 m |
| Aachen | cyclist | 811 | 0.40 s | 0.10 m | 3.67 m | 10.29 m |

"No reaction" is a follower that keeps its starting speed. Every row is in
`results/idm_fit.txt`.

- **IDM follows the real gap well.** The error over a 5 to 15 s stretch is 2.5 to 5 m on most
  rows, against 9 to 23 m without it. The exceptions say something: Aachen's pedestrians follow
  nobody (IDM 1.83 m, worse than no reaction at 1.12 m), and in Delhi IDM gains least of
  anywhere (motorcycles 4.07 m against 5.85 m), because in lane-less traffic a two-wheeler
  weaves around the one ahead instead of following it.
- **South Asian two-wheelers follow closest of all**: a time headway of 0.14 s in Delhi and
  0.19 s in Dhaka, against 0.29 s in Athens and 0.66 s for Xuancheng's mopeds. Cars keep 0.4
  to 1.1 s everywhere, Delhi's the least and Songdo's the most. One caution: DhaTraX does not
  measure vehicle sizes, so Dhaka gaps use nominal sizes.

**Does it work on a city it has never seen?** Gap error on each city's later stretches, by
where the constants came from:

| scored on | all six pooled | own city | other cities only | no reaction |
|---|---|---|---|---|
| Dhaka motorcycle | 2.57 m | 2.48 m | 2.58 m | 15.01 m |
| Dhaka car | 3.34 m | 3.37 m | 3.34 m | 14.22 m |
| Delhi motorcycle | 5.57 m | 4.07 m | **6.01 m** | 5.85 m |
| Delhi auto | 4.83 m | 4.89 m | **6.97 m** | 6.37 m |
| Delhi car | 6.19 m | 4.73 m | 6.37 m | 10.83 m |
| Xuancheng car | 5.86 m | 5.20 m | 6.15 m | 15.59 m |
| Athens car | 3.30 m | 3.33 m | 3.54 m | 17.78 m |
| Athens motorcycle | 4.25 m | 4.12 m | 4.71 m | 13.36 m |
| Songdo car | 4.82 m | 3.26 m | 5.08 m | 22.53 m |
| Aachen car | 4.58 m | 4.06 m | 4.60 m | 15.83 m |

With six cities the answer is clearer than it was with three. Pooled constants are about as
good as a city's own for Dhaka, Athens and Aachen, but about 1.5 m worse for Delhi's cars and
motorcycles and for Songdo's cars. A city
left out entirely costs up to 2.1 m, and for Delhi's motorcycles and autos the constants of the
other five cities do **worse than assuming no reaction at all**. Borrowing one single other
city can fail completely: Xuancheng's moped constants give 21.19 m on Delhi motorcycles. So a
new place needs some of its own data, and lane-less traffic most of all. That is the measured
reason a Pakistani recording matters; Delhi is the closest stand-in until then.

Some constants are unmeasured where they sit at a bound of the fit: comfortable braking at
its floor of 0.3 m/s^2 (Dhaka buses, cars, CNGs and trucks, Athens buses) and Dhaka trucks'
acceleration at its ceiling of 5 m/s^2. Those values should not be quoted. Steering enters
through the bicycle model's turning limit on every heading (section 2 and 6).

The fit was run again after all 35 Dhaka hours were converted with the turning limit, and again
on 11 November with Delhi, Songdo, Aachen and nine more Athens flights. Dhaka's and Xuancheng's
rows did not move; Athens motorcycles went from 3,164 to 19,772 stretches with the same headway
to within 0.04 s. A few constants sit at a bound and should not be quoted: the desired speed of
Aachen cars and Songdo buses at its 30 m/s ceiling, and comfortable braking at its 0.3 m/s^2
floor on several rows.

**Can IDM decide whether a follower that reacts would have avoided the collision? No, and
this is measured** (`react.py`). The margin lets the other road user do exactly what it did.
The obvious improvement is to let the follower of a rear-end near miss react through its
city's fitted IDM, with a reaction time handled as in Treiber's Human Driver Model (it knows
its own speed now and sees the leader one reaction time late). The follower keeps its recorded
motion plus the difference IDM makes between the changed and the recorded world, so with no
change nothing moves, and a reaction slower than the encounter reproduces every collision
(checked: 100%). On 1,449 Xuancheng rear-end near misses, 73% still touch at a 0.5 s
reaction, 70% at 1 s and 66% at 1.5 s. The numbers cannot be trusted, for two measured
reasons: in a median of about half the reacting time IDM asks for more braking than a tyre
can give (its interaction term grows with the inverse square of the gap), so the 8 m/s^2
limit imposed here decides the outcome; and in 254 of 1,449 cases (18%) the slower driver
comes out safer than the faster one, which no sound reaction model can do. (616 more are
left out because their change is the follower braking later, which a reaction would undo.) IDM was fitted to ordinary following,
and its gap error over 5 to 15 s (2.5 to 5 m) is ten times the distances that decide a
contact. So the margin keeps its stated no-reaction definition, and IDM is used for what it
measures well: how each city's road users follow, and whether that transfers.

**Steering as a what-if.** Besides limiting every heading, the bicycle model now bounds a
steering what-if in the sweep (section 4b): a road user drifting up to 1 m sideways, only as
far as it can turn at its speed. The plain-English what-if understands it too ("what if car
3165 had drifted half a metre to the left around 1654 s?": yes, they touch, and the smallest
drift that does is about 0.3 m).

## 5b. The world model: a whole scene with a change (BO-3, BO-5)

The audit's what-ifs change one road user and replay everyone else as recorded. That answers
how close an encounter came, but not "what happens at this junction if every motorcycle rides
5 km/h slower", because then the others would react. `world.py` runs a whole stretch of a
recording again under such a change, with every road user reacting, and `scenario.py` compares
it with the same stretch built the same way without the change. Both worlds go through the
normal audit, and their near misses are compared pair by pair (the road users are the same
people in both). The app's **What if** page does all of it from a form.

How it moves road users:
- Each keeps the path it really took, and its recorded timetable along it while nobody is in
  its way. With no change at all the world is the recording: 0.00 m position error for all
  217 road users of a two-minute Xuancheng stretch.
- Every half second each footprint is predicted 0.2 to 3.2 s ahead. For each predicted conflict
  one road user gives way. A follower follows its leader with its city's fitted IDM, reading the
  real gap and the leader's real speed every step; at a crossing whoever reaches the other's
  ground first goes, and the other stops short of it.
- A road user that gave way speeds up again at its own comfortable rate and rejoins its
  timetable, later by the time it lost. It never jumps and never races to catch up.

Three things had to be measured before it behaved, each found by a test, not assumed:
- **Tracking glitches.** On FLUID motorcycles the fastest moment of a track has a median of
  97 km/h: boxes that jump a few metres. A changed timetable is built on positions smoothed over
  two seconds, which keeps every metre. Smoothing the speed instead lost 9% of the distance,
  so the slowed road users fell behind and everyone queued behind them.
- **Boxes overlap in the footage itself.** On FLUID, 15 to 45% of close passes have overlapping
  boxes, mostly by less than 0.25 m: boxes are drawn larger than the bodies, and dense traffic
  squeezes past. The model calls only an overlap deeper than the recording's own (its 90th
  percentile, measured on each stretch, at most 0.3 m) a conflict. Before that, slowing the
  motorcycles by 1 km/h jammed the whole junction.
- **Overlaps the recording already had are data**, not conflicts, but only when both road users
  are at those places at about the moment they really were.

Validation: motorcycles 5 km/h slower over two minutes (cars in Aachen). A contact is two road
users first seen apart that then overlap beyond the recording's own overlap.

| place | contacts in the recording | unchanged world | slower, nobody reacts | slower, everyone reacts |
|---|---|---|---|---|
| Xuancheng FI (mopeds) | 1 | 0 | 8 | 1 |
| Aachen Heckstrasse (orderly) | 0 | 0 | 1 | 0 |
| Delhi DEL3 (lane-less) | 2 | 3 | 5 | **14** |

In Xuancheng and Aachen the reacting world removes the contacts the change would otherwise cause,
and the cost shows up as time: Xuancheng's motorcycles drop from 10.8 to 6.6 km/h on average and
everyone else from 9.8 to 8.5 km/h; in Aachen the cars drop from 31.7 to 27.5 km/h and the rest
from 24.6 to 21.8 km/h. **In Delhi it does not work yet**: 8 of its 14 contacts are side by side
and 6 nose to tail. Vehicles there pass each other with centimetres to spare, and a model that
keeps every road user on the path it really took can brake but cannot steer around a slowed
motorcycle. Making everyone keep 15 cm of room instead jammed the road (1,212 contacts in two
minutes). Steering within each road user's turning limit is the next step for the world model
(section 7). The What-if page shows the contacts of both worlds, so a user can see when the model
is out of its depth.

Three what-ifs are in the app as examples (run again with steering in section 5c, whose numbers replace these):

| what if | place, stretch | near misses as it was / with the change | new / gone | chance of a split this uneven |
|---|---|---|---|---|
| every motorcycle 5 km/h slower | Xuancheng FI, 2 min | 34 / 40 | 32 / 26 | 0.51: no clear difference |
| every motorcycle 5 km/h slower | Delhi DEL3, 2 min | 127 / 121 | 59 / 65 | 0.65: no clear difference (and 14 contacts the model could not avoid, flagged on the page) |
| every car capped at 30 km/h | Aachen Heckstrasse, 5 min | 6 / 15 | 12 / 3 | **0.035: more near misses** |

The Aachen one is the effect the What-if page exists to show: slowing one group can create near
misses as well as remove them. The new ones are almost all car with car, at the two places where
traffic merges and crosses: the capped cars reach them at different moments and meet other road
users with less time to spare. One stretch of one junction is one measurement, not a finding
about speed limits.

Results are reported with their uncertainty. With no real effect, the near misses that are new
with the change and those that are gone would split about evenly, so the page gives the chance of
a split at least as uneven (a two-sided sign test) and says "no clear difference" unless it is
small. Speed-ups are not offered: on the path it really took, a faster road user cannot overtake
the one in front, so that world would be made up.

## 5c. Steering, South Asian vehicle classes, crash records, an action sheet (11 November)

**Steering in the world model (BO-3).** A road user can now move sideways off its recorded path
as well as brake. It takes the smallest sideways step (0.4 m at a time; at most 1.5 m for cars and
motorcycles, 1.2 m for three-wheelers, 1 m for buses, trucks, cyclists and people on foot) that
keeps its footprint clear of everyone's predicted footprints for the next 3.2 s. The kinematic
bicycle model bounds the move: no sideways motion while standing, sideways acceleration at most
half of v^2 / R_min (the other half is kept for the bends of its own path), heading at most 20
degrees off the path. It may only move onto ground that a road user of its kind really used in
the recording, so it never leaves the road, and no road map is needed. Drivers brake at crossings,
so nobody steers there. Two- and three-wheelers squeeze past one in front by up to 1 m, and any
road user may hold off a weave that would now cut in close. When its own path is clear again it
moves back onto it. `--no-steer` switches it off for comparison (`src/validate_world.py`).

Tracing the Delhi contacts that were left found a flaw in the following logic. A follower's own
look-ahead is capped behind its leader, so the fresh look every half second found no conflict and
let it go: it sped up, was caught again, and crept into the leader. A follower is now let go only
when its free run (with no cap) would not meet the leader. A first fix that kept every road user
behind anything "in front" of it jammed the road (1,010 contacts in two minutes) and was taken out.

Same stretches as section 5b (two minutes; motorcycles 5 km/h slower, cars in Aachen):

| place | recording | unchanged world | slower, nobody reacts | slower, brake only (5b) | slower, brake only (fixed) | slower, brake or steer |
|---|---|---|---|---|---|---|
| Xuancheng FI (mopeds) | 1 | 0 | 8 | 1 | 2 | 1 |
| Aachen Heckstrasse (orderly) | 0 | 0 | 1 | 0 | 0 | 0 |
| Delhi DEL3 (lane-less) | 2 | 3 | 5 | 14 | 12 | **7** |

The unchanged world still matches the footage to the centimetre (median 0.00 m). 63 road users
steered in Delhi, 44 in Xuancheng and 3 in Aachen, none further than 1.5 m. Delhi's contacts halve,
but 7 is still more than the 5 of a world where nobody reacts: most of the rest are cars closing
fast on a slowed motorcycle straight ahead of them, where a car may only brake. The world model is
now usable in lane-less traffic, and still better in traffic that keeps to lanes.

The app's three examples, run again:

| what if | place, stretch | near misses as it was / with the change | new / gone | chance of a split this uneven |
|---|---|---|---|---|
| every motorcycle 5 km/h slower | Xuancheng FI, 2 min | 34 / 34 | 24 / 24 | 1.0: no difference |
| every motorcycle 5 km/h slower | Delhi DEL3, 2 min | 127 / 125 | 56 / 58 | 0.93: no difference (contacts 3 and 7, were 3 and 14) |
| every car capped at 30 km/h | Aachen Heckstrasse, 5 min | 6 / 13 | 9 / 2 | **0.065: more near misses, borderline** |

The Aachen result was the one clear difference before (0.035). With followers that no longer creep
up, the cap adds 7 near misses instead of 9, and the chance of a split this uneven rises to 0.065.
Five minutes of one junction cannot settle it either way.

**South Asian vehicle classes (BO-1).** No public detection dataset labels qingqis (searched Kaggle,
Roboflow, Mendeley Data and the literature). The closest usable model is UVH-26 from AIM@IISc
(November 2025): 26,646 Bengaluru Safe City CCTV frames with 14 Indian vehicle classes, three-wheeler
among them, and a trained YOLO11s released under Apache-2.0. It has no class for people, so
`perception.py --detector uvh` runs it beside the COCO model on every frame, keeps every UVH-26 box,
adds a COCO box only where UVH-26 found nothing (and every person), and feeds the merged boxes to
one ByteTrack. Finer classes also give finer footprints: a hatchback 3.8 m, an SUV 4.7 m, a
three-wheeler 2.7 m. The model file was opened with PyTorch's restricted loader before use, which
accepts only the layer types listed in it and refuses anything else.

Test: the 600 validation photos of Dhaka-AI (Dhaka streets, 21 local classes), which neither model
was trained on. A road user counts as found when a detection overlaps its box by IoU 0.5 or more,
and as named right when that detection's class gives the right footprint (`src/eval_detector.py`):

| road user | labelled | COCO (current) found / named | UVH-26 alone | merged (new option) |
|---|---|---|---|---|
| CNG (motor three-wheeler) | 680 | 32% / **0%** | 43% / 34% | 50% / **34%** |
| auto rickshaw | 70 | 13% / 0% | 26% / 19% | 29% / 19% |
| pedal rickshaw | 851 | 8% / 0% | 10% / 1% | 14% / 1% |
| motorbike, scooter | 473 | 23% / 14% | 38% / 35% | 45% / 38% |
| bicycle | 97 | 19% / 16% | 24% / 15% | 31% / 22% |
| car, van, SUV, taxi | 1,620 | 59% / 54% | 48% / 43% | 62% / 56% |
| bus, minibus | 716 | 44% / 40% | 19% / 12% | 44% / 34% |
| truck, pickup | 520 | 41% / 27% | 19% / 15% | 42% / 30% |
| **all** | 5,027 | **38% / 27%** | 32% / 26% | **45% / 35%** |

The merged detector finds more of everything and names three-wheelers, which COCO cannot. Pedal
rickshaws stay unseen: Bengaluru has none, so no available model knows them. The low found rates
on both sides come from the test photos (dense street scenes with heavy occlusion), and they are
per photo: a tracker that sees a road user in some frames still keeps it. The cost is speed: 2.2
frames a second on this laptop against 7, so the option is off by default and is a tick box on
Add footage. A Pakistani qingqi should come out as a three-wheeler; that is untested, because no
labelled Pakistani images exist.

**Police crash records (BO-6).** inD gives each recording's exact map position, and Germany
publishes every police-recorded injury crash with its coordinates, hour, kind and the road users
involved (Unfallatlas; North Rhine-Westphalia from 2019). `src/crash_overlay.py` puts both on one
map for the four Aachen junctions and asks whether crashes sit where the near misses are. Every 1 m
cell that 20 or more road users passed through is ranked by near-miss density (smoothed over 4 m),
and separately by traffic (how many road users passed), and each crash cell gets its rank.

| junction | video | near misses | injury crashes 2019 to 2025 | crash cells' mean rank: near misses / traffic | in the top quarter: near misses / traffic |
|---|---|---|---|---|---|
| Bendplatz | 3.1 h | 162 | 11 | 65% / 70% | 7 / 6 |
| Frankenburg | 4.0 h | 344 | 2 | 84% / 83% | 1 / 1 |
| Heckstrasse | 0.9 h | 55 | 16 | 69% / 64% | 10 / 7 |
| Neukoellner Strasse | 1.8 h | 72 | 3 | 73% / 58% | 2 / 1 |
| **all four** | 9.8 h | 633 | **32** | **69% / 67%** (chance 50%) | **20 / 15** (chance 8) |

Near misses point at the places where crashes happen: 20 of the 32 crashes fall in the busiest
quarter of near misses, where chance would put 8 (p = 0.00001). Traffic alone does almost as well
(15, p = 0.006), and the two rankings do not differ (paired p = 0.78). On this sample near misses
add nothing measurable to where traffic is; the FHWA's simulation study found the same for
conflicts against volume. The kinds can disagree as well: at Heckstrasse a cyclist is in 31% of the
crashes and in 2% of the near misses, because under an hour of video saw few cyclists. Caveats:
crash positions are placed on the road's axis line (3 m of slack is allowed), seven years of
crashes are set against a few hours of video from 2017 to 2019, and 32 crashes is a small sample.
The same code takes any city's crash list with positions in a site's metres.

**A possible-crash flag (BO-5).** The audit sets aside pairs whose boxes overlap; on camera
footage most are tracking errors, and a real crash would be among them unseen. `src/crash_flags.py`
flags a pair for a person to check when the boxes came together from at least 0.3 m apart at 7 km/h
or more, one of them lost 3 m/s within 0.6 s, both then stood still for 2 s, the impact shows (the
other one is jolted forward, or both stop abruptly), and no speed rose faster than 4.5 m/s^2 before
(a box jumping from standing to 30 km/h in under a second is a tracking error). Every rule came from
looking at what the previous version flagged: 597 cases at first (vehicles rolling up to a queue),
then 153, 15 (cars stopping hard beside parked cars), and finally **1 in 60 hours** of video out of
124,849 overlapping pairs: a car arriving at 25 km/h stops dead at a standing car, which is pushed
forward. It looks like a low-speed rear-end bump; nobody has confirmed it. The public datasets have
no labelled crashes, so the flag's accuracy cannot be measured; it runs inside every audit and
prints what it finds, with a picture for review (`results/possible_crashes/`). A crash is never a
near miss: a near miss is a collision that did not happen.

**An action sheet per site (BO-5).** `src/action_sheet.py` writes one page per site in plain words
for the people who can change the road: the three biggest problems (near misses grouped by how the
two road users met and who they were, ranked by how many and how hard the would-be collision would
hit: closing speed, with people on foot and cyclists counted double), where (a ring on the app's
map), when (the peak hour where the clock is known), how sure the audit is, what to check on site,
and the measures engineers usually look at for that kind of conflict, with names from the U.S.
Federal Highway Administration's Proven Safety Countermeasures list. Where police crash records are
loaded (the Aachen junctions) they are shown beside the near misses. It suggests what to look at;
an engineer on site decides what fits. In the app it is the "What to look at first" section of
every site page, with a printable version.

**Privacy.** An uploaded video is now deleted as soon as its road users are tracked, unless the
user ticks "keep the video". Only the tracks (positions in metres) stay.

## 6. Mistakes found and fixed along the way

Each was caught by a check, and none of the numbers in this report carries it.

- **PET was off by up to two frames.** At 10 fps a car moves a metre between frames, so
  measuring entry and exit only at frames gave 0.6 s for a crossing whose true PET is 0.4 s.
  Tracks are now interpolated to 50 Hz before the grid; the same test gives 0.44 s.
- **The margin search missed grazing contacts.** A touch shorter than one 0.02 s check slipped
  between samples (18.4% where the true speed margin is 17.4%). Contact is now checked in
  continuous time, with an exact TTC across each step, and the test gives 17.39%.
- **Speed smoothing sagged at the ends of tracks**, which would have faked a braking at the
  end of every track. Fixed by normalising the moving average at the edges.
- **Frame numbers could collide.** Rounding time x frame rate gives two samples the same
  frame at exact halves (Python rounds 175.5 and 176.5 both to 176). Frames are now counted.
- **Dhaka's own class names were missing from the class table**, so its cars, motorcycles
  and buses were labelled "other". The source labels are stored, so the classes were
  recomputed without converting again (`fix_classes.py`).
- **The first IDM fit was wrong in method.** Fitting accelerations drove every constant to
  its bound. Replaced by the standard trajectory calibration.
- **The smoother test was scored against FLUID's velocity column**, which is itself off;
  the truth is now the derivative of FLUID's clean positions.
- **A road user lived on after its track ended.** In the first speed and brake replays, a road
  user whose track had ended kept gliding at its last speed, so the search found "collisions
  at zero change" between road users that were metres apart. Now a changed road user is in
  the scene only while the recording shows it, or while it is running late and has not yet
  reached the end of its recorded path. A test that fails under the old rule guards this,
  and the first FLUID margin run was thrown away and redone.
- **Dhaka road users could be looked up in the wrong piece of their track.** DhaTraX tracks
  are cut where the detections stop for too long, and every piece keeps the source id (one
  Dhaka id in seven has more than one piece, 15,362 of 105,260). The margin step took the first piece with
  the id, which could be minutes away from the encounter. It crashed on 4 pairs whose replay
  came out empty, and would have quietly replayed the wrong piece for others. It now takes the
  piece that is on screen at the riskiest frame (checked: right for all 4,000 pairs of the
  busiest hour). Nothing earlier was affected: FLUID and pNEUMA have one piece per id, and the
  scan and the IDM fit work on pieces directly.
- **The FLUID report pages had no pictures.** The page looked up each track file by its
  recording name, which differs from the file name for FLUID and Dhaka, and a catch-all error
  handler skipped the failure 11,678 times without stopping. It now skips only the expected
  "this case cannot be drawn" error, and anything else stops the run. The same mix-up counted
  13 FLUID recordings instead of 14 (two sites both have one called 20250120_video).
- **"5 km/h faster" was not a small change.** The first analysis counted a speed change of at
  most 5 km/h as a near miss, and the headline read "57% of near misses are invisible to TTC".
  A speed change is held for several seconds, and by the moment of contact it had the effect
  of arriving about 1 s early, twice the timing line. Counting only timing and braking
  changes cut FLUID's near misses from 11,678 to 3,420, and the share that neither TTC nor PET
  flags to 5%. The speed change is still shown for every case.
- **PET had been compared only where it existed.** The scan computes PET only when TTC fell to
  4 s, so a near miss found by its small gap alone had no PET, and "TTC cannot see it" was
  never checked against the second baseline. `fill_pet.py` computes it for those, with the
  scan's own method. Most of what TTC misses, PET sees.
- **The cap on Dhaka spent itself on unmeasurable pairs.** Replaying "the 4,000 most critical
  pairs" picked the closest pairs, which on dense CCTV are the ones whose boxes already
  overlap: on the busiest hour 93% of them were then set aside, while 81% of that hour's
  candidates never overlap. The cap now skips overlapping pairs and records how many it left.
- **Wrong headings made fake near misses on CCTV.** A slow bus's tracked point can jump
  backwards and sideways as its box changes; its heading followed, and the turned 9 m box
  "nearly hit" a motorcycle in the next lane, at the top of the ranked list. Two fixes:
  headings now turn no faster than the vehicle can (speed over its tightest turning radius,
  the kinematic bicycle model's limit), and pairs where a track runs backwards are set aside.
  Above 3 m/s the new headings differ from the old by more than 5 degrees in 0.01% of frames.
- **The "too close to call" line was set for drone boxes.** On Dhaka's pole camera the
  smoother's residual has a 95th percentile of about 0.37 m and the sizes are nominal, so a
  recorded gap of 0.3 m cannot be told from a touch. The line is now 0.5 m for Dhaka and stays
  0.2 m for the drone datasets.
- **The what-if sweep slowed down with the square of a recording's size.** Every encounter
  looked up its evidence by reading and parsing the whole evidence file, 28 MB for the
  biggest Xuancheng recording, so that recording took 2.6 hours to sweep (0.73 s per
  encounter, against 0.04 s on a small one). The lookup now reads each file once and keeps
  where every pair's line starts: 0.0006 s per lookup, and the same answer on 360 lookups
  checked against the old code, pairs that meet more than once included. The report, replay
  and what-if pages use the same lookup and got faster too. Found next to it: the PET fill
  rewrote every margin file even when it had nothing to add, and a newer margin file tells
  every later step that its results are out of date, so each rerun of the audit would have
  swept every recording again. It now writes only when it adds something.
- **A road user seen for under a second crashed the braking detector.** Its 1 s smoothing
  window outgrew the track, on the last Athens recording. The window is now never longer than
  the track; every track long enough before gets exactly the same answer, so no earlier
  result changed.

- **The first reacting world crashed more than one where nobody reacts** (21 contacts against
  17). A road user that had given way jumped from 5 to 30 km/h in one step when it rejoined its
  timetable, and drove into the car ahead. Two more causes followed: a road user leaving the
  camera view froze for one frame at the edge and was rear-ended, and a follower read its leader
  only every half second, so a leader that braked in between was hit. All three fixed and
  re-measured (section 5b).
- **The world model's contact counter counted groups that walked or rode into view already
  overlapping** (38 "contacts" in a world with no change at all). It now counts only two road
  users that were seen apart first.

## 7. What is next

In order of what unblocks the most. Items 1 to 3 need the team; the rest is code.

1. **A Pakistani junction (BO-7).** Film 30 to 60 minutes from a roof or a pole, with
   permission, mark four or more ground points (`mark_points.py`), and run
   `audit.py video ...`. The perception step is built and passes its known-answer test; the
   guide is `docs/FILMING_GUIDE.md`. The car-following result in section 5 says a new place
   needs some of its own data.
2. **The position error of our own perception (BO-1).** Comes with the same footage: the
   held-out marked points give it directly, and the margins can be recomputed with that error
   added to see how much it moves them.
3. **The team's hand review** of the 60 cases in `results/review_sheet.csv`, in the web app's
   Review page (keyboard verdicts, one button writes them into the sheet).
4. **Measured footprints for CCTV.** Many of the closest Dhaka encounters cannot be measured,
   because DhaTraX gives no sizes and pole-camera positions are off by tens of centimetres.
   Our own detector gives a box every frame, so sizes can be measured.
5. **A fair "small" for the speed change.** Judge it by how far it moves the road user by the
   moment of contact, the way a timing change is judged, so it can count again.
6. **Cars squeezing past in lane-less traffic.** Steering is in (section 5c) and halves Delhi's
   contacts, but a car may still only brake behind a slowed motorcycle straight ahead. Letting
   cars pass too, where the recording shows there is room, is the next step.
7. **Longer what-ifs.** One two-minute stretch rarely gives a clear answer; a whole recording,
   run on a quiet night, would.
8. **Recommendations.** The action sheet (section 5c) now names what to check and the measures
   engineers usually look at for each kind of conflict. Testing a measure needs footage from
   before and after it was built at the same place.
9. **Qingqis and pedal rickshaws.** The South Asian detector names three-wheelers but has never
   seen a Pakistani qingqi or a pedal rickshaw. A few hundred labelled frames from the team's own
   footage would let it be fine-tuned on Kaggle's free GPU.
10. **Crash records for a Pakistani site.** The crash module takes any list of crashes with
   positions; Rescue 1122 or traffic police records for the filmed junction would give the first
   Pakistani comparison.
