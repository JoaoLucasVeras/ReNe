// Extension slides: oracle headroom and partner cost (numbers from extension_report.json).
// Usage: node build_extension_slides.js <repo> <out.pptx>. Needs pptxgenjs; SKILL_DIR must point
// to a folder with scripts/apply_theme.js (writes theme colors); drop that call to skip theming.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.SKILL_DIR + "/scripts/apply_theme.js");

const repo = process.argv[2];
const out = process.argv[3];
const R = JSON.parse(fs.readFileSync(path.join(repo, "results/summaries/extension_report.json"), "utf8"));

const THEME = {
  name: "ReNe Extension",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1F2328", lt1: "FFFFFF", dk2: "4A5058", lt2: "F1F2F4",
    accent1: "4C78A8", accent2: "F58518", accent3: "54A24B", accent4: "3A3F45",
    accent5: "9AA0A6", accent6: "C8102E", hlink: "4C78A8", folHlink: "6E5494",
  },
};
const HEX = { b1: "4C78A8", ai: "F58518", b2: "54A24B", oracle: "3A3F45", grid: "E3E5E8", muted: "6B7178" };

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "ReNe extension: oracle headroom and partner cost";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "EXT_CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9, h: 0.8,
      fontSize: 28, bold: true, color: C.text1, valign: "top", align: "left", margin: 0 }, text: "" } },
    { text: { text: "Extension analysis (not part of the frozen comparison) | offline, frozen test seeds 1001-1005",
      options: { x: 0.5, y: 5.2, w: 7.8, h: 0.3, fontSize: 9, color: C.text2, margin: 0 } } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 9, color: C.text2, align: "right" },
});

const pct = (x) => (x * 100).toFixed(1);
const o = R.oracle_overall;
const dist = ["none", "intent_mismatch", "braking", "cut_in"];
const distLabel = ["No disturbance", "Intent change", "Front car brakes", "Car cuts in"];
const D = R.deal_rate_by_disturbance_pct;

function statCard(slide, x, y, w, big, label, color, name) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 1.05, rectRadius: 0.08,
    fill: { color: C.background2 }, line: { color: C.background2 }, objectName: name + " card" });
  slide.addText(big, { x: x + 0.15, y: y + 0.08, w: w - 0.3, h: 0.5, fontSize: 26, bold: true,
    color, margin: 0, isTextBox: true, objectName: name + " value" });
  slide.addText(label, { x: x + 0.15, y: y + 0.58, w: w - 0.3, h: 0.42, fontSize: 11,
    color: C.text2, margin: 0, valign: "top", isTextBox: true, objectName: name + " label" });
}

pres.addSection({ title: "Extension: why never-cancel wins" });

