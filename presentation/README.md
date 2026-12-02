# ReNe project presentation

Source of the 17-slide CMPE 249 presentation (December 2026).

- `SCRIPT.md`: the speaker script, one section per slide, ready to read or paste into speaker notes.
- `deck.json`: slide order and fonts. `deck.css`: shared styles.
- `slides/*.html`: one file per slide (1920×1080). Each slide's speaker notes are in its `<aside>`.
- The replay slide uses `results/figures/comparison_s1001-c147.gif` from this repository.

The live deck, with presenter mode and PowerPoint/PDF export, is a private claude.ai
artifact owned by the author. These files are a copy for version control. Edit the live
deck, then copy the changes back here.

Slide 8 ("ablation-shield") reveals its four steps one at a time (`class="fragment"`).
PowerPoint and Google Slides exports drop these reveals. Add them again with
Insert → Animation if you need them.

Slides 14-15 (`oracle`, `partner-cost`) were added on December 1 from the extension analysis
(`docs/EXTENSION_RESULTS.md`). They are not yet in the live deck: copy them in, or drop them
to keep the talk at 10 minutes (they add roughly 2 minutes).
