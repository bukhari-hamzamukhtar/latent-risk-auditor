# Datasets: every one considered, and where each stands

Collected from the three scope documents (v1, v2.0, v3.0), the team notes and our chats. The
rule for using one: open data, no account to create on our side, and trajectories in metres
(or video we can turn into them). A dataset behind a request form is listed with what to ask
for, because the team can fill the form; we never do.

## In use

| dataset | where | what | licence | status |
|---|---|---|---|---|
| FLUID | Xuancheng, China | drone, 3 junctions, mopeds, 855 labelled conflicts | CC BY 4.0 | all 14 recordings audited |
| DhaTraX | Dhaka, Bangladesh | pole CCTV, 3 roads, rickshaws, CNGs, motorcycles | CC BY 4.0 | all 35 hours audited |
| pNEUMA | Athens, Greece | drone swarm, 10 drones over the city centre, 4 mornings, 199 half-hour flights in one zip | CC BY 4.0 | drone 1 (five flights) and one flight of each of drones 2 to 10, all audited |
| inD | Aachen, Germany | drone, 4 junctions, cyclists and pedestrians, measured sizes | non-commercial, not to be passed on | all 33 recordings audited; checked against 165 conflicts labelled by FLUID's authors |
| Delhi NCR MVT (Ali, Rao, Bhaskar, Chatterjee 2025; Zenodo 17745347) | Delhi and Noida, India | drone, 6 mid-block roads, 5.7 hours of lane-less mixed traffic: cars, two-wheelers, autos, buses, goods vehicles | CC BY 4.0 | all 6 roads audited; the closest open match to Pakistani traffic found so far |
| Songdo Traffic (Fonod, Cho, Yeo, Geroliminis 2025; Zenodo 13828384) | Songdo, South Korea | drone swarm; we took the 7 sessions at intersections B and H that carry most of FLUID's Songdo labels (1.0 hour of footage: every session has long breaks with no data, for example nothing between 250 and 838 s in 2022-10-04_H_PM3) | CC BY 4.0 | all 7 audited; checked against FLUID's 1,189 labels there |

### What the two new ones showed

**Delhi is the densest traffic audited.** On DEL2 and DEL3 most encounters are set aside
because the two boxes already touch in the recording, and of the rest more than half are near
misses (71% on DEL2, against 4% on a FLUID flight): vehicles pass with a median of 0.8 m of room.
That is what lane-less traffic looks like to a timing margin, not an error, and it is the
reason Delhi is the dataset to compare Pakistani footage with.

**Songdo's source clock stops early in two sessions.** In 2022-10-04_H_PM3 and 2022-10-05_H_PM4
the Local_Time column stops advancing about 1001 s in, and every vehicle recorded after that
carries one timestamp on every row (vehicle 441: 2316 rows, all at 16:47:03.640). Those vehicles
cannot be placed in time, so the converter leaves them out. FLUID's labels were made from the
same files: 782 of their 1,189 Songdo conflicts (66%) sit on that frozen instant, pairing vehicles that were
on the road minutes apart. On the other 407, our positions match theirs to 3 cm (median), and the
scan finds 86.5% of them. `src/compare_songdo.py` does both checks.

## Checked on 23 November 2026: Pakistani and crash data

No public dataset gives Pakistani traffic as trajectories or as fixed-camera video we can
calibrate. The ones below help with two narrower jobs: teaching the detector Pakistani
vehicles, and measuring the possible-crash flag on real crashes.

| dataset | where | what | licence and access | use for us |
|---|---|---|---|---|
| Pakistani road anomalies (Natha, QUEST, Zenodo 13832363, 2024) | Pakistan, several sites | images and videos from phones and surveillance cameras; YOLO boxes for vehicle accidents, vehicle fire, fighting, snatching, potholes; 1.8 GB | CC BY 4.0, direct download | downloaded to `data/pak_road_anomaly/`: Pakistani accident footage to test the possible-crash flag and to show Pakistani scenes |
| TU-DAT (Pradeep Kumar and Kant, Sensors 2025) | US roadside CCTV, news clips, BeamNG simulator | 49 accident clips (about 11 s), about 50 normal clips, 18 in bad weather or at night, plus rash-driving clips | non-commercial research | unpacked to `data/tu_dat/`: the first labelled crash and no-crash set we have, to measure the possible-crash flag; not Pakistani |
| CARL-D (Butt et al.) | more than 100 Pakistani cities | dashcam (stereo) frames; vehicle detection set of 15,000 images, 25 classes, 50,348 boxes in YOLO format | non-commercial; request form https://forms.gle/gr8XRirRpKkPBsuA8 | the best source to fine-tune the detector on Pakistani vehicles; the team fills the form |
| PAKVehicle-ReId (Multimedia Tools and Applications, 2023) | Pakistani city surveillance cameras | 80,000 images of 20,000 vehicles for re-identification | ask the authors | could help the tracker keep identities through occlusion |
| Overhead vehicle make and model set (Hayee et al., UET Taxila, Frontiers 2025) | Pakistan | 129,000 overhead images, 94 classes | ask the corresponding author | overhead views of Pakistani vehicles, close to a raised camera's view |
| PakVehicle-Net (Hugging Face, gated) | Pakistan | 15,000 images of cars, 49 make classes | CC BY-NC 4.0; requested | little: cars only, and the make of a car does not change a near miss |
| CROWD (crowd-dataset.github.io) | dashcam drives from YouTube in many countries | YOLO11 boxes and tracks, video ids only | CC BY 4.0 | not usable: a moving dashcam has no fixed ground plane for metres |

Two of the pages sent to us are papers without released data: helmet-violation detection
(Mathematical Problems in Engineering, 2022, doi 10.1155/2022/8246776) and road features for
driver assistance (Sensors 2023, 23(9) 4466). The Bangladeshi sets HeteroTraffic (Mendeley,
17,310 images with rickshaw, CNG and easybike classes) and Auto-RickshawImageBD are further
open sources of three-wheeler boxes if the detector needs more.

## Open, but not useful here

| dataset | why not |
|---|---|
| NGSIM (US-101, I-80, Lankershim, Peachtree) | public domain, but mostly US freeway lanes and known noisy positions; nothing it adds that Aachen and Songdo do not |
| Stanford Drone Dataset | campus paths in pixels with no ground scale, so no metres |
| ETH / UCY | pedestrians only |
| DRINF (Hugging Face) | top-down video of Dhaka intersections with no tracks; usable only through our own perception, and a detector trained on street-level images sees cars from above poorly |

## Needs a request form (the team can ask)

| dataset | where | what | ask at |
|---|---|---|---|
| highD, rounD, exiD, uniD | Germany | motorways, roundabouts, motorway exits, a campus with shared space | levelXdata (links inside the inD download) |
| SinD | Tianjin, China | signalised intersection with many two-wheelers | the authors' application form |
| CitySim | US | drone, conflicts already marked | "contact the team" |
| INTERACTION | several countries | intersections, roundabouts, merges | request form |
| Dhaka Airport Highway (IEEE DataPort) | Dhaka | drone, autos, motorbikes, rickshaws | needs an IEEE account |

## Tried and dead

| dataset | what happened |
|---|---|
| Chennai mixed traffic (IIT Madras, hosted at Technion) | the download site does not answer |
| Lahore tracking study | data never released |
| a provider a teammate emailed | no reply in three weeks |

## Kept out on purpose

CLEVRER, CoPhy and ComPhy (synthetic physics puzzles from the old v1 and v2 scopes) belong to a
different project and are not used in the FYP.
