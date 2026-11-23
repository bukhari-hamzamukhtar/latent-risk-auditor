"""
docs/srs/build_srs.py  -  fills the official IEEE SRS template (Wiegers, 1999) for PID 52

    python -E -P docs/srs/build_srs.py

Reads srs_template_ieee.docx (the university's .doc template, saved as .docx by Word), the
diagrams from make_srs_figures.py, the app screenshots in screens/, and writes PID_52_SRS.docx.
The table of contents is filled in afterwards by Word (update_with_word.ps1), which also writes
the PDF. Everything the template asks for keeps its place, headings and numbering.
"""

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
SHOT = lambda n: os.path.join(HERE, "screens", n + ".jpg")          # noqa: E731
FIG = lambda n: os.path.join(HERE, n + ".png")                       # noqa: E731
WORKFLOW = os.path.join(DOCS, "workflow.png")
LOGO = os.path.join(DOCS, "giki_logo_t.png")

TITLE = "Neurosymbolic Counterfactual Kinematics for Automated Latent Risk Auditing"
DATE = "12 November 2026"
TEAM = ["Syed Hamza Mukhtar Bukhari (2023682)", "Muhammad Hashir Awaiz (2023429)",
        "Muhammad Moosa (2023469)", "Muhammad Saim (2023503)"]

# =====================================================================================
# CONTENT
# Block kinds: p (body), b (bullets), item (label + hanging text), sub (small heading),
# tbl (caption, header, rows, widths), fig (path, width, caption), ref (reference list),
# h2 (numbered heading 2), pb (page break before the next block)
# =====================================================================================

C = {}

C["Purpose"] = [
    ("p", "This document specifies the software requirements for release 1.0 of the **Latent Risk Auditor**, "
          "the system built in Senior Design Project PID 52, " + TITLE + ", at the Faculty of Computer "
          "Science and Engineering, GIKI."),
    ("p", "The Latent Risk Auditor finds the near misses in traffic footage, measures how close each one came to "
          "a collision, and reports them so that the people who look after a road can act before a crash happens. "
          "This SRS covers the whole software system: the perception step for the team's own footage, the "
          "reasoning engine, the reports and the web application. The research paper planned under objective "
          "BO-8 is a separate deliverable and is not specified here."),
]

C["Document Conventions"] = [
    ("b", [
        "This SRS follows the IEEE recommended practice for requirements specifications [2] and the "
        "university's IEEE template [3]. BO-1 to BO-8 are the business objectives of the approved scope "
        "document [1].",
        "Every requirement uses the word **shall** and has a unique tag. Functional requirements are tagged "
        "REQ-n.m, where n is the system feature in Section 4 (Section 4.n) and m counts within it. Section 5 "
        "uses PR-n for performance, SR-n for safety, SE-n for security, QA-n for quality attributes and BR-n "
        "for business rules.",
        "Each system feature has a priority of High, Medium or Low. A requirement takes the priority of its "
        "feature.",
        "Section 6.4 maps every requirement to its objective, to the design component that meets it and to "
        "the check that verifies it.",
        "Measured figures come from the team's own runs on the open datasets of Section 2.7, on the reference "
        "laptop of Section 2.4. Each one is produced by a script in the project repository and can be "
        "generated again.",
        "Terms such as near miss, risk margin, TTC and PET are defined in Appendix A. Open items are marked "
        "TBD and listed in Appendix C.",
    ]),
]

C["Intended Audience and Reading Suggestions"] = [
    ("p", "This SRS is written for four groups of readers:"),
    ("b", [
        "**The SDP evaluation panel and the supervisors** can read Sections 1 and 2 for the product as a whole, "
        "then Section 6.3 (how the requirements were gathered) and Section 6.4 (how they map to the design).",
        "**The project team**, as developers and testers, uses every section, in particular Sections 3, 4 and 5 "
        "and the analysis models in Appendix B.",
        "**Prospective users**, such as traffic engineers, Safe City operators and road safety researchers, can "
        "read Sections 1.4, 2.2, 2.3 and 3.1 to see what the product does for them and how its screens work.",
        "**Future maintainers** should read Sections 2.5, 3.3 and 6.1 before changing the code.",
    ]),
    ("p", "Section 2 describes the product as a whole, Section 3 its interfaces, Section 4 the functional "
          "requirements feature by feature, and Section 5 the performance, safety, security and quality "
          "requirements. Section 6 adds the data, legal and ethical requirements, how the requirements were "
          "gathered, and how they map to the design. Appendix A is the glossary, Appendix B holds the analysis "
          "models and Appendix C lists the open items."),
]

C["Product Scope"] = [
    ("p", "Road safety in Pakistan is managed from records of crashes that have already happened, and those "
          "records are rare, late and badly under-counted. The World Health Organization estimated about "
          "28,000 road deaths in Pakistan in 2021, about five times the 5,600 in the national record [4]. Near "
          "misses, events where a crash almost happened, are far more common, and they are already on camera: "
          "the Punjab Safe Cities Authority runs more than 8,000 cameras in Lahore alone [5]. Today none of "
          "that footage is used to measure how close a scene came to a collision."),
    ("p", "The Latent Risk Auditor turns such footage into an automatic audit of **latent risk**, the danger a "
          "scene contained but did not deliver. A neural perception step detects and tracks every road user "
          "and maps it onto the ground in metres. From there on the reasoning is symbolic. For each close "
          "encounter the system replays the scene with one small change (arriving a little earlier or later, "
          "braking a little later, going a little faster or slower, or drifting a little sideways) and searches "
          "for the smallest change that would have caused a collision. That smallest change is the **risk "
          "margin**. An encounter is a **near miss** when a timing or braking change of at most 0.5 s would have "
          "caused contact."),
    ("p", "The results come back as a ranked report per site, a risk map on the real picture of the place, "
          "animated replays of what happened beside what nearly happened, and an action sheet in plain words. "
          "The product has three main benefits. Near misses are counted automatically, so the safety record no "
          "longer depends on someone choosing to report them. The record keeps growing with every hour of "
          "footage. And near misses that the standard measures TTC and PET cannot see, because someone braked "
          "in time, are captured with a margin in seconds. On six open datasets, 60 hours of video at 28 sites "
          "in six countries, the current system has found 26,537 near misses."),
    ("p", "The approved scope document (version 3.0) [1] gives the full vision, objectives and scope, and this "
          "SRS does not repeat them."),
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
        "Statistische Aemter des Bundes und der Laender. Unfallatlas: Unfallorte 2019 to 2025. "
        "https://www.opengeodata.nrw.de/produkte/transport_verkehr/unfallatlas/",
    ]),
]

