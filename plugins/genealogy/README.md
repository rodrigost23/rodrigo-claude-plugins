# genealogy

Modular genealogy research plugin.

Install from the marketplace:

```bash
/plugin install genealogy --marketplace rodrigost23/rodrigo-claude-plugins
```

- `skills/genealogy/SKILL.md`: general method, action rules, tree conventions, research log template, and the module index.
- `skills/genealogy/references/portugal.md`: Digitarq, Tombo, CRAV, diocesan archives, passport registers.
- `skills/genealogy/references/brazil.md`: civil and church records, SIAN, state archives, immigration records, the São Paulo Hospedaria and passenger lists (Museu da Imigração), and the genealogik.com.br table of Rio arrivals with origin and stopovers.
- `skills/genealogy/references/sian.md`: SIAN civil registry books, direct PDF URL pattern (no login), finding the book, reading by montage.
- `skills/genealogy/references/familysearch.md`: FamilySearch reading in text mode, tile extraction, source attachment, finding non-indexed records.
- `skills/genealogy/scripts/fs_tiles_montage.js`: stitches FamilySearch deep-zoom tiles in the browser.
- `skills/genealogy/scripts/digitarq_api.py`: Digitarq search, record details, book file listing and image download through the JSON API, with year filtering and paging workarounds. No browser.
- `skills/genealogy/scripts/digitarq_montage.js`: in-browser margin montage for digitized parish books.
- `skills/genealogy/scripts/sian_pdf.py`: builds and downloads SIAN PDF URLs and makes relevant-region montages from any PDF.
- `skills/genealogy/scripts/sian_cover.py`: reads the cover (page 1) of SIAN book PDFs with OCR and finds the book by date or registration number, without viewing images.
- `skills/genealogy/scripts/decode_montage.py`: decodes saved montage output into JPEG files.

Add a country by creating `references/<country>.md` and adding a row to the module table in `SKILL.md`.
