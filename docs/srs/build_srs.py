"""
docs/srs/build_srs.py  -  fills the official IEEE SRS template (Wiegers, 1999) for PID 52

    python -E -P docs/srs/build_srs.py

Reads srs_template_ieee.docx (the university's .doc template, saved as .docx by Word), the
black-and-white diagrams from make_srs_diagrams.py, the app screenshots in screens/ (printed in
greyscale from screens/bw/, made here), and writes PID_52_SRS.docx.
The table of contents is filled in afterwards by Word (update_with_word.ps1), which also writes
the PDF. Everything the template asks for keeps its place, headings and numbering.
"""

import copy
import math
import os
import re

import docx
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from docx.text.paragraph import Paragraph

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(HERE)
TEMPLATE = os.path.join(HERE, "srs_template_ieee.docx")
OUT = os.path.join(HERE, "PID_52_SRS.docx")
SHOT = lambda n: os.path.join(HERE, "screens", "bw", n + ".jpg")    # noqa: E731
DIAG = lambda n: os.path.join(HERE, "diagrams", n + ".png")          # noqa: E731
LOGO = os.path.join(DOCS, "giki_logo_t.png")
SIGN = os.path.join(HERE, "advisor_signature.png")      # the supervisor's signature, from the scope document

# Every figure, in the order it appears in the document. Text refers to a figure as {fig:key}
# ("Figure 12") or {fignum:key} ("12"), so the numbers follow this list; main() checks the order.
FIG_ORDER = ["context", "architecture", "deployment",
             "ui_add", "ui_overview", "ui_site", "ui_event", "ui_live", "ui_whatif", "ui_review",
             "components", "usecases", "dataflow", "classes", "er", "seq_audit", "seq_ask", "seq_review",
             "act_audit", "act_margin", "stm_job", "stm_encounter"]
FIGNO = {k: i for i, k in enumerate(FIG_ORDER, 1)}


def fig_refs(text):
    text = re.sub(r"\{fignum:(\w+)\}", lambda m: str(FIGNO[m.group(1)]), text)
    return re.sub(r"\{fig:(\w+)\}", lambda m: "Figure %d" % FIGNO[m.group(1)], text)


TITLE = "Neurosymbolic Counterfactual Kinematics for Automated Latent Risk Auditing"
DATE = "8 December 2026"          # date of this version (3.0); the cover and the revision history use it
REVISIONS = [                     # (date, reason, version): the document's own history, oldest first
    ("12 November 2026", "First version, for Presentation II", "1.0"),
    ("6 December 2026", "Analysis and design models completed: context, deployment, component, class, "
                        "sequence, activity and state machine diagrams added; the other diagrams redrawn "
                        "in UML for black-and-white printing", "2.0"),
    (DATE, "Verification and validation: Pakistani CCTV clips audited with measured error (Table 2), "
           "To Be Determined list resolved, supervisor's sign-off, wording and layout revised", "3.0"),
]
TEAM = ["Syed Hamza Mukhtar Bukhari (2023682)", "Muhammad Hashir Awaiz (2023429)",
        "Muhammad Moosa (2023469)", "Muhammad Saim (2023503)"]

# =====================================================================================
# CONTENT
# Block kinds: p (body), b (bullets), item (label + hanging text), sub (small heading),
# tbl (caption, header, rows, widths), fig (path, width, caption), dfig (diagram key, caption),
# ref (reference list),
# h2 (numbered heading 2), pb (page break before the next block)
# =====================================================================================

C = {}

C["Purpose"] = [
    ("p", "This document sets out the software requirements for release 1.0 of the **Latent Risk Auditor**. "
          "We are building it as our Senior Design Project, PID 52, " + TITLE + ", in the Faculty of Computer "
          "Science and Engineering at GIKI. Put simply, the Latent Risk Auditor goes through traffic footage, "
          "picks out the near misses, works out how close each one came to a crash, and reports them. That "
          "gives whoever looks after the road a warning while nobody has been hurt yet. Every piece of "
          "software in the product falls under this SRS: perception on camera footage, the reasoning engine, "
          "the reports and the web app. The research paper (objective BO-8) does not, as we hand it in on its "
          "own."),
]

C["Document Conventions"] = [
    ("p", "We took the layout from the university's IEEE template [3] and kept to IEEE's recommended practice "
          "for the wording [2]. When the text mentions BO-1 to BO-8, those are the business objectives in our "
          "approved scope document [1]. Any sentence with **shall** in it is a requirement, and each one has "
          "its own tag. A tag like REQ-5.3 is the third requirement of feature 5 in Section 4. Section 5 uses "
          "short prefixes in its place: PR-2 is a performance requirement, and SR, SE, QA and BR stand for "
          "safety, security, quality and business rules. Features are rated High, Medium or Low, and a "
          "requirement takes the rating of its feature. Section 6.4 traces each requirement to its objective, "
          "to the part of the design that meets it, and to the check that verifies it."),
    ("p", "The figures we quote are our own measurements, made on the datasets and clips named in Sections 2.1 "
          "and 2.7 with the reference laptop of Section 2.4. Each one comes out of a script in the repository, "
          "so anyone can run it and get the same number back. Words like near miss, risk margin, TTC and PET "
          "are explained in Appendix A. Only one thing is still undecided, and Appendix C keeps it under the "
          "label TBD."),
]

C["Intended Audience and Reading Suggestions"] = [
    ("p", "Four groups of people will read this document, and they need different parts of it. The SDP "
          "evaluation panel and our supervisors can get the whole product from Sections 1 and 2, then look at "
          "Section 6.3 to see where the requirements came from and Section 6.4 to see how each one reaches the "
          "design. We, the team, use all of it while building and testing, though the pages we open most are "
          "Sections 3, 4 and 5 and the models in Appendix B. A traffic engineer, a Safe City operator or a road "
          "safety researcher thinking of using the product should read Sections 1.4, 2.2, 2.3 and 3.1, where "
          "we say what it does for them and show its screens. Anyone who maintains the code after us should "
          "start with Sections 2.5, 3.3 and 6.1."),
    ("p", "Sections follow the template's order: 2 overall description; 3 interfaces; 4 features; 5 "
          "performance, safety, security, quality and business rules; 6 data, legal and ethical requirements, "
          "how we gathered the requirements and where each lands in the design; then Appendix A (glossary), B "
          "(analysis models) and C (open items)."),
]

C["Product Scope"] = [
    ("p", "In Pakistan, road safety work begins with crash records, which means somebody has to get hurt "
          "before anything is done, and a lot of deaths never make it into the records at all. The World "
          "Health Organization estimated about 28,000 road deaths in Pakistan in 2021, roughly five times the "
          "5,600 that were officially reported [4]. Near misses, the times a crash almost happened, are far "
          "more common, and many of them are already on camera: the Punjab Safe Cities Authority runs more "
          "than 8,000 cameras in Lahore alone [5]. At present nobody uses that footage to measure how close a "
          "scene came to a collision."),
    ("p", "The Latent Risk Auditor turns such footage into an automatic audit of **latent risk**, which is the "
          "danger a scene held without it ending in a crash. A neural perception step detects and tracks every "
          "road user and places it on the ground in metres. Every step after that is symbolic. For each close "
          "encounter the system replays the scene with one small change, such as arriving a little earlier or "
          "later, braking a little later, going a little faster or slower, or drifting slightly to one side. It "
          "then searches for the smallest change that would have caused a collision. We call that change the "
          "**risk margin**. An encounter counts as a **near miss** when a timing or braking change of 0.5 s or "
          "less would have caused contact."),
    ("p", "For each site the user gets a ranked report, a risk map drawn on a real picture of the place, "
          "replays of what happened next to what nearly happened, and a short action sheet in plain words. "
          "Nobody files a report: a near miss gets counted from the video itself, so each extra hour of "
          "footage raises the count, and that includes the ones TTC and PET (the usual measures) overlook when "
          "a driver braked in time. So far the system has found 26,537 near misses in six open datasets, covering 60 "
          "hours of video at 28 sites in six countries. Public CCTV clips from Pakistan have been through the "
          "full pipeline as well (Section 2.1)."),
    ("p", "Our approved scope document (version 3.0) [1] sets out the full vision, objectives and scope, and we "
          "do not repeat them here."),
]

C["References"] = [
    ("ref", [
        "PID 52 team. Project Scope Document: " + TITLE + ", version 3.0. Faculty of Computer Science and "
        "Engineering, GIKI, 3 November 2026.",
        "IEEE. IEEE Std 830-1998, IEEE Recommended Practice for Software Requirements Specifications. IEEE, 1998.",
        "K. E. Wiegers. Software Requirements Specification template (srs_template-ieee), 1999. The template "
        "this document follows.",
        "Asian Transport Observatory. Pakistan road safety profile 2025. "
        "https://asiantransportobservatory.org/analytical-outputs/roadsafetyprofiles/pakistan-road-safety-profile-2025/",
        "Punjab Safe Cities Authority. About us. https://psca.gop.pk/about-us/",
        "Ultralytics. YOLO11 documentation. https://docs.ultralytics.com",
        "A. Sharma et al. The Urban Vision Hackathon Dataset and Models: Towards Image Annotations and "
        "Accurate Vision Models for Indian Traffic (UVH-26). arXiv:2511.02563, 2025. Models: "
        "https://huggingface.co/iisc-aim/UVH-26",
        "Y. Zhang et al. ByteTrack: Multi-object tracking by associating every detection box. European "
        "Conference on Computer Vision (ECCV), 2022.",
        "H. E. Rauch, F. Tung and C. T. Striebel. Maximum likelihood estimates of linear dynamic systems. "
        "AIAA Journal 3(8), 1445-1450, 1965.",
        "M. Treiber, A. Hennecke and D. Helbing. Congested traffic states in empirical observations and "
        "microscopic simulations. Physical Review E 62(2), 1805-1824, 2000.",
        "R. Rajamani. Vehicle Dynamics and Control, 2nd edition. Springer, 2012.",
        "OpenAI. gpt-oss-120b and gpt-oss-20b model card, 2025.",
        "Groq. GroqCloud API documentation. https://console.groq.com/docs",
        "Y. Chen et al. FLUID: A fine-grained lightweight urban signalized-intersection dataset of dense "
        "conflict trajectories. Figshare, 2025. doi:10.6084/m9.figshare.29974954",
        "J. Bock et al. The inD dataset: A drone dataset of naturalistic road user trajectories at German "
        "intersections. IEEE Intelligent Vehicles Symposium, 1929-1934, 2020.",
        "E. Barmpounakis and N. Geroliminis. On the new era of urban traffic monitoring with massive drone "
        "data: The pNEUMA large-scale field experiment. Transportation Research Part C 111, 50-71, 2020.",
        "A. Roy. DhaTraX (data set). Zenodo, 2026. doi:10.5281/zenodo.22157752",
        "Ali, Rao, Bhaskar and Chatterjee. Delhi NCR mixed vehicular traffic (MVT) trajectory data set. "
        "Zenodo record 17745347, 2025.",
        "Fonod, Cho, Yeo and Geroliminis. Songdo Traffic data set. Zenodo record 13828384, 2025.",
        "J. C. Hayward. Near-miss determination through use of a scale of danger. Highway Research Record "
        "384, 1972.",
        "D. Gettman, L. Pu, T. Sayed and S. Shelby. Surrogate Safety Assessment Model and Validation: Final "
        "Report. Federal Highway Administration, FHWA-HRT-08-051, 2008.",
        "Federal Highway Administration. Proven Safety Countermeasures. "
        "https://highways.dot.gov/safety/proven-safety-countermeasures",
        "N. Carion et al. SAM 3: Segment Anything with Concepts. arXiv:2511.16719, 2025. International "
        "Conference on Learning Representations (ICLR), 2026.",
        "T. Cheng et al. YOLO-World: Real-Time Open-Vocabulary Object Detection. IEEE/CVF Conference on "
        "Computer Vision and Pattern Recognition (CVPR), 2024.",
        "S. Natha et al. Comprehensive Dataset for Detecting Road Anomalies in Diverse Real-World Situations. "
        "Quaid-e-Awam University of Engineering, Science and Technology (QUEST). Zenodo, 2024. "
        "doi:10.5281/zenodo.13832363",
    ]),
]

