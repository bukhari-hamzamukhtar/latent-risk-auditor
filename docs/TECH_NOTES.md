# Technical notes: what the workflow actually does, and what we will use

Read this the night before. It is written so you can answer a panel question without bluffing.
Diagram it explains: `fyp/workflow.png`.

---

## Part 1. What "neurosymbolic" means, in one breath

> Neural networks are good at perception and bad at guarantees. Symbolic systems give guarantees
> and cannot see. Neurosymbolic means using each half for the job it is actually good at, with a
> clean interface between them.

**In our system the interface is the kinematic state vector.**
Everything before it is neural: pixels go in, objects come out.
Everything after it is symbolic: objects go in, physics, events and an answer come out.

The state vector per object per frame is just:

```
[ x, y, vx, vy, heading, radius, class ]
```

Seven numbers you could read out loud. That is why the answer is auditable.

### What the symbolic half buys you that a network cannot

| | Why it matters |
|---|---|
| **Conservation laws hold by construction** | Momentum is conserved because force comes from a shared potential energy that depends only on the difference of positions, so every push is automatically equal and opposite. It is arithmetic, not a trained behaviour. A black box cannot promise that. |
| **You can edit the world** | A counterfactual needs named, modifiable variables. "Remove object 3" is meaningless to a video-prediction network. It is a one-line edit to a symbolic state. |
| **Every step leaves a trace** | "Contact rule fired at frame 84, gap 0.028 m, velocity changed by 0.004" is a sentence you can put in a safety report. A softmax output is not. |

### What the neural half buys you
You cannot hand-write a detector for "motorcycle in Pakistani traffic at dusk". That is what
learning is for. The same goes for turning a user's English sentence into a formal edit.

### If a panel member is academic and pushes
- Kautz's taxonomy of neurosymbolic systems: ours is a **Neuro | Symbolic** cascade, neural
  perception feeding a symbolic reasoner. When the learned simulator is plugged into stage 6 it
  also has a **Symbolic[Neuro]** flavour, a symbolic solver calling a neural subroutine.
- Pearl's ladder of causation: rung 1 seeing, rung 2 doing, rung 3 imagining. Counterfactuals are
  rung 3, and rung 3 requires a structural model of the world. The symbolic half **is** that
  structural model. This is why "just train a bigger network" does not reach rung 3.

---

## Part 2. The workflow, stage by stage

### Stage 1. Footage in
Two entry paths, and this matters for the data question.

- **Trajectory file.** highD, inD, NGSIM, Stanford Drone give you a CSV of
  `track_id, frame, x, y, vx, vy, width, height, class`. Already metres, already tracked. Stage 2
  is skipped entirely.
- **Raw video.** Needs stage 2.

Say out loud: *our engine is pixel-free, it consumes tracks, so half our data plan needs no vision
work at all.*

### Stage 2. Perception — the NEURAL half
Three sub-steps, none of which we invent.

1. **Detection.** A convolutional detector (YOLO) outputs a bounding box and a class per object per
   frame. Pretrained on COCO, which already contains car, bus, truck, motorcycle, bicycle, person.
   No training needed to start.
2. **Tracking.** ByteTrack or SORT links boxes across frames so each object keeps one ID. Under the
   hood it is a Kalman filter predicting where each box goes next, plus Hungarian matching on
   box overlap. No training.
3. **Ground-plane projection (homography).** A camera sees perspective; physics needs metres on a
   flat plane. You pick four points in the image whose real positions you know (lane markings, a
   known road width), solve a 3×3 matrix **H**, and map the bottom-centre of each box to (X, Y) in
   metres. One `cv2.findHomography` call. Drone and overhead footage skips this because it is
   already top-down.

Out: object id, class, position in metres, size, per frame.

### Stage 3. Kinematic state — SYMBOLIC
Detections are noisy. Subtracting consecutive positions to get velocity amplifies that noise, so
you never do it raw.