C["Product Perspective"] = [
    ("p", "The Latent Risk Auditor is a new, self-contained product. It gives a new use to footage that cameras "
          "already record, and it works beside the standard surrogate safety measures TTC and PET, which it "
          "computes as baselines and compares itself against."),
    ("p", "Figure 1 shows the architecture in layers. Footage or ready-made tracks enter at the bottom. The "
          "perception and data-preparation layer turns them into one common track format in metres. The core "
          "engine reasons over those tracks: it scans for close encounters, searches for risk margins, sweeps "
          "what-ifs and runs the world model. The application layer, a Python web server, prepares the "
          "engine's results and runs long jobs in the background, and the presentation layer shows them as web "
          "pages and printable reports. Storage is plain files on the local disk."),
    ("p", "Neural components appear in only two places, coloured blue in Figure 1: the object detector in "
          "perception, and the optional language model that turns a plain-English question into a formal "
          "change. Everything between them is explicit rules that a person can read, so every result can be "
          "traced back to the frames and contact checks behind it. This split is what the word neurosymbolic "
          "in the project title refers to."),
    ("fig", FIG("fig_architecture_p"), 6.5, "Figure 1: System architecture of the Latent Risk Auditor"),
    ("p", "Table 1 lists the AI and ML models the product uses, what each one does, and what it was measured "
          "to achieve."),
    ("tbl", "Table 1: AI and ML models used by the system",
     ["Model", "Kind", "Role in the system", "Trained or fitted on", "Measured result"],
     [["YOLO11n [6]", "Neural object detector, pretrained", "Finds cars, buses, trucks, motorcycles, bicycles and "
       "people in each video frame", "COCO images; used as released", "About 7 frames a second on the reference "
       "CPU; found 38% of road users on 600 Dhaka street photos"],
      ["UVH-26 YOLO11s [7] (optional)", "Neural object detector, pretrained", "Adds South Asian classes such as "
       "the CNG three-wheeler; merged with YOLO11n", "26,646 Bengaluru Safe City CCTV frames, 14 classes",
       "Merged: found 45% of road users on the same photos and named 34% of CNGs right (YOLO11n alone: 0%); "
       "2.2 frames a second"],
      ["ByteTrack [8]", "Multi-object tracker", "Links each road user's detections across frames into one "
       "track", "No training; an association algorithm", "Runs inside the detector step"],
      ["Homography", "Geometric model", "Maps image pixels to metres on the ground", "Fitted per camera from at "
       "least four ground points marked by the user", "Error measured on held-out check points; known-answer "
       "test passes; own-footage figure is TBD-2"],
      ["Kalman filter and RTS smoother [9]", "State estimator", "Smooths positions and gives speed and heading",
       "Settings chosen on half of the FLUID tracks, damaged the way CCTV damages them", "Speed error 0.45 m/s "
       "against 3.12 m/s for plain differencing (0.3 m jitter, 10% missed frames)"],
      ["Intelligent Driver Model [10]", "Car-following model with fitted constants", "How a follower reacts to "
       "its leader in the world model", "Fitted per road-user type and per city on all six datasets",
       "Constants transfer between cities that keep to lanes; Delhi needs its own"],
      ["Kinematic bicycle model [11]", "Vehicle motion limits", "Caps how sharply a road user can turn or move "
       "sideways at its speed", "Limits per road-user class", "Used for headings, drift what-ifs and steering"],
      ["gpt-oss-120b on Groq [12], [13] (optional)", "Large language model", "Turns a plain-English what-if into "
       "a formal change; the physics decides the answer", "Used as released, at temperature 0", "Without a "
       "key, a rule-based reader handles common phrasings"]],
     [1.15, 0.95, 1.5, 1.35, 1.55]),
]

C["Product Functions"] = [
    ("p", "The major functions of the product are listed below. Section 4 gives each one in detail, and the "
          "use-case diagram in Appendix B (Figure 10) shows which user class reaches which function."),
    ("b", [
        "**Take in data:** video files of any length, a live camera, a CSV of tracks, or any of six open "
        "datasets, all converted to one track format in metres.",
        "**Perceive:** detect and track every road user in video, and map it to the ground through points the "
        "user marks on a frame.",
        "**Prepare motion:** smooth every track, derive speed and heading within the kinematic bicycle model's "
        "turning limit, give every road user a footprint, and set aside encounters that cannot be measured "
        "reliably.",
        "**Scan:** find every close encounter and compute TTC and PET as baselines.",
        "**Measure the risk margin:** find the smallest timing, braking or speed change that would have caused "
        "a collision, with an evidence record.",
        "**Sweep what-ifs:** replay every encounter under up to 120 small changes to show where and when a site "
        "comes closest to crashes.",
        "**Run a scene what-if:** run a whole stretch again with part of the traffic changed, every road user "
        "reacting, and compare the near misses of the two worlds.",
        "**Answer plain-English questions** such as \"what if the cyclist came half a second earlier?\"",
        "**Report:** rank sites and near misses, draw risk maps on real pictures, replay near misses, and print "
        "action sheets and incident reports.",
        "**Check itself:** support a hand review of a sample of near misses, and compare the results with "
        "conflicts labelled by other people and with police crash records.",
        "**Explain a crash:** for a possible crash, find the smallest change that would have prevented it, "
        "and the likely cause.",
    ]),
]

C["User Classes and Characteristics"] = [
    ("p", "Table 2 lists the user classes. The traffic engineer or Safe City operator is the favoured class: "
          "the product is designed first for this user, who has no programming background."),
    ("tbl", "Table 2: User classes",
     ["User class", "Who they are", "Functions they use most", "Skills"],
     [["Traffic engineer or Safe City operator (favoured)", "City traffic engineers; Safe City and traffic "
       "police control-room staff", "Add footage, run audits, site risk maps, control room, action sheet, "
       "incident reports", "Uses a web browser; knows traffic terms; no programming"],
      ["Road safety researcher or consultant", "University and consultancy researchers", "What-if lab, scene "
       "what-ifs, Find and Compare with CSV export, checks against labels and crash records, batch audits "
       "from the command line", "Statistics; some Python"],
      ["Insurer or accident investigator", "Claims staff and investigators", "Find an encounter by place and "
       "time; printable incident report", "Uses a web browser"],
      ["Industrial or plant safety officer", "Safety staff at plants, ports and yards", "Add footage from "
       "their own camera; site page", "Uses a web browser"],
      ["Project team reviewer", "The four team members", "Hand review of sampled near misses with keyboard "
       "verdicts", "Trained on the method"],
      ["Administrator", "The project team, in this release", "Installation, batch audits of datasets, "
       "refreshing results, a public copy", "Python and the command line"]],
     [1.45, 1.55, 2.2, 1.3]),
]

C["Operating Environment"] = [
    ("b", [
        "**Server software:** Python 3.11 or newer on Windows 10 or 11 (developed and tested) or Linux, with "
        "the packages in requirements.txt (Section 3.3).",
        "**Reference machine:** the team laptop, an Intel Core i5-8350U with 4 cores (8 threads), 8 GB of RAM "
        "and no GPU. Every step after perception runs on the CPU. Perception uses a GPU when one is present, "
        "for example a free Kaggle notebook, which shortens long videos.",
        "**Disk:** about 600 MB for the converted tracks and results of the six datasets without inD. The raw "
        "downloads take about 18 GB and are needed only to convert a dataset again.",
        "**Client:** a current desktop web browser (Chrome, Edge or Firefox). The pages need no installation, "
        "and a phone-sized screen is supported for viewing.",
        "**Network:** none in normal use, since the server runs on the same computer as the browser. The "
        "internet is needed only to download datasets and for the optional language model.",
        "**Coexistence:** the server uses port 8050, and batch steps start as many worker processes as "
        "FYP_WORKERS sets (4 by default), so other work on the machine slows down while an audit runs.",
    ]),
]

C["Design and Implementation Constraints"] = [
    ("b", [
        "**Zero budget.** Only free and open tools, datasets and compute may be used: the team laptop, "
        "Kaggle's free GPU and Groq's free tier.",
        "**CPU-only reference hardware.** The reasoning must run on a laptop CPU; the detector is the only "
        "heavy neural step.",
        "**Offline, batch analysis.** The system audits recordings that already exist. Real-time alerting, "
        "deployment inside cameras or on edge devices, and integration with live Safe City systems are out of "
        "scope [1].",
        "**Pretrained detectors.** Training a large custom detector is out of scope [1]. A small fine-tune on "
        "the team's own labelled frames is allowed (TBD-4).",
        "**Licences.** inD may be used for research but may not be passed on, so it stays on the team's "
        "machine and is left out of any public copy. FLUID, pNEUMA, DhaTraX, Delhi NCR and Songdo are CC BY "
        "4.0 and must be shown with their credit. Ultralytics YOLO is AGPL-3.0, which matters for any "
        "commercial release (Section 6.2).",
        "**Privacy.** No face or number plate may reach any output, so road users are drawn from their tracks.",
        "**Physics.** Headings and sideways motion must respect the kinematic bicycle model's turning limit, "
        "and in the margin search a changed road user keeps its recorded path.",
        "**Technology.** Python for all processing; plain HTML, CSS and JavaScript modules for the pages, with "
        "no build step; files on disk in place of a database server.",
        "**Measurement limits.** Gaps smaller than the sensor can resolve (0.2 m for drones, 0.5 m for pole "
        "cameras) are reported as too close to call.",
    ]),
]