C["Product Perspective"] = [
    ("p", "The Latent Risk Auditor is a new product that stands on its own. It gives a second use to footage "
          "that cameras already record. It also computes the two standard surrogate safety measures, TTC and "
          "PET, as baselines to judge itself against. Figures {fignum:context} and {fignum:architecture} show "
          "its context and architecture."),
    ("dfig", "context", "{fig:context}: System context diagram (level-0 data flow diagram)"),
    ("p", "{fig:context} places the product in its surroundings as a context diagram, which is a level-0 data "
          "flow diagram. The whole system is drawn as one process. Six user classes (Table 3) stand round that "
          "process, along with what it swaps data with outside: cameras and footage, the six open datasets, a "
          "GPU notebook for the detector, and an optional language model service that sees nothing but the "
          "text of a question."),
    ("dfig", "architecture", "{fig:architecture}: High-level architecture: the layers and how they communicate"),
    ("p", "{fig:architecture} shows the architecture, a layered client-server design. The browser is the "
          "client, a Python web server on the same machine is the server, and a request travels down through "
          "the layers. At the bottom, footage or ready-made tracks arrive, and perception and data preparation "
          "convert them into a single track format in metres. The core engine works on those tracks: it scans "
          "for close encounters, searches for risk margins, sweeps what-ifs and runs the world model. One "
          "level up, the application layer packages the results and looks after long background jobs, and the "
          "top layer turns everything into web pages and printable reports."),
    ("p", "There is no database; everything is a plain file on disk. The browser reaches the server's REST API "
          "with JSON over HTTP, every audit gets a process of its own, and engine and server hand data to each "
          "other through files."),
    ("p", "Two parts are neural, both grey in {fig:architecture}: the object detector inside perception, run "
          "on the GPU notebook or on the computer itself, and the optional language model that rewrites a "
          "plain-English question as a formal change. Everything in between is ordinary rules that a person "
          "can read and follow, which is why every result can be traced to the frames and contact checks it "
          "came from. This split between learned perception and readable reasoning is what the word "
          "neurosymbolic in our title refers to."),
    ("p", "Table 1 lists the AI and ML models in the product, the job each one does, and what we measured."),
    ("tbl", "Table 1: AI and ML models used by the system",
     ["Model", "Kind", "Role in the system", "Trained or fitted on", "Measured result"],
     [["SAM3 [23]", "Neural open-vocabulary detector, pretrained", "The main detector. Finds road users from "
       "fifteen names, rickshaws and donkey carts included", "Meta's release, used as is; its score threshold "
       "set on our labelled Pakistani frames", "Found 77% of the vehicles in Pakistani videos it was not tuned "
       "on and named 73% right; about 1.8 s a frame on a free T4 GPU"],
      ["YOLO11n [6]", "Neural object detector, pretrained", "Fast detector on the laptop's CPU for cars, buses, "
       "trucks, motorcycles, bicycles and people", "COCO images; used as released", "About 7 frames a second "
       "on the reference CPU; found 38% of road users on 600 street photos from Dhaka"],
      ["UVH-26 YOLO11s [7] and YOLO-World [24] (optional)", "Neural object detectors, pretrained", "CPU "
       "add-ons for South Asian vehicles such as three-wheelers, rickshaws and carts, merged with YOLO11n",
       "UVH-26: 26,646 Bengaluru Safe City CCTV frames, 14 classes. YOLO-World: open vocabulary", "On the "
       "Pakistani frames: 60% found with UVH-26, 65% with YOLO-World added; 2.2 and 0.8 frames a second"],
      ["YOLO11 fine-tuned on Pakistani frames", "Neural object detector, fine-tuned", "Trial detector for "
       "Pakistani vehicles; not used in release 1.0", "Our 176 hand-labelled frames from 64 QUEST videos "
       "[25], in two halves split by video", "About 98% found on the videos it was trained on, but 56% on "
       "videos it had not seen"],
      ["ByteTrack [8]", "Multi-object tracker", "Links each road user's detections across frames into one "
       "track", "No training; an association algorithm", "Runs inside the detector step"],
      ["Homography", "Geometric model", "Maps image pixels to metres on the ground", "Fitted for each camera "
       "from four or more ground points marked by the user", "Error measured at held-out check points; the "
       "known-answer test passes; median 0.23 m and 0.19 m on the two Pakistani clips (Table 2)"],
      ["Kalman filter and RTS smoother [9]", "State estimator", "Smooths positions and gives speed and heading",
       "Settings chosen on half of the FLUID tracks, damaged the way CCTV damages them", "Speed error 0.45 m/s "
       "against 3.12 m/s for plain differencing (0.3 m jitter, 10% missed frames)"],
      ["Intelligent Driver Model [10]", "Car-following model with fitted constants", "How a follower reacts to "
       "its leader in the world model", "Fitted per road-user type and per city on all six datasets",
       "Constants carry over between cities that keep to lanes; Delhi needs its own"],
      ["Kinematic bicycle model [11]", "Vehicle motion limits", "Caps how sharply a road user can turn or move "
       "sideways at its speed", "Limits for each road-user class", "Used for headings, drift what-ifs and "
       "steering"],
      ["gpt-oss-120b on Groq [12], [13] (optional)", "Large language model", "Turns a plain-English what-if "
       "into a formal change; the physics decides the answer", "Used as released, at temperature 0", "Without "
       "a key, a rule-based reader handles the common phrasings"]],
     [1.15, 0.95, 1.5, 1.35, 1.55]),
    ("p", "We chose the detector in two rounds. First we took detectors pretrained on other data and tested "
          "them on footage they had never seen, such as 600 street photos from Dhaka. Then we turned to "
          "Pakistani video. We hand-labelled 807 vehicles on 176 frames from 64 videos of the QUEST road-anomaly "
          "set [25], which its authors collected for Pakistani roads (a share of its clips come from other "
          "countries). We fine-tuned YOLO11 on these frames and tested every detector on videos it had not "
          "been trained or tuned on: the videos were split into two halves, and each frame was scored by a "
          "model that had never seen its video. The fine-tuned model learned the videos it was trained on but "
          "found only 56% of the vehicles in new ones. SAM3 found 77%, so it became the main detector. Its "
          "misses are mostly small, dark or blurred: it finds 92% of the vehicles taller or wider than 80 "
          "pixels."),
    ("sub", "Pakistani CCTV clips"),
    ("p", "Two public CCTV clips from Pakistani junctions went through the whole pipeline, from video to near "
          "misses. Both clips are from the QUEST road-anomaly set [25], and neither could be used as it was. "
          "The Wah Cantt one had been filmed with a phone held up to a control-room monitor, so the picture "
          "wobbles by 5 to 15 pixels. We matched points on the scene from frame to frame and mapped every frame "
          "back onto one reference frame. The Lahore clip is a Safe City recording reposted as a phone video, "
          "and the post freezes twice to circle a crash. We cropped the camera picture out of it and cut the "
          "two frozen parts, which puts the clip back at its true speed."),
    ("p", "Nobody had measured ground points at either junction, so road markings of standard size had to do: "
          "lane dashes 3.0 m long on 3.65 m lanes in Lahore, and zebra stripes 1.0 m apart in Wah. Lahore "
          "needed one more step. Two lane lines tell you distances along the road and across it, but nothing "
          "about the angle between those two directions, so we fitted the points assuming the camera is level. "
          "The fence posts in the frame stand upright and parallel, which says it is. The results are in "
          "Table 2."),
    ("tbl", "Table 2: Pakistani CCTV clips audited with the full pipeline",
     ["Clip", "Place and camera", "Video", "Road users tracked", "Position error at held-out points",
      "Near misses"],
     [["Lahore (QUEST clip 11)", "A Safe City camera over a city road, reposted as a tall phone video",
       "7.6 s of real time, 608 x 830 pixels", "36: 13 pedestrians, 8 motorcycles, 8 cars, 4 three-wheelers, "
       "3 trucks", "0.23 m median, 0.51 m worst (10 points). Leaving out a whole marking at a time: 0.34 m "
       "median, none over 0.65 m", "2 among 80 close encounters: neither holds on "
       "review (a pickup sized as a truck)"],
      ["Wah Cantt (QUEST clip 14)", "A junction PTZ camera, filmed off the control-room monitor; every frame "
       "steadied to within 0.8 pixels", "96.5 s, 626 x 360 pixels, 20 frames a second", "221: 80 "
       "pedestrians, 71 motorcycles, 60 cars, 4 bicycles, 3 three-wheelers, 3 trucks", "0.19 m median, "
       "0.65 m worst (46 points). Leaving out a whole marking at a time: 0.25 m median, none over 0.65 m",
       "4 among 144 close encounters: 3 clear on the video, 1 unsure"]],
     [1.0, 1.5, 1.05, 0.95, 1.05, 0.95]),
    ("p", "We also checked each near miss by eye against the video. Lahore's two share one vehicle, a small "
          "Suzuki Ravi pickup. On every frame SAM3 scored it higher as a truck (median 0.94) than as a pickup "
          "(0.86), so the pipeline gave it a truck's 8.0 m footprint. With the 5.0 m pickup footprint the two "
          "pairs would need 0.58 s and 0.70 s to touch, more than 0.5 s, so neither counts as a near miss. In "
          "Wah, three are clear on the video: a motorcycle riding "
          "0.65 m behind a small truck at the same speed, two motorcycles crossing 0.46 s apart, and a car "
          "that would have hit the car in front had it braked 0.33 s later. The fourth is a person standing at "
          "a corner while a truck turned past. The person was tracked only after the truck had gone by, so the "
          "gap cannot be measured, and we mark it unsure. The rider rule of REQ-2.5 came out of this work. "
          "SAM3 boxes the rider of a motorcycle as a person, and before the rule a rider and their own "
          "motorcycle showed up in Lahore as a near miss."),
]

C["Product Functions"] = [
    ("p", "Section 4 gives each main function in detail, and the use case diagram in Appendix B "
          "({fig:usecases}) shows which user class uses which function. Here they are in the order a recording "
          "meets them."),
    ("p", "The system first takes in data: video files of any length, a live camera, a CSV of tracks or any of "
          "six open datasets, all converted to one track format in metres (Section 4.1). In a video it finds "
          "and tracks every road user, and places it on the ground through points the user marks on a frame "
          "(4.2). Then it prepares the motion. Each track is smoothed, speed and heading are worked out within "
          "the turning limit of the kinematic bicycle model, each road user gets a footprint, and encounters "
          "that cannot be measured reliably are set aside (4.3)."),
    ("p", "With the motion ready, every pair of road users is scanned for close encounters, and TTC and PET are "
          "computed for each one as baselines (4.4). The main job of the product comes next. For each "
          "encounter the system finds its risk margin, the smallest change in timing, braking or speed that "
          "turns it into a collision, and keeps the evidence with it (4.5). A sweep then replays the encounter "
          "with up to 120 small changes, which shows where and when a site gets closest to a crash (4.6). A "
          "scene what-if goes further: part of the traffic changes over a whole stretch, everyone else reacts, "
          "and the near misses of the two worlds are compared (4.7). Users can also type a question in plain "
          "English, like \"what if the cyclist came half a second earlier?\" (4.8)."),
    ("p", "Sites and near misses come out ranked, with risk maps drawn over real pictures, replays, and "
          "printable action sheets and incident reports (4.9 and 4.10). The system also checks its own results "
          "in two ways: a hand review of sampled near misses, and a comparison against conflicts that other "
          "researchers labelled (4.11 and 4.12). Last, when a possible crash turns up, it looks for the "
          "smallest change that would have avoided it and names the likely cause (4.12)."),
]

C["User Classes and Characteristics"] = [
    ("p", "Table 3 lists the user classes. The favoured one is the traffic engineer or Safe City operator, who "
          "has no programming background; we designed for that person first."),
    ("tbl", "Table 3: User classes",
     ["User class", "Who they are", "Functions they use most", "Skills"],
     [["Traffic engineer or Safe City operator (favoured)", "City traffic engineers; staff in Safe City and "
       "traffic police control rooms", "Add footage, run audits, site risk maps, control room, action sheet, "
       "incident reports", "Uses a web browser; knows traffic terms; no programming"],
      ["Road safety researcher or consultant", "University and consultancy researchers", "What-if lab, scene "
       "what-ifs, Find and Compare with CSV export, checks against labelled conflicts, batch audits from the "
       "command line", "Statistics; some Python"],
      ["Insurer or accident investigator", "Claims staff and investigators", "Find an encounter by place and "
       "time; printable incident report", "Uses a web browser"],
      ["Industrial or plant safety officer", "Safety staff at plants, ports and yards", "Add footage from "
       "their own camera; site page", "Uses a web browser"],
      ["Project team reviewer", "The four team members", "Hand review of sampled near misses with keyboard "
       "verdicts", "Trained on the method"],
      ["Administrator", "The project team, in this release", "Installation, batch audits of datasets, "
       "refreshing results, running the team copy on the server", "Python and the command line"]],
     [1.45, 1.55, 2.2, 1.3], {"split": True}),
]

C["Operating Environment"] = [
    ("p", "{fig:deployment} shows the deployment."),
    ("dfig", "deployment", "{fig:deployment}: Deployment diagram", 0.92),
    ("p", "In the usual setup one computer runs everything. The browser on it talks to the Python server over "
          "HTTP on 127.0.0.1, audit jobs run beside the server as separate processes, and all of them share the "
          "local disk. The other nodes in {fig:deployment} sit outside, and each has a single job. A camera "
          "feeds live audits, the dataset hosts are where downloads come from, the Groq API reads plain-English "
          "questions, and a Colab GPU runs SAM3."),
    ("p", "The team has a second copy of the same app on a small AWS server (EC2, in the Mumbai region), and all "
          "four of us use it at once. Caddy puts it behind an HTTPS address and a shared password. Within "
          "minutes of a verdict or an audit, a copy goes to a private Hugging Face dataset, so the work "
          "survives even if the server dies."),
    ("p", "On the server side the product needs Python 3.11 or later and the packages listed in "
          "requirements.txt (Section 3.3). We develop and test on Windows 10 and 11, and the team copy runs on "
          "Ubuntu Linux. Our reference machine is the team laptop, an Intel Core i5-8350U with 4 cores, 8 "
          "threads, 8 GB of RAM and no GPU at all. Everything after perception runs on that CPU. SAM3 is the "
          "exception: it is our most accurate detector, and it runs on a borrowed Google Colab GPU that sends "
          "only the boxes back."),
    ("p", "Leaving inD aside, the converted tracks and results of the six datasets take about 600 MB of disk. "
          "The raw downloads come to around 18 GB, and we only need them again if a dataset has to be "
          "converted a second time. On the client side any current desktop browser such as Chrome, Edge or "
          "Firefox will do, with nothing to install, and the pages open on a phone as well. The local copy "
          "needs no network, because server and browser are on one computer. The internet comes in only for "
          "downloading datasets, reaching the GPU detector and the optional language model, and opening the "
          "team copy. The server takes port 8050. Batch steps start as many worker processes as FYP_WORKERS "
          "says (4 by default), so other programs slow down while an audit runs."),
]

