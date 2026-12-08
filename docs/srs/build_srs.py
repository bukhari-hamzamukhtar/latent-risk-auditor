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
             "ui_overview", "ui_site", "ui_event", "ui_live", "ui_whatif", "ui_add", "ui_review",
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
    ("p", "This document sets out the software requirements for release 1.0 of the **Latent Risk Auditor**. We "
          "are building it as our Senior Design Project, PID 52, " + TITLE + ", in the Faculty of Computer "
          "Science and Engineering at GIKI."),
    ("p", "Put simply, the Latent Risk Auditor goes through traffic footage, picks out the near misses, works out "
          "how close each one came to a crash, and reports them. The people who run a road can then fix the "
          "problem before anyone is hurt. This SRS covers all of the software: perception for camera footage, "
          "the reasoning engine, the reports and the web app. The research paper under objective BO-8 is a "
          "separate deliverable, so it is left out here."),
]

C["Document Conventions"] = [
    ("b", [
        "We follow the IEEE recommended practice for requirements specifications [2] and the university's IEEE "
        "template [3]. BO-1 to BO-8 are the business objectives of our approved scope document [1].",
        "Each requirement uses the word **shall** and has its own tag. Functional requirements are tagged "
        "REQ-n.m, where n is the feature's number in Section 4 and m counts inside that feature. Section 5 uses "
        "PR-n for performance, SR-n for safety, SE-n for security, QA-n for quality attributes and BR-n for "
        "business rules.",
        "Every system feature is rated High, Medium or Low priority, and its requirements carry the same rating.",
        "Section 6.4 traces each requirement to its objective, to the part of the design that meets it, and to "
        "the check that verifies it.",
        "The figures we quote are our own measurements, made on the datasets and clips named in Sections 2.1 "
        "and 2.7 with the reference laptop of Section 2.4. A script in the project repository produces each "
        "one, so any of them can be checked by running it again.",
        "Terms such as near miss, risk margin, TTC and PET are defined in Appendix A. The one item still open "
        "is marked TBD and listed in Appendix C.",
    ]),
]

C["Intended Audience and Reading Suggestions"] = [
    ("p", "We wrote this SRS for four kinds of reader:"),
    ("b", [
        "**The SDP evaluation panel and our supervisors.** Sections 1 and 2 give the product as a whole. "
        "Section 6.3 then shows how we gathered the requirements, and Section 6.4 how they map to the design.",
        "**Our own team**, as developers and testers, works from the whole document, mostly Sections 3, 4 "
        "and 5 and the models in Appendix B.",
        "**Possible users**, such as traffic engineers, Safe City operators and road safety researchers, can "
        "start with Sections 1.4, 2.2, 2.3 and 3.1. Those show what the product does for them and what its "
        "screens look like.",
        "**Whoever maintains the code later** should read Sections 2.5, 3.3 and 6.1 before changing it.",
    ]),
    ("p", "The sections keep the template's order. Section 2 describes the product overall and Section 3 its "
          "interfaces. Section 4 gives the functional requirements one feature at a time, and Section 5 the "
          "performance, safety, security and quality requirements. Section 6 adds the data, legal and ethical "
          "requirements, explains how we gathered the requirements, and maps them to the design. Appendix A is "
          "the glossary, Appendix B holds the analysis models and Appendix C lists what is still open."),
]