C["User Documentation"] = [
    ("p", "The following user documentation is delivered with the software, as Markdown files in the project "
          "repository and as pages inside the app:"),
    ("b", [
        "**README:** installation, the one-command audit, and every script in pipeline order.",
        "**Web app guide** (webapp/README.md): every page, and the rules for hosting a public copy.",
        "**Filming guide** (docs/FILMING_GUIDE.md): where to put the camera, how to measure ground points, and "
        "the privacy rules for the team's own footage.",
        "**Demo walkthrough** (docs/DEMO.md): a five-minute tour of the results.",
        "**In the app:** the Method page explains the audit in plain words, a keyboard sheet lists the "
        "shortcuts, and the server publishes its API documentation at /api/docs.",
        "**Progress report:** every measured result with the script that produced it.",
    ]),
]

C["Assumptions and Dependencies"] = [
    ("sub", "Assumptions"),
    ("item", [
        ("A1", "Footage comes from a camera that does not move or zoom during a recording, such as a pole camera "
               "or a hovering drone."),
        ("A2", "The ground in view is flat enough for one homography to map it to metres."),
        ("A3", "Pretrained detectors see the main road users well enough from a raised camera. Three-wheelers "
               "need the optional South Asian detector, and Pakistani qingqis and pedal rickshaws may be missed "
               "until a fine-tune is done (TBD-4)."),
        ("A4", "Permission to film a Pakistani junction will be given (TBD-1)."),
        ("A5", "In a margin replay the other road user keeps its recorded motion, so a margin measures how close "
               "an encounter came and does not predict what would have happened next."),
    ]),
    ("sub", "Dependencies"),
    ("item", [
        ("D1", "The open datasets stay available from their hosts: FLUID [14] on Figshare; inD [15] through "
               "levelXdata; pNEUMA [16], DhaTraX [17], Delhi NCR [18] and Songdo [19] on Zenodo."),
        ("D2", "Ultralytics YOLO, the UVH-26 weights on Hugging Face, and the Python packages of Section 3.3 "
               "stay available."),
        ("D3", "Groq's free API serves the optional language-model reader; the rule-based reader takes over "
               "when it is unavailable."),
        ("D4", "The team laptop does all processing, and Kaggle provides any GPU work."),
    ]),
]

C["User Interfaces"] = [
    ("p", "The user interface is a web application served from the analyst's own computer and opened in a "
          "browser. Every page follows the same rules:"),
    ("b", [
        "A top bar on every page holds the product name and the main pages (Overview, Control room, Find, "
        "Review, Clips, What if, Method), with buttons for Add footage, refreshing the results, the keyboard "
        "shortcut sheet, and a light or dark theme.",
        "Breadcrumbs under the top bar show where a page sits, for example Overview, Xuancheng, Junction FI.",
        "Road users are drawn from their tracks as coloured footprints on one background picture of the place: "
        "an aerial photo, or a still frame from the camera drawn through its calibration.",
        "Every number carries a plain label and a unit (s, m or km/h), and colour is always paired with text.",
        "Long jobs show their stage, progress and speed, and can be cancelled. Errors appear in the page as a "
        "short message that says what went wrong.",
        "Review pages work from the keyboard: 1 marks a near miss real, 2 a tracking error, 3 unsure, N moves "
        "to the next case and P to the previous one.",
    ]),
    ("p", "Figures 2 to 8 show the main screens as built in release 1.0."),
    ("fig", SHOT("ui_overview"), 6.0, "Figure 2: Overview. Every site ranked by near misses per hour, with a "
                                      "starting point for each kind of user"),
    ("fig", SHOT("ui_site"), 6.0, "Figure 3: Site page. The risk map and near misses drawn on the aerial photo, "
                                  "beside the closest calls"),
    ("fig", SHOT("ui_event"), 6.0, "Figure 4: Near-miss page. What happened beside the smallest change that makes "
                                   "it a collision, the distance over time, the verdict buttons and every change "
                                   "that collides"),
    ("fig", SHOT("ui_live"), 6.0, "Figure 5: Control room. Recorded CCTV footage from Dhaka replayed as live "
                                  "feeds, with an alert for each near miss"),
    ("fig", SHOT("ui_whatif"), 6.0, "Figure 6: Scene what-if. The same stretch run by the world model with and "
                                    "without a change, near misses compared pair by pair"),
    ("fig", SHOT("ui_add"), 6.0, "Figure 7: Add footage, the first step of the four-step wizard"),
    ("fig", SHOT("ui_review"), 6.0, "Figure 8: Hand review. The 60-case review sheet with keyboard verdicts"),
    ("p", "Printable outputs follow the same visual rules: the Latent Risk Report and replay page for each site, "
          "the action sheet for each site, and the one-page incident report."),
]

C["Hardware Interfaces"] = [
    ("b", [
        "**Cameras.** The system has no direct link to camera hardware. Video arrives as files that OpenCV can "
        "read (for example MP4) from any camera: a phone, a drone, a pole camera or a CCTV export. The filming "
        "guide asks for 25 or 30 frames a second at 1080p, from 5 to 10 m up, looking down at an angle, with "
        "the camera fixed for the whole recording.",
        "**Live cameras.** A network stream (RTSP or HTTP) or a USB webcam, read frame by frame, and recorded "
        "and audited in chunks of ten minutes by default.",
        "**GPU.** Optional. When a CUDA GPU is present the detector uses it automatically.",
        "**Printer.** Reports are printed from the browser.",
    ]),
]

C["Software Interfaces"] = [
    ("p", "Table 3 lists the software the product depends on and the data that crosses each interface."),
    ("tbl", "Table 3: Software interfaces",
     ["Component", "Version", "Data in and out", "Purpose"],
     [["Python", "3.11 or newer", "Runs every part of the system", "Runtime"],
      ["NumPy, SciPy, pandas", "2.0, 1.13, 2.2 or newer", "Arrays of tracks; tables of results",
       "Computation, smoothing, statistics"],
      ["Ultralytics (YOLO11 and ByteTrack)", "8.3 or newer", "In: video frames. Out: boxes, classes, track ids, "
       "scores", "Detection and tracking"],
      ["OpenCV", "4.9 or newer", "In: video files and streams. Out: frames", "Video decoding; homography "
       "fitting"],
      ["FastAPI and Uvicorn", "0.110 and 0.29 or newer", "In: HTTP requests. Out: JSON and files",
       "Web server and API"],
      ["Matplotlib and Pillow", "3.9 and 10.0 or newer", "Out: PNG drawings and background pictures",
       "Report figures and images"],
      ["Groq chat API (gpt-oss-120b)", "Online service", "Out: the question text only. In: a change in JSON "
       "(road user, kind of change, amount)", "Optional plain-English reader"],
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
        "connect. The pages exchange JSON with the server's API, which documents itself at /api/docs.",
        "**Uploads:** videos are sent in pieces, so a video of any length survives a slow or broken "
        "connection. Each piece is written to the upload folder and the file is put together on the server.",
        "**Language model:** HTTPS to the Groq API, only when a key is set. Only the question text is sent.",
        "**Live camera:** RTSP or HTTP from the camera to the server, only when the user connects one.",
        "**Public copy:** a copy hosted for other people (TBD-7) must run in public mode behind HTTPS (SE-6). "
        "Release 1.0 has no e-mail, user accounts or messaging.",
    ]),
]