C["Design and Implementation Constraints"] = [
    ("b", [
        "**Zero budget.** The project pays for nothing. It runs on the team laptop, the free tiers of Google "
        "Colab, Groq and Hugging Face, and the AWS free-plan credit for the team copy.",
        "**CPU-only reference hardware.** All of the reasoning has to run on a laptop CPU. Detection is the "
        "only heavy neural step, and it may borrow a GPU.",
        "**Offline, batch analysis.** The system audits recordings that already exist. Real-time alerts, "
        "running inside cameras or on edge devices, and a link to live Safe City systems are out of scope [1].",
        "**Pretrained detectors.** Training a large detector from scratch is out of scope [1]. We use "
        "pretrained models and tune them on our own labelled Pakistani frames (Section 2.1).",
        "**Licences.** inD is licensed for research and may not be passed on, so it stays on our machine and "
        "is left out of any copy hosted for others. FLUID, pNEUMA, DhaTraX, Delhi NCR, Songdo and the QUEST "
        "road-anomaly set are CC BY 4.0 and are shown with their credit. Ultralytics YOLO is AGPL-3.0 and SAM3 "
        "comes with Meta's own licence, which matters for any commercial release (Section 6.2).",
        "**Privacy.** No face or number plate may reach any output, which is why road users are drawn from "
        "their tracks.",
        "**Physics.** Headings and sideways motion have to respect the turning limit of the kinematic bicycle "
        "model, and in the margin search a changed road user keeps its recorded path.",
        "**Technology.** Python does all the processing. The pages are plain HTML, CSS and JavaScript modules "
        "with no build step, and files on disk take the place of a database server.",
        "**Measurement limits.** Some gaps are smaller than the sensor can resolve, about 0.2 m from a drone "
        "and 0.5 m from a pole camera. Those are reported as too close to call.",
    ]),
]

C["User Documentation"] = [
    ("p", "The software comes with six guides. Some are Markdown files in the repository and some are pages "
          "inside the app. The README (README.md) covers installing, running an audit with one command, and "
          "every script in pipeline order. The web app has its own guide in webapp/README.md, which goes "
          "through each page and explains how the team copy is hosted. For people recording new footage there "
          "is a filming guide, docs/FILMING_GUIDE.md, on good camera views, marking and measuring ground "
          "points, and the privacy rules for footage. docs/DEMO.md is a walkthrough of the results that takes "
          "roughly five minutes. Inside the app itself, the Method page explains the audit in plain words, a "
          "sheet lists the keyboard shortcuts, and the API is documented at /api/docs. Finally, "
          "PROGRESS_REPORT.md lists each measured result next to the script that produced it."),
]

C["Assumptions and Dependencies"] = [
    ("sub", "Assumptions"),
    ("item", [
        ("A1", "The camera stays in one place and keeps the same zoom for the whole recording, as a pole camera "
               "or a hovering drone does. Footage shot off a screen is steadied first, which is what we did "
               "with the Wah clip."),
        ("A2", "The ground in view is flat enough for one homography to map it to metres."),
        ("A3", "A raised camera sees the main road users clearly enough for a pretrained detector. Small, dark "
               "or blurred road users are the ones it misses most."),
        ("A4", "Where a site cannot be measured on foot, ground points may be placed from standard road "
               "markings and checked against vehicles of known size (Section 2.1)."),
        ("A5", "In a margin replay the other road user keeps its recorded motion. A margin therefore measures "
               "how close an encounter came and does not predict what would have happened next."),
    ]),
    ("sub", "Dependencies"),
    ("item", [
        ("D1", "The open datasets stay available from their hosts: FLUID [14] on Figshare; inD [15] through "
               "levelXdata; pNEUMA [16], DhaTraX [17], Delhi NCR [18], Songdo [19] and the QUEST road-anomaly "
               "set [25] on Zenodo."),
        ("D2", "Ultralytics YOLO, the SAM3 and UVH-26 weights on Hugging Face, and the Python packages of "
               "Section 3.3 stay available."),
        ("D3", "Groq's free API serves the optional language-model reader. The rule-based reader takes over "
               "when it is down."),
        ("D4", "Google Colab lends a GPU for SAM3; Kaggle is tried when Colab is busy, and a laptop detector "
               "takes over when neither answers. The team copy depends on its AWS server and on Hugging Face "
               "for backups."),
    ]),
]

C["User Interfaces"] = [
    ("p", "The interface is a web app, served from the analyst's own computer or from the team copy, and "
          "opened in a browser. All pages share a few rules:"),
    ("b", [
        "A bar along the top holds the product name, the main pages (Overview, Control room, Find, Review, "
        "Clips, What if, Method) and buttons for adding footage, refreshing, shortcuts and the light or dark "
        "theme.",
        "Breadcrumbs below the bar tell the user where they are, for example Overview, Xuancheng, Junction FI.",
        "Road users are coloured footprints drawn from their tracks on one background picture: an aerial "
        "photo, or a camera still drawn through its calibration.",
        "Numbers carry a plain label and a unit (s, m or km/h). Colour is never used without text.",
        "Long jobs show stage, progress and speed and can be cancelled; errors appear in the page as a short "
        "note on what went wrong.",
        "Review pages work from the keyboard alone: 1 real, 2 tracking error, 3 unsure, N next case, P "
        "previous.",
        "Paper follows the same rules: each site's Latent Risk Report and replay page, its action sheet, and "
        "the one-page incident report.",
    ]),
    ("p", "The main screens of release 1.0 are in Figures {fignum:ui_add} to {fignum:ui_review}, printed in "
          "greyscale. {fig:ui_add} is the first step of the four-step Add footage wizard. The Overview "
          "({fig:ui_overview}) ranks sites by near misses per hour and suggests where each kind of user should "
          "start. On a site page ({fig:ui_site}) the near misses sit on the risk map over the aerial photo, with "
          "the closest calls listed alongside. {fig:ui_event} is a near-miss page: the real event plays beside "
          "its smallest colliding change, and the page carries the verdict buttons. The Control room "
          "({fig:ui_live}) plays recorded Dhaka CCTV back as if it were live and raises an alert at each near "
          "miss. {fig:ui_whatif} runs one stretch of traffic with and without a change and compares the near "
          "misses, and {fig:ui_review} is the hand review sheet, where verdicts are given from the keyboard."),
    ("fig", SHOT("ui_add"), 6.0, "{fig:ui_add}: Add footage"),
    ("fig", SHOT("ui_overview"), 6.0, "{fig:ui_overview}: Overview"),
    ("fig", SHOT("ui_site"), 6.0, "{fig:ui_site}: Site page"),
    ("fig", SHOT("ui_event"), 6.0, "{fig:ui_event}: Near-miss page"),
    ("fig", SHOT("ui_live"), 6.0, "{fig:ui_live}: Control room"),
    ("fig", SHOT("ui_whatif"), 6.0, "{fig:ui_whatif}: Scene what-if"),
    ("fig", SHOT("ui_review"), 6.0, "{fig:ui_review}: Hand review"),
]

C["Hardware Interfaces"] = [
    ("b", [
        "**Cameras.** The system does not talk to camera hardware directly. Video reaches it as files that "
        "OpenCV can read, such as MP4, from any camera: a phone, a drone, a pole camera or a CCTV export. "
        "The filming guide asks for 25 or 30 frames a second at 1080p, a camera 5 to 10 m up looking down "
        "at an angle, and a camera that stays fixed for the whole recording.",
        "**Live cameras.** Live input can be a network stream (RTSP or HTTP) or a USB webcam. Frames are read "
        "one at a time and recorded, and each ten minutes of recording is audited as a chunk unless the user "
        "picks another length.",
        "**GPU.** None is needed on the computer that runs the audit. SAM3 runs on a GPU borrowed from "
        "Google Colab or Kaggle, and the laptop detectors use a local CUDA GPU on their own when one is "
        "present.",
        "**Printer.** Reports go to the printer straight from the browser.",
    ]),
]

C["Software Interfaces"] = [
    ("p", "The software the product relies on, and the data passed across each interface, are listed in Table "
          "4."),
    ("tbl", "Table 4: Software interfaces",
     ["Component", "Version", "Data in and out", "Purpose"],
     [["Python", "3.11 or newer", "Runs every part of the system", "Runtime"],
      ["NumPy, SciPy, pandas", "2.0, 1.13, 2.2 or newer", "Arrays of tracks; tables of results",
       "Computation, smoothing, statistics"],
      ["SAM3 weights (Hugging Face)", "As released by Meta", "In: video frames and fifteen road-user "
       "names. Out: boxes, names and scores", "Main detector, run on a borrowed GPU"],
      ["Google Colab and Kaggle", "Free tiers, through their command-line tools", "Out: the video. In: "
       "the boxes, saved home at checkpoints", "GPU for SAM3"],
      ["Ultralytics (YOLO11 and ByteTrack)", "8.3 or newer", "In: video frames or boxes. Out: boxes, "
       "classes, track ids, scores", "Laptop detectors and tracking"],
      ["OpenCV", "4.9 or newer", "In: video files and streams. Out: frames", "Video decoding; homography "
       "fitting; steadying a shaking picture"],
      ["FastAPI and Uvicorn", "0.110 and 0.29 or newer", "In: HTTP requests. Out: JSON and files",
       "Web server and API"],
      ["Matplotlib and Pillow", "3.9 and 10.0 or newer", "Out: PNG drawings and background pictures",
       "Report figures and images"],
      ["Groq chat API (gpt-oss-120b)", "Online service", "Out: the question text only. In: a change in JSON "
       "(road user, kind of change, amount)", "Optional plain-English reader"],
      ["Hugging Face dataset (private)", "Online service", "Out: review verdicts and new audits from the "
       "team copy", "Backup of the team copy"],
      ["Open dataset files", "As published", "In: FLUID, inD, pNEUMA, DhaTraX, Delhi NCR and Songdo files, or "
       "any CSV of tracks", "Converted to the common track format"],
      ["Common track format", "Project format", "One compressed .npz file per recording (Section 4.1)",
       "The single input to the engine"],
      ["Result files", "Project formats", "CSV and JSON results, HTML reports, PNG drawings, CSV exports",
       "Read by the app and by other tools"]],
     [1.55, 1.15, 2.25, 1.55], {"split": True}),
]

C["Communications Interfaces"] = [
    ("b", [
        "**Browser to server:** HTTP on 127.0.0.1 (port 8050 unless changed), which means only the same "
        "computer can connect. Pages exchange JSON with the server's API, and its documentation is generated "
        "at /api/docs.",
        "**Uploads:** a video is sent in pieces, so one of any length survives a slow or broken connection. "
        "Each piece is written to the upload folder and the server joins them into one file.",
        "**GPU detector:** the video goes to a Colab or Kaggle session over HTTPS, and the boxes come back "
        "in batches as the run goes, so a session that ends early loses little.",
        "**Language model:** HTTPS to the Groq API, only when a key is set, and only the question text is "
        "sent.",
        "**Live camera:** RTSP or HTTP from the camera to the server, only when the user connects one.",
        "**Team copy:** the four of us reach the copy on the AWS server over HTTPS, through Caddy and a "
        "shared password. The server sends verdicts and new audits to a private Hugging Face dataset over "
        "HTTPS. Release 1.0 sends no e-mail and has no messaging.",
    ]),
]