C["Product Scope"] = [
    ("p", "Road safety work in Pakistan starts from crashes that have already happened, so action comes only "
          "after people have been hurt, and many deaths are never counted. The World Health Organization estimated about 28,000 road "
          "deaths in Pakistan in 2021, roughly five times the 5,600 that were officially reported [4]. Near misses, the "
          "times a crash almost happened, are far more common, and many of them are already on camera: the "
          "Punjab Safe Cities Authority runs more than 8,000 cameras in Lahore alone [5]. At present nobody uses "
          "that footage to measure how close a scene came to a collision."),
    ("p", "The Latent Risk Auditor turns such footage into an automatic audit of **latent risk**, which is the "
          "danger a scene held without it ending in a crash. A neural perception step detects and tracks every "
          "road user and places it on the ground in metres. Every step after that is symbolic. For each close "
          "encounter the system replays the scene with one small change, such as arriving a little earlier or "
          "later, braking a little later, going a little faster or slower, or drifting slightly to one side. It "
          "then searches for the smallest change that would have caused a collision. We call that change the "
          "**risk margin**. An encounter counts as a **near miss** when a timing or braking change of 0.5 s or "
          "less would have caused contact."),
    ("p", "For each site the user gets a ranked report, a risk map drawn on a real picture of the place, replays "
          "of what happened next to what nearly happened, and a short action sheet in plain words. Near misses "
          "are counted without anyone having to report them, and the count grows with every hour of footage. "
          "The count also includes the cases that the standard measures TTC and PET miss because someone braked "
          "in time. So far the system has found 26,537 near misses in six open datasets, covering 60 hours of "
          "video at 28 sites in six countries. We have also run the full pipeline on public CCTV clips from "
          "Pakistan (Section 2.1)."),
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
    ("dfig", "architecture", "{fig:architecture}: High-level architecture: the layers and how they communicate"),
    ("p", "{fig:context} places the product in its surroundings as a context diagram, which is a level-0 data "
          "flow diagram. The whole system is drawn as one process. Around it are the six user classes of "
          "Table 3, and the outside sources and services it exchanges data with: cameras and footage, "
          "the six open datasets, a GPU notebook that runs the detector, and the optional language model "
          "service, which only ever receives the text of a question."),
    ("p", "{fig:architecture} shows the architecture. It is a layered client-server design: the browser is the "
          "client, a Python web server on the same computer is the server, and a request travels down through "
          "the layers. Footage or ready-made tracks come in at the bottom, where perception and data "
          "preparation turn them into one common track format in metres. The core engine does the reasoning "
          "on those tracks. It scans for close encounters, searches for risk margins, sweeps what-ifs and runs "
          "the world model. Above it, the application layer prepares the results and runs long jobs in the "
          "background, and the presentation layer shows them as web pages and printable reports. Storage is "
          "plain files on disk. The browser calls the server's REST API with JSON over HTTP, the server starts "
          "each audit as its own process, and the engine and the server hand data to each other through files."),
    ("p", "Only two parts are neural, and both are shaded grey in {fig:architecture}: the object detector inside "
          "perception, which runs on the GPU notebook or on the computer itself, and the optional language "
          "model that turns a plain-English question into a formal "
          "change. Everything between them is written as rules a person can read, so any result can be traced "
          "back to the frames and contact checks behind it. This split between learned perception and readable "
          "reasoning is what the word neurosymbolic in our title refers to."),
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
    ("p", "Two public CCTV clips from Pakistani junctions went through the whole pipeline, from video to "
          "near misses. Both come from the QUEST road-anomaly set [25], and each needed one fix first. The Wah "
          "Cantt clip was filmed off a control-room monitor with a phone, so the picture shakes by 5 to 15 "
          "pixels. We mapped every frame back onto one reference frame by matching points on the scene. The "
          "Lahore clip is a Safe City recording reposted as a phone video, and the post stops twice to circle a "
          "crash. We cut the picture out of the post and removed the two frozen stretches, so time runs at its "
          "real rate. The ground points came from road markings of standard size: lane dashes 3.0 m long on "
          "lanes 3.65 m wide in Lahore, and zebra stripes 1.0 m apart in Wah. Two lane lines fix distances along "
          "the road and across it, but they leave the angle between the two directions open, so for Lahore we "
          "fitted the points with a model of a level camera. The fence posts in that picture stand upright and "
          "parallel, which shows the camera is level. Table 2 gives the results."),
    ("tbl", "Table 2: Pakistani CCTV clips audited with the full pipeline",
     ["Clip", "Place and camera", "Video", "Road users tracked", "Position error at held-out points",
      "Near misses"],
     [["Lahore (QUEST clip 11)", "A Safe City camera over a city road, reposted as a tall phone video",
       "7.6 s of real time, 608 x 830 pixels", "36: 13 pedestrians, 8 motorcycles, 8 cars, 4 three-wheelers, "
       "3 trucks", "0.23 m median, 0.51 m worst (10 points)", "2 among 80 close encounters: neither holds on "
       "review (a pickup sized as a truck)"],
      ["Wah Cantt (QUEST clip 14)", "A junction PTZ camera, filmed off the control-room monitor; every frame "
       "steadied to within 0.8 pixels", "96.5 s, 626 x 360 pixels, 20 frames a second", "221: 80 "
       "pedestrians, 71 motorcycles, 60 cars, 4 bicycles, 3 three-wheelers, 3 trucks", "0.19 m median, "
       "0.65 m worst (46 points)", "4 among 144 close encounters: 3 clear on the video, 1 unsure"]],
     [1.0, 1.5, 1.05, 0.95, 1.05, 0.95]),
    ("p", "Leaving out a whole marking at a time is a harder test of the ground mapping. It gives a median "
          "error of 0.34 m in Lahore and 0.25 m in Wah, and no point is more than 0.65 m off. We checked every near miss by eye against the video. Both "
          "Lahore ones involve the same small Suzuki Ravi pickup. On every frame SAM3 scored it higher as a truck (median "
          "0.94) than as a pickup (0.86), so the pipeline gave it the 8.0 m footprint of a truck. With the "
          "5.0 m footprint it uses for a pickup, the two pairs would need changes of 0.58 s and 0.70 s to "
          "touch. That is more than 0.5 s, so neither is a near miss. In Wah, three are clear on the "
          "video: a motorcycle riding 0.65 m behind a small truck at the same speed, two motorcycles crossing "
          "0.46 s apart, and a car that would have hit the car in front had it braked 0.33 s later. The fourth "
          "is a person standing at a corner while a truck turned past. The person was tracked only after the "
          "truck had gone by, so the gap cannot be measured, and we mark it unsure. The rider rule of REQ-2.5 "
          "came out of this work. SAM3 boxes the rider of a motorcycle as a person, and before the rule a "
          "rider and their own motorcycle showed up in Lahore as a near miss."),
]