// Slide 1: oracle vs managers by disturbance
{
  const s = pres.addSlide({ masterName: "EXT_CONTENT", sectionTitle: "Extension: why never-cancel wins" });
  s.addText("Even a future-knowing oracle barely beats never-cancel", { placeholder: "title" });
  const series = [
    ["Never cancel (B1)", "one_shot"], ["AI (B4)", "learned"],
    ["Paper's rule (B2)", "paper_cancel_merge_adapted"], ["Oracle", "oracle"],
  ].map(([name, key]) => ({ name, labels: distLabel, values: dist.map((d) => Math.round(D[d][key] * 10) / 10) }));
  s.addChart(pres.charts.BAR, series, {
    x: 0.4, y: 1.15, w: 6.2, h: 3.95, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60,
    chartColors: [HEX.b1, HEX.ai, HEX.b2, HEX.oracle],
    showTitle: true, title: "% of scenarios merged through the deal (260-320 m ramps)",
    titleFontSize: 11, titleColor: HEX.muted, titleFontFace: "+mn-lt",
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 8, dataLabelColor: HEX.muted,
    dataLabelFormatCode: "0", dataLabelFontFace: "+mn-lt",
    showLegend: true, legendPos: "b", legendFontSize: 9, legendFontFace: "+mn-lt", legendColor: HEX.muted,
    catAxisLabelFontSize: 9, catAxisLabelColor: HEX.muted, catAxisLabelFontFace: "+mn-lt",
    valAxisHidden: true, valAxisMaxVal: 110, valAxisMinVal: 0,
    valGridLine: { style: "none" }, catGridLine: { style: "none" },
    objectName: "Deal rate by disturbance chart",
  });
  statCard(s, 6.9, 1.2, 2.6, `${pct(o.scenarios_with_headroom)}%`,
    "of scenarios had any better single change", C.text1, "Headroom share");
  statCard(s, 6.9, 2.45, 2.6, `+${(100 * (o.oracle_all_deal - o.never_cancel_deal)).toFixed(1)} pts`,
    "best possible gain in deal merges (needs foresight)", C.accent4, "Max gain");
  statCard(s, 6.9, 3.7, 2.6, `0 of ${R.headroom_scenarios}`,
    "of those scenarios captured by any manager, AI included", C.accent6, "Captured");
  s.addNotes(
    "Our main result was that never cancelling wins. The obvious question is: could anything have beaten it? " +
    "To check, we built an oracle. For every test scenario it replays never-cancel, and at every decision point " +
    "it secretly tries each alternative, cancel or shift the timing by one second, peeks at how the episode ends, " +
    "and keeps the best. It cheats on purpose: it knows the future.\n\n" +
    `Even with that cheat, it only finds a better move in ${pct(o.scenarios_with_headroom)} percent of scenarios. ` +
    `Deal merges go from ${pct(o.never_cancel_deal)} to ${pct(o.oracle_all_deal)} percent, under two points. ` +
    "With no disturbance there is nothing to fix, and when a car cuts in nothing can be saved. " +
    "The only room is in braking and intent-change scenarios.\n\n" +
    "And none of our managers, including the AI, captured any of that room. So never-cancel wins because there was " +
    "almost nothing left to win, not because the AI was weak."
  );
}

// Slide 2: where the headroom is
{
  const s = pres.addSlide({ masterName: "EXT_CONTENT", sectionTitle: "Extension: why never-cancel wins" });
  s.addText("The little room there was sits in a few narrow situations", { placeholder: "title" });
  const cells = R.headroom_cells;
  const n = (action, ramp) => cells.filter((c) => c.oracle_all_action === action && c.ramp_end_m === ramp)
    .reduce((a, c) => a + c.scenarios, 0);
  const delay260 = n("RENEGOTIATE_DELAY", 260), delay270 = n("RENEGOTIATE_DELAY", 270), cancel320 = n("CANCEL", 320);
  const cards = [
    [HEX.b1, "Delay the deal by 1 s", `${delay260 + delay270} scenarios`,
      `Short ramps only: 260 m in light traffic (${delay260}) and 270 m in medium traffic (${delay270}). ` +
      "Braking or intent change. Turns a solo merge back into a deal merge."],
    [HEX.b2, "Cancel the deal", `${cancel320} scenarios`,
      "320 m ramp, light traffic, front car brakes. Turns a failed merge into a solo merge: the only case where cancelling helps."],
    [HEX.oracle, "Same moment", "t = 6 s",
      "In every case, the earliest moment a change helps is the first decision after the disturbance starts at 5 s."],
  ];
  cards.forEach(([color, head, big, body], i) => {
    const x = 0.5 + i * 3.1;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.55, w: 2.8, h: 2.75, rectRadius: 0.08,
      fill: { color: C.background2 }, line: { color: C.background2 }, objectName: `Headroom card ${i + 1}` });
    s.addShape(pres.shapes.OVAL, { x: x + 0.2, y: 1.75, w: 0.32, h: 0.32, fill: { color },
      line: { color }, objectName: `Headroom marker ${i + 1}` });
    s.addText(head, { x: x + 0.62, y: 1.73, w: 2.05, h: 0.36, fontSize: 14, bold: true, color: C.text1,
      margin: 0, valign: "middle", isTextBox: true, objectName: `Headroom heading ${i + 1}` });
    s.addText(big, { x: x + 0.2, y: 2.25, w: 2.4, h: 0.6, fontSize: 28, bold: true, color: C.text1,
      margin: 0, isTextBox: true, objectName: `Headroom number ${i + 1}` });
    s.addText(body, { x: x + 0.2, y: 2.95, w: 2.4, h: 1.25, fontSize: 12, color: C.text2, margin: 0,
      valign: "top", isTextBox: true, objectName: `Headroom detail ${i + 1}` });
  });
  s.addNotes(
    "So where was that small room? It falls into very specific pockets.\n\n" +
    `In ${delay260 + delay270} scenarios, all on the shortest ramps, pushing the deal back by one second would have kept it alive. ` +
    `In ${cancel320} scenarios on the 320 meter ramp, cancelling would have let the car merge on its own instead of not merging at all. ` +
    "That's the only place in the whole test set where cancelling actually helps.\n\n" +
    "Notice the timing: in every case the earliest helpful moment is the first decision after the disturbance starts. " +
    "The car can already see the braking by then, so in principle a smarter predictor could find some of these. " +
    "But it's a handful of cells out of thousands, and a ceiling of under two points. That's why we didn't go on to " +
    "redesign the simulator and retrain: there isn't enough room to justify it."
  );
}