# ------------------------------------------------------------------ section 4
FEATURES = [
    dict(name="Data Intake and Common Track Format", bo="BO-1", prio="High",
         why="Every later step reads the track files it writes.",
         desc="Every source of motion data ends up in one track format in metres, so no later step has to "
              "care where a recording came from.",
         sr=[("The administrator runs the converter for one of the open datasets.",
              "The system reads and checks the source files, then writes one track file for each recording."),
             ("A user uploads a CSV file of tracks through Add footage.",
              "The system checks its columns, converts the rows and starts the audit."),
             ("The source has gaps, jumps or a clock that stops.",
              "The system repairs what it can. Rows it cannot place in time are left out, and it reports how "
              "many and why.")],
         reqs=["The system shall store every recording in one common track format, one compressed file per "
               "recording. For each road user and frame the file holds the position x, y in metres, the "
               "velocity in m/s, the heading, and a flag saying whether the row was measured or filled in. "
               "For each road user it holds the original id, a common class (car, bus, truck, motorcycle, "
               "bicycle, three-wheeler, pedestrian or other), the source's own label, and the footprint "
               "length and width.",
               "The system shall convert each of the six open datasets (FLUID, inD, pNEUMA, DhaTraX, Delhi NCR "
               "and Songdo) into the common format.",
               "The system shall accept a CSV file of tracks that gives, for each road user and moment, an id, "
               "a time or frame number, and x, y in metres, plus the class and size when the file has them.",
               "Before any other step, the system shall bring tracks sampled at different instants onto one "
               "shared clock.",
               "The system shall find rows that cannot be placed in time, such as rows that all carry one "
               "frozen timestamp, leave them out, and report how many there were.",
               "The system shall read a large dataset straight from its compressed archive, without unpacking "
               "it to disk.",
               "Dataset downloads shall resume after an interruption and shall be checked against the "
               "published checksums."]),
    dict(name="Perception for Camera Footage", bo="BO-1 and BO-7", prio="High",
         why="Camera footage, such as Safe City CCTV, is what the product is built to audit.",
         desc="Turns video from a camera, as a file or a live stream, into tracks in metres. A pretrained "
              "detector finds the road users in each frame, ByteTrack links them from frame to frame, and a "
              "homography maps each image position to the ground. Section 2.1 shows it at work on two "
              "Pakistani CCTV clips.",
         sr=[("The user opens Add footage and chooses video files, or types in a live camera address.",
              "The system uploads the files in pieces and shows a frame from the video."),
             ("The user clicks ground points on the frame and types in their positions in metres.",
              "The system fits the homography and shows its position error in metres."),
             ("The user picks the detector and how many frames to skip, and starts.",
              "The system queues the job and shows its stage and speed."),
             ("Detection and tracking finish.",
              "The system writes the tracks in the common format, deletes the uploaded video unless asked to "
              "keep it, and carries on with the audit.")],
         reqs=["The system shall find road users in every analysed frame with SAM3 [23], by asking it for "
               "fifteen kinds of road user by name: car, van, pickup truck, truck, bus, motorcycle, bicycle, "
               "auto rickshaw, motorcycle rickshaw, loader rickshaw, cycle rickshaw, donkey cart, tractor, "
               "handcart and person. Detections that score 0.40 or more shall be kept.",
               "SAM3 shall run on a GPU borrowed from Google Colab, or from Kaggle when Colab does not answer. "
               "Only the boxes shall come back to the computer running the audit, and a detection run that is "
               "cut off shall carry on from its last checkpoint.",
               "When no GPU answers, the system shall detect on the computer's own processor with YOLO11n [6] "
               "merged with UVH-26 [7] and YOLO-World [24] for South Asian vehicles. YOLO11n on its own shall "
               "stay available as the fastest choice.",
               "The system shall link detections across frames into tracks with ByteTrack [8].",
               "A person who moves with a motorcycle, bicycle or rickshaw (within 4 m of it, at nearly its "
               "velocity, for at least half the time both are tracked) shall be treated as its rider and "
               "shall not appear as a pedestrian. A person who keeps moving faster than 4 m/s (14 km/h) with "
               "no vehicle found under them shall be kept as a motorcycle.",
               "The system shall map image positions to metres on the ground with a homography fitted from "
               "at least four ground points that the user marks on a frame. Their positions may be measured "
               "on site or taken from road markings of standard size.",
               "The system shall measure the homography's position error in metres, at check points that "
               "were not used to fit it or, when there are none, by leaving out each fitting point in turn, "
               "and shall show the error to the user.",
               "The system shall read video files of any length and live streams (RTSP, HTTP or a webcam). A "
               "live stream shall be recorded and audited in chunks of a set length, ten minutes by default.",
               "The system shall let the user analyse every n-th frame, to trade detail for speed.",
               "The system shall be able to steady a recording whose picture shakes, such as a camera filmed "
               "off a control-room screen, by mapping every frame onto one reference frame before detection.",
               "The system shall delete an uploaded video once its tracks exist, unless the user ticked "
               "\"keep the video\"."]),
    dict(name="Kinematic State and Data-Quality Gates", bo="BO-2", prio="High",
         why="Margins measured on jittery or broken tracks would be wrong.",
         desc="Turns raw tracks into smooth motion that a real road user could make, and decides which "
              "encounters can be measured at all.",
         sr=[("Tracks arrive from Feature 4.1 or 4.2.",
              "The system smooths them, works out speed and heading, and gives each road user a footprint."),
             ("During the scan, an encounter fails a data-quality gate.",
              "The system sets it aside and counts it under the reason it failed.")],
         reqs=["The system shall smooth positions with a Kalman filter and a Rauch-Tung-Striebel smoother [9], "
               "and take each velocity from the smoothed track.",
               "The system shall take each road user's heading from its motion. The heading shall never turn "
               "faster than the kinematic bicycle model [11] allows for that class at that speed.",
               "The system shall give each road user a footprint rectangle: its measured length and width "
               "when the source gives them, and otherwise a nominal size for its class.",
               "The system shall set aside, and count by reason, every encounter between two people on foot "
               "(walking close together is normal), and every encounter in which the two footprints already "
               "overlap in the recording, a track runs backwards, a road user is tracked for less than 2 s, or "
               "the closest gap is smaller than the sensor can resolve (0.2 m for drones, 0.5 m for pole "
               "cameras).",
               "For pole-camera footage, the system shall report how far from the camera encounters can be "
               "measured reliably."]),
    dict(name="Conflict Scan and Baseline Safety Measures", bo="BO-6", prio="High",
         why="The risk margin is judged against these baselines.",
         desc="Lists every close encounter and works out the two standard surrogate safety measures, time to "
              "collision (TTC) [20] and post-encroachment time (PET) [21]. They are the baselines we compare "
              "the risk margin with, and they let us check the system against conflicts that other people "
              "labelled.",
         sr=[("An audit reaches the scan stage.",
              "The system looks at every pair of road users present at the same time and writes the list of "
              "candidate encounters, each with its TTC, PET, closest gap and conflict type.")],
         reqs=["The system shall examine every pair of road users present at the same time in a recording and "
               "record, for each pair, the minimum two-dimensional TTC between their oriented footprints, the "
               "closest gap, and the time of closest approach.",
               "The system shall compute PET for every pair whose paths cross, with the entry and exit times "
               "interpolated between frames.",
               "The system shall label each encounter as rear end, angle, sideswipe or head on.",
               "The system shall flag an encounter by TTC when its TTC is 2 s or less and by PET when its PET "
               "is 1 s or less, and show both flags beside every near miss.",
               "For dense recordings, the system shall let the user limit the margin search to the most "
               "critical pairs (the Athens and Dhaka audits used 4,000 per recording)."]),
    dict(name="Risk Margin Search", bo="BO-3 and BO-4", prio="High",
         why="This is the project's main contribution.",
         desc="For each encounter, one road user is replayed with one change while "
              "the other does exactly what it did in the recording, and the change is shrunk by bisection "
              "until the two footprints just stop touching. Three kinds of change are tried: arriving earlier "
              "or later, braking later (only where the road user really braked), and going faster or slower.",
         sr=[("An audit reaches the margin stage.",
              "For every candidate pair, the system tries each change in both directions on both road users "
              "and records the smallest one that causes contact, together with its evidence."),
             ("The smallest timing or braking change is 0.5 s or less.",
              "The system marks the encounter as a near miss and ranks it by its margin."),
             ("No change within the search range causes contact.",
              "The system records the encounter as one that resolves without a collision.")],
         reqs=["For every resolvable encounter, the system shall find for each of the two road users the "
               "smallest timing shift (earlier or later), the smallest braking delay and the smallest speed "
               "change (faster or slower) that makes their footprints touch.",
               "The search shall use bisection over each change, with the other road user following its "
               "recording exactly.",
               "The system shall check contact between the two footprint rectangles in continuous time "
               "between frames.",
               "The system shall try a braking delay only on a road user that really braked in the recording.",
               "The system shall call an encounter a near miss when a timing change of at most 0.5 s, or a "
               "braking delay of at most 0.5 s, causes contact. Speed changes shall be reported for every "
               "encounter but shall not count toward this definition.",
               "For every encounter the system shall keep an evidence record listing each change it tried, the "
               "moment of contact, and each contact decision taken along the way.",
               "Once a road user's track has ended, the system shall not let that road user cause a collision.",
               "Near-miss counts shall also be reported with the line at 0.25 s and at 1 s, to show how much "
               "the 0.5 s choice matters."]),
    dict(name="What-If Sweep: Where and When", bo="BO-5", prio="High",
         why="An engineer needs to know where on the ground a site is risky, and when in the recording.",
         desc="Replays every encounter under a fixed sweep of up to 120 small changes, and turns the ones "
              "that end in contact into a risk map and a list of risky moments for each site.",
         sr=[("The margin search for a recording finishes.",
              "The system sweeps every replayed encounter and stores each what-if that ends in contact, with "
              "its place and moment."),
             ("The user opens a site page.",
              "The system shows the risk map, the riskiest moments, and which changes and which road users "
              "the risk comes from.")],
         reqs=["The system shall try these changes on every replayed encounter: timing shifts of 0.1 to 1.0 s "
               "either way; speed changes of 1 to 10 km/h for each road user, starting 3 s before the riskiest "
               "moment; sideways drifts of 0.1 to 1.0 m to either side for each road user, eased in over 2 s; "
               "and braking delays of 0.1 to 1.0 s for each road user that braked.",
               "The system shall skip any drift that the road user could not make within the kinematic "
               "bicycle model's turning limit at its speed.",
               "The system shall weight each what-if that ends in contact by how ordinary its change is, on "
               "normal curves (spread 0.5 s for timing and braking, 2.5 km/h for speed, 0.3 m for drift), and "
               "add the weights up into a risk score.",
               "The system shall produce for each site a risk map on squares of ground (5 m, smaller on narrow "
               "roads), the riskiest 2-second moments, and the share of the risk that comes from each kind of "
               "change and each pair of road-user classes.",
               "The system shall present the risk score as a ranking of places and moments, labelled so that "
               "nobody can read it as a number of crashes."]),
    dict(name="World Model and Scene What-If", bo="BO-3 and BO-5", prio="Medium",
         why="It answers questions about a whole scene, such as a speed limit, that go beyond single "
             "encounters.",
         desc="Runs a whole stretch of a recording again with part of its traffic changed and every road user "
              "reacting, then compares the near misses with the same stretch run without the change. It "
              "answers questions such as \"what happens here if every motorcycle rides 5 km/h slower?\"",
         sr=[("The user opens What if and picks a site, a recording, a stretch, the road users to change and "
              "the change (slower by some km/h, a speed cap, or a share of their own speed).",
              "The system queues a job that builds both worlds and audits each one."),
             ("The job finishes.",
              "The system plays both worlds side by side on one clock and shows the near misses that are new "
              "and the ones that are gone, the speeds, the contacts the model could not avoid, and the chance "
              "that the difference is luck.")],
         reqs=["With no change, the world model shall reproduce the recording to within 0.01 m for every road "
               "user.",
               "Every road user shall keep its recorded path, and its recorded timetable along that path, "
               "while nobody is in its way.",
               "Every half second, the system shall predict each footprint 0.2 to 3.2 s ahead and, for each "
               "conflict it predicts, make one road user give way. A follower shall follow its leader with "
               "the Intelligent Driver Model [10] fitted for its city and class. At a crossing, the road user "
               "that reaches the shared ground first shall go first.",
               "A road user shall be able to move sideways off its recorded path to avoid a conflict: by at "
               "most 1.5 m for cars and motorcycles, 1.2 m for three-wheelers and 1 m for buses, trucks, "
               "cyclists and pedestrians, within the kinematic bicycle model's limits, and only onto ground "
               "that road users of its kind used in the recording.",
               "A road user that gave way shall speed up again at a comfortable rate and rejoin its timetable "
               "later, without jumping.",
               "The system shall audit both worlds with the same pipeline, compare their near misses pair by "
               "pair, give the chance of a split at least as uneven under a two-sided sign test, and say "
               "plainly when the difference could be chance.",
               "The system shall show the contacts the model could not avoid in each world, so a user can see "
               "when the model is out of its depth.",
               "Only changes that slow road users down shall be offered: a road user sped up on its recorded "
               "path has no way past the one in front of it (TBD-1)."]),
    dict(name="Plain-English What-If", bo="BO-5", prio="Medium",
         why="It lets a user with no technical training put a question to the engine.",
         desc="A question typed in plain words, for example \"what if the cyclist came half a second "
              "earlier?\", becomes a formal change (through a language model, or a rule-based reader when no "
              "key is set). The physics engine then answers it.",
         sr=[("The user types a what-if on a near-miss page.",
              "The system shows the change it understood, replays it, and reports whether and when the two "
              "road users touch."),
             ("The question cannot be read.",
              "The system says so, and the what-if lab stays open for the same change.")],
         reqs=["The system shall translate a plain-English what-if into a formal change: which road user, "
               "which kind of change, how much, and from when.",
               "The language model shall only translate the question. Whether a collision happens shall be "
               "decided by the physics engine.",
               "The system shall show the user the formal change it understood, next to the answer.",
               "When no language-model key is set, or the service fails, the system shall use a rule-based "
               "reader for the common phrasings.",
               "The system shall send only the text of the question to the language-model service."]),
    dict(name="Reports, Replay and Action Sheet", bo="BO-5", prio="High",
         why="The reports are what a traffic authority acts on.",
         desc="Gives each site its results in forms a person can act on: a ranked report, an animated replay, "
              "an action sheet in plain words, printable incident reports and CSV exports.",
         sr=[("An audit finishes.",
              "The system writes the report, the replay page and the action sheet for the site."),
             ("The user clicks Print report, Incident report or CSV.",
              "The system opens a printable page or downloads the file.")],
         reqs=["The system shall produce for each site a Latent Risk Report that opens with one sentence of "
               "the form \"In H hours of video this site came within half a second of a collision N times, "
               "about M an hour\", then ranks the near misses by margin and draws the worst ones from above.",
               "The system shall produce an animated replay of each near miss that shows what happened beside "
               "the smallest change that makes it a collision, with the distance between the two road users "
               "over time.",
               "The system shall produce an action sheet for each site that names its three biggest problems "
               "in plain words: how often, where and when each happens, how sure the result is, what to check "
               "on site, and the measures engineers usually consider for that kind of conflict, named as in "
               "the FHWA Proven Safety Countermeasures [22].",
               "The system shall print a one-page incident report for any near miss: three pictures, the key "
               "numbers, and the change that would have turned it into a crash.",
               "The system shall export any filtered list of near misses to CSV.",
               "Every report shall carry the limits of the method, one of them being that a margin measures "
               "how close an encounter came."]),
    dict(name="Web Application", bo="BO-5", prio="High",
         why="It is how every user class reaches the results.",
         desc="Puts the whole audit in one place that a traffic inspector can work in, from adding footage to "
              "reviewing what it found.",
         sr=[("The user opens the app.", "The Overview page ranks every site."),
             ("The user clicks a site.", "The Site page shows its risk map, closest calls and recordings."),
             ("The user clicks a near miss or an alert.",
              "The Near-miss page replays it, with the what-if lab beside it."),
             ("The user starts an audit or a what-if.",
              "The job runs in the background, and Audits running shows how far it has got.")],
         reqs=["The system shall provide an Overview page that ranks every audited site by near misses per "
               "hour, with its picture and what drives its risk.",
               "The system shall provide a Site page with the risk map and every near miss drawn on the "
               "picture of the place, the closest calls, and every recording.",
               "The system shall provide a Control room page that replays the recordings of a city as camera "
               "feeds at 1x to 16x and adds an alert to a list the moment each near miss happens. Clicking an "
               "alert shall open that near miss.",
               "The system shall provide a Near-miss page with a what-if lab, in which the user picks the road "
               "user, the kind of change and its size, and the replay updates within one second.",
               "The system shall provide Find (every near miss in one table, filtered by place, road users, "
               "closeness and cause), Compare (up to four sites side by side), Clips (every recording and how "
               "far its audit has got) and Method (the method in plain words).",
               "The system shall provide an Add footage wizard in four steps (what you have, place and "
               "camera, settings, start) for video files, a live camera or a CSV of tracks.",
               "The system shall run audits and what-ifs as background jobs, one at a time and each in its own "
               "process, so that closing the page does not stop them, and shall show each job's stage and "
               "speed with a cancel button.",
               "The system shall reload its results from disk when the user presses refresh, without a "
               "restart.",
               "The system shall have a public mode that leaves out inD and switches off adding footage and "
               "running what-ifs.",
               "The system shall offer a 3D view of any recording: road users as blocks with their footprint "
               "and a typical height for their class, standing on the picture of the place, which the user "
               "can turn, zoom and play like the flat view.",
               "The system shall run as one shared copy for the team on a server, reached over HTTPS behind a "
               "shared password, and shall copy the team's verdicts and new audits off the server within "
               "minutes."]),
    dict(name="Hand Review", bo="BO-6", prio="Medium",
         why="It is the human check on whether the near misses are real.",
         desc="Lets the team judge by eye whether the near misses the system finds are real. In release 1.0 "
              "we reviewed all 59 sampled near misses: 48 were judged real, 9 were tracking errors and 2 were "
              "left as unsure.",
         sr=[("A reviewer opens Review and presses Start reviewing.",
              "The system opens the first case of the sample that nobody else has open."),
             ("The reviewer presses 1, 2 or 3.", "The system saves the verdict and moves on."),
             ("The reviewer presses Write to review sheet.",
              "The system writes every verdict into the review sheet.")],
         reqs=["The system shall draw a random sample of near misses across sites into a review sheet (59 "
               "cases in release 1.0).",
               "The system shall let a reviewer step through the cases with keyboard verdicts (1 real, 2 "
               "tracking error, 3 unsure, N next, P previous), with an optional note and name.",
               "The system shall save each verdict the moment it is given, and write all verdicts into the "
               "review sheet (CSV) with one button.",
               "The system shall display how far the review has got: the number of cases reviewed and how many "
               "got each verdict.",
               "When several reviewers work at once, the system shall give each of them a case that no one "
               "else has open."]),
    dict(name="Evaluation and Possible Crashes", bo="BO-6", prio="Medium",
         why="These checks are what make the results worth trusting.",
         desc="The checks that keep the system honest: tests whose answers are known in advance, a comparison "
              "with conflicts labelled by other people, and a test of the fitted physics in a city it was not "
              "fitted on. The feature also flags possible real crashes in the footage for a person to check, "
              "and works out what would have prevented each one.",
         sr=[("The administrator runs the tests.", "Each test prints PASSED or FAILED."),
             ("The administrator runs a comparison script.",
              "The system writes the agreement figures to a results file.")],
         reqs=["The system shall include known-answer tests for TTC, PET, the smoother, the margin search, the "
               "drift what-if, the homography and the rider rule, each printing PASSED or FAILED.",
               "The system shall compare its baseline with FLUID's 855 labelled conflicts and with the "
               "conflicts that FLUID's authors labelled on inD and Songdo, reporting agreement on TTC, on "
               "conflict type, and how many of them it finds.",
               "The system shall fit the car-following constants on some cities and test them on a city they "
               "were not fitted on.",
               "The system shall flag a possible crash when two road users that were apart closed at 2 m/s or "
               "more, one of them lost at least 3 m/s within 0.6 s, and both then stood still for at least "
               "2 s. The flag is for a person to check, and the system shall never report it as a confirmed "
               "crash.",
               "For every possible crash, the system shall search back from crash to no crash. Carrying the "
               "motion on straight from the instant before contact, it shall find the smallest single change "
               "(arriving earlier or later, braking earlier, going slower or faster, keeping further to one "
               "side) and the cheapest pair of changes, one for each road user, that would have kept the two "
               "apart. From these it shall name the likely cause and say how common the same pattern is among "
               "the site's near misses."]),
]

