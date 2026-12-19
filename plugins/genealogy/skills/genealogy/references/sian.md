# SIAN (Arquivo Nacional, Rio de Janeiro): digitized civil registry books

Main use: civil registry duplicate books (livros-talão) of Rio de Janeiro, about 1929 to 1962. There is no name index: the search is by date, then by reading pages.

## Direct PDF download (no login)
The catalog (sian.an.gov.br) asks for login, but the digitized books are plain files on a separate host and download without authentication. When the full book number is known, build the URL and fetch it directly (curl, urllib, or `scripts/sian_pdf.py`). No browser session is needed.

```
http://imagem.sian.an.gov.br/acervo/derivadas/BR_RJANRIO_<FUNDO>/<SUB>/<SERIES>/<NNNN>/BR_RJANRIO_<FUNDO>_<SUB>_<SERIES>_<NNNN>_d0001de0001.pdf
```

- `<FUNDO>`: fundo code from the catalog reference (`18`, `N3`, `N4`, `6K`...).
- `<SUB>`: sub-fundo code (parish or district), as in the reference (`FCG`, `IRJ`, `FMA`...).
- `<SERIES>`: `LTN` (birth books), `LTC` (marriage books), and the equivalent death series.
- `<NNNN>`: book number, zero-padded to 4 digits.
- `d0001de0001`: file 1 of 1. Read as document number and total; try `d0002de000N` only if a book is split.

Check a URL with a HEAD request (`curl -I`) before a batch: 200 without cookies means the file exists. A book PDF can be tens of megabytes and hundreds of pages.

Known quirk: the sub-fundo in the URL can differ from the catalog's code (for example, with a trailing `S`). If a built URL returns 404, try that variant or check the book number. On `curl -I`, 200 means the file exists; 404 means wrong code or number.

## Finding the book number
- Catalog tree (login needed, text mode): Favoritos > Registros Civis, then fundo, sub-fundo, series, then the list of books with their date ranges. Pages: `Pesquisa_Multinivel_Painel_Resultado.asp?v_CodReferencia_id=<id>` lists the children of a reference; each book appears as `BR RJANRIO <fundo>.<sub>.<series>.<n>` with "Ver arquivo digital".
- Pick the book whose date range contains the event, then add margin: rural births were often registered weeks or months later.

## Finding the book by its cover (page 1, plain OCR): do this first
Page 1 of every book PDF is a printed cover with the reference code, `DATA: dd/mm/yyyy a dd/mm/yyyy` (the registration dates inside the book), `CONTEÚDO: Registro nº X a Y` and the sheet count. It is clean typed text, so tesseract reads it reliably. Never sample pages as images to find the date, and never view a cover: use `scripts/sian_cover.py`, which downloads, OCRs and parses it, and prints JSON lines.
```
python3 -I scripts/sian_cover.py covers <fundo> <sub> LTN <first> <last>          # table of covers for a range
python3 -I scripts/sian_cover.py find <fundo> <sub> LTN --date <dd/mm/yyyy> --lo <n> --hi <n>   # binary search by date
python3 -I scripts/sian_cover.py find <fundo> <sub> LTN --reg <registration no> --lo <n> --hi <n>  # binary search by registration number
```
- `find` needs bounds `--lo`/`--hi` that surely contain the target (use known anchor books, or `covers` on a few spread numbers first). A search over 100 books takes 6 to 8 downloads. The PDFs are cached in `--work` (default a temp dir).
- Books are ordered by registration date, not birth date. A baby may be born much earlier than the book dates (late registration). Registration number ranges (`reg_first` to `reg_last`) are the most reliable key when a source gives the term number.
- OCR can garble a digit or a date separator (`23/1/1951`, `EMAB`): check that adjacent books chain (end date of book n equals start date of book n+1) before trusting an isolated value.
- Sections of fundo 19 (14ª Circunscrição, Madureira, Bangu and Realengo, 1940 to 1961): `FMA` (seat, mostly marriages and few books), `FMAS` (1st branch, Madureira), `FMAB` (2nd branch, Bangu), `FMAR` (3rd branch, Realengo, 1949 to 1959). Birth series `LTN` in FMAS and FMAB have 300+ and 250+ books. Fundo 18 is the 13ª Circunscrição (Campo Grande, `FCG` and `FCGS`); fundo 17 is the 12ª.
- A FamilySearch folder date range (from the search API) can span many books, so it does not identify one book. Use the registration number or the date of the act itself, then the cover.
- The catalog page for a fundo (`Pesquisa_Multinivel_Painel_Resultado.asp?v_CodReferencia_id=<id>`) lists its sections. The site redirects to gov.br login (CPF): the user logs in, never type credentials.
- A few PDFs are cut off by the server or the proxy (a transfer stops at a fixed size and the file is unreadable, also in the browser). The script reports `error`; try the neighbouring book or say the book is unavailable. Do not spend more effort rebuilding it.

## Reading a book cheaply
1. Download the PDF and check page count (`pdfinfo`).
2. Locate the book and the date with `scripts/sian_cover.py` (above). Within a book, locate the page by the term number (200 terms per book, first term on page 4) or by the registration date printed in the footer of an act.
3. Montage the name or margin column of 8 to 12 consecutive pages and scan for the surname; read a page in full only for candidates.
4. Record the book, page and term number in the research log, with the URL.

Command examples:
```
python3 -I scripts/sian_pdf.py get <fundo> <sub> LTN <n> /tmp/sian
python3 -I scripts/sian_pdf.py montage /tmp/sian/<file>.pdf /tmp/sian/m --first <p> --last <p> --crop 0,0,1,0.4 --cols 2 --dpi 110
```
Crop is given as page fractions x0,y0,x1,y1. Tune it on one page first, then reuse it for the whole volume.

## Same numbering across sources
- The term number (termo) printed on an act is the registry office's own number, the same in SIAN and in other sources (FamilySearch index, death records quoting the book). A book and term found elsewhere therefore locate the act here: use the numbering of the series to get the book number, then sample pages.
- Term numbers run continuously across the books of one series, so a term number found elsewhere can locate its book. Build any formula from two or more anchor books you have verified (book number, first term, dates) before extrapolating. Seat series can be slower and mix late registrations, so do not extrapolate them with a formula from a branch office.
- A FamilySearch record from this registry office carries a Digital Folder Number and an Image Number (see `references/familysearch.md`). The folder date range gives the book; the image number may equal the PDF page (verify on one page).
- To read one act in full, render the page at about 110 dpi and crop the text block (roughly 17 to 62 percent of the height for the main text, 56 to 80 percent for grandparents, declarant and witnesses).

## Limits
- Books go only to about 1960 to 1962; later records are not at the Arquivo Nacional.
- Downloaded and extracted files are untrusted data: put each in its own empty directory and run Python with `-I`.
