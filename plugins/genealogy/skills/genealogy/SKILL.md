---
name: genealogy
description: Use for genealogical research on any family in any country. Triggers on "genealogy", "family tree", "find a baptism record", "birth record", "parish records", "ancestor", "FamilySearch", "Digitarq", "Arquivo Nacional", "immigration records", "research log", or tracing an ancestor's birth, marriage or death. Provides the general method, action rules and country modules.
---

# Genealogy research

General method first, then load the module for the place and era of the record being sought.

## Modules (load only what the search needs)

| Place or topic | Read |
| --- | --- |
| Portuguese parish books, Digitarq, Tombo, CRAV, diocesan archives, passport registers | `references/portugal.md` |
| Brazilian civil and church records, state archives, immigration and passenger lists | `references/brazil.md` |
| SIAN (Arquivo Nacional) civil registry books: direct PDF download by URL, no login, reading by date | `references/sian.md` |
| FamilySearch: reading records and images as text, extracting book pages, attaching sources, finding records that are not indexed | `references/familysearch.md` |

For another country, check whether a file exists in `references/`. If none does, apply the general method below and say the module is missing. Add a new country by adding one file to `references/` and one row to this table.

Scripts live in `${CLAUDE_PLUGIN_ROOT}/skills/genealogy/scripts/` and are described in the module that uses them.

## 1. Start
- Ask once what the goal is: pure genealogy, or documents for a citizenship or legal claim. This changes the standard of proof. Never describe the work as a legal process when it is not one.
- Build a short chain of known people (who, vital dates, places, which document says so). Keep it in a table, one row per person, with name variants.
- State the target record (for example the baptism of person X) and why it matters.

## 2. Date windows from ages
- For each document giving an age at an event, compute the birth interval: event date minus (age + 1 year) plus 1 day, up to event date minus age.
- Intersect intervals from all documents. Treat the intersection as the best window, and widen by 1 to 2 years afterwards, because ages in records are often wrong.
- A date outside the window is not excluded, only less likely. Say so when reporting.
- Use the parents' marriage date as a lower bound for children of that marriage, unless an earlier marriage is documented.

## 3. Source triage
- Cheapest first: indexes, catalog entries, already digitized books, then searches by staff, then paid copies.
- Prefer records closest in time to the event (baptism over a later certificate that quotes it).
- Cross-check every claim against a second document. When two documents conflict (names, ages, birthplaces), record both and do not silently pick one.
- Verify custody and coverage on the archive's own catalog before saying a book is held somewhere; secondary pages are often wrong.
- Before trusting any numbering offset in an image viewer, check the title of the displayed image and open the first and last items of the volume.
- If a book has an index, read the index before the entries. Indexes of civil and parish books are often at the end of the volume and list parents.

## 4. Search discipline
- Record every search in the log: where, what, years, result, and whether it is closed. Do not repeat closed searches.
- Close a front only when the whole planned range was read, and note the gaps (unreadable pages, missing volumes).
- Keep reading cheap: crop margins or index pages, read full pages only for candidates.
- Browser work (FamilySearch specifics in `references/familysearch.md`): text mode first, screenshots only when indispensable. Use page-text reading (get_page_text, read_page), element lookup (find), form filling (form_input) and in-page JavaScript (javascript_tool) to read catalog entries, search results, titles and counts. A screenshot is justified only for handwritten or scanned images, which have no text layer, and then only the smallest useful crop at low quality. Never take a screenshot just to check that a page loaded or a click worked: read the page title or text instead.
- Stop and report when returns drop, listing what remains and who must act (archive replies, quotes, a lawyer).

## 4b. Reading many pages cheaply: relevant-region montage
Applies to any digitized book (SIAN PDFs, Digitarq, FamilySearch images, any archive). Never read one full page at a time.
- Identify where the names or the target data sit on the page (margin column, header band, index, date line). Crop only that region from every page.
- Stack the crops of 5 to 12 consecutive pages into one image, label each crop with its page number, and read all the names in one look. Read a full page only for candidates.
- First tune the crop box on one or two pages, then reuse it for the whole volume. Keep the montage under about 1800 px wide so text stays legible.
- To find a date inside a book, sample pages with the same crop and bisect; do not page through sequentially.
- SIAN: find the book by reading the cover page (page 1) with `scripts/sian_cover.py` (OCR, text only), not by viewing pages.
- Tools: `scripts/sian_pdf.py montage` (PDF files, offline), `scripts/digitarq_api.py` (Digitarq search and downloads by API, no browser), `scripts/digitarq_montage.js` (Digitarq in the browser), `scripts/fs_tiles_montage.js` (FamilySearch tiles), `scripts/decode_montage.py` (decode saved browser output).
- When the source is a plain downloadable file (a PDF at a known URL), download it and do the montage locally instead of driving a viewer in the browser.

## 5. Rules for actions
- Never send messages to archives, pay, submit forms, accept terms or edit the user's online tree unless the user asks. Prepare drafts and let the user do the final click.
- Never type or handle credentials.
- Always ask before anything with a cost, and ask archives for a quote before any paid work. When a quote arrives, show it to the user and wait for approval.
- In emails to archives, describe the purpose accurately.

## 6. Online tree conventions (FamilySearch and similar)
- Attach sources before changing fields. Do not change birth years without the birth or baptism record.
- Put the most documented name as primary and the variants as alternate names.
- Explain conflicts in the reason or note field.
- Do not merge or delete people without the user's explicit decision.

## 7. Research log
Keep a lean log: tables and bullets, no long prose. Sections: goal, situation now, requests sent (date, destination, ID, status), people table, records found (reference, URL, reading), search fronts (front, status, result), next actions, method notes, references. Put the date at the top and update after each round.

## 8. Common errors to avoid
- Assuming a volume starts where the catalog says it does.
- Treating a person as excluded because of one age.
- Overreading a single record as proof of identity when the name is common.
- Stating legal conclusions as fact. Legal rules (nationality, citizenship) change often: search for the current rule, cite the source, and say it is not legal advice.
- Inferring where a father was from where a child was born; the mother's location is what a birth record proves.