- **Smoothing.** A Kalman filter with a constant-velocity or constant-turn-rate motion model, or a
  Savitzky-Golay filter over a short window. Gives clean velocity and heading.
- **Footprint.** Each object gets a physical radius or rectangle from its class and measured size.
- **Entry correction.** An object sliding into frame is measured wrong for its first ~10 frames
  because only part of it is visible. We measured this on CLEVRER: speed off by 46 percent at the
  median, position off by about a third of a contact distance. We fit a correction curve from
  training data and apply it. This is the kind of detail that makes a panel believe you have
  actually built something.

### Stage 4a. Perturbation search — SYMBOLIC, and this is the new module
It enumerates a small, parameterised family of physically plausible edits:

| edit | parameter |
|---|---|
| time shift | agent A arrives Δt earlier or later |
| speed scale | agent A moves at k times its recorded speed |
| heading offset | agent A's path rotated by θ |
| removal | object X is not present |
| no evasive action | agent A does not brake |

Each is one number. The search is:

1. **Coarse sweep** over each parameter alone, asking only "does this produce contact, yes or no".
2. **Bisection** on any parameter that flips the answer, to find the boundary value.
3. That boundary value **is the risk margin**. "0.4 seconds" is the smallest Δt at which these two
   touch.

It is cheap because each simulation is about two seconds and each parameter is one-dimensional.
If asked how it relates to prior work: Adaptive Stress Testing searches a *simulator* for the *most
likely* failure of a controller. We search a *recording* for the *smallest* change. Same maths,
different question.

### Stage 4b. Plain-English what-if — NEURAL, and deliberately fenced in
A language model takes "what if the white car had run the red light" and emits a JSON plan of typed
events, for example `{"op": "move", "target": "A", "speed_factor": 1.0, "ignore_signal": true,
"frame": 120}`.

**The language model does not do physics and does not answer the question.** It only translates
English into the same formal edit the search produces. That containment is the whole design point:
if it hallucinates you get a visibly wrong plan, not a quietly wrong physics answer.

We already measured this on CLEVRER: the model parsed 60 out of 60 interventions correctly, and
when it answered from a consistent stored world it agreed with the literal reading on 203 out of
203 choices. The reader adds nothing once the world is right. The world is the thing that matters.

### Stage 5. Counterfactual world builder — SYMBOLIC, the key algorithm
The naive approach is to re-simulate the whole scene from frame 0. We measured that: **62 percent**.
The approach below: **88 to 90 percent**. The difference is the algorithm, not the physics.

1. Mark the changed object as **influenced**.
2. Every other object replays its **recorded** path, untouched.
3. An object becomes influenced only when the change can physically reach it: it loses a contact it
   had in the recording with an influenced object, or gains a new one.
4. At that moment, hand it to the simulator using its true recorded state. We measured the best
   hand-off at **3 frames** before the contact it is about to lose. Every extra frame of real
   recorded path is drift you avoid.
5. Anything the change never reaches keeps its recorded path exactly.

This is light-cone reasoning: causality spreads at a finite rate, through contact. Concede openly
that CRCG (WACV 2024) published this idea and we cite it. What we measured on top of it:
hand-off at 3 frames instead of 12 is worth +1.8 points (z = 4.4), and simulating 30 frames past
the end of the video is worth +4.5 points (z = 16).

### Stage 6. Simulator — SYMBOLIC, with a NEURAL option, and it is pluggable
Three interchangeable back ends, all measured on the same held-out questions:

| simulator | what it is | score |
|---|---|---|
| **Textbook laws, constants fitted from data** | constant deceleration for sliding, exponential damping for rolling, impulse along the line of centres with a fitted restitution. This is system identification. | **91.4%** |
| **Learned world model** | a 43,000-parameter network that learns one thing, the pairwise potential energy V(r). Force is its negative gradient by autograd. Integrated with a symplectic leapfrog so energy does not drift. | 90.4% |
| **Constant velocity** | straight lines | 89.7% |
| no physics at all | delete the object, keep the recording | 81.4% |

