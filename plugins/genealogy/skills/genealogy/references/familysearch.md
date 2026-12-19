# FamilySearch: reading, extracting and finding records

Use with the general method in SKILL.md. Applies to any country. Region-specific notes live in the country module.

## Reading rule: text first, no screenshots
- Person pages (`/tree/person/details/<ID>`, `/sources/<ID>`) render family data lazily. Wait a few seconds, then read with get_page_text or read_page. Never take a screenshot to see whether a page loaded.
- Record pages (`/ark:/61903/1:1:...`) give indexed fields as text: read them, do not look at the image to learn what the index already says.
- Image viewer pages: read the title and the image counter (for example "image 61 of 209") as text to confirm which image is open.
- Full-text view (button VIEW on a record with an AI transcript) gives a machine transcript as page text. Use it as a draft only: it misreads handwriting (a surname read as "Gabelo" was "Rabelo" in the image). Confirm every name, date and number that matters against the image, using one cropped view.
- A screenshot is justified only for handwriting that has no text layer, and then only the smallest crop.

## Extracting a book page without screenshots
Images are deep-zoom tiles. Fetch and stitch them in the page, then crop only the part to read.
1. With read_network_requests (filter `image_files`) find one tile URL. Shape: `.../dz/v1/<imageArk>/image_files/<level>/<col>_<row>.jpg`. Tiles are about 257 px (256 plus 1 px overlap).
2. Check the `<imageArk>` in the URL matches the image ark of the page you are on. A tile set found elsewhere on the page (for example an `apid` path) can be a different image.
3. Pick the highest level that fits the page, find the grid size by probing columns and rows until a request fails, then run `scripts/fs_tiles_montage.js` through javascript_tool. It fetches tiles as blobs, stitches them on an offscreen canvas and returns a JPEG data URL.
4. Save the tool result to a file and decode it with `scripts/decode_montage.py`.
5. Crop the region of interest (act header, margin note, index column) and send only that crop to the user with SendUserFile. If the file is bigger than needed, downscale first.
6. Margin notes (retifications, annotations, later marriages) sit outside the main text block and are often missed. Always crop the margins and the top of the facing page, because a note can continue there.

## Browser pitfalls
- Error "page's zoom or size has changed": take one small screenshot (scale 0.2 to 0.3) to refresh the coordinate frame, then click. Do not batch clicks after closing a dialog; the layout shifts and stray clicks and typing land on other elements.
- Disabled controls (for example "Administrar índices") do nothing. Check the disabled state from read_page before clicking and never click one repeatedly.
- Prefer find and form_input over coordinate clicks.

## Attaching sources to a person (Source Box)
- On the person's Sources page use ANEXAR. The dialog has tabs: by name, by ID number, recent. Use "by ID number" or "recent" for a source already saved in the Source Box.
- Fill the reason field with the facts the source proves (event, date, place, relationship) and any conflict with the tree.
- Attach to every person the record actually names (groom, bride, each parent, each declared child). Check each profile name and dates match the record before attaching.
- Do not merge or edit fields unless the user asks. When the user merges himself, give a short justification text for the merge reason: the two profiles, the matching facts (names, parents, places, dates), and any known conflict.

## Reading the tree critically
- The shared tree contains many wrong or duplicated profiles. Treat tree dates, places and parents as leads. Prefer the record and its image.
- Look for duplicate people (same ancestor present twice under different IDs) and for entries without a first name (for example only a surname); these are usually placeholders.
- Tree "facts" may carry the wrong place or date for an event (for example a marriage place taken from where the couple was buried). Confirm with the act.