# ------------------------------------------------------------------ section 4
FEATURES = [
    dict(name="Data Intake and Common Track Format", bo="BO-1", prio="High",
         why="Nothing else can run without it.",
         desc="Every source of motion data is converted into one track format in metres, so the rest of the "
              "system never needs to know where a recording came from.",
         sr=[("The administrator runs the converter for an open dataset.",
              "The system reads the source files, checks them, and writes one track file per recording."),
             ("A user uploads a CSV of tracks on Add footage.",
              "The system checks the columns, converts the rows, and starts the audit."),
             ("The source has gaps, jumps or a frozen clock.",
              "The system repairs what it can, leaves out the rows it cannot place in time, and reports how many "
              "it dropped and why.")],
         reqs=["The system shall store every recording in one common track format: one compressed file per "
               "recording holding, for each road user and frame, the position x, y in metres, the velocity in "
               "m/s, the heading, and a flag for measured or filled rows; and for each road user its original "
               "id, a common class (car, bus, truck, motorcycle, bicycle, three-wheeler, pedestrian or other), "
               "the source's own label, and its footprint length and width.",
               "The system shall convert each of the six open datasets (FLUID, inD, pNEUMA, DhaTraX, Delhi NCR "
               "and Songdo) into the common format.",
               "The system shall accept a CSV file of tracks with, for each road user and moment, an id, a time "
               "or frame number, and x, y in metres, plus the class and size when they are given.",
               "The system shall put tracks sampled at different instants onto one shared clock before any "
               "other step.",
               "The system shall detect rows that cannot be placed in time, such as rows that all share one "
               "frozen timestamp, leave them out, and report their number.",
               "The system shall read a large dataset straight from its compressed archive without unpacking "
               "it to disk.",
               "Dataset downloads shall resume after an interruption and be checked against the published "
               "checksums."]),
    dict(name="Perception for the Team's Own Footage", bo="BO-1 and BO-7", prio="High",
         why="Without it the system cannot audit a Pakistani junction.",
         desc="Turns video from a camera or a live stream into tracks in metres. A pretrained detector finds the "
              "road users in each frame, ByteTrack links them over time, and a homography maps image positions "
              "to the ground.",
         sr=[("The user opens Add footage and chooses video files, or enters a live camera address.",
              "The system uploads the files in pieces and shows a frame from the video."),
             ("The user clicks ground points on the frame and types their measured positions in metres.",
              "The system fits the homography and shows its position error on the check points."),
             ("The user chooses the settings, such as South Asian classes, and starts.",
              "The system queues the job and shows its stage and frames per second."),
             ("Detection and tracking finish.",
              "The system writes the tracks in the common format, deletes the uploaded video unless asked to "
              "keep it, and continues the audit.")],
         reqs=["The system shall detect cars, buses, trucks, motorcycles, bicycles and pedestrians in every "
               "analysed frame with a pretrained YOLO11 detector, keeping detections with a confidence of at "
               "least 0.25.",
               "The system shall offer an optional South Asian detector (UVH-26) that adds three-wheelers and "
               "other regional classes. When it is on, the system shall keep every UVH-26 box, add a COCO vehicle "
               "box only where it overlaps no UVH-26 box by an IoU of 0.3 or more, and take people from the "
               "COCO detector.",
               "The system shall link detections across frames into tracks with ByteTrack.",
               "The system shall map image positions to ground metres with a homography fitted from at least "
               "four ground points that the user marks on a frame and measures on site.",
               "The system shall measure the homography's position error in metres on check points that were "
               "not used to fit it, and show it to the user.",
               "The system shall read video files of any length and live streams (RTSP, HTTP or a webcam). A "
               "live stream shall be recorded and audited in chunks of a set length, ten minutes by default.",
               "The system shall let the user analyse every n-th frame, to trade detail for speed.",
               "The system shall delete an uploaded video once its tracks exist, unless the user ticked \"keep "
               "the video\"."]),
    dict(name="Kinematic State and Data-Quality Gates", bo="BO-2", prio="High",
         why="Margins measured on jittery or broken tracks would be wrong.",
         desc="Turns raw tracks into smooth, physically possible motion, and decides which encounters can be "
              "measured at all.",
         sr=[("Tracks arrive from Feature 4.1 or 4.2.",
              "The system smooths them, computes speed and heading, and gives every road user a footprint."),
             ("An encounter fails a data-quality gate during the scan.",
              "The system sets it aside and counts it under the reason it failed.")],
         reqs=["The system shall smooth positions with a Kalman filter and a Rauch-Tung-Striebel smoother, and "
               "take velocity from the smoothed track.",
               "The system shall take each road user's heading from its motion and shall never let it turn "
               "faster than the kinematic bicycle model allows for its class and speed.",
               "The system shall give each road user a footprint rectangle: the measured length and width when "
               "the source provides them, and otherwise a nominal size for its class.",
               "The system shall set aside, and count by reason, every encounter between two people on foot (who "
               "do not crash into each other), and every encounter in which the two boxes already "
               "overlap in the recording, a track runs backwards, a road user is tracked for less than 2 s, or "
               "the closest gap is below what the sensor can resolve (0.2 m for drones, 0.5 m for pole cameras).",
               "For pole-camera footage the system shall report how far from the camera encounters can be "
               "measured reliably."]),
    dict(name="Conflict Scan and Baseline Safety Measures", bo="BO-6", prio="High",
         why="The baselines are what the risk margin is judged against.",
         desc="Lists every close encounter and computes the standard surrogate safety measures, time to "
              "collision (TTC) [20] and post-encroachment time (PET) [21]. They are the baselines the risk margin "
              "is compared with, and they let the system be checked against conflicts labelled by other people.",
         sr=[("An audit reaches the scan stage.",
              "The system examines every pair of road users present at the same time and writes the list of "
              "candidate encounters with their TTC, PET, closest gap and conflict type.")],
         reqs=["The system shall examine every pair of road users present at the same time in a recording and "
               "record, for each pair, the minimum two-dimensional TTC between their oriented footprints, the "
               "closest gap, and the time of closest approach.",
               "The system shall compute PET for every pair whose paths cross, with entry and exit times "
               "interpolated between frames.",
               "The system shall classify each encounter as rear end, angle, sideswipe or head on.",
               "The system shall flag an encounter by TTC when its TTC is at most 2 s and by PET when its PET is "
               "at most 1 s, and show both flags beside every near miss.",
               "For dense recordings the system shall let the user limit the margin search to the most critical "
               "pairs (the Athens and Dhaka audits used 4,000 per recording)."]),
    dict(name="Risk Margin Search", bo="BO-3 and BO-4", prio="High",
         why="It is the core contribution of the project.",
         desc="The core of the system. For each encounter one road user is replayed with one change while the "
              "other does exactly what it did, and the change is shrunk by bisection until the two footprints "
              "stop touching. Three kinds of change are tried: arriving earlier or later, braking later (only "
              "where the road user really braked), and going faster or slower.",
         sr=[("An audit reaches the margin stage.",
              "For every candidate pair the system tries each change in both directions on both road users, and "
              "records the smallest one that causes contact, with its evidence."),
             ("The smallest timing or braking change is 0.5 s or less.",
              "The system marks the encounter as a near miss and ranks it by its margin."),
             ("No change within the search range causes contact.",
              "The system records the encounter as resolvable without a collision.")],
         reqs=["For every resolvable encounter the system shall find, for each of the two road users, the "
               "smallest timing shift (earlier or later), the smallest braking delay, and the smallest speed "
               "change (faster or slower) that makes their footprints touch.",
               "The search shall use bisection over each change, with the other road user following its "
               "recording exactly.",
               "The system shall check contact between the two footprint rectangles in continuous time between "
               "frames.",
               "The system shall try a braking delay only for a road user that really braked in the recording.",
               "The system shall call an encounter a near miss when a timing change of at most 0.5 s or a "
               "braking delay of at most 0.5 s causes contact. Speed changes shall be reported for every "
               "encounter and shall not count toward this definition.",
               "The system shall keep an evidence record for every encounter: each change tried, the moment of "
               "contact, and every contact decision made along the way.",
               "A road user whose track has ended shall not be able to cause a collision after it has gone.",
               "The system shall also report near-miss counts at lines of 0.25 s and 1 s, so the effect of the "
               "0.5 s choice is visible."]),
    dict(name="What-If Sweep: Where and When", bo="BO-5", prio="High",
         why="An engineer needs to know where on the ground and at what time a site is risky.",
         desc="Replays every encounter under a fixed sweep of up to 120 small changes, and turns the ones that "
              "end in contact into a risk map and a list of risky moments for each site.",
         sr=[("The margin search for a recording finishes.",
              "The system sweeps every replayed encounter and stores each what-if that ends in contact with its "
              "place and moment."),
             ("The user opens a site page.",
              "The system shows the risk map, the riskiest moments, and which changes and which road users "
              "produce the risk.")],
         reqs=["For every replayed encounter the system shall try timing shifts of 0.1 to 1.0 s either way; "
               "speed changes of 1 to 10 km/h for each road user, starting 3 s before the riskiest moment; "
               "sideways drifts of 0.1 to 1.0 m to either side for each road user, eased in over 2 s; and "
               "braking delays of 0.1 to 1.0 s for each road user that braked.",
               "The system shall skip any drift that the road user could not make within the kinematic bicycle "
               "model's turning limit at its speed.",
               "The system shall weight every what-if that ends in contact by how ordinary the change is, using "
               "normal curves with spreads of 0.5 s for timing and braking, 2.5 km/h for speed and 0.3 m for "
               "drift, and add the weights into a risk score.",
               "The system shall produce for each site a risk map on squares of ground (5 m, smaller on narrow "
               "roads), the riskiest 2-second moments, and the share of risk from each kind of change and each "
               "pair of road-user classes.",
               "The system shall present the risk score as a ranking of places and moments, labelled so that it "
               "cannot be read as a number of crashes."]),
    dict(name="World Model and Scene What-If", bo="BO-3 and BO-5", prio="Medium",
         why="It answers questions about a whole scene, such as a speed limit, beyond single encounters.",
         desc="Runs a whole stretch of a recording again with part of its traffic changed, every road user "
              "reacting, and compares the near misses with the same stretch run without the change. It answers "
              "questions such as \"what happens here if every motorcycle rides 5 km/h slower?\"",
         sr=[("The user opens What if and picks a site, a recording, a stretch, the road users to change and the "
              "change (slower by some km/h, a speed cap, or a share of their own speed).",
              "The system queues a job that builds both worlds and audits each one."),
             ("The job finishes.",
              "The system plays both worlds side by side on one clock and shows the near misses that are new and "
              "gone, the speeds, the contacts the model could not avoid, and the chance that the difference is "
              "luck.")],
         reqs=["With no change, the world model shall reproduce the recording to within 0.01 m for every road "
               "user.",
               "Every road user shall keep its recorded path, and its recorded timetable along it, while nobody "
               "is in its way.",
               "Every half second the system shall predict each footprint 0.2 to 3.2 s ahead and, for each "
               "predicted conflict, make one road user give way. A follower shall follow its leader with the "
               "Intelligent Driver Model fitted for its city and class; at a crossing the road user that reaches "
               "the shared ground first shall go first.",
               "A road user shall be able to move sideways off its recorded path to avoid a conflict: by at most "
               "1.5 m for cars and motorcycles, 1.2 m for three-wheelers and 1 m for buses, trucks, cyclists and "
               "pedestrians, within the kinematic bicycle model's limits, and only onto ground that road users of "
               "its kind used in the recording.",
               "A road user that gave way shall speed up again at a comfortable rate and rejoin its timetable "
               "later, without jumping.",
               "The system shall audit both worlds with the same pipeline, compare their near misses pair by "
               "pair, give the chance of a split at least as uneven under a two-sided sign test, and say plainly "
               "when the difference could be chance.",
               "The system shall show the contacts the model could not avoid in each world, so a user can see "
               "when the model is out of its depth.",
               "The system shall offer only changes that slow road users down, because on its recorded path a "
               "faster road user cannot overtake the one in front."]),
    dict(name="Plain-English What-If", bo="BO-5", prio="Medium",
         why="It lets a user without technical training ask the engine a question.",
         desc="A user types a question such as \"what if the cyclist came half a second earlier?\" A language "
              "model, or a rule-based reader when no key is set, turns it into a formal change, and the physics "
              "engine answers it.",
         sr=[("The user types a what-if on a near-miss page.",
              "The system shows the change it understood, replays it, and reports whether and when the two road "
              "users touch."),
             ("The question cannot be read.",
              "The system says so, and the what-if lab stays available for the same change.")],
         reqs=["The system shall translate a plain-English what-if into a formal change: which road user, which "
               "kind of change, how much, and from when.",
               "The language model shall only translate the question. Whether a collision happens shall be "
               "decided by the physics engine.",
               "The system shall show the user the formal change it understood together with the answer.",
               "When no language-model key is set or the service fails, the system shall use a rule-based "
               "reader for common phrasings.",
               "The system shall send only the question text to the language-model service."]),
    dict(name="Reports, Replay and Action Sheet", bo="BO-5", prio="High",
         why="The reports are what a traffic authority acts on.",
         desc="Gives each site its results in forms a person can act on: a ranked report, an animated replay, an "
              "action sheet in plain words, printable incident reports and CSV exports.",
         sr=[("An audit finishes.",
              "The system writes the report, the replay page and the action sheet for the site."),
             ("The user clicks Print report, Incident report or CSV.",
              "The system opens a printable page or downloads the file.")],
         reqs=["The system shall produce for each site a Latent Risk Report that opens with one sentence of the "
               "form \"In H hours of video this site came within half a second of a collision N times, about M "
               "an hour\", then ranks the near misses by margin and draws the worst ones from above.",
               "The system shall produce an animated replay of each near miss that shows what happened beside "
               "the smallest change that makes it a collision, with the distance between the two road users "
               "over time.",
               "The system shall produce an action sheet for each site that names its three biggest problems in "
               "plain words, with how often, where and when they happen, how sure the result is, what to check "
               "on site, and the measures engineers usually consider for that kind of conflict, named as in the "
               "FHWA Proven Safety Countermeasures [22].",
               "The system shall produce a printable one-page incident report for any near miss, with three "
               "pictures, the numbers, and what would have made it a crash.",
               "The system shall export any filtered list of near misses as a CSV file.",
               "Every report shall state the method's limits, including that a margin measures how close an "
               "encounter came."]),
    dict(name="Web Application", bo="BO-5", prio="High",
         why="It is how every user class reaches the results.",
         desc="Puts the audit in one place that a traffic inspector can work in, from adding footage to "
              "reviewing what it found.",
         sr=[("The user opens the app.", "The Overview page ranks every site."),
             ("The user clicks a site.", "The Site page shows its risk map, closest calls and recordings."),
             ("The user clicks a near miss or an alert.",
              "The Near-miss page replays it with the what-if lab beside it."),
             ("The user starts an audit or a what-if.",
              "The job runs in the background and Audits running shows its progress.")],
         reqs=["The system shall provide an Overview page that ranks every audited site by near misses per hour, "
               "with its picture and what drives its risk.",
               "The system shall provide a Site page with the risk map and every near miss drawn on the picture "
               "of the place, the closest calls, and every recording.",
               "The system shall provide a Control room page that replays the recordings of a city as camera "
               "feeds at 1x to 16x and adds an alert to a list the moment each near miss happens. Clicking an "
               "alert shall open that near miss.",
               "The system shall provide a Near-miss page with a what-if lab in which the user picks the road "
               "user, the kind of change and its size, and the replay updates within one second.",
               "The system shall provide Find (every near miss in one table, filtered by place, road users, "
               "closeness and cause), Compare (up to four sites side by side), Clips (every recording and how far "
               "its audit has got) and Method (the method in plain words).",
               "The system shall provide an Add footage wizard in four steps (what you have, place and camera, "
               "settings, start) for video files, a live camera or a CSV of tracks.",
               "The system shall run audits and what-ifs as background jobs, one at a time, each in its own "
               "process so that closing the page does not stop it, and shall show each job's stage and speed "
               "with a cancel button.",
               "The system shall reload its results from disk when the user presses refresh, without a restart.",
               "The system shall have a public mode that leaves out inD and switches off adding footage and "
               "running what-ifs.",
               "The system shall offer a 3D view of any recording: road users as blocks of their footprint and "
               "a typical height for their class, standing on the picture of the place, which the user can turn, "
               "zoom and play like the flat view."]),
    dict(name="Hand Review", bo="BO-6", prio="Medium",
         why="It is the human check on whether the near misses are real.",
         desc="Lets the team check by eye whether the near misses the system finds are real.",
         sr=[("A reviewer opens Review and presses Start reviewing.",
              "The system opens the first case of the sample."),
             ("The reviewer presses 1, 2 or 3.", "The system saves the verdict and moves on."),
             ("The reviewer presses Write to review sheet.",
              "The system writes every verdict into the review sheet.")],
         reqs=["The system shall draw a random sample of near misses across sites into a review sheet, with 60 "
               "cases in release 1.0.",
               "The system shall let a reviewer step through the cases with keyboard verdicts (1 real, 2 tracking "
               "error, 3 unsure, N next, P previous) and an optional note and name.",
               "The system shall save each verdict when it is given, and write all verdicts into the review sheet "
               "(CSV) with one button.",
               "The system shall show review progress: cases reviewed and the count of each verdict."]),
    dict(name="Evaluation Against Labels and Crash Records", bo="BO-6", prio="Medium",
         why="These checks are what make the results trustworthy.",
         desc="The checks that keep the system honest: tests with answers known in advance, comparison with "
              "conflicts labelled by other people, transfer of the fitted physics to a city it was not fitted "
              "on, police crash records, and a flag for possible real crashes.",
         sr=[("The administrator runs the tests.", "Each test prints PASSED or FAILED."),
             ("The administrator runs a comparison script.",
              "The system writes the agreement figures to a results file.")],
         reqs=["The system shall include known-answer tests for TTC, PET, the smoother, the margin search, the "
               "drift what-if and the homography, each printing PASSED or FAILED.",
               "The system shall compare its baseline with FLUID's 855 labelled conflicts and with the conflicts "
               "that FLUID's authors labelled on inD and Songdo, reporting agreement on TTC, on conflict type, and "
               "how many of them it finds.",
               "The system shall fit the car-following constants on some cities and test them on a city they "
               "were not fitted on.",
               "Given police crash records with positions, the system shall place them on each site's ground grid "
               "and test whether crashes fall where near misses concentrate, against chance and against traffic "
               "volume [23].",
               "The system shall flag possible crashes, in which two road users that were apart closed at 2 m/s "
               "or more, one lost at least 3 m/s within 0.6 s, and both then stood still for at least 2 s, for a "
               "person to check. It shall never report a flag as a confirmed crash.",
               "For every possible crash the system shall search from crash back to no crash: carried on "
               "straight from the instant before contact, the smallest single change (arriving earlier or "
               "later, braking earlier, going slower or faster, keeping further to one side) and the cheapest "
               "pair of changes, one for each road user, that would have kept the two apart; from these it "
               "shall name the likely cause and say how common the same pattern is among the site's near misses."]),
]