// Slide 3: partner cost
{
  const s = pres.addSlide({ masterName: "EXT_CONTENT", sectionTitle: "Extension: why never-cancel wins" });
  s.addText("Holding the deal costs the partner car very little", { placeholder: "title" });
  const P = R.partner_cost_by_manager;
  const rows = [["one_shot", "Never cancel (B1)"], ["learned", "AI (B4, 5 seeds)"], ["paper_cancel_merge_adapted", "Paper's rule (B2)"]];
  const head = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text1 }, align: "center" } });
  const data = [[head("Manager"), head("Rear car holds the deal"), head("...of that in deals that fail"),
    head("Speed rear car gives up"), head("Hard braking (>1.5 m/s²)"), head("Rear car slowest speed (avg)")]];
  rows.forEach(([k, label]) => {
    const p = P[k];
    data.push([
      { text: label, options: { bold: true, align: "left" } },
      { text: `${p.rear_yield_s.toFixed(1)} s` },
      { text: `${p.wasted_yield_s.toFixed(1)} s (${Math.round(p.wasted_share * 100)}%)` },
      { text: `${p.rear_speed_shed_mps.toFixed(2)} m/s` },
      { text: `${p.rear_hard_brake_s.toFixed(2)} s` },
      { text: `${p.rear_min_speed_mps.toFixed(1)} m/s` },
    ]);
  });
  s.addTable(data, { x: 0.5, y: 1.25, w: 9, colW: [1.9, 1.45, 1.6, 1.4, 1.35, 1.3], fontSize: 12,
    color: C.text1, align: "center", valign: "middle", rowH: 0.48,
    border: { type: "solid", pt: 0.75, color: HEX.grid }, objectName: "Partner cost table" });
  const wasted = Math.round(P.one_shot.wasted_share * 100), wastedB2 = Math.round(P.paper_cancel_merge_adapted.wasted_share * 100);
  statCard(s, 0.5, 3.55, 4.3, `${wasted}-${wastedB2}%`,
    "of the rear car's cooperation goes to deals that end without a deal merge, for every manager", C.text1, "Wasted share");
  statCard(s, 5.2, 3.55, 4.3, "No savings",
    "Cancelling early does not spare the partner: the paper's rule wastes slightly more, not less", C.accent6, "No savings");
  s.addNotes(
    "A fair objection to never-cancel: isn't it selfish? The car behind is slowing down to hold the gap for us.\n\n" +
    `So we measured it on all 7,680 test scenarios per manager. The rear car holds the deal for about ${P.one_shot.rear_yield_s.toFixed(0)} seconds per episode, ` +
    `but it only gives up about ${P.one_shot.rear_speed_shed_mps.toFixed(1)} meters per second of speed in total, and on average its slowest moment is still about ${P.one_shot.rear_min_speed_mps.toFixed(0)} meters per second, close to highway speed. ` +
    "Hard braking is well under half a second.\n\n" +
    `The honest catch: over half of that cooperation, ${wasted} to ${wastedB2} percent, goes into deals that end up failing anyway. ` +
    "But that's true for every manager. Cancelling early, like the paper's rule, doesn't save the partner anything. " +
    "So the cost of never-cancel to other drivers is small, and the alternatives aren't cheaper."
  );
}

(async () => {
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