C["Performance Requirements"] = [
    ("p", "The product audits recordings offline, so its performance requirements are about turnaround. Each "
          "target is followed by the value we measured in release 1.0, on the reference laptop or, for SAM3, "
          "on a free Colab T4 GPU."),
    ("item", [
        ("PR-1", "SAM3 shall analyse at least one frame every 2 s (measured: 1.8 s a frame on the Wah clip). "
                 "The laptop detectors shall manage at least 2 frames a second with YOLO11n alone and at least "
                 "0.5 with the South Asian merge (measured: about 7, and 0.8 to 2.2)."),
        ("PR-2", "The margin search shall take at most 0.5 s per encounter on average (measured: 0.1 to 0.3 s)."),
        ("PR-3", "In the what-if lab the replay shall redraw in under 1 s after the user changes something "
                 "(measured: about 0.05 s)."),
        ("PR-4", "A one-minute video shall show up as a new site within 10 minutes of its upload when the "
                 "default laptop detector is used (measured: 290 s for a 54-second video)."),
        ("PR-5", "Every page shall load in under 3 s. The server makes that possible by cutting the results "
                 "into small files, one set for each page."),
        ("PR-6", "Batch steps shall use all the processor cores, with FYP_WORKERS setting how many worker "
                 "processes start. A run that gets interrupted shall carry on from where it stopped and leave "
                 "finished work alone."),
    ]),
    ("p", "Why these numbers? A laptop and a free GPU are all the product may count on, and detection is the "
          "slow step: with SAM3, an hour of 30 frame-a-second video sampled every tenth frame needs about five "
          "hours of GPU time. The laptop detectors are faster but miss more road users. Real-time processing "
          "is out of scope [1]."),
]

C["Safety Requirements"] = [
    ("item", [
        ("SR-1", "A near miss shall be shown as a measure of how close an encounter came. The product shall "
                 "not put a number on future crashes. We tried extreme value theory on these data for that, "
                 "and it gave no usable estimate."),
        ("SR-2", "Results are for safety analysis only. The Method page and every report shall say they must "
                 "not be used for enforcement or to blame anyone [1]."),
        ("SR-3", "A possible crash (REQ-12.4) shall only ever appear as a case for a person to check."),
        ("SR-4", "Each scene what-if shall display its uncertainty together with any contacts the model was "
                 "unable to avoid (REQ-7.6 and REQ-7.7)."),
        ("SR-5", "Release 1.0 shall not send real-time alarms to road users or control rooms; the Control room "
                 "alerts are made from recorded footage."),
    ]),
]

C["Security Requirements"] = [
    ("item", [
        ("SE-1", "No face or number plate from the video shall appear in any output, and road users are drawn "
                 "from their tracks for that reason. For each site, the one photograph shown shall be a "
                 "background picture, either an aerial photo or a single still from the camera."),
        ("SE-2", "Once its tracks have been made, an uploaded video shall be deleted unless the user asked to "
                 "keep it. Deletion shall only ever happen inside the upload folder."),
        ("SE-3", "By default the server shall accept connections only from the same computer (127.0.0.1)."),
        ("SE-4", "Every file name in a request shall be checked against a strict pattern, so nothing outside "
                 "the results folders can be read."),
        ("SE-5", "API keys and tokens (Groq, Hugging Face, Kaggle) shall be read from environment variables "
                 "or the tools' own login files, and shall never be written to the project, a log or a page."),
        ("SE-6", "The team copy shall be reached only over HTTPS and behind a password. A copy open to anyone "
                 "shall run in public mode (REQ-10.9)."),
    ]),
    ("p", "Release 1.0 has no user accounts. The team copy is shared by the four of us behind one password; a "
          "copy for several organisations would need sign-in and roles."),
]

C["Software Quality Attributes"] = [
    ("item", [
        ("QA-1", "**Correctness.** Every measure shall be checked against answers known in advance and, where "
                 "they exist, against labels made by other people (Feature 4.12). Measured: on a hand-solved "
                 "crossing the timing margin equals the PET (0.40 s and 0.40 s); against FLUID's labels the "
                 "TTC differs by a median of 0.09 s; in our hand review, 48 of 59 sampled near misses were "
                 "judged real."),
        ("QA-2", "**Reproducibility.** Each number in the reports, the progress report and the paper shall be "
                 "produced by a script running on the stored results."),
        ("QA-3", "**Explainability.** For any near miss, a user shall be able to open its evidence record and "
                 "see the change, the contact moment and the contact checks behind it."),
        ("QA-4", "**Robustness.** Finished work shall survive a power cut or a crash. Every batch step, "
                 "run_all.bat and the GPU detector pick up where they stopped."),
        ("QA-5", "**Portability.** The system shall run on Windows and Linux with Python 3.11 or newer, and "
                 "make full use of a stronger machine when FYP_WORKERS is raised."),
        ("QA-6", "**Usability.** A traffic engineer with no programming skill shall be able to audit a new "
                 "video through the Add footage wizard, without the command line."),
        ("QA-7", "**Maintainability.** All data shall enter through the common track format, so adding a "
                 "dataset only means writing one new converter."),
        ("QA-8", "**Testability.** Before a release, the known-answer tests and the 49 end-to-end browser "
                 "checks of the app shall pass."),
    ]),
]

C["Business Rules"] = [
    ("item", [
        ("BR-1", "Only footage recorded with permission, or published under an open licence, may be audited."),
        ("BR-2", "inD data never leaves the team's machine and is left out of every copy given to others. Pages "
                 "that show a CC BY 4.0 dataset or clip carry its credit."),
        ("BR-3", "Only project team reviewers give hand-review verdicts, and each verdict carries the "
                 "reviewer's name."),
        ("BR-4", "A copy running in public mode shows its results to visitors, but nobody can add footage to it "
                 "or run what-ifs on it."),
        ("BR-5", "Results go out as near misses and margins only. We do not predict crashes from them, and we "
                 "do not blame any individual."),
        ("BR-6", "Every tool and service the project uses is free."),
    ]),
]