For road users the textbook analogue is a **kinematic bicycle model** for steering plus a
car-following model such as **IDM** for acceleration. Both have about five parameters you fit from
the data rather than guess.

**Why pluggability is itself an argument:** if the conclusion only held for one simulator, it would
be a property of that simulator. Swapping it is one flag.

### Stage 7. Contact check — SYMBOLIC
Two rules, OR'd, both calibrated on validation data and never on test:

- **Distance rule.** Surfaces within (radius × 1.2 + 0.03). The 1.2 is not arbitrary: detectors
  under-segment object boundaries by about 20 percent, and without that margin 20.7 percent of real
  annotated collisions were invisible to our measurement.
- **Path change.** Surfaces within 0.03 **and** either object's velocity changes by at least 0.002
  within six frames. In plain words: a collision changes somebody's path.

The union beats either rule alone (z = +2.1). Every firing is logged with its frame, so the
evidence trail falls out of the design rather than being bolted on.

### Stage 8. The loop
The orange arrow in the diagram. Bisect the parameter, rebuild the world, re-check contact,
converge on the boundary. That boundary is the number in the report.

### Stage 9. Out
Ranked report, a replay you can rotate (pinhole camera projection, painter's-algorithm depth order,
Lambert and Blinn shading, drawn on an HTML canvas), and the evidence trail.

---

## Part 3. What we will probably use

All free, all CPU, no GPU anywhere.

| Layer | Tool | Why |
|---|---|---|
| Detection | YOLO (Ultralytics), COCO-pretrained | free, runs on CPU, already knows the classes we need |
| Tracking | ByteTrack, bundled with Ultralytics | Kalman filter plus Hungarian matching, no training |
| Ground plane | OpenCV `findHomography`, `perspectiveTransform` | four points and one 3×3 matrix |
| Smoothing | Kalman filter (`filterpy`) or Savitzky-Golay (`scipy`) | never differentiate raw positions |
| State and engine | NumPy, PyTorch on CPU | PyTorch only for autograd forces in the learned simulator |
| Road-user dynamics | kinematic bicycle model, IDM car-following | the textbook analogue for traffic |
| Margin search | SciPy `brentq`, or plain bisection | one-dimensional root finding |
| Baselines | TTC, PET, DRAC, SSAM-style conflict extraction | so we can show where we disagree with the standard measure |
| Language parsing | Groq free tier, JSON-schema output | free, and it only writes plans |
| Viewer | HTML canvas, already built | no dependency |
| Report | Python and pandas into HTML or PDF | plain |
| Data | NGSIM, Stanford Drone, ETH and UCY, then highD and inD | free, and tiers 1 and 2 arrive as tracks |

---

## Part 4. Three questions you should not be caught by

**"Where exactly is the neural part? It sounds mostly symbolic."**
Two places, both necessary. Perception, because nobody can hand-write a detector for real traffic.
And language parsing, because a safety officer will not write JSON. The reasoning is symbolic on
purpose, because that is what makes the answer checkable. If we made the reasoning neural we would
lose the only thing that makes this usable in a safety case.

**"Why not just train one end-to-end network on video?"**
Three reasons. It needs labels of risk, and those not existing is our problem statement. It cannot
be edited, and a counterfactual requires an editable world. And it returns a number with no trace,
which is useless to a regulator. Also we have no GPU and no budget.

**"How do you know your simulator is not just wrong?"**
We measured it before trusting it. On data where the true counterfactual is known the engine gets
91.4 percent. We report per answer how much came from the recording and how much from simulation:
98.2 percent of our checkable correct answers rest on a real event, and 40.5 percent are decided
inside simulation where nothing can be checked. We publish that split instead of hiding it, and the
system declines to answer past the horizon where we have measured it to drift.
