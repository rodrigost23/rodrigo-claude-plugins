# Brazil: records and immigration traces

Use together with the general method in SKILL.md. Records in Brazil are held regionally: first identify the state, city and port of the ancestors, then pick the archive that covers that place and period. Do not assume a national database covers everyone.

## Civil and church records
- Civil birth, marriage and death certificates usually list parents and often grandparents. Use them to confirm names and to find foreign-born ancestors' origin (naturalidade). Record the reported age and compare it with other documents.
- Death certificates give declared parents; the declarant may confuse names. Treat a conflicting father's name as a lead, not an error to fix.
- Church marriage records may say where the groom was baptized, but the source of that information is unknown (often the groom or a witness). Give it limited weight.
- Marriage preliminary files (habilitação matrimonial) can contain a copy of the baptism certificate presented. They are held by the parish or the archdiocese curia. Ask the parish first, then the curia; a curia may not hold them. Record every reply.
- Civil registries (cartórios) issue certified copies; older books may be at the state's records center.

## Immigration and foreigner records
- Arquivo Nacional (SIAN, sian.an.gov.br): for the digitized civil registry books and the direct PDF download by URL (no login), read `references/sian.md`. National institution located in Rio de Janeiro. Its immigration holdings are mostly the Port of Rio and federal bodies headquartered there, so it is useful mainly for people who landed or lived in Rio. Search by name; results for common names are large, so filter by year, nationality and age, and look for relatives travelling together. A negative result does not rule out arrival through another port.
- State archives, by region (check each one; coverage and search tools differ):
  - Rio de Janeiro: Arquivo Nacional (SIAN) and Arquivo Público do Estado do RJ.
  - São Paulo: APESP, with registers of foreigners, the Hospedaria de Imigrantes and passenger lists of the Port of Santos. Some lists are searchable only by date and ship, and many entries have no surnames; use them only when a date or ship is known.
  - Other states (ES, BA, PE, RS, SC, PR, MG, AM, PA): look for the state public archive and the main port's records; confirm what is digitized before relying on it.
- Steamship arrival lists can be browsed by month, but thousands of entries per year make name-by-name browsing impractical without a narrow date.
- Consular registration (matrícula) at the origin country's consulate may exist for adult nationals. Ask the consulate.
- Naturalization records matter for nationality questions: an ancestor who naturalized may have lost the origin nationality.
- Ages and ports in these records help set an arrival window. A child born in the origin country and a later sibling born in Brazil bracket the family's arrival by the mother's location at each birth.

## Rio port arrivals with origin, stopovers and PDF link (genealogik.com.br)
Table "Lista de vapores/veleiros trazendo imigrantes ao Brasil" at `https://genealogik.com.br/lista-de-vapores-veleiros-trazendo-imigrantes-ao-brasil/` (about 138 thousand arrivals at Rio from 1875; built from the SIAN passenger books). Columns: ship, origin (procedência), stopovers (escalas), arrival date, landing port, and a direct download link to the SIAN PDF of that ship's list. Use it to choose which SIAN lists are worth reading, since SIAN itself has no way to guess the ship.
- It is a server-side DataTable loaded by `POST /wp-admin/admin-ajax.php` with `action=carregar_navios` and the usual DataTables fields (`draw`, `start`, `length`, `search[value]`, `order[0][column]=3`, `columns[i][...]` for i 0 to 5). Run it from a page of that site (same origin) with `fetch`; `length=500` works. The global search matches any column, so `search[value]=YYYY-` returns all rows of one year and `Leixões` matches origin or stopovers.
- Each row's last cell is an `<a href>` with the SIAN PDF (`imagem.sian.an.gov.br/.../BR_RJANRIO_OL_0_RPV_PRJ_NNNNN_d0001de0001.pdf`). Rows ending in `/ENT/` are another SIAN series (smaller coastal ships and some Leixões entries); `/PRJ/` is the main Rio passenger series.
- Filter after loading: arrival date on or after the passport or emigration date, then origin or stopovers containing Lisboa, Leixões, Porto, Funchal. Rank first the ships whose origin is a Portuguese port, then those with a Leixões or Lisboa stopover. Origin ports and stopovers are as transcribed and misspelled often (Leixoes, Oporto, Villagarcia), so match loosely.
- The same site covers Santos in its name but the table found is Rio only; Santos lists are in the Museu da Imigração "Listas de bordo" (below).