C["Performance Requirements"] = [
    ("p", "The product audits recordings offline, so its performance requirements are about turnaround on the "
          "reference laptop. Each target is followed by the value measured in release 1.0."),
    ("item", [
        ("PR-1", "Perception shall process at least 5 frames a second with the default detector, and at least 2 "
                 "frames a second with the South Asian detector (measured: about 7 and 2.2)."),
        ("PR-2", "The margin search shall take at most 0.5 s per encounter on average (measured: 0.1 to 0.3 s)."),
        ("PR-3", "The what-if lab shall update a replay within 1 s of a change (measured: about 0.05 s)."),
        ("PR-4", "A one-minute video shall go from upload to a new site in the app within 10 minutes (measured: a "
                 "54-second video in 290 s)."),
        ("PR-5", "Any page shall open within 3 s, because the server cuts the results into small files for each "
                 "page."),
        ("PR-6", "Batch steps shall use every processor core (as many worker processes as FYP_WORKERS sets) and "
                 "shall resume after an interruption without redoing finished work."),
    ]),
    ("p", "Rationale: these targets keep the product usable on a laptop. An hour of 30 frames-a-second video "
          "takes about four hours of detection on the reference CPU, and less on a GPU or with a frame stride. "
          "Real-time processing is out of scope [1]."),
]

