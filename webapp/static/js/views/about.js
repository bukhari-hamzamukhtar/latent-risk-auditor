// Method: what the auditor does, in plain words, for anyone who opens the app cold.

import { h, api, icon, int, num } from "../lib.js";

export async function render(main) {
  const d = await api.get("/api/sites");
  const st = await api.get("/api/status", { fresh: true });
  const T = d.totals;
  const step = (n, title, text) => h("div.step", h("span.n", n), h("b", title), h("span", text));
  main.replaceChildren(h("div.page", h("div.prose",
    h("div.eyebrow", "Method"),
    h("h1", { style: { fontSize: "30px", color: "var(--text)", margin: "8px 0 12px" } }, "Finding the accidents that almost happened"),
    h("p", "Crashes are rare, so a junction can look safe in the crash records for years while it produces close calls every day. ",
      "The auditor looks for those close calls in ordinary traffic footage. For every pair of road users that came close, it asks ",
      h("b", "how small a change would have made them collide"), "."),
    h("div.steps",
      step("1", "Tracks", "Every road user in the footage becomes a track on the ground: where it is, which way it faces and how big it is, many times a second."),
      step("2", "Encounters", "Every pair of road users that comes close is found, including the pairs the usual measures miss."),
      step("3", "Smallest change", "Each encounter is replayed with one road user arriving earlier or later, braking later, or going faster or slower, and the smallest change that makes them touch is searched."),
      step("4", "What-if sweep", "Up to 120 small changes per encounter, including drifting sideways within the turning limit, show where and when a place comes closest to crashes."),
      step("5", "Report", "Near misses are ranked, mapped and replayed, and anyone can try their own what-if.")),
    h("h2", "What counts as a near miss"),
    h("p", "An encounter is a near miss when arriving at most ", h("b", "0.5 s"), " earlier or later, or braking at most ", h("b", "0.5 s"),
      " later, would have made the two footprints touch. The number shown with each near miss is that smallest change: 0.05 s means the two were a twentieth of a second from contact."),
    h("p", "Encounters whose tracks are unreliable are set aside before anything is counted: footprints that already overlap in the recording, a track that turns back on itself, a fragment shorter than 2 s, ",
      "and pairs closer than the boxes can be measured (0.2 m from a drone, 0.5 m from a pole camera)."),
    h("h2", "What a what-if assumes"),
    h("p", "Only one road user changes. It keeps its recorded path and its own speed profile, just shifted in time, sped up, or with its braking moved later; ",
      "a sideways drift is eased in over 2 s and never turns tighter than that road user can. The other road user does exactly what it did. ",
      "So a what-if measures how close the situation was. It does not predict what would have happened next, because in reality the other road user would often have reacted."),
    h("h2", "How it compares with TTC and PET"),
    h("p", "Time to collision (TTC) and post-encroachment time (PET) are the usual surrogate safety measures. On crossing paths the margin ranks encounters almost exactly as PET does. ",
      "Its value is in the cases they miss: across all sites ", h("b", int(T.neither) + " near misses"), " are flagged by neither, mostly road users that braked just in time."),
    h("h2", "This installation"),
    h("p", `${num(T.hours, 1)} hours of footage from ${T.sites} sites in ${T.countries} countries, ${int(T.recordings)} recordings, ${int(T.near)} near misses. `,
      `Results built ${d.built}. Plain-English what-ifs are read by ${st.language_model ? "a language model (GROQ_API_KEY is set)" : "the rule-based reader (set GROQ_API_KEY for a language model)"}; either way the physics decides the answer.`),
    h("h2", "Data"),
    h("p", d.sites.map((s) => s.licence).filter((v, i, a) => a.indexOf(v) === i).map((l) => h("span", { style: { display: "block" } }, l))),
    h("p.muted", { style: { fontSize: "13px" } }, "The app never shows video: every road user is drawn from its track, so no faces or number plates exist anywhere in it."))));
}