C["Other Requirements"] = [
    ("h2", "Data Requirements"),
    ("b", [
        "**Stored data:** common track files (.npz); conflicts, margins and sweeps (CSV and JSON); the small "
        "result files the app reads (JSON); camera files (JSON), each with its ground points, its background "
        "picture, and the place and licence of the footage; the boxes from the GPU detector (JSON lines); "
        "review verdicts (CSV); and uploads while they are being processed.",
        "**Volume:** about 600 MB of tracks and results for the six datasets without inD. Raw downloads of "
        "about 18 GB are kept only to convert a dataset again.",
        "**Retention:** tracks and results are kept, and an uploaded video is deleted after tracking (SE-2). "
        "Any result can be produced again from the tracks.",
        "**No database server:** every step reads and writes files, so any step can be run again on its own.",
    ]),
    ("h2", "Legal and Ethical Requirements"),
    ("b", [
        "**Dataset licences:** FLUID, pNEUMA, DhaTraX, Delhi NCR, Songdo and the QUEST road-anomaly set are "
        "CC BY 4.0 and are credited wherever they are shown. inD is for non-commercial research and may not "
        "be passed on. The UVH-26 models are Apache-2.0.",
        "**Software licences:** Ultralytics YOLO is AGPL-3.0, and the SAM3 weights come under Meta's own "
        "licence. A commercial release would need an Ultralytics enterprise licence, or detectors under "
        "permissive licences, and a check of the SAM3 terms.",
        "**Footage:** footage is used only with permission or under an open licence (BR-1), and the people in "
        "it are never identified (SE-1).",
        "**Use of results:** the results serve safety analysis. Using them for enforcement, or to blame "
        "someone, is ruled out (SR-2).",
        "**Honest reporting:** we write down every limit we know of, in the reports and in Section 2.7 of this "
        "document.",
    ]),
    ("h2", "Requirement Gathering Methodology"),
    ("p", "We used seven methods (Table 5), and two of them shaped this SRS more than the rest. First, data: "
          "we measured six real datasets before writing code that relied on them, which is how problems like "
          "Songdo's frozen clock and Dhaka's jittery pole-camera positions turned into requirements early. "
          "Second, a working prototype of every page. Whenever a prototype showed a requirement was wrong, we "
          "changed the requirement; REQ-2.5, REQ-5.5 and REQ-7.4 came about that way."),
    ("tbl", "Table 5: How the requirements were gathered",
     ["Method", "What it gave", "Requirements it shaped"],
     [["Problem and document study", "Road-safety records for Pakistan, the Safe City camera network, and "
       "surrogate safety practice (TTC, PET, SSAM)", "Product scope (Section 1.4); baselines in Feature 4.4"],
      ["Supervisor meetings and panel feedback", "Guidance from Dr. Khurram Jadoon and Engr. Ahsan Shah, "
       "including treating a scene as a set of event-level subproblems; the Presentation-I panel's request to "
       "aim at Pakistani traffic and to prove the method on open data first", "One encounter at a time "
       "(Feature 4.5); Pakistani CCTV clips (Section 2.1, BO-7); six datasets (REQ-1.2)"],
      ["Study of existing systems", "What TTC and PET tools, FLUID's labelled conflicts, adaptive stress "
       "testing and counterfactual video reasoning do and leave out", "The search for the smallest change, "
       "with evidence (REQ-5.1 to 5.6)"],
      ["Analysis of real data", "Measured problems in six open datasets: a frozen clock in Songdo, jittery "
       "pole-camera positions in Dhaka, boxes that overlap in dense traffic, tracking jumps of a few metres",
       "REQ-1.4, REQ-1.5, REQ-3.1, REQ-3.4, REQ-7.1"],
      ["User classes and scenarios", "Six user classes (Table 3), each with a scenario, such as a traffic "
       "officer who adds an hour of video and reviews the near misses afterwards", "Features 4.9 and 4.10; "
       "QA-6"],
      ["Prototyping and iteration", "A working version of every page, driven in a browser by 49 end-to-end "
       "checks, and the full pipeline run on Pakistani CCTV; requirements changed whenever a prototype showed "
       "a problem", "REQ-2.5 (riders were boxed as pedestrians on the Pakistani clips); REQ-5.5 (speed changes "
       "left out of the near-miss count after they tripled it with slow encounters); REQ-7.4 (steering added "
       "after braking alone failed in lane-less traffic)"],
      ["Known-answer cases", "Hand-solved examples written before the code, such as a crossing whose margin "
       "must equal its PET", "REQ-12.1; QA-1"]],
     [1.45, 2.75, 2.3], {"split": True}),
    ("h2", "Requirement-to-Design Mapping"),
    ("p", "Table 6 traces each group of requirements to its business objective, its component and modules, and "
          "the check that verifies it."),
    ("tbl", "Table 6: Requirement-to-design mapping",
     ["Requirements", "Objective", "Design component and modules", "Verified by"],
     [["REQ-1.1 to 1.7", "BO-1", "Data converters: tracks.py, convert_*.py, download_data.py",
       "Converter checks; compare_songdo.py"],
      ["REQ-2.1 to 2.11", "BO-1, BO-7", "Perception: perception.py, remote_detect.py, gpu/detect_remote.py, "
       "mark_points.py, pk_clips.py, pk_cameras.py; Add footage page; run_job.py",
       "test_perception.py; eval_pk.py; position error on the Pakistani clips (Table 2)"],
      ["REQ-3.1 to 3.5", "BO-2", "Kinematic state: kinematics.py; quality gates in run_margins.py and "
       "analyze_margins.py; camera_range.py", "test_kinematics.py"],
      ["REQ-4.1 to 4.5", "BO-6", "Conflict scan: ssm.py, scan_conflicts.py, fill_pet.py",
       "test_ssm.py; compare_fluid.py; compare_ind.py"],
      ["REQ-5.1 to 5.8", "BO-3, BO-4", "Margin search: margin.py, run_margins.py", "test_margin.py"],
      ["REQ-6.1 to 6.5", "BO-5", "What-if sweep: scene_audit.py", "test_margin.py (drift cases)"],
      ["REQ-7.1 to 7.8", "BO-3, BO-5", "World model: world.py, scenario.py, fit_idm.py; What if page",
       "validate_world.py"],
      ["REQ-8.1 to 8.5", "BO-5", "Plain-English reader: whatif.py, webapp/engine.py",
       "Example questions in the README"],
      ["REQ-9.1 to 9.6", "BO-5", "Reports: make_report.py, make_replay.py, plot_case.py, action_sheet.py",
       "Review of the generated reports"],
      ["REQ-10.1 to 10.11", "BO-5", "Web application: webapp/server.py, build.py, jobs.py, run_job.py, static "
       "pages, 3D view (view3d.js); team copy in deploy/", "49 end-to-end browser checks"],
      ["REQ-11.1 to 11.5", "BO-6", "Hand review: make_review.py; Review page", "Review sheet with 59 "
       "verdicts"],
      ["REQ-12.1 to 12.5", "BO-6", "Evaluation: test_*.py, compare_*.py, fit_idm.py, crash_flags.py, "
       "crash_reverse.py", "Result files in results/; test_crash_reverse.py"],
      ["PR-1 to PR-6", "BO-1, BO-4, BO-5", "perception.py, remote_detect.py, run_margins.py, webapp/engine.py, "
       "build.py", "Timings on the reference laptop and a Colab T4"],
      ["SR-1 to SR-5, SE-1 to SE-6", "All", "server.py, run_job.py, perception.py, report pages, deploy/",
       "Code review; public-mode check"],
      ["QA-1 to QA-8", "All", "tracks.py (one track format for all data), restartable batch steps and "
       "run_all.bat, test_*.py", "Known-answer tests; 49 end-to-end browser checks"],
      ["BR-1 to BR-6", "All", "server.py (public mode), deploy/ (the team copy), dataset credits on the pages",
       "Code review; public-mode check"],
      ["Research paper", "BO-8", "paper/ (outside this SRS)", "Supervisor review"]],
     [1.35, 0.95, 2.6, 1.6], {"split": True}),
    ("dfig", "components", "{fig:components}: Component diagram", 0.77),
    ("p", "The software components and the interfaces between them are drawn in {fig:components}. Each "
          "provided interface (a ball) plugs into the socket of the component that needs it: the web pages use "
          "the REST API, the API uses the job manager and the engine adapter, the engine adapter uses the "
          "plain-English reader, and the reader uses the outside chat API. The job manager starts the audit "
          "pipeline as a process of its own, perception asks the GPU detector for boxes, and the results "
          "builder turns what the pipeline writes into the files the pages read."),
]

C["Appendix A: Glossary"] = [
    ("tbl", None, ["Term", "Meaning"],
     [["Action sheet", "A one-page summary for each site of its three biggest problems in plain words, with what "
       "to check and the measures engineers usually consider."],
      ["Bisection", "A search that halves the range of a change at every step, to find the smallest change "
       "that still causes contact."],
      ["ByteTrack", "A multi-object tracker that links an object's detections across video frames."],
      ["CC BY 4.0", "Creative Commons Attribution licence: data may be reused as long as the source is "
       "credited."],
      ["Colab", "Google Colaboratory: notebooks that run in the cloud, with a free GPU for limited hours."],
      ["Common track format", "The project's single file format for motion: one compressed file per recording "
       "with every road user's position, velocity, heading, class and footprint in metres."],
      ["Counterfactual", "What would have happened if one thing had been different."],
      ["Encounter", "Two road users that come close to each other in a recording."],
      ["Evidence record", "The stored trail behind a result: each change tried, the moment of contact and every "
       "contact check."],
      ["Footprint", "The rectangle that a road user's body covers on the ground (length by width)."],
      ["Homography", "A mapping from the image to the ground plane, fitted from points whose image and ground "
       "positions are both known."],
      ["IDM", "Intelligent Driver Model: a car-following model that sets a follower's acceleration from its "
       "speed, its gap and its leader's speed."],
      ["IoU", "Intersection over union: how much two boxes overlap, from 0 (not at all) to 1 (exactly)."],
      ["Kinematic bicycle model", "A simple vehicle model that limits how sharply a road user can turn at a "
       "given speed."],
      ["Latent risk", "The danger a scene held without it ending in a crash."],
      ["LLM", "Large language model."],
      ["Near miss", "An encounter that a timing change or a braking delay of at most 0.5 s would have turned "
       "into a collision."],
      ["Open-vocabulary detector", "A detector that is told in words what to look for, so it can find kinds "
       "of object it was never trained on by name, such as a donkey cart."],
      ["PET", "Post-encroachment time: the time between one road user leaving a spot and the other arriving "
       "at it."],
      ["QUEST road-anomaly set", "A public set of road videos, many of them from Pakistani CCTV, published by "
       "researchers at QUEST, Nawabshah, under CC BY 4.0 [25]."],
      ["Registration", "Mapping every frame of a shaking video onto one reference frame, so the picture stays "
       "still."],
      ["Rider", "The person on a motorbike, bicycle or rickshaw. The detector boxes them as a person, and the "
       "system folds them into their vehicle."],
      ["Risk margin", "The smallest change to one road user's real motion that would have caused a collision."],
      ["Risk score", "The weighted count of what-ifs that end in contact, used to rank places and moments."],
      ["RTS smoother", "Rauch-Tung-Striebel smoother: a Kalman filter run forward and then backward over a "
       "whole track."],
      ["RTSP", "Real Time Streaming Protocol, used by network cameras."],
      ["Safe City", "A city camera network run by an authority such as the Punjab Safe Cities Authority."],
      ["SAM3", "Segment Anything Model 3, from Meta: given the name of a kind of object, it finds every object "
       "of that kind in an image."],
      ["SDP", "Senior Design Project."],
      ["Site", "One audited place, such as a junction or a stretch of road, with one or more recordings."],
      ["TBD", "To be determined; see Appendix C."],
      ["Three-wheeler", "A three-wheeled vehicle common in South Asia, such as an auto rickshaw (called a CNG "
       "where it runs on gas) or a motorcycle rickshaw."],
      ["TTC", "Time to collision: how long until two road users touch if both keep their speed and direction."],
      ["UVH-26", "An Indian traffic image dataset with detection models from IISc Bengaluru, covering 14 South "
       "Asian vehicle classes."],
      ["What-if sweep", "The fixed set of up to 120 small changes tried on every encounter."],
      ["World model", "The part of the system that runs a whole scene again with a change, every road user "
       "reacting."],
      ["YOLO", "You Only Look Once: a family of fast neural object detectors."]],
     [1.6, 4.9]),
]