C["Safety Requirements"] = [
    ("item", [
        ("SR-1", "The product shall present a near miss as a measurement of how close an encounter came. It "
                 "shall not estimate numbers of crashes, because the team's test of extreme value theory on these "
                 "data gave no usable estimate."),
        ("SR-2", "Results shall be used for safety analysis only. The Method page and every report shall say "
                 "that they must not be used for enforcement or to blame a person [1]."),
        ("SR-3", "Possible crashes (REQ-12.5) shall be shown only as cases for a person to check."),
        ("SR-4", "Every scene what-if shall show its uncertainty and the contacts the model could not avoid "
                 "(REQ-7.6 and REQ-7.7)."),
        ("SR-5", "Release 1.0 shall raise no real-time alarm to road users or control rooms. Alerts in the "
                 "Control room come from recorded footage."),
        ("SR-6", "Team members filming for the case study shall follow the filming guide; in particular, nobody "
                 "stands in moving traffic to measure ground points."),
    ]),
]

C["Security Requirements"] = [
    ("item", [
        ("SE-1", "Road users shall be drawn from their tracks, so no face or number plate from the video appears "
                 "in any output. The only photograph shown for a site shall be one background picture: an aerial "
                 "photo or a single still frame from the camera."),
        ("SE-2", "An uploaded video shall be deleted as soon as its tracks exist, unless the user chose to keep "
                 "it. The system shall delete files only inside its upload folder."),
        ("SE-3", "By default the server shall accept connections only from the same computer (127.0.0.1)."),
        ("SE-4", "The server shall check every requested file name against a strict pattern, so that no request "
                 "can read a file outside the results folders."),
        ("SE-5", "The language-model key shall be read from an environment variable and shall never be written "
                 "to disk, to a log or to a page."),
        ("SE-6", "A copy hosted for other people shall run in public mode (REQ-10.9) behind HTTPS."),
        ("SE-7", "Footage of a Pakistani junction shall be recorded only with the permission of whoever controls "
                 "the spot."),
    ]),
    ("p", "Release 1.0 runs on one computer for one team, so it has no user accounts. A hosted copy for several "
          "organisations would need sign-in and roles (TBD-7)."),
]

C["Software Quality Attributes"] = [
    ("item", [
        ("QA-1", "**Correctness.** Every measure shall be checked against answers known in advance and, where they "
                 "exist, against labels made by other people (Feature 4.12). Measured: on a hand-solved crossing "
                 "the timing margin equals the PET (0.40 s and 0.40 s); against FLUID's labels the TTC differs by "
                 "a median of 0.09 s."),
        ("QA-2", "**Reproducibility.** Every number in the reports, the progress report and the paper shall be "
                 "produced by a script from the stored results."),
        ("QA-3", "**Explainability.** Every near miss shall be traceable to its evidence record: the change, the "
                 "moment of contact and the contact checks."),
        ("QA-4", "**Robustness.** A power cut or a crash shall lose no finished work; every batch step and "
                 "run_all.bat resume where they stopped."),
        ("QA-5", "**Portability.** The system shall run on Windows and Linux with Python 3.11 or newer, and use a "
                 "stronger machine fully when FYP_WORKERS is raised."),
        ("QA-6", "**Usability.** A traffic engineer with no programming skill shall be able to audit a new video "
                 "through the Add footage wizard, without the command line."),
        ("QA-7", "**Maintainability.** Every data source shall enter through the common track format, so a new "
                 "dataset needs only a new converter."),
        ("QA-8", "**Testability.** Before a release, the known-answer tests and the 49 end-to-end browser checks of "
                 "the app shall pass."),
    ]),
]

C["Business Rules"] = [
    ("item", [
        ("BR-1", "Only footage recorded with permission may be audited."),
        ("BR-2", "inD data stays on the team's machine and is left out of public copies. Datasets under CC BY 4.0 "
                 "are shown with their credit on every page that uses them."),
        ("BR-3", "Hand-review verdicts are recorded by project team reviewers, each with the reviewer's name."),
        ("BR-4", "Adding footage and running what-ifs are available only in local mode."),
        ("BR-5", "Results are reported as near misses and margins. The team makes no crash predictions and assigns "
                 "no blame to individuals."),
        ("BR-6", "Only free tools and services are used."),
    ]),
]