C["Product Functions"] = [
    ("p", "The main functions are listed below. Section 4 gives each one in detail, and the use case diagram in "
          "Appendix B ({fig:usecases}) shows which user class uses which function."),
    ("b", [
        "**Take in data** from video files of any length, a live camera, a CSV of tracks or any of six open "
        "datasets, and convert all of it to one track format in metres.",
        "**Perceive:** find and track every road user in a video, and place it on the ground through points "
        "the user marks on a frame.",
        "**Prepare the motion:** smooth each track, work out speed and heading within the turning limit of the "
        "kinematic bicycle model, give each road user a footprint, and set aside encounters that cannot be "
        "measured reliably.",
        "**Scan** for every close encounter, with TTC and PET worked out as baselines.",
        "**Measure the risk margin:** the smallest change in timing, braking or speed that would have caused a "
        "collision, stored with its evidence.",
        "**Sweep what-ifs:** replay each encounter under as many as 120 small changes, to show where and when "
        "a site comes closest to a crash.",
        "**Run a scene what-if:** replay a whole stretch with part of the traffic changed, let every road user "
        "react, and compare the near misses in the two worlds.",
        "**Answer plain-English questions** such as \"what if the cyclist came half a second earlier?\"",
        "**Report:** rank sites and near misses, draw risk maps on real pictures, replay near misses, and "
        "print action sheets and incident reports.",
        "**Check its own results:** a hand review of a sample of near misses, and a comparison with conflicts "
        "that other researchers labelled.",
        "**Explain a crash:** for a possible crash, find the smallest change that would have prevented it, and "
        "name the likely cause.",
    ]),
]

C["User Classes and Characteristics"] = [
    ("p", "Table 3 lists the user classes. We favour the traffic engineer or Safe City operator, who has no "
          "programming background, and the product is designed for this user first."),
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
     [1.45, 1.55, 2.2, 1.3]),
]