C["Appendix B: Analysis Models"] = [
    ("p", "This appendix holds the analysis and design models of the system. The context diagram "
          "({fig:context}) and the high-level architecture ({fig:architecture}) are in Section 2.1, the "
          "deployment diagram ({fig:deployment}) is in Section 2.4, and the component diagram "
          "({fig:components}) is in Section 6.4. The models here are the use cases ({fig:usecases}), the data "
          "flow ({fig:dataflow}), the classes ({fig:classes}), the data model ({fig:er}), three sequence "
          "diagrams (Figures {fignum:seq_audit} to {fignum:seq_review}), two activity diagrams "
          "({fig:act_audit} and {fig:act_margin}) and two state machines ({fig:stm_job} and "
          "{fig:stm_encounter})."),
    ("p", "Every diagram is drawn to be printed in black and white. Neural parts, which learn from data, are "
          "shaded grey. Symbolic parts, which follow rules a person can read, are white. What the user sees "
          "has a thick border, and storage and systems outside the product have a dashed border."),
    ("sub", "B.1  Use cases"),
    ("p", "{fig:usecases} shows which actor reaches which use case. Most use cases are shared by traffic "
          "engineers and researchers. Insurers and investigators look up an encounter and print its incident "
          "report, and plant safety officers add footage from their own camera. Near misses are judged by hand "
          "by the project team reviewer, while the administrator runs batch audits and keeps the team copy "
          "running. The diagram also has three secondary actors, which the system calls on: the camera, the GPU "
          "notebook and the language model. Three dashed arrows join use cases to each other. Marking ground "
          "points extends Add footage, asking a what-if in plain English extends Inspect a near miss in the "
          "what-if lab, and Add footage always includes Run an audit."),
    ("dfig", "usecases", "{fig:usecases}: Use case diagram"),
    ("sub", "B.2  Data flow"),
    ("p", "{fig:dataflow} traces a single recording through the system. Read the top row from left to right, "
          "then the bottom row from right to left. Footage comes in from a pole camera, a drone or a live "
          "stream, or a ready-made track file comes in instead. Perception, the neural step, detects and tracks "
          "every road user and maps it onto the ground in metres. From the kinematic state onward the system "
          "holds only position, speed, heading and size for each frame, and no pixels. A change is then "
          "proposed, either by the system itself in the perturbation search or by a language model reading a "
          "plain-English what-if. In the counterfactual world one road user is replayed with that change while "
          "the other moves as recorded. The contact check tests the footprint rectangles in continuous time "
          "and logs every decision. The margin search keeps shrinking the change and running it again until it "
          "no longer causes contact, and what survives is the smallest change that would have caused a "
          "collision. At the end come the ranked risk report, the replay and the evidence trail."),
    ("dfig", "dataflow", "{fig:dataflow}: Data flow from footage to results"),
    ("sub", "B.3  Classes"),
    ("p", "{fig:classes} is the class diagram of the main parts of the code. Python modules that hold functions "
          "rather than objects are drawn as classes with the «module» keyword. The web application's "
          "classes are at the top and the engine's are below them, and the data they pass to each other, such "
          "as a job, a scenario, a recording, a road user's motion and its path, are classes of their own. The "
          "two neural classes are shaded grey."),
    ("dfig", "classes", "{fig:classes}: Class diagram", 0.93),
    ("p", "Read from the top, the first row holds the REST API (server.py), the job queue (jobs.py) and a "
          "Job, stored as jobs/<id>.json. The second has the engine adapter (engine.py), the job runner "
          "(run_job.py) and Scenario (scenario.py). The third is the plain-English reader (whatif.py), the "
          "audit pipeline (audit.py) and the world model (world.py). Motion and the margin search (both in "
          "margin.py) and Path (world.py) make up the fourth, and the bottom row is perception (perception.py), the "
          "conflict scan (scan_conflicts.py) and Recording (tracks.py). The reader and perception are the two "
          "grey ones."),
    ("sub", "B.4  Data model"),
    ("p", "{fig:er} is the data model as an entity-relationship diagram with crow's-foot ends. A site has "
          "recordings, and a camera calibration serves the recordings filmed through it. A recording has "
          "road-user tracks, encounters and scenarios. Each encounter joins two road users and has at most one "
          "possible-crash flag and at most one margin result, which in turn has many what-if results and at "
          "most one review verdict. Every entity is stored as files, as Section 6.1 describes."),
    ("dfig", "er", "{fig:er}: Data model (entity-relationship diagram)"),
    ("sub", "B.5  Sequence diagrams"),
    ("p", "Three core scenarios are drawn as sequence diagrams. Each one reads from top to bottom in time. The "
          "people and parts of the system involved stand along the top, each with a dashed lifeline below it, "
          "and a thin bar on a lifeline shows that the part is busy. A solid arrow is a call, a dashed arrow "
          "is its reply, and an arrow that turns back to its own lifeline is a step that a part does by "
          "itself. Frames group steps: loop repeats them, opt runs them only if the condition in square "
          "brackets is true, alt picks one of its parts, and par runs its parts together."),
    ("p", "{fig:seq_audit} is a traffic engineer adding footage, from the first POST /api/uploads to the new "
          "site in the ranked list."),
    ("dfig", "seq_audit", "{fig:seq_audit}: Sequence diagram: adding footage and running an audit", 0.88),
    ("p", "{fig:seq_ask} is an analyst asking a what-if in plain English through POST /api/ask."),
    ("dfig", "seq_ask", "{fig:seq_ask}: Sequence diagram: asking a what-if in plain English"),
    ("p", "{fig:seq_review} is the shared hand review, from GET /api/handreview to POST /api/handreview/write."),
    ("dfig", "seq_review", "{fig:seq_review}: Sequence diagram: the shared hand review"),
    ("sub", "B.6  Activity diagrams"),
    ("p", "{fig:act_audit} has three lanes: the user, the browser with the REST API, and the audit job "
          "(run_job.py, audit.py, build.py). Its margin-search action carries a rake, so {fig:act_margin} draws "
          "that action out in full."),
    ("dfig", "act_audit", "{fig:act_audit}: Activity diagram: auditing new footage"),
    ("dfig", "act_margin", "{fig:act_margin}: Activity diagram: the risk-margin search for one encounter"),
    ("sub", "B.7  State machines"),
    ("p", "{fig:stm_job} shows the life of an audit job. A job waits in the queue until no other job is "
          "running, then runs its stages in its own process; which stages it runs depends on what it was "
          "given. It ends as done or failed by its exit code, as cancelled by the user, or as interrupted if "
          "its process disappears, for example when the server restarts. A job that has ended is never run "
          "again: starting the audit again makes a new job, and the steps that are already up to date are "
          "skipped."),
    ("p", "{fig:stm_encounter} shows the life of one close encounter. The scan makes it a candidate and the "
          "margin search measures it. It is then set aside when a quality check fails, listed apart when it is "
          "too close to call, and becomes a near miss when a change of at most 0.5 s in timing or braking makes "
          "it collide. A near miss starts unreviewed. Keys 1, 2 and 3 judge it real, a tracking error or "
          "unsure; another key changes the verdict, and the same key again clears it."),
    ("dfig", "stm_job", "{fig:stm_job}: State machine diagram of an audit job"),
    ("dfig", "stm_encounter", "{fig:stm_encounter}: State machine diagram of a close encounter"),
]

C["Appendix C: To Be Determined List"] = [
    ("p", "One item is still open in release 1.0."),
    ("item", [
        ("TBD-1", "Letting a faster road user overtake a slower one in the world model, so that a scene "
                  "what-if can speed road users up as well as slow them down. Today a road user can only "
                  "brake behind the one in front, or steer around it within its limits (REQ-7.4 and "
                  "REQ-7.8)."),
    ]),
]


# =====================================================================================
# DOCUMENT MACHINERY
# =====================================================================================


def add_style(doc, name, base, size=None, bold=None, italic=None, before=None, after=None, line=None,
              align=None, left=None, hanging=None, keep_next=None, color=None, keep_together=None):
    st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    st.base_style = doc.styles[base]
    st.quick_style = True
    f, pf = st.font, st.paragraph_format
    if size is not None:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic
    if color is not None:
        f.color.rgb = RGBColor.from_string(color)
    if before is not None:
        pf.space_before = Pt(before)
    if after is not None:
        pf.space_after = Pt(after)
    if line == "single":
        pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    elif line is not None:
        pf.line_spacing = Pt(line)
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    if align is not None:
        pf.alignment = align
    if left is not None:
        pf.left_indent = Inches(left)
    if hanging is not None:
        pf.first_line_indent = Inches(-hanging)
    if keep_next is not None:
        pf.keep_with_next = keep_next
    if keep_together is not None:
        pf.keep_together = keep_together          # one requirement or item never breaks across two pages
    return st


def bullet_numbering(doc):
    """A one-level bullet list definition, added to the template's numbering part."""
    numbering = doc.part.numbering_part.element
    absnums = numbering.findall(qn("w:abstractNum"))
    aid = max(int(a.get(qn("w:abstractNumId"))) for a in absnums) + 1
    absel = parse_xml(
        '<w:abstractNum %s w:abstractNumId="%d"><w:multiLevelType w:val="singleLevel"/>'
        '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/>'
        '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="360" w:hanging="230"/></w:pPr>'
        '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/></w:rPr></w:lvl></w:abstractNum>'
        % (nsdecls("w"), aid))
    absnums[-1].addnext(absel)
    nid = max(int(n.get(qn("w:numId"))) for n in numbering.findall(qn("w:num"))) + 1
    numbering.append(parse_xml('<w:num %s w:numId="%d"><w:abstractNumId w:val="%d"/></w:num>'
                               % (nsdecls("w"), nid, aid)))
    return nid


def setup_styles(doc):
    add_style(doc, "SRS Body", "Normal", before=0, after=6, line=14.5)
    add_style(doc, "SRS Body Indent", "SRS Body", left=1.0)
    st = add_style(doc, "SRS Bullet", "SRS Body", after=3, left=0.32, hanging=0.2)
    numpr = st.element.get_or_add_pPr().get_or_add_numPr()
    numpr.get_or_add_ilvl().val = 0
    numpr.get_or_add_numId().val = bullet_numbering(doc)
    add_style(doc, "SRS Item", "SRS Body", after=4, left=0.75, hanging=0.75, keep_together=True)
    add_style(doc, "SRS Req", "requirement", before=0, after=5, line=14.5, left=1.92, hanging=0.92,
              keep_together=True)
    add_style(doc, "SRS Ref", "SRS Body", size=11, after=3, line=13, left=0.45, hanging=0.45, keep_together=True)
    add_style(doc, "SRS Sub", "SRS Body", size=12.5, bold=True, before=10, after=4, keep_next=True)
    add_style(doc, "SRS Figure", "Normal", before=8, after=2, line="single", align=WD_ALIGN_PARAGRAPH.CENTER,
              keep_next=True)
    add_style(doc, "SRS Caption", "Normal", size=10.5, italic=True, before=2, after=12, line="single",
              align=WD_ALIGN_PARAGRAPH.CENTER)
    add_style(doc, "SRS Table Caption", "SRS Caption", before=8, after=4, keep_next=True)
    add_style(doc, "SRS Table", "Normal", size=9.5, before=1.5, after=1.5, line="single")
    add_style(doc, "SRS Spacer", "Normal", size=4, before=0, after=4, line="single")


def add_runs(par, text):
    for part in re.split(r"(\*\*[^*]+\*\*)", fig_refs(text)):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            par.add_run(part[2:-2]).bold = True
        else:
            par.add_run(part)


TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize",
               "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar",
               "tblLook", "tblCaption", "tblDescription"]


def tblpr_put(tbl, el):
    tag = el.tag.split("}")[1]
    pr = tbl.tblPr
    old = pr.find(qn("w:" + tag))
    if old is not None:
        pr.remove(old)
    k = TBLPR_ORDER.index(tag)
    for child in pr:
        ctag = child.tag.split("}")[1]
        if ctag in TBLPR_ORDER and TBLPR_ORDER.index(ctag) > k:
            child.addprevious(el)
            return
    pr.append(el)


PAGE_ROOM = 8.0          # inches of a page a table may fill and still be kept on one page


def table_height(header, rows, widths, pt=9.5):
    """A rough height of a table in inches: lines of 9.5 pt Times wrapped in each cell, plus padding."""
    char, line = 0.47 * pt / 72.0, 1.17 * pt / 72.0
    total = 0.0
    for row in [header] + rows:
        tallest = 0.0
        for val, w in zip(row, widths):
            inner = w - 2 * 85 / 1440.0
            h = sum(max(1, math.ceil(len(part) * char / inner)) * line + 3 / 72.0
                    for part in str(val).split(chr(10)))
            tallest = max(tallest, h)
        total += tallest + 60 / 1440.0
    return total


class Writer:
    """Inserts blocks one after another, starting right after a given element."""

    def __init__(self, doc, after):
        self.doc, self.cur = doc, after

    def _par(self, style):
        p = OxmlElement("w:p")
        self.cur.addnext(p)
        self.cur = p
        par = Paragraph(p, self.doc._body)
        par.style = self.doc.styles[style]
        return par

    def p(self, text, style="SRS Body"):
        par = self._par(style)
        add_runs(par, text)
        return par

    def item(self, label, text, style="SRS Item"):
        par = self._par(style)
        par.add_run(label + ":\t")
        add_runs(par, text)
        return par

    def figure(self, path, width, caption, height=None):
        par = self._par("SRS Figure")
        if height:
            par.add_run().add_picture(path, height=Inches(height))
        else:
            par.add_run().add_picture(path, width=Inches(width))
        self.p(caption, "SRS Caption")

    def table(self, caption, header, rows, widths, indent=0.0, split=False):
        # split: the table may break across pages anywhere, except that the header stays with the first
        # row and the last row keeps company with the one before it, so no page ends on a lone header
        if caption:
            self.p(caption, "SRS Table Caption")
        t = self.doc.add_table(rows=1 + len(rows), cols=len(header))
        tbl = t._tbl
        self.cur.addnext(tbl)
        self.cur = tbl
        t.autofit = False
        total = int(round(sum(widths) * 1440))
        tw = OxmlElement("w:tblW")
        tw.set(qn("w:w"), str(total))
        tw.set(qn("w:type"), "dxa")
        tblpr_put(tbl, tw)
        if indent:
            ti = OxmlElement("w:tblInd")
            ti.set(qn("w:w"), str(int(round(indent * 1440))))
            ti.set(qn("w:type"), "dxa")
            tblpr_put(tbl, ti)
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement("w:" + edge)
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), "4")
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), "8C8C8C")
            borders.append(e)
        tblpr_put(tbl, borders)
        lay = OxmlElement("w:tblLayout")
        lay.set(qn("w:type"), "fixed")
        tblpr_put(tbl, lay)
        mar = OxmlElement("w:tblCellMar")
        for side, w in (("top", 30), ("left", 85), ("bottom", 30), ("right", 85)):
            e = OxmlElement("w:" + side)
            e.set(qn("w:w"), str(w))
            e.set(qn("w:type"), "dxa")
            mar.append(e)
        tblpr_put(tbl, mar)
        for j, w in enumerate(widths):
            t.columns[j].width = Inches(w)
        for i, row in enumerate([header] + rows):
            tr = t.rows[i]
            trpr = tr._tr.get_or_add_trPr()
            trpr.append(OxmlElement("w:cantSplit"))
            if i == 0:
                trpr.append(OxmlElement("w:tblHeader"))
            for j, val in enumerate(row):
                cell = tr.cells[j]
                cell.width = Inches(widths[j])
                lines = str(val).split("\n")
                par = cell.paragraphs[0]
                par.style = self.doc.styles["SRS Table"]
                add_runs(par, ("**%s**" % lines[0]) if i == 0 else lines[0])
                for extra in lines[1:]:
                    q = cell.add_paragraph(style="SRS Table")
                    add_runs(q, extra)
                if i == 0:
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:val"), "clear")
                    shd.set(qn("w:color"), "auto")
                    shd.set(qn("w:fill"), "D9D9D9")
                    cell._tc.get_or_add_tcPr().append(shd)
        n = len(rows) + 1
        if split:
            keep = sorted({0, max(0, n - 2)})
        elif table_height(header, rows, widths) < PAGE_ROOM:
            keep = range(n - 1)
        else:
            keep = sorted(set(range(min(3, n - 1))) | set(range(max(0, n - 3), n - 1)))
        for i in keep:
            for cell in t.rows[i].cells:
                for par in cell.paragraphs:
                    par.paragraph_format.keep_with_next = True
        self._par("SRS Spacer")

    def run(self, blocks):
        for i, b in enumerate(blocks):
            kind = b[0]
            if kind == "p":
                par = self.p(b[1])
                if i + 1 < len(blocks) and blocks[i + 1][0] == "tbl" and not blocks[i + 1][1]:
                    par.paragraph_format.keep_with_next = True     # a lead-in stays with its table
            elif kind == "b":
                for t in b[1]:
                    self.p(t, "SRS Bullet")
            elif kind == "item":
                for lab, t in b[1]:
                    self.item(lab, t)
            elif kind == "sub":
                self.p(b[1], "SRS Sub")
            elif kind == "h2":
                self.p(b[1], "Heading 2")
            elif kind == "ref":
                for k, t in enumerate(b[1], 1):
                    self.item("[%d]" % k, t, "SRS Ref").runs[0].text = "[%d]\t" % k
            elif kind == "fig":
                self.figure(b[1], b[2], b[3])
            elif kind == "dfig":                 # a diagram, placed at the size it was drawn (300 dpi),
                from PIL import Image            # or scaled a little (4th item) to share a page with its text
                with Image.open(DIAG(b[1])) as im:
                    width = im.size[0] / 300.0
                self.figure(DIAG(b[1]), width * (b[3] if len(b) > 3 else 1.0), b[2])
            elif kind == "tbl":
                self.table(b[1], b[2], b[3], b[4], **(b[5] if len(b) > 5 else {}))
            else:
                raise ValueError(kind)