## Finding records that are not (fully) indexed
Indexing is partial and uneven. A missing search hit does not mean the record does not exist.
1. Search by a different person in the same record. A marriage or baptism is indexed under whoever the indexer chose: the mother can be the only name found, the index can carry a variant (for example the wife indexed under her married name or a different surname form). Search each party, each parent, each witness.
2. Search by relatives in other records of the same family (siblings, spouse, children) and reconstruct the event from there.
3. Use spelling variants and surname forms: y/i, s/z/ss, b/v, ll/lh, h dropped, double names, patronymic forms, de/da/dos. Search with first name only plus place plus a year range. Use wildcards when the site allows.
4. Use place and year filters instead of names: restrict by locality, then by year, and read results.
5. Browse the images when the index fails. In Catalog, find the collection for the place and record type (for example civil registration, church records, marriage books), open the waypoint or "Browse images" for the right volume, and read the book's own index (usually at the end) before the entries. Verify the book title and date range on the first image.
6. Check the neighbouring jurisdictions. People marry and baptize where they live or where the bride lives, not where the family later settled. Search the parishes and municipalities around the last known place, and the places named in other records (naturalidade, residence, burial).
7. A record may exist only as an image with no index entry, and its collection may be under a state or diocese different from the one expected. Search the catalog by locality name, not by the state of the ancestor you started from.
8. Record every search (collection, name forms, years, result) in the research log and mark closed fronts.

## Indexed record with "Image Unavailable": finding the image group, the dates and the real book
An indexed record can exist while its image is blocked in the viewer. The index has no book, page or act number (only event type, date, place and people), but the record page carries the address of the image inside its folder. The image exists; trace it, then read the original in the archive that holds the book (for Rio de Janeiro civil registry, SIAN: `references/sian.md`).
1. Read the folder and image numbers. The record page (`/ark:/61903/1:1:<id>`) has a table with `Digital Folder Number` (the DGS), `Image Number` and `Originating System`. get_page_text and the Document Information panel do not show it; read it from the DOM with javascript_tool: `document.querySelector('a[href*="q.filmNumber"]')` gives the folder number, and its table row and the next row give the image number. Wait a few seconds for the page first.
2. Get the folder's own metadata from the search API, with javascript_tool on a FamilySearch page: `fetch('/service/search/hr/v2/personas?count=100&offset=0&q.filmNumber=<DGS>', {credentials:'include', headers:{Accept:'application/json'}})`. Each entry has `content.gedcomx.sourceDescriptions`; the one with `resourceType` ending in `DigitalArtifact` carries `coverage[0].spatial.original` (the registry office, for example "13a Circunscricao (Campo Grande)") and `coverage[0].temporal.original` (the first and last date of the folder). For civil registry these are registration dates, not birth dates: a child born in September can sit in an October folder.
3. Caveats on that search. Entries are persons, not records (a record gives about 10 entries, one per person named); count unique records by the image ark or the record id. It returns only the indexed part of the folder and may not include the target record even though the record page shows the same folder number, so it cannot prove or disprove membership; the record page's own table is the proof. Neighbouring records by image number (the next image has the next act) help to confirm the folder.
4. Index dates can be garbled by computer aided indexing (for example 1804, 1819, 1924 or 0195 for 195x). Trust month, day and place, not the year, and say so when reporting.
5. Turn folder dates into a book. In the archive, estimate the act numbers from the date range and the registry office's daily rate, then check one page by date. A folder covering a few weeks of a busy office can match one book of about 200 acts. The FamilySearch image number may equal the PDF page; verify this on one page before relying on it for another folder.
6. FamilySearch's own Browse images (collection page, "Browse all images": municipality, then registry office, then record type and years) and the Catalog item of the registry office (`/en/search/catalog/<id>`) only list what was filmed or published. Check the year range of a catalog item: a catalog item can end before the year you need, and an indexed record may still point to an image after that range. A record missing from browse and catalog is not proof that the image does not exist.
7. The act itself names the maternal and paternal grandparents, the declarant and the witnesses. A name in the index that does not fit the family (for example a surname listed as "other person") is often a witness: read the original before treating it as a relative.
8. Do not state facts from the tree (for example that a person is deceased, or when) without opening the person page. A "Deceased" flag has no date or source and does not say the death falls inside the coverage of a death-record search.

## Reading acts correctly
- Ages and birth years in rural acts are often approximate. Intersect several documents (see SKILL.md section 2) and enter approximate dates in the tree ("about 1904") with a note, rather than forcing one value.
- Children declared in a marriage act (legitimized at the wedding) give names and ages of siblings. Use them to find baptisms.
- A marginal retification annotation (name correction by court sentence) can explain why later records use a different surname form. Note the sentence date, the annotation date and the officer.
- Dispensation wording such as "3rd touching 2nd degree" is the canonical count of consanguinity (longest line, shorter line). It means a close-cousin marriage. Check the tree for the shared ancestor appearing twice.