C["Operating Environment"] = [
    ("p", "{fig:deployment} shows the deployment. The usual setup is one computer. The browser and the Python "
          "server talk over HTTP on 127.0.0.1, audit jobs run as separate processes beside the server, and all "
          "of them read and write the local disk. Each outside node is there for one task: a camera for live "
          "audits, the dataset hosts for downloads, the Groq API for plain-English questions, and a Colab GPU "
          "for SAM3. The team copy is the same app on a small AWS server (EC2, Mumbai region), which all four "
          "of us use at the same time. Caddy gives it an HTTPS address and a shared password guards it. The "
          "team's verdicts and audits are copied to a private Hugging Face dataset within minutes, so a server "
          "failure cannot lose them."),
    ("dfig", "deployment", "{fig:deployment}: Deployment diagram"),
    ("b", [
        "**Server software:** Python 3.11 or newer with the packages in requirements.txt (Section 3.3). We "
        "develop and test on Windows 10 and 11, and the team copy runs on Ubuntu Linux.",
        "**Reference machine:** our team laptop, with an Intel Core i5-8350U (4 cores, 8 threads), 8 GB of RAM "
        "and no GPU. Every step after perception runs on this CPU. For the most accurate detector, SAM3, "
        "perception borrows a GPU from Google Colab, and only the boxes come back to the laptop.",
        "**Disk:** roughly 600 MB holds the converted tracks and results of the six datasets without inD. The "
        "raw downloads take about 18 GB and are needed only to convert a dataset again.",
        "**Client:** a current desktop browser (Chrome, Edge or Firefox). Nothing has to be installed, and the "
        "pages can be viewed on a phone.",
        "**Network:** the local copy needs none, because the server and the browser share one computer. The "
        "internet is used to download datasets, to reach the GPU detector and the optional language model, "
        "and to open the team copy.",
        "**Coexistence:** the server listens on port 8050. Batch steps start as many worker processes as "
        "FYP_WORKERS says (4 by default), so other programs slow down while an audit runs.",
    ]),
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
        "**Measurement limits.** A gap smaller than the sensor can resolve (0.2 m for drones, 0.5 m for pole "
        "cameras) is reported as too close to call.",
    ]),
]

C["User Documentation"] = [
    ("p", "These guides come with the software, as Markdown files in the repository and as pages inside the "
          "app:"),
    ("b", [
        "**README:** installation, the one-command audit, and every script in pipeline order.",
        "**Web app guide** (webapp/README.md): what each page does, and how the team copy is hosted.",
        "**Filming guide** (docs/FILMING_GUIDE.md): which camera views work, how to mark and measure ground "
        "points, and the privacy rules for footage.",
        "**Demo walkthrough** (docs/DEMO.md): a five-minute tour of the results.",
        "**Inside the app:** a Method page that explains the audit in plain words, a sheet of keyboard "
        "shortcuts, and the API documentation the server publishes at /api/docs.",
        "**Progress report:** every measured result next to the script that produced it.",
    ]),
]

C["Assumptions and Dependencies"] = [
    ("sub", "Assumptions"),
    ("item", [
        ("A1", "The camera stays still and does not zoom during a recording, as with a pole camera or a "
               "hovering drone. Footage filmed off a screen can be steadied first, as we did for the Wah clip "
               "(Section 2.1)."),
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
        "A top bar holds the product name and the main pages (Overview, Control room, Find, Review, Clips, "
        "What if, Method), with buttons to add footage, refresh the results, open the keyboard shortcuts and "
        "switch between light and dark themes.",
        "Breadcrumbs under the top bar show where a page sits, for example Overview, Xuancheng, Junction FI.",
        "Road users are drawn from their tracks as coloured footprints on one background picture of the place. "
        "The picture is an aerial photo, or a still frame from the camera drawn through its calibration.",
        "Every number has a plain label and a unit (s, m or km/h). Colour never carries meaning alone; text "
        "always goes with it.",
        "A long job shows its stage, progress and speed, and can be cancelled. An error appears inside the "
        "page as a short message saying what went wrong.",
        "The review pages work from the keyboard: 1 marks a near miss as real, 2 as a tracking error and 3 as "
        "unsure, while N opens the next case and P the previous one.",
    ]),
    ("p", "Figures {fignum:ui_overview} to {fignum:ui_review} show the main screens of release 1.0, printed in "
          "greyscale."),
    ("fig", SHOT("ui_overview"), 6.0, "{fig:ui_overview}: Overview. Every site ranked by near misses per hour, "
                                      "with a starting point for each kind of user"),
    ("fig", SHOT("ui_site"), 6.0, "{fig:ui_site}: Site page. The risk map and the near misses drawn on the "
                                  "aerial photo, beside the closest calls"),
    ("fig", SHOT("ui_event"), 6.0, "{fig:ui_event}: Near-miss page. What happened beside the smallest change "
                                   "that makes it a collision, the distance over time, the verdict buttons and "
                                   "every change that collides"),
    ("fig", SHOT("ui_live"), 6.0, "{fig:ui_live}: Control room. Recorded CCTV footage from Dhaka replayed as "
                                  "live feeds, with an alert for each near miss"),
    ("fig", SHOT("ui_whatif"), 6.0, "{fig:ui_whatif}: Scene what-if. The same stretch run by the world model "
                                    "with and without a change, near misses compared pair by pair"),
    ("fig", SHOT("ui_add"), 6.0, "{fig:ui_add}: Add footage, the first step of the four-step wizard"),
    ("fig", SHOT("ui_review"), 6.0, "{fig:ui_review}: Hand review. The review sheet with keyboard verdicts"),
    ("p", "Printed outputs follow the same rules: the Latent Risk Report and replay page of each site, its "
          "action sheet, and the one-page incident report."),
]