## São Paulo: Hospedaria de Imigrantes (Museu da Imigração, Acervo Digital)
Current address (the old `200.144.6.120/memoriaimigrante` link from older guides no longer works; `museudaimigracao.org.br/acervodigital` is a 404): `https://www.museudaimigracao.org.br/acervo/registro-de-matricula`. Other collections are linked from `/acervo/sobre-acervo`: `/acervo/passageiros` (Listas de bordo, Port of Santos 1888 to 1965), `/acervo/cartas` (cartas de chamada), `/acervo/requerimento` (SACOP), plus iconography, maps and newspapers.
- Search is a plain GET, so build the URL directly: `/acervo/registro-de-matricula?nome=Joao&sobrenome=Silva&nacionalidade=&chegada=<year>&vapor=`. `chegada` is the arrival year (books exist for 1881 to 1930, 1936 to 1943 and 1947 to 1958). Accent-insensitive; "Joao" finds "JOÃO".
- Results are server-rendered. Read `document.body.innerText` after the header "N REGISTRO(OS) ENCONTRADO(OS)". Each hit shows name, surname, nationality, age, arrival date, kinship to the head of family (CHEFE, SÓ, PRIMO, NETA...), family number and book. "Visualizar" opens the page image. Surnames are the key field; compound surnames may be split (first name "JOÃO DA SILVA", surname "PEREIRA").
- Search the surname alone for the year first and scan ages: a child travelling alone appears with a low age and kinship such as SÓ or a relative, under the destination family. Then try the first name. Also try the surname variants (de, dos Santos).
- It is slow (a few seconds per query). From the browser tool, run several queries in a background promise (`window.__r = {}` filled by `fetch` calls, `window.__r.done = true` at the end) and poll with short calls. A single call that awaits many fetches times out.
- Listas de bordo (`/acervo/passageiros`) cover arrivals at Santos 1888 to 1965 and are searched by ship name, period (`periodo_ano`, `periodo_ano2`) or exact date (`dia`, `mes`, `ano`), never by passenger name: `/acervo/passageiros?navio=&periodo_ano=<year>&periodo_ano2=<year>&page=1` (10 per page; each hit links a PDF under `/uploads/portal/acervo/listas/BR_APESP_MI_LP_NNNNNN.pdf`). They do not say the origin port, so they are hard to filter; prefer the Rio table above or a known ship name.
- The hospedaria covers only people who went through São Paulo; a family living in Rio will not be here. A zero result does not exclude the person.
- Support: pesquisa@museudaimigracao.org.br.
- Access: the user chose to use the browser for this site, so do it there. Shell access from the cloud depends on the user's egress settings; on a 403, ask the user whether to allow the domain instead of looking for workarounds, and do not assume it is blocked.

## Practical rules
- For any archive request (for example an email to a parish or curia), prepare the draft and let the user send it.
- When the archive replies with a quote, show the value to the user and wait for approval.
- Log each search, including empty results.

## Records outside Rio and the main archives
- Start from the place where the person lived or married, not from the state of a later residence. Civil registration (from 1889 in Brazil) and church books are held by municipality; small municipalities may have been districts of another one at the time, so check the parent municipality's books too.
- Many rural records are on FamilySearch as images with no or partial index (see `references/familysearch.md`, section on non-indexed records). Browse the collection for the municipality and the book type (marriages, births, deaths), read the book index, then the entries.
- Rural marriage acts commonly list the couple's already-born children (legitimized at the wedding), the parents of both spouses, witnesses and place of residence. They can be the best source for siblings of an ancestor.
- Ages in rural acts are approximate and a person may have no birth registration at all. Do not treat an age mismatch as proof of a different person; weigh names of parents, surnames, places and witnesses together.
- Names vary: Souza/Sousa, Ferreira/Ferreyra, Antonia/Antônia. Surname sets can change after a court retification, and a margin note records it.
- Court annotations on civil acts name the court (vara) and date. Numbering and specialization of varas changed over time, so do not infer the city from the number alone; check the exact text and the year against the court's history (a state's judicial memorial may hold the records of a given comarca).
- Regional family-history groups (for example, a municipal history group) may hold transcriptions and trees. Use them as leads and confirm against the act.

## Brazil: death-record search by Corregedoria (CGJ-RJ Portal Extrajudicial)
- Covers deaths only from 01/08/2007 onward. A death before that (for example one from 2000) cannot be found there. State the coverage before recommending the search.
- The deceased's name is unmasked only on an exact match including accents. The parents' surnames stay masked even then, so the portal gives the registry office, book, page and term and the parents' given names, not their full names.
- The captcha is solved only by the user.
