# Portugal: archives and parish records

Use together with the general method in SKILL.md.

## Background
- Civil registration became mandatory in 1911. Before that, only parish records (baptism, marriage, burial) exist.
- Parish books are held by district archives (state, DGLAB) or by diocesan archives (Church). Custody differs by parish and by year range. A closed fonds can end earlier than the parish books that exist elsewhere.
- Verify custody on Tombo (tombo.pt, page per parish: books and holder) and on the holder's catalog. Do not trust blog posts.
- Each year of a larger parish may have two volumes, and only one may be digitized. Volumes can be bound out of order, with entries reversed or numbering that jumps.
- Annual parish books often have an index at the end (name of the baptized, parents, entry number). Read the index first.
- A baptism entry gives the baptism date, birth date and hour, parents, paternal and maternal grandparents, godparents, parish priest. Margins carry the entry number, the child's first name, parents and later notes (marriage, death).

## Digitarq (digitarq.arquivos.pt)
- Work in text mode: catalog pages, search results and the viewer title are all readable as text (find, form_input, get_page_text, read_page). Use screenshots only for handwritten images, and then only through the margin montage script, never for navigation or confirmation.
- Search: use the search box on the home page (find the input, fill it, click Search). Direct search URLs often hang on "A atualizar dados".
- Result links look like `/documentDetails/ID`. Images open in `/fileViewer/HASH?isRepresentation=false&selectedFile=ID&fileType=IMAGE`.
- The viewer title shows the real image name (for example `..._m0001.jpg`). Check it before trusting offsets. Composite viewers can show older volumes before the one wanted.
- Image IDs are sequential in some books and not in others. Test with Next and Previous, or compare two IDs. If not sequential, use the page-number field of the viewer.
- Image file: `https://digitarq.arquivos.pt/rdigital/dissemination?fileId=ID`, fetched with `fetch()` from inside an open Digitarq page. A HEAD request returns content-length; jumps in size help find where a volume ends and another book begins.
- "Sem pré-visualização" means no digitized images.
- Passport registers (Governo Civil, 1900s) may be only index entries: applicant, age, parish, district, destination, date, folio. Entries sometimes list family in the description. The passport is issued by the district of residence, not of birth.

## Digitarq through the API (preferred over the browser for search and downloads)
Use `${CLAUDE_PLUGIN_ROOT}/skills/genealogy/scripts/digitarq_api.py` (standard library only). It searches, reads record descriptions, lists a book's files and downloads images, with no browser. Run it where the network reaches digitarq.arquivos.pt (in this setup, the user's computer shell, not the cloud container).
- `search --field title|description --query "..." [--year-from Y --year-to Y] [--sort-desc | --both-ends] [--csv out.csv]`, then `details ID`, `files PARENT_ID`, `image FILE_ID out.jpg`.
- Indexing is irregular. Search BOTH fields and several wordings: a passport entry may carry the person's name only in the description (scope and content), and the title may be only "passaporte" or have no name at all. A name search in title alone misses entries; searching the name in the description field found the passport when the title did not.
- Page size is 10 and paging stops being useful near 500 results. For larger sets, add `--year-from/--year-to` with `--sort-desc`, run `--both-ends`, or narrow the query.
- Check the reported total against what was kept. Do not conclude that a series does not cover a year from a sample sorted by relevance: sort by date and filter by year.
- The Lisbon series "Relação de passageiros" (`PT/TT/AC/GCL/H-D/011`) found so far runs 1875 to 1900 only. Departure lists for later years were not found by title search; they may be indexed under other wording or in other fonds, so retry with description-field searches before declaring them absent.

## Cheap reading of parish images (margin montage)
This is the Digitarq case of the general relevant-region montage strategy in SKILL.md section 4b.
Two scripts in `${CLAUDE_PLUGIN_ROOT}/skills/genealogy/scripts/`:

1. `digitarq_montage.js`: run in the browser on an open Digitarq page (javascript_tool). Read the file, replace `FIRST_IMAGE_ID` with the ID of image 1 of the volume, and run it. It defines `window.__m(start, n)` (margin strips of n images, joined in one picture) and `window.__f(n, scale)` (one full page). Variables are lost when the page navigates; run the script again.
2. `decode_montage.py`: when a tool result is too large and is saved to a file, run `python3 decode_montage.py <saved-result-file> <output-prefix>` to extract the JPEG data URLs into `.jpg` files, then view them.

Usage notes:
- The crop boxes are tuned for images of 2250 x 1500 with two margin columns. Check the real image size and adjust the constants at the top of the script for other books.
- Use 5 to 10 images per montage.
- Margins show number, name and place but not the year: open one full page to anchor the year and check headers.
- Open a full page only for candidates.

## CRAV (crav.arquivos.pt) research requests
- For DGLAB archives (district archives). Diocesan archives are not on CRAV.
- New request, "Pedido de Pesquisa", category parish and civil registers. Fields: archive, type of act, district, municipality, parish, name, parents, entry number, date or range, free text (about 4000 characters). Day and year are typed; month by name.
- Works by quote: the archive answers with a price, and payment happens only after approval. Ask in the free text for a quote before any work.
- The user submits the request and approves payments. Never submit or pay.
- Status appears under "Os meus pedidos". Add a follow-up in the same request when possible; do not file duplicates.

## Diocesan archives
- Contact by email, phone or in person. Check the archive's official page for hours, any free research time, hourly rate and cost per image; confirm before quoting.
- Ask which years exist, whether staff search by parents' names, and the cost before research.

## Name and place pitfalls
- Surnames are not inherited in a fixed pattern; children may carry mother's, grandmother's or a locality name. Foreign records may add a different surname.
- Parish names repeat across districts (several parishes with the same saint). Confirm by concelho and diocese.
- Spelling varies by period (j/i, ç/ss, double letters). Search variants.
- Dioceses and districts do not match: a parish in one civil district can belong to another diocese.