C["Hardware Interfaces"] = [
    ("b", [
        "**Cameras.** The system does not talk to camera hardware directly. Video reaches it as files that "
        "OpenCV can read, such as MP4, from any camera: a phone, a drone, a pole camera or a CCTV export. "
        "The filming guide asks for 25 or 30 frames a second at 1080p, a camera 5 to 10 m up looking down "
        "at an angle, and a camera that stays fixed for the whole recording.",
        "**Live cameras.** A network stream (RTSP or HTTP) or a USB webcam is read frame by frame, then "
        "recorded and audited in chunks, ten minutes long by default.",
        "**GPU.** None is needed on the computer that runs the audit. SAM3 runs on a GPU borrowed from "
        "Google Colab or Kaggle, and the laptop detectors use a local CUDA GPU on their own when one is "
        "present.",
        "**Printer.** Reports are printed from the browser.",
    ]),
]

C["Software Interfaces"] = [
    ("p", "Table 4 lists the software the product depends on and the data that crosses each interface."),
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
     [1.55, 1.15, 2.25, 1.55]),
]

C["Communications Interfaces"] = [
    ("b", [
        "**Browser to server:** HTTP on 127.0.0.1, port 8050 by default, so only the same computer can "
        "connect. The pages swap JSON with the server's API, which documents itself at /api/docs.",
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
         why="Nothing else can run without it.",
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
         why="It is the main contribution of the project.",
         desc="The heart of the system. For each encounter, one road user is replayed with one change while "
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
               "The system shall keep an evidence record for every encounter: each change tried, the moment "
               "of contact, and every contact decision made on the way.",
               "A road user whose track has ended shall not be able to cause a collision after it has gone.",
               "The system shall also report near-miss counts at lines of 0.25 s and 1 s, so the effect of the "
               "0.5 s choice can be seen."]),
    dict(name="What-If Sweep: Where and When", bo="BO-5", prio="High",
         why="An engineer needs to know where on the ground, and at what time, a site is risky.",
         desc="Replays every encounter under a fixed sweep of up to 120 small changes, and turns the ones "
              "that end in contact into a risk map and a list of risky moments for each site.",
         sr=[("The margin search for a recording finishes.",
              "The system sweeps every replayed encounter and stores each what-if that ends in contact, with "
              "its place and moment."),
             ("The user opens a site page.",
              "The system shows the risk map, the riskiest moments, and which changes and which road users "
              "the risk comes from.")],
         reqs=["For every replayed encounter, the system shall try timing shifts of 0.1 to 1.0 s either way; "
               "speed changes of 1 to 10 km/h for each road user, starting 3 s before the riskiest moment; "
               "sideways drifts of 0.1 to 1.0 m to either side for each road user, eased in over 2 s; and "
               "braking delays of 0.1 to 1.0 s for each road user that braked.",
               "The system shall skip any drift that the road user could not make within the kinematic "
               "bicycle model's turning limit at its speed.",
               "The system shall weight every what-if that ends in contact by how ordinary the change is, "
               "using normal curves with spreads of 0.5 s for timing and braking, 2.5 km/h for speed and "
               "0.3 m for drift, and add the weights up into a risk score.",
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
               "The system shall offer only changes that slow road users down, because a faster road user on "
               "its recorded path cannot get past the one in front (TBD-1)."]),
    dict(name="Plain-English What-If", bo="BO-5", prio="Medium",
         why="It lets a user with no technical training put a question to the engine.",
         desc="A user types a question such as \"what if the cyclist came half a second earlier?\" A language "
              "model, or a rule-based reader when no key is set, turns it into a formal change, and the "
              "physics engine answers it.",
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
               "The system shall produce a printable one-page incident report for any near miss, with three "
               "pictures, the numbers, and what would have turned it into a crash.",
               "The system shall export any filtered list of near misses as a CSV file.",
               "Every report shall state the limits of the method, including that a margin measures how close "
               "an encounter came."]),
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
               "The system shall show the review's progress: cases reviewed and the count of each verdict.",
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
        ("PR-3", "The what-if lab shall update a replay within 1 s of a change (measured: about 0.05 s)."),
        ("PR-4", "With the default laptop detector, a one-minute video shall go from upload to a new site in "
                 "the app within 10 minutes (measured: a 54-second video in 290 s)."),
        ("PR-5", "Any page shall open within 3 s, because the server cuts the results into small files for "
                 "each page."),
        ("PR-6", "Batch steps shall use every processor core (as many worker processes as FYP_WORKERS sets) "
                 "and shall resume after an interruption without redoing finished work."),
    ]),
    ("p", "Rationale: these targets keep the product usable on a laptop and a free GPU. Detection is the slow "
          "step. One hour of 30 frame-a-second video, analysed at every tenth frame, takes about five hours of "
          "GPU time with SAM3; the laptop detectors are quicker but find fewer road users. Real-time "
          "processing is out of scope [1]."),
]

