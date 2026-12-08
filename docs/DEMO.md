# Showing the Latent Risk Auditor (about 5 minutes)

Everything below runs on a laptop with no internet and no GPU. Double-click `run_webapp.bat` in
the `fyp` folder; the app opens at http://127.0.0.1:8050. (The older static pages in `results/`
still work from disk with no server: `results/index.html`.)

## 1. The answer first: which place is riskiest (45 seconds)

The **Overview** page.

- Read the headline: how many hours of traffic, how many moments came within half a second of a
  collision.
- The cards rank every site by **near misses per hour**, each with its own picture. Say the
  caution yourself before anyone asks: drone sites and pole-camera sites are not directly
  comparable, because a pole camera resolves less.

## 2. The control room: the inspector's view (1.5 minutes)

Click **Control room**, then **Dhaka**.

- Three real CCTV views of Dhaka roads. The road users are drawn where the camera saw them,
  through the camera's published calibration; no video is shown, so no faces or plates.
- Leave it at 4x. When a near miss happens, a ring appears on that camera and an alert drops into
  the list on the right: who, how close (in seconds), and which small change would have hit.
- Switch to **Aachen**: four drone views at once. Click any camera to watch it alone with every
  near miss marked on its timeline.
- Switch to **Pakistan**: a Safe City camera in Lahore and a junction camera in Wah Cantt, two
  public clips run from video through the whole pipeline. Ground positions are off by 0.23 m and
  0.19 m at the median. Wah's 4 near misses: 3 clear on the video, 1 unsure. Lahore's 2 alerts
  come from a small Suzuki Ravi pickup that the detector called a truck; sized as a pickup,
  neither is a near miss. That is what the hand review in step 5 is for.

## 3. One near miss, and a what-if (1.5 minutes)

Click an alert (or any near miss in a site page).

- Left is what happened, right is the smallest change that makes it a crash; the pink outline
  is the changed road user, the red burst the contact. The chart below shows the distance
  between the two in both worlds.
- In **Try a what-if**, drag the slider: at 0 nothing changes and the result says "No contact";
  push it and watch the moment it turns into a collision. Switch between timing, braking, speed
  and drift, or type a sentence ("what if the cyclist came half a second earlier") and press
  Enter.
- Say the assumption: the changed road user keeps its path, the other does exactly what it did.
  So the result measures how close it came; it does not predict what would have happened next.
- A good one to show: Aachen, Bendplatz, recording 10 at 04:14. Car #83 stopped at the edge of
  the junction while car #85 passed at 49 km/h, 0.87 m away. TTC sees nothing and PET is
  1.28 s, yet braking 0.22 s later would have hit. That is the kind of near miss the auditor
  exists to find.

## 4. The site report (45 seconds)

Breadcrumb back to the site (or Overview, then a card). Xuancheng FI is the clearest.

- The risk map lies on the aerial photo; the dots are the closest calls. Hover one for its
  details, click it to open it.
- "What would have caused the crash", "Between whom", "When".
- **Print report** gives a clean printout.

## 5. The hand review (30 seconds)

Click **Review**. The 60 randomly drawn near misses; press **Start reviewing**, then 1 (real),
2 (tracking error) or 3 (unsure) for each, N for the next. **Write to review sheet** puts the
verdicts into `results/review_sheet.csv`.

## 6. What if the motorcycles slowed down? (1 minute)

Click **What if**, or **What if** on a site page. Pick a place, a stretch, who changes and how
(for example every motorcycle 5 km/h slower), and **Run both worlds**; a 2-minute stretch takes a
few minutes, so open one already run from the list at the bottom.

- The two pictures are the same stretch as the world model sees it: as it was, and with the
  change. Every road user keeps its real path; the ones behind a slowed motorcycle brake, and
  at a crossing whoever gets there first goes. Both play on one clock.
- Orange marks on the timeline are near misses that only happen with the change, green ones
  are near misses the change takes away. Click one in the lists to jump both pictures there.
- The sentence at the top says whether the difference is clear. With no real effect, new and
  gone would split about evenly, so it reports how often a split that size comes about by chance.
  That is the honest answer to "does slowing the bikes help here?"
- If asked how we know the world model is not making things up: with no change it reproduces
  the recording to the centimetre, and the contacts it could not avoid are counted on the page.

## If they ask "does it work on video?" (30 seconds, or show the output)

    python -E -P -X utf8 src/audit.py video data/samples/street.mp4 --camera data/samples/cam_street.json --name demo_street --site DEMO

YOLO finds the road users, ByteTrack follows them, the homography turns pixels into metres, and
the same audit runs on the result. The same command takes a live camera address with `live`
and `--minutes 10` and audits it chunk by chunk. The two Pakistani clips went through the same
steps, with SAM3 on a borrowed GPU as the detector. For a new camera, how to mark the ground
points is in `docs/FILMING_GUIDE.md`.

## Questions to expect

- **"Is the risk score a number of crashes?"** No. It adds up the what-ifs that end in a crash,
  weighted so small changes count more. It ranks places and moments against each other.
- **"Why not just use TTC?"** TTC misses the near misses that someone avoided by braking, and
  most pairs it flags could not have touched under any small change. The near-miss page shows
  both.
- **"How do you know it is right?"** Known-answer tests (`src/test_margin.py`, all pass), the
  baseline checked against labelled conflicts on two datasets (FLUID's own, and the ones FLUID's
  authors labelled on inD: our TTC within 0.2 s of theirs for 98% of pairs), agreement with PET on
  crossings, and the hand review.
- **"Pakistani traffic?"** Two Pakistani CCTV clips, from Lahore and Wah Cantt, run through the
  whole pipeline; they are under **Pakistan** in the control room, with their measured errors in
  step 2. The detector is SAM3, which found 77% of the vehicles in Pakistani videos it was not
  tuned on. DhaTraX (Dhaka) is the closest large dataset in vehicle mix and camera type.
- **"Can it go online?"** Yes: `run_webapp.bat --public` leaves out inD, whose licence forbids
  passing it on; the rest is CC BY 4.0. Hosting needs a small Python server for the what-ifs.
- **"Does the world model know how drivers react?"** It uses car-following physics fitted to each
  city's own traffic (`src/fit_idm.py`) and a simple rule at crossings. It cannot change lanes
  or overtake, so it only offers changes that slow traffic down; both worlds share its limits,
  so the difference between them is the change.