C["Other Requirements"] = [
    ("p", "This section adds the data, legal and ethical requirements, then describes how the requirements were "
          "gathered and how they map to the design."),
    ("h2", "Data Requirements"),
    ("b", [
        "**Stored data:** common track files (.npz); conflicts, margins and sweeps (CSV and JSON); the small "
        "result files the app reads (JSON); camera files (JSON); review verdicts (CSV); and uploads while they "
        "are being processed.",
        "**Volume:** about 600 MB of tracks and results for the six datasets without inD. Raw downloads of about "
        "18 GB are kept only to convert a dataset again.",
        "**Retention:** tracks and results are kept, and uploaded video is deleted after tracking (SE-2). Any "
        "result can be generated again from the tracks.",
        "**No database server:** every step reads and writes files, so any step can be run again on its own.",
    ]),
    ("h2", "Legal and Ethical Requirements"),
    ("b", [
        "**Dataset licences:** FLUID, pNEUMA, DhaTraX, Delhi NCR and Songdo are CC BY 4.0 and are credited. inD "
        "is for non-commercial research and may not be passed on. The UVH-26 models are Apache-2.0. The "
        "Unfallatlas crash data is under the Data Licence Germany, Attribution 2.0.",
        "**Software licences:** Ultralytics YOLO is AGPL-3.0. A commercial release would need an Ultralytics "
        "enterprise licence or a detector under a permissive licence.",
        "**Filming:** footage is recorded only with permission (BR-1), and the people filmed are not identified "
        "(SE-1).",
        "**Use of results:** results support safety analysis only, and are never used for enforcement or to "
        "blame a person (SR-2).",
        "**Honest reporting:** every limit known to the team is stated in the reports and in Section 2.7 of this "
        "document.",
    ]),
    ("h2", "Requirement Gathering Methodology"),
    ("p", "The requirements were gathered with the seven methods summarised in Table 4. Two of them shaped this "
          "SRS most. First, much of it is data-driven: measuring six real datasets showed what the system must "
          "cope with before any code depended on it. Second, the requirements were checked by building a working "
          "prototype of every page and revising a requirement whenever a prototype showed it was wrong."),
    ("tbl", "Table 4: How the requirements were gathered",
     ["Method", "What it gave", "Requirements it shaped"],
     [["Problem and document study", "Road-safety records for Pakistan, the Safe City camera network, and "
       "surrogate safety practice (TTC, PET, SSAM)", "Product scope (Section 1.4); baselines in Feature 4.4"],
      ["Supervisor meetings and panel feedback", "Guidance from Dr. Khurram Jadoon and Engr. Ahsan Shah, including "
       "treating a scene as a set of event-level subproblems; the Presentation-I panel's request to aim at "
       "Pakistani traffic and to prove the method on open data first", "One encounter at a time (Feature 4.5); "
       "the case study (BO-7); South Asian detector (REQ-2.2); six datasets (REQ-1.2)"],
      ["Study of existing systems", "What TTC and PET tools, FLUID's labelled conflicts, adaptive stress testing "
       "and counterfactual video reasoning do and leave out", "Search for the smallest change, with evidence "
       "(REQ-5.1 to 5.6)"],
      ["Analysis of real data", "Measured problems in six open datasets: a frozen clock in Songdo, jittery "
       "pole-camera positions in Dhaka, boxes that overlap in dense traffic, tracking jumps of a few metres",
       "REQ-1.4, REQ-1.5, REQ-3.1, REQ-3.4, REQ-7.1"],
      ["User classes and scenarios", "Six user classes (Table 2), each with a scenario, such as a traffic "
       "officer who adds an hour of video and reviews the near misses afterwards", "Features 4.9 and 4.10; "
       "QA-6"],
      ["Prototyping and iteration", "A working version of every page, driven in a browser by 49 end-to-end "
       "checks; requirements were changed when a prototype showed a problem", "REQ-5.5 (speed changes left out "
       "of the near-miss count after they tripled it with slow encounters); REQ-7.4 (steering added after "
       "braking alone failed in lane-less traffic)"],
      ["Known-answer cases", "Hand-solved examples written before the code, such as a crossing whose margin "
       "must equal its PET", "REQ-12.1; QA-1"]],
     [1.45, 2.75, 2.3]),
    ("p", "No traffic engineer or traffic police officer has used the system yet. A feedback session with one is "
          "planned together with the Pakistani case study (TBD-6), and its findings will go into the next "
          "version of this SRS."),
    ("h2", "Requirement-to-Design Mapping"),
    ("p", "Table 5 traces every group of requirements to the business objective it serves, the design component "
          "that meets it (Figure 1), and the check that verifies it. Module names refer to the project "
          "repository."),
    ("tbl", "Table 5: Requirement-to-design mapping",
     ["Requirements", "Objective", "Design component and modules", "Verified by"],
     [["REQ-1.1 to 1.7", "BO-1", "Data converters: tracks.py, convert_*.py, download_data.py",
       "Converter checks; compare_songdo.py"],
      ["REQ-2.1 to 2.8", "BO-1, BO-7", "Perception: perception.py, mark_points.py; Add footage page; run_job.py",
       "test_perception.py; eval_detector.py; position error (TBD-2)"],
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
      ["REQ-10.1 to 10.10", "BO-5", "Web application: webapp/server.py, build.py, jobs.py, run_job.py, static "
       "pages, 3D view (view3d.js)", "49 end-to-end browser checks"],
      ["REQ-11.1 to 11.4", "BO-6", "Hand review: make_review.py; Review page", "Review sheet (TBD-3)"],
      ["REQ-12.1 to 12.6", "BO-6", "Evaluation: test_*.py, compare_*.py, fit_idm.py, crash_overlay.py, "
       "crash_flags.py, crash_reverse.py", "Result files in results/; test_crash_reverse.py"],
      ["PR-1 to PR-6", "BO-1, BO-4, BO-5", "perception.py, run_margins.py, webapp/engine.py, build.py",
       "Timings on the reference laptop"],
      ["SR-1 to SR-6, SE-1 to SE-7", "All", "server.py, run_job.py, perception.py, report pages",
       "Code review; public-mode check"],
      ["Research paper", "BO-8", "paper/ (outside this SRS)", "Supervisor review"]],
     [1.35, 0.95, 2.6, 1.6]),
]