C["Safety Requirements"] = [
    ("item", [
        ("SR-1", "The product shall present a near miss as a measurement of how close an encounter came. It "
                 "shall not estimate numbers of crashes, because our test of extreme value theory on these "
                 "data gave no usable estimate."),
        ("SR-2", "Results shall be used for safety analysis only. The Method page and every report shall say "
                 "that they must not be used for enforcement or to blame a person [1]."),
        ("SR-3", "Possible crashes (REQ-12.4) shall be shown only as cases for a person to check."),
        ("SR-4", "Every scene what-if shall show its uncertainty and the contacts the model could not avoid "
                 "(REQ-7.6 and REQ-7.7)."),
        ("SR-5", "Release 1.0 shall raise no real-time alarm to road users or control rooms. The alerts in the "
                 "Control room come from recorded footage."),
    ]),
]

C["Security Requirements"] = [
    ("item", [
        ("SE-1", "Road users shall be drawn from their tracks, so no face or number plate from the video "
                 "appears in any output. The only photograph shown for a site shall be one background picture: "
                 "an aerial photo, or a single still frame from the camera."),
        ("SE-2", "An uploaded video shall be deleted as soon as its tracks exist, unless the user chose to "
                 "keep it. The system shall delete files only inside its upload folder."),
        ("SE-3", "By default the server shall accept connections only from the same computer (127.0.0.1)."),
        ("SE-4", "The server shall check every requested file name against a strict pattern, so that no "
                 "request can read a file outside the results folders."),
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
        ("QA-2", "**Reproducibility.** Every number in the reports, the progress report and the paper shall "
                 "come from a script run on the stored results."),
        ("QA-3", "**Explainability.** Every near miss shall be traceable to its evidence record: the change, "
                 "the moment of contact and the contact checks."),
        ("QA-4", "**Robustness.** A power cut or a crash shall lose no finished work. Every batch step, "
                 "run_all.bat and the GPU detector pick up where they stopped."),
        ("QA-5", "**Portability.** The system shall run on Windows and Linux with Python 3.11 or newer, and "
                 "make full use of a stronger machine when FYP_WORKERS is raised."),
        ("QA-6", "**Usability.** A traffic engineer with no programming skill shall be able to audit a new "
                 "video through the Add footage wizard, without the command line."),
        ("QA-7", "**Maintainability.** Every data source shall come in through the common track format, so a "
                 "new dataset needs nothing more than a new converter."),
        ("QA-8", "**Testability.** Before a release, the known-answer tests and the 49 end-to-end browser "
                 "checks of the app shall pass."),
    ]),
]