def features(w):
    w.p("Section 4 is organised by system feature. The first four features (4.1 to 4.4) get the data "
        "ready, 4.5 to 4.8 make up the reasoning engine, and the last four cover what the user sees and how the "
        "results are checked. {fig:dataflow} in Appendix B shows how data flows through them.")
    for n, f in enumerate(FEATURES, 1):
        w.p(f["name"], "Heading 2")
        w.p("4.%d.1\tDescription and Priority" % n, "level 4").paragraph_format.keep_with_next = True
        w.p(f["desc"] + " Business objective" + ("s " if " and " in f["bo"] else " ") + f["bo"] + ".", "SRS Body Indent")
        w.p("**Priority: %s.** %s" % (f["prio"], f["why"]), "SRS Body Indent")
        w.p("4.%d.2\tStimulus/Response Sequences" % n, "level 4").paragraph_format.keep_with_next = True
        w.table(None, ["Stimulus", "Response"], [list(x) for x in f["sr"]], [2.45, 3.05], indent=1.0, split=True)
        w.p("4.%d.3\tFunctional Requirements" % n, "level 4").paragraph_format.keep_with_next = True
        for m, r in enumerate(f["reqs"], 1):
            w.item("REQ-%d.%d" % (n, m), r, "SRS Req")


def body_children(doc):
    return list(doc.element.body.iterchildren())


def text_of(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def style_of(el):
    ps = el.find("./" + qn("w:pPr") + "/" + qn("w:pStyle"))
    return ps.get(qn("w:val")) if ps is not None else ""


def find_par(doc, text, styles):
    for el in body_children(doc):
        if el.tag == qn("w:p") and style_of(el) in styles and text_of(el).strip() == text:
            return el
    raise KeyError(text)


def set_par_text(par, text, size=None, bold=None):
    for r in list(par.runs):
        r._r.getparent().remove(r._r)
    run = par.add_run(text)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    return run


def cover(doc):
    pars = doc.paragraphs
    t1 = next(p for p in pars if p.text.strip() == "Software Requirements Specification" and p.style.name == "Title")
    tfor = next(p for p in pars if p.text.strip() == "for" and p.style.name == "Title")
    tproj = next(p for p in pars if p.text.strip() == "<Project>")
    ver = next(p for p in pars if p.text.strip().startswith("Version 1.0"))
    prep = next(p for p in pars if p.text.strip().startswith("Prepared by"))
    org = next(p for p in pars if p.text.strip() == "<organization>")
    date = next(p for p in pars if p.text.strip() == "<date created>")

    # GIKI logo above the title
    logo_el = OxmlElement("w:p")
    t1._p.addprevious(logo_el)
    logo = Paragraph(logo_el, doc._body)
    logo.style = doc.styles["Normal"]
    logo.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    logo.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    logo.paragraph_format.space_after = Pt(6)
    logo.add_run().add_picture(LOGO, height=Inches(0.8))

    t1.paragraph_format.space_after = Pt(6)
    tfor.paragraph_format.space_before = Pt(0)
    tfor.paragraph_format.space_after = Pt(6)
    set_par_text(tproj, TITLE, size=24)
    tproj.paragraph_format.space_before = Pt(0)
    tproj.paragraph_format.space_after = Pt(18)
    set_par_text(ver, "Version " + REVISIONS[-1][2])
    ver.paragraph_format.space_after = Pt(10)

    def byline_after(anchor, text, size=12.5, bold=True, after=1, before=0):
        el = OxmlElement("w:p")
        anchor._p.addnext(el)
        q = Paragraph(el, doc._body)
        q.style = doc.styles["ByLine"]
        set_par_text(q, text, size=size, bold=bold)
        q.paragraph_format.space_before = Pt(before)
        q.paragraph_format.space_after = Pt(after)
        return q

    set_par_text(prep, "Prepared by")
    prep.paragraph_format.space_after = Pt(3)
    last = prep
    for name in TEAM:
        last = byline_after(last, name)
    last = byline_after(last, "Supervisor: Dr. Khurram Jadoon", before=10)
    last = byline_after(last, "Signature: ", size=11.5, bold=False, before=2, after=2)
    last.add_run().add_picture(SIGN, height=Inches(0.62))
    last = byline_after(last, "Co-Supervisor: Engr. Ahsan Shah")
    set_par_text(org, "Bachelor of Science in Artificial Intelligence (2023-2027)", size=12)
    org.paragraph_format.space_before = Pt(12)
    org.paragraph_format.space_after = Pt(1)
    q = byline_after(org, "Faculty of Computer Science and Engineering (FCSE)", size=12)
    byline_after(q, "Ghulam Ishaq Khan Institute of Engineering Sciences and Technology (GIKI)", size=10.5)
    set_par_text(date, DATE, size=12.5)
    date.paragraph_format.space_before = Pt(12)


def headers(doc):
    for s in doc.sections:
        for part in (s.header, s.first_page_header, s.even_page_header):
            for par in part.paragraphs:
                for r in par.runs:
                    if "<Project>" in r.text:
                        r.text = r.text.replace("<Project>", "Latent Risk Auditor")
        for part in (s.header, s.first_page_header):
            for par in part.paragraphs:
                tabs = [r for r in par.runs if r.text == "\t"]
                if tabs and par.text.count("\t") > 1:
                    tabs[0]._r.getparent().remove(tabs[0]._r)
        # the template splits "<Project>" across runs in some headers
        for par in s.header.paragraphs:
            runs = par.runs
            for k in range(len(runs) - 2):
                if runs[k].text.endswith("<") and runs[k + 1].text == "Project" and runs[k + 2].text.startswith(">"):
                    runs[k].text = runs[k].text[:-1]
                    runs[k + 1].text = "Latent Risk Auditor"
                    runs[k + 2].text = runs[k + 2].text[1:]


def revision_history(doc):
    t = doc.tables[0]
    for j, wdt in enumerate((1.15, 1.45, 3.05, 0.85)):
        t.columns[j].width = Inches(wdt)
        for row in t.rows:
            row.cells[j].width = Inches(wdt)
    for r in t.rows[2:]:
        r._tr.getparent().remove(r._tr)
    proto = t.rows[1]._tr
    for _ in REVISIONS[1:]:                          # one row for each version, oldest first
        proto.addnext(copy.deepcopy(proto))
    for row, (when, why, ver) in zip(t.rows[1:], REVISIONS):
        for cell, v in zip(row.cells, ["PID 52 team", when, why, ver]):
            set_par_text(cell.paragraphs[0], v)


def lists_of_figures_and_tables(doc):
    """A list of figures and a list of tables on their own page after the contents. Word fills them in
    from the caption styles, like the table of contents (update_with_word.ps1)."""
    rev = find_par(doc, "Revision History", {"TOCEntry"})
    gap = rev.getprevious()                          # an empty paragraph left after the contents
    if gap is not None and gap.tag == qn("w:p") and not text_of(gap).strip() \
            and gap.find(".//" + qn("w:fldChar")) is None:
        gap.getparent().remove(gap)
    Paragraph(rev, doc._body).paragraph_format.page_break_before = True
    toc1 = doc.styles["toc 1"].paragraph_format       # room on the contents page for the two new entries
    toc1.space_before = Pt(2)
    st = doc.styles["toc 9"]                         # the entries of both lists
    st.font.size = Pt(11)
    pf = st.paragraph_format
    pf.left_indent, pf.first_line_indent = Inches(0.85), Inches(-0.85)
    pf.right_indent = Inches(0.4)                  # a long caption wraps before the page number
    pf.space_before, pf.space_after, pf.line_spacing = Pt(3), Pt(0), 1.0
    for k, (title, style) in enumerate((("List of Figures", "SRS Caption"),
                                        ("List of Tables", "SRS Table Caption"))):
        h = OxmlElement("w:p")
        rev.addprevious(h)
        hp = Paragraph(h, doc._body)
        hp.style = doc.styles["TOCEntry"]
        hp.add_run(title)
        if k == 0:
            hp.paragraph_format.page_break_before = True
        else:
            hp.paragraph_format.space_before = Pt(24)
        f = OxmlElement("w:p")
        rev.addprevious(f)
        fp = Paragraph(f, doc._body)
        fp.style = st
        for kind, val in (("begin", None), ("instr", ' TOC \\h \\z \\t "%s,9" ' % style), ("separate", None),
                          ("text", "Word fills in this list when the fields are updated."), ("end", None)):
            r = OxmlElement("w:r")
            if kind == "instr":
                e = OxmlElement("w:instrText")
                e.set(qn("xml:space"), "preserve")
                e.text = val
            elif kind == "text":
                e = OxmlElement("w:t")
                e.text = val
            else:
                e = OxmlElement("w:fldChar")
                e.set(qn("w:fldCharType"), kind)
                if kind == "begin":
                    e.set(qn("w:dirty"), "true")
            r.append(e)
            f.append(r)


def remove_between(doc, start_el, stop_el):
    kids = body_children(doc)
    i, j = kids.index(start_el), kids.index(stop_el)
    for el in kids[i + 1:j]:
        if el.find(".//" + qn("w:sectPr")) is not None:
            continue
        el.getparent().remove(el)


def trim_bottom(im, keep=30, tol=18):
    """Cut the empty band at the bottom of a screenshot (a short page leaves one), keeping a small margin."""
    import numpy as np
    a = np.asarray(im, float)
    busy = np.nonzero(np.abs(a - np.median(a[-5:, :])).max(1) > tol)[0]
    if not len(busy) or a.shape[0] - busy[-1] < 3 * keep:
        return im
    return im.crop((0, 0, im.width, min(im.height, int(busy[-1]) + keep)))


def bw_screens():
    """The SRS is printed in black and white: greyscale copies of the screenshots go to screens/bw/."""
    from PIL import Image
    src = os.path.join(HERE, "screens")
    os.makedirs(os.path.join(src, "bw"), exist_ok=True)
    for f in sorted(os.listdir(src)):
        if f.endswith(".jpg"):
            out = os.path.join(src, "bw", f)
            if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(os.path.join(src, f)):
                with Image.open(os.path.join(src, f)) as im:
                    trim_bottom(im.convert("L")).save(out, quality=92)


def check_figures(path):
    """Every figure caption, in document order, must be Figure 1, 2, 3 ... as FIG_ORDER numbers them."""
    got = [int(m.group(1)) for p in docx.Document(path).paragraphs
           for m in [re.match(r"Figure (\d+):", p.text)] if m and p.style.name == "SRS Caption"]
    assert got == list(range(1, len(FIG_ORDER) + 1)), "figures out of order: %s" % got
    print("figures 1 to %d in order" % len(got))


def main():
    bw_screens()
    doc = docx.Document(TEMPLATE)
    setup_styles(doc)
    cover(doc)
    headers(doc)
    revision_history(doc)
    lists_of_figures_and_tables(doc)

    # section 4: replace the sample feature block
    h_feat = find_par(doc, "System Features", {"Heading1"})
    h_nfr = find_par(doc, "Other Nonfunctional Requirements", {"Heading1"})
    remove_between(doc, h_feat, h_nfr)
    features(Writer(doc, h_feat))

    for heading, blocks in C.items():
        el = find_par(doc, heading, {"Heading1", "Heading2", "TOCEntry"})
        Writer(doc, el).run(blocks)

    # drop the template's guidance text
    for el in body_children(doc):
        if el.tag == qn("w:p") and style_of(el) in ("template", "level3text") \
                and el.find(".//" + qn("w:sectPr")) is None:
            el.getparent().remove(el)

    # appendices start on a new page
    for name in ("Appendix A: Glossary",):
        Paragraph(find_par(doc, name, {"TOCEntry"}), doc._body).paragraph_format.page_break_before = True

    doc.core_properties.title = "Software Requirements Specification: " + TITLE
    doc.core_properties.author = "PID 52 team, FCSE, GIKI"
    doc.core_properties.subject = "SRS for Presentation II"
    doc.save(OUT)
    print("wrote", OUT)
    check_figures(OUT)


if __name__ == "__main__":
    main()
