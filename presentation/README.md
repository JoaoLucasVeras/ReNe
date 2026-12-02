# ReNe project presentation

Source of the 16-slide CMPE 249 presentation (December 2026).

- `SCRIPT.md`: the speaker script, one section per slide, ready to read or paste into speaker notes.
  Regenerate it from the slides' `<aside>` notes with `python presentation/build_script.py`.
- `deck.json`: slide order and fonts. `deck.css`: shared styles.
- `slides/*.html`: one file per slide (1920×1080). Each slide's speaker notes are in its `<aside>`.
- The replay slide uses `results/figures/comparison_s1001-c147.gif` from this repository.

The live deck, with presenter mode and PowerPoint/PDF export, is a private claude.ai
artifact owned by the author. These files are a copy for version control. Edit the live
deck, then copy the changes back here.

Slide 8 ("ablation-shield") reveals its four steps one at a time (`class="fragment"`).
PowerPoint and Google Slides exports drop these reveals. Add them again with
Insert → Animation if you need them.

## December 2 changes (post-freeze extension)

The deck went from 17 to 16 slides. To bring the live deck in line, in this order:

1. **Delete** `compute` (old slide 11). Its content is now one line on `setup` (slide 7):
   copy `slides/setup.html` over the live `setup` slide (new "Compute" line and one extra
   paragraph in the notes).
2. **Replace** `ablation-value` (slide 10) with `slides/ablation-value.html`: two cards instead
   of three, the B3 fix moved to one line, shorter notes.
3. **Replace** `oracle` (slide 13) with `slides/oracle.html`. It now also carries the partner
   cost (third card), so **delete** `partner-cost` (old slide 15).
4. **Add** `slides/decision-matters.html` right after `oracle`, as slide 14 ("When does the
   decision matter?"), from `docs/EXTENSION_RESULTS.md` sections C-F.
5. Slides `insights` and `close` are unchanged (now slides 15 and 16).

Final order: cover, problem, question, landscape, design, managers, setup, ablation-shield,
ablation-ramp, ablation-value, results, replay, oracle, decision-matters, insights, close.