C["Appendix A: Glossary"] = [
    ("tbl", None, ["Term", "Meaning"],
     [["Action sheet", "A one-page summary for each site of its three biggest problems in plain words, with what "
       "to check and the measures engineers usually consider."],
      ["Bisection", "A search that halves the range of a change at every step to find the smallest change that "
       "still causes contact."],
      ["ByteTrack", "A multi-object tracker that links an object's detections across video frames."],
      ["CC BY 4.0", "Creative Commons Attribution licence: data may be reused if the source is credited."],
      ["CNG, auto-rickshaw, qingqi", "Three-wheeled vehicles common in South Asia. A CNG is a gas-powered "
       "auto-rickshaw; a qingqi is a Pakistani motorcycle rickshaw."],
      ["Common track format", "The project's single file format for motion: one compressed file per recording "
       "with every road user's position, velocity, heading, class and footprint in metres."],
      ["CoTracker3", "A neural model from Meta AI that follows many chosen points through a video at once, "
       "even through short occlusions."],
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
      ["Latent risk", "The danger a scene contained but did not deliver."],
      ["LLM", "Large language model."],
      ["Near miss", "An encounter that a timing change or a braking delay of at most 0.5 s would have turned "
       "into a collision."],
      ["PET", "Post-encroachment time: the time between one road user leaving a spot and the other arriving "
       "at it."],
      ["Risk margin", "The smallest change to one road user's real motion that would have caused a collision."],
      ["Risk score", "The weighted count of what-ifs that end in contact, used to rank places and moments."],
      ["RTS smoother", "Rauch-Tung-Striebel smoother: a Kalman filter run forward and then backward over a "
       "whole track."],
      ["RTSP", "Real Time Streaming Protocol, used by network cameras."],
      ["Safe City", "A city camera network run by an authority such as the Punjab Safe Cities Authority."],
      ["SAM2", "Segment Anything Model 2, from Meta AI: given a box around an object in one frame, it "
       "outlines that object, pixel by pixel, through the rest of the video."],
      ["SDP", "Senior Design Project."],
      ["Site", "One audited place, such as a junction or a stretch of road, with one or more recordings."],
      ["TBD", "To be determined; see Appendix C."],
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
    ("p", "This appendix gives four analysis models: the data flow from footage to results (Figure 9), the use "
          "cases (Figure 10), the states of an audit job (Figure 11) and the data model (Figure 12)."),
    ("sub", "B.1  Data flow"),
    ("p", "Figure 9 follows one recording through the system. Footage or tracks come in, and perception and the "
          "kinematic state turn them into motion in metres. Changes come either from the system itself (the "
          "perturbation search) or from a plain-English question. Each changed world is checked for contact, the "
          "margin search shrinks the change until contact stops, and the results go to the ranked report, the "
          "replay and the evidence trail. Blue stages are neural, green stages are symbolic, and orange boxes are "
          "what the user gets."),
    ("figh", FIG("fig_workflow_rot"), 8.1, "Figure 9: Data flow from footage to results (turned sideways to fit the page)"),
    ("sub", "B.2  Use cases"),
    ("p", "Figure 10 shows which user class reaches which use case. Traffic engineers and researchers share most "
          "of the list; the language model and the camera are secondary actors that the system calls on."),
    ("fig", FIG("fig_usecases_p"), 6.0, "Figure 10: Use-case diagram"),
    ("sub", "B.3  States of an audit job"),
    ("p", "Figure 11 is the state-transition model of a job started from Add footage or What if. A job waits in "
          "the queue, runs its stages in order in its own process, and ends done, failed or cancelled. A failed "
          "or cancelled job can be queued again, and the stages it already finished are skipped. A job that "
          "starts from tracks skips the perception stage."),
    ("fig", FIG("fig_job_states_p"), 6.5, "Figure 11: State-transition diagram of an audit job"),
    ("sub", "B.4  Data model"),
    ("p", "Figure 12 is the data model as an entity-relationship diagram. A site has recordings; a recording has "
          "road-user tracks and encounters; each encounter has one margin result, many what-if results and at "
          "most one review verdict. Every entity is stored as files, as Section 6.1 describes."),
    ("fig", FIG("fig_data_model_p"), 6.5, "Figure 12: Data model (entity-relationship diagram)"),
]

C["Appendix C: To Be Determined List"] = [
    ("item", [
        ("TBD-1", "The Pakistani junction to film, and written permission to film it (BO-7; assumption A4)."),
        ("TBD-2", "The position error of the perception step on the team's own footage, from held-out ground "
                  "points (REQ-2.5; BO-1)."),
        ("TBD-3", "The verdicts of the team's hand review of the 60 sampled near misses (REQ-11.1 to 11.4)."),
        ("TBD-4", "Detection of qingqis and pedal rickshaws, which needs a few hundred labelled frames from the "
                  "team's footage for a fine-tune (REQ-2.2; assumption A3)."),
        ("TBD-5", "Crash records with positions for the filmed Pakistani junction, from Rescue 1122 or the "
                  "traffic police (REQ-12.4)."),
        ("TBD-6", "A feedback session in which a traffic engineer or traffic police officer uses the app "
                  "(Section 6.3)."),
        ("TBD-7", "Whether to host a public copy, and whether it needs user accounts (Sections 3.4 and 5.3)."),
        ("TBD-8", "Letting a car pass a slowed vehicle in lane-less traffic in the world model; today it can only "
                  "brake behind it (REQ-7.4)."),
        ("TBD-9", "Whether SAM2 masks or CoTracker3 point tracks should replace the bottom centre of the box as "
                  "each road user's ground point; gpu/track_refine.py measures this on a Colab GPU, and the team's "
                  "own footage decides it (REQ-2.4)."),
        ("TBD-10", "Access to CARL-D (15,000 labelled images from Pakistani roads), requested to fine-tune the "
                   "detector on Pakistani vehicles (REQ-2.2, TBD-4)."),
    ]),
]

# =====================================================================================
# DOCUMENT MACHINERY
# =====================================================================================


def add_style(doc, name, base, size=None, bold=None, italic=None, before=None, after=None, line=None,
              align=None, left=None, hanging=None, keep_next=None, color=None):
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
    add_style(doc, "SRS Item", "SRS Body", after=4, left=0.75, hanging=0.75)
    add_style(doc, "SRS Req", "requirement", before=0, after=5, line=14.5, left=1.92, hanging=0.92)
    add_style(doc, "SRS Ref", "SRS Body", size=11, after=3, line=13, left=0.45, hanging=0.45)
    add_style(doc, "SRS Sub", "SRS Body", size=12.5, bold=True, before=10, after=4, keep_next=True)
    add_style(doc, "SRS Figure", "Normal", before=8, after=2, line="single", align=WD_ALIGN_PARAGRAPH.CENTER,
              keep_next=True)
    add_style(doc, "SRS Caption", "Normal", size=10.5, italic=True, before=2, after=12, line="single",
              align=WD_ALIGN_PARAGRAPH.CENTER)
    add_style(doc, "SRS Table Caption", "SRS Caption", before=8, after=4, keep_next=True)
    add_style(doc, "SRS Table", "Normal", size=9.5, before=1.5, after=1.5, line="single")
    add_style(doc, "SRS Spacer", "Normal", size=4, before=0, after=4, line="single")


def add_runs(par, text):
    for part in re.split(r"(\*\*[^*]+\*\*)", text):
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
                    shd.set(qn("w:fill"), "E3E8EF")
                    cell._tc.get_or_add_tcPr().append(shd)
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
            elif kind == "figh":
                self.figure(b[1], None, b[3], height=b[2])
            elif kind == "tbl":
                self.table(b[1], b[2], b[3], b[4])
            else:
                raise ValueError(kind)


def features(w):
    w.p("The functional requirements are organised by system feature. Features 4.1 to 4.4 prepare the data, "
        "4.5 to 4.8 are the reasoning engine, and 4.9 to 4.12 are what the user sees and how the results are "
        "checked. Figure 9 in Appendix B shows the data flow through them.")
    for n, f in enumerate(FEATURES, 1):
        w.p(f["name"], "Heading 2")
        w.p("4.%d.1\tDescription and Priority" % n, "level 4")
        w.p(f["desc"] + " This feature serves " + f["bo"] + ".", "SRS Body Indent")
        w.p("**Priority: %s.** %s" % (f["prio"], f["why"]), "SRS Body Indent")
        w.p("4.%d.2\tStimulus/Response Sequences" % n, "level 4")
        w.table(None, ["Stimulus", "Response"], [list(x) for x in f["sr"]], [2.45, 3.05], indent=1.0)
        w.p("4.%d.3\tFunctional Requirements" % n, "level 4")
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
    set_par_text(ver, "Version 1.0")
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
    last = byline_after(last, "Signature: ______________________", size=11.5, bold=False, before=6, after=4)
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
    for j, wdt in enumerate((1.6, 1.45, 2.65, 0.8)):
        t.columns[j].width = Inches(wdt)
        for row in t.rows:
            row.cells[j].width = Inches(wdt)
    vals = ["PID 52 team", DATE, "First version, for Presentation II", "1.0"]
    for j, v in enumerate(vals):
        cell = t.rows[1].cells[j]
        set_par_text(cell.paragraphs[0], v)
    if len(t.rows) > 2:
        for r in t.rows[2:]:
            r._tr.getparent().remove(r._tr)


def remove_between(doc, start_el, stop_el):
    kids = body_children(doc)
    i, j = kids.index(start_el), kids.index(stop_el)
    for el in kids[i + 1:j]:
        if el.find(".//" + qn("w:sectPr")) is not None:
            continue
        el.getparent().remove(el)


def main():
    doc = docx.Document(TEMPLATE)
    setup_styles(doc)
    cover(doc)
    headers(doc)
    revision_history(doc)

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


if __name__ == "__main__":
    main()