C["Business Rules"] = [
    ("item", [
        ("BR-1", "Only footage recorded with permission, or published under an open licence, may be audited."),
        ("BR-2", "inD data stays on the team's machine and is left out of any copy for others. Datasets and "
                 "clips under CC BY 4.0 are shown with their credit on every page that uses them."),
        ("BR-3", "Hand-review verdicts are given by project team reviewers, each under the reviewer's name."),
        ("BR-4", "Adding footage and running what-ifs are switched off in public mode."),
        ("BR-5", "Results are reported as near misses and margins. The team makes no crash predictions and "
                 "blames no individual."),
        ("BR-6", "Only free tools and services are used."),
    ]),
]

C["Other Requirements"] = [
    ("p", "This section adds the data, legal and ethical requirements, then describes how we gathered the "
          "requirements and how they map to the design."),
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
        "**Use of results:** results support safety analysis only, and are never used for enforcement or to "
        "blame a person (SR-2).",
        "**Honest reporting:** every limit we know of is stated in the reports and in Section 2.7 of this "
        "document.",
    ]),
    ("h2", "Requirement Gathering Methodology"),
    ("p", "We gathered the requirements with the seven methods in Table 5. Two of them shaped this SRS most. "
          "First, much of it comes from data: measuring six real datasets showed what the system has to cope "
          "with before any code depended on it. Second, we checked the requirements by building a working "
          "prototype of every page, and changed a requirement whenever a prototype showed it was wrong."),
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
     [1.45, 2.75, 2.3]),
    ("h2", "Requirement-to-Design Mapping"),
    ("p", "{fig:components} shows the design as software components and their interfaces. Each provided "
          "interface (a ball) plugs into the socket of the component that needs it: the web pages use the REST "
          "API, the API uses the job manager and the engine adapter, the engine adapter uses the plain-English "
          "reader, and the reader uses the outside chat API. The job manager starts the audit pipeline as a "
          "process of its own, perception asks the GPU detector for boxes, and the results builder turns what "
          "the pipeline writes into the files the pages read. Table 6 traces each group of requirements to its "
          "business objective, its component and modules, and the check that verifies it."),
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
      ["Research paper", "BO-8", "paper/ (outside this SRS)", "Supervisor review"]],
     [1.35, 0.95, 2.6, 1.6]),
    ("dfig", "components", "{fig:components}: Component diagram"),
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
    ("p", "{fig:usecases} shows which actor reaches which use case. Traffic engineers and researchers share "
          "most of the list. Insurers and investigators look up an encounter and print its incident report, "
          "and plant safety officers add footage from their own camera. The project team reviewer judges near "
          "misses by hand, and the administrator runs the batch audits and keeps the team copy going. The "
          "camera, the GPU notebook and the language model are secondary actors that the system calls on. "
          "Marking ground points extends adding footage, adding footage always includes running an audit, and "
          "asking a what-if in plain English extends the what-if lab."),
    ("dfig", "usecases", "{fig:usecases}: Use case diagram"),
    ("sub", "B.2  Data flow"),
    ("p", "{fig:dataflow} follows one recording through the system. Footage or tracks come in, and perception "
          "and the kinematic state turn them into motion in metres. Changes come either from the system itself "
          "(the perturbation search) or from a plain-English question. Each changed world is checked for "
          "contact, the margin search shrinks the change until contact stops, and the results go to the ranked "
          "report, the replay and the evidence trail. The top row reads from left to right and the bottom row "
          "from right to left."),
    ("dfig", "dataflow", "{fig:dataflow}: Data flow from footage to results"),
    ("sub", "B.3  Classes"),
    ("p", "{fig:classes} is the class diagram of the main parts of the code. Python modules that hold functions "
          "rather than objects are drawn as classes with the «module» keyword. The web application's "
          "classes are at the top and the engine's are below them, and the data they pass to each other, such "
          "as a job, a scenario, a recording, a road user's motion and its path, are classes of their own. The "
          "two neural classes are shaded grey."),
    ("dfig", "classes", "{fig:classes}: Class diagram"),
    ("sub", "B.4  Data model"),
    ("p", "{fig:er} is the data model as an entity-relationship diagram with crow's-foot ends. A site has "
          "recordings, and a camera calibration serves the recordings filmed through it. A recording has "
          "road-user tracks, encounters and scenarios. Each encounter joins two road users and has at most one "
          "possible-crash flag and at most one margin result, which in turn has many what-if results and at "
          "most one review verdict. Every entity is stored as files, as Section 6.1 describes."),
    ("dfig", "er", "{fig:er}: Data model (entity-relationship diagram)"),
    ("sub", "B.5  Sequence diagrams"),
    ("p", "Three core scenarios are drawn as sequence diagrams. Each one reads from top to bottom in time. "
          "The people and parts of the system involved stand along the top, each with a dashed lifeline "
          "below it, and a thin bar on a lifeline shows that the part is busy. A solid arrow is a call, a "
          "dashed arrow is its reply, and an arrow that turns back to its own lifeline is a step that a part "
          "does by itself. A frame marked loop repeats its steps, opt runs them only when the condition in "
          "square brackets holds, alt runs one of its parts, and par runs its parts at the same time."),
    ("p", "In {fig:seq_audit} a traffic engineer adds "
          "footage: the video is uploaded in pieces, the camera is calibrated, and the audit runs in its own "
          "process while the page asks for its progress every few seconds."),
    ("dfig", "seq_audit", "{fig:seq_audit}: Sequence diagram: adding footage and running an audit"),
    ("p", "In {fig:seq_ask} an analyst asks a what-if in plain English: the language model, or the rule-based "
          "reader when no key is set, turns the sentence into a change, and the physics decides the answer."),
    ("dfig", "seq_ask", "{fig:seq_ask}: Sequence diagram: asking a what-if in plain English"),
    ("p", "In {fig:seq_review} the team shares the hand review: each reviewer gets a case that nobody else has "
          "open, and every verdict is saved at once. The server holds a case for ten minutes while it is "
          "being judged, and it saves each verdict by writing a temporary file and then renaming it, so that "
          "a crash cannot leave a partly written file. At the end, one request copies the verdicts into the "
          "review sheet."),
    ("dfig", "seq_review", "{fig:seq_review}: Sequence diagram: the shared hand review"),
    ("sub", "B.6  Activity diagrams"),
    ("p", "{fig:act_audit} is the workflow of auditing new footage, in three lanes: the user, the web app and "
          "the audit job. A tracks CSV skips the camera steps, and the user can watch the job's progress while "
          "it runs. The rake symbol on the margin search marks an action that {fig:act_margin} shows in detail. "
          "There, every change is tried at 21 sizes, the first size that collides is narrowed down by "
          "bisection, and the encounter is then classified by its quality checks and its smallest margin."),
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

    def table(self, caption, header, rows, widths, indent=0.0):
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
        if table_height(header, rows, widths) < PAGE_ROOM:
            keep = range(n - 1)
        else:
            keep = sorted(set(range(min(3, n - 1))) | set(range(max(0, n - 3), n - 1)))
        for i in keep:
            for cell in t.rows[i].cells:
                for par in cell.paragraphs:
                    par.paragraph_format.keep_with_next = True
        self._par("SRS Spacer")

    def run(self, blocks):
        for b in blocks:
            kind = b[0]
            if kind == "p":
                self.p(b[1])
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
                self.table(b[1], b[2], b[3], b[4])
            else:
                raise ValueError(kind)


def features(w):
    w.p("The functional requirements are organised by system feature. Features 4.1 to 4.4 prepare the data, "
        "4.5 to 4.8 are the reasoning engine, and 4.9 to 4.12 are what the user sees and how the results are "
        "checked. {fig:dataflow} in Appendix B shows the data flow through them.")
    for n, f in enumerate(FEATURES, 1):
        w.p(f["name"], "Heading 2")
        w.p("4.%d.1\tDescription and Priority" % n, "level 4").paragraph_format.keep_with_next = True
        w.p(f["desc"] + " This feature serves " + f["bo"] + ".", "SRS Body Indent")
        w.p("**Priority: %s.** %s" % (f["prio"], f["why"]), "SRS Body Indent")
        w.p("4.%d.2\tStimulus/Response Sequences" % n, "level 4").paragraph_format.keep_with_next = True
        w.table(None, ["Stimulus", "Response"], [list(x) for x in f["sr"]], [2.45, 3.05], indent=1.0)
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
