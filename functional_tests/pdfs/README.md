# The functional tests' PDFs

The cases in [`../cases/`](../cases/) use these files. We make them ourselves, with
[`make_pdfs.py`](make_pdfs.py), [`documents.py`](documents.py), [`settlement.py`](settlement.py),
[`overlaps.py`](overlaps.py), [`pieces.py`](pieces.py), [`survey.py`](survey.py),
[`downwards.py`](downwards.py), [`released.py`](released.py), [`berth_form.py`](berth_form.py),
[`inspection.py`](inspection.py), [`mooring_permit.py`](mooring_permit.py), [`offer.py`](offer.py),
[`harbour_bill.py`](harbour_bill.py) and [`pump_manual.py`](pump_manual.py), and keep them here
(M212):

* **Only files we make.** A document such as a company's annual report is not ours to publish. Once
  added, it stays in the repository's history for good. A case can name a public document as an extra
  check, with its download link and its checksum.
* **Words that are easy to count.** We decide where each word is, so a person can check a result by
  eye.
* **Each file is made with the cases that need it**, by the milestone that writes them. Later cases
  use it again where it fits. Add a file to `make_pdfs.py`, run it, and describe the file below.
* **A run works on copies.** A test never changes these files.

To make them again, run `python functional_tests/pdfs/make_pdfs.py` from the repository's root. Name one
or more files after it to make only those. It gives the same pages, but not the same bytes, because the
file's ID and dates change. So make them again only to change them.

## six-pages.pdf

Made for M212, for the cases in [`PAGES.md`](../cases/PAGES.md).

* Six pages. Each shows "Page 1" to "Page 6" in large letters at the top. Below that is a line about
  the page, and a line that names the file.
* Pages 1, 2, 3 and 5 are US Letter, upright: 612 by 792 points.
* Page 4 is wider than it is tall: 792 by 612 points.
* Page 6 looks upright, but the file stores it turned a quarter turn, as a scanner often does. Its
  paper is 792 by 612 points, its `/Rotate` is 90, and its text is drawn turned the other way.
* One bookmark for each page, named "Page 1" to "Page 6", each going to its page.
* No other content: no marks, no form fields, no password.

## phrases.pdf

Made for M213, for the cases in [`FIND.md`](../cases/FIND.md). Three pages, US Letter.

* Page 1: nine sentences with "fast" and "car": together, inside longer words, in capitals, the other way
  round, over two lines, with a word or a hyphen between them, and in brackets. The last word of the page
  is "fast".
* Page 2: its first word is "car". Then "fire", with "fi" drawn as one joined shape; "John SMITH said" in
  two letter sizes; and "ZX4471" twice, the second with "old" right after it in white.
* Page 3: the file stores it turned a quarter turn, and it looks upright. Three lines read "John Smith,
  account 4417-9902-5531", with a large grey "SAMPLE" drawn at an angle across them.

## words.pdf

Made for M213. Three pages, US Letter, on how characters are read and where a word ends.

* Page 1: "automobile", "telephone", "well-known" and "Mary Smith-Jones", each split at the end of a line.
  The hyphen in "telephone" is a soft hyphen: the file marks it as there only because the line ended.
  Then "Mary Smith-Jones" and "part-time", each on one line. The last word of the page is "news-".
* Page 2: its first word is "paper". Then "ZX4471" in ten forms, one on each line, such as "ZX4471-old",
  "<Ref:ZX4471-9>" and "ZX4471old".
* Page 3: "baker’s" with a curly apostrophe, "baker's" with a straight one, and "bakers". Then “tenant” and
  ‘lessor’ in curly quotes, each followed by a line that has it in straight ones. The last line has „mieter“,
  with quotes as German writes them.

## long-report.pdf

Made for M213. Thirty pages, US Letter, each with paragraphs of made-up text down to its foot. A sentence runs
on from line to line, and a paragraph can go on over the page. Each page shows "Page 1" to "Page 30" at the
top, and has a bookmark of that name. The header, "Meridian Quarterly Review", is stored once, and every page
shows it.

Words to search for, and their pages: "heron" on 4, 9 (twice), 17, 21 and 28; "lantern" on 2, 5 and 8;
"kestrel" on 15 (near the top and near the foot) and 16; "otters" on 11, "otter" on 13 and 19, "Otter"
on 14. The letter "e" is in the file 14,095 times, and the word "the" 4,017 times.

## annual-report.pdf

Made for M213, to look like a report people read. Three pages, US Letter. `documents.py` makes it.

* **Page 1: an article in two columns.** Its lines have both edges straight. In the left column, each line is one
  piece of text with its spaces stretched, as Word writes it. In the right column, each word is put down on its
  own, with no space in the file between them, as LaTeX writes it.
  * "tidal barrier commission" is there twice. The first is on one line. The second starts at the foot of the left
    column, and ends at the top of the right one.
  * "findings" is split at the end of a line, as "find-" and "ings".
  * "coastal pilots" are the last words of the page, and "association" is the first word of page 2.
* **Page 2: pictures.** A photograph with white words on it, a caption under it, and a paragraph beside it. White
  words on a dark blue panel. Then, under the heading "Pictures over the words":
  * a photograph lies over the middle of two lines of a paragraph. It covers "Pelican Dredging" and "Northgate" of
    "Northgate Stone". "Ashdown Marine" and "Quayside Electrical" can be read beside it;
  * a red seal covers the small "e" of "Eleanor" and the "it" of "Whitcombe". The middle of the seal is
    see-through;
  * a pale yellow strip lies over "Saltmarsh", which can still be read through it.
* **Page 3: small print.** The heading "STATEMENT OF ACCOUNTS" with its letters spaced out. A paragraph whose first
  letter is three lines tall. "revenue" with a small raised 2 after it, for the note at the foot of the page. "Meridian
  Star" half in italics and half in bold. Names with accents: José Álvarez, Zoë Müller, Jürgen Strauß, Łucja Żak and
  René Fauché. In that last name, the file stores each accent as a character of its own. A long dash, a minus
  sign, and a space and a hyphen that never end a line. Words in Russian, Greek, Japanese and Hebrew. A list of three
  points, each over two lines.

## tables.pdf

Made for M213. Three pages, US Letter. `documents.py` makes it.

* **Page 1: two tables with lines.** In "Income and spending", some items and remarks run over two or three lines of
  their cell. The heading "Year ended 31 March" is over two columns, in white on dark blue. Some amounts are in
  brackets. In "Berths, by quay":
  * three headings are turned on their side;
  * "Fish quay and icehouse" is too long for its cell. The next cell covers "ouse";
  * "Ashdown Marine Engineering Limited" and "Fishermen's Cooperative of Lower Meridian" are cut off at the edge of
    their cells. The page shows "Ashdown Marine Engineering L", and "Fishermen's Cooperative of Low" with only half
    of the "w".
* **Pages 2 and 3: one long table with no lines.** 58 payments, with dots from each name to its invoice number, and
  every second row on grey. "Harbour Lamps and Signal Company" is on two lines. The dots, the invoice, the date and
  the amount come between the two in the file.

## scanned-letter.pdf

Made for M213. One typed letter, scanned four times: a page-size picture with specks on it, a little askew. The pages
look the same. They differ in the text the file keeps with the picture.

| Page | The text in the file |
| --- | --- |
| 1 | Over the picture, and not painted, as most programs that read scans store it. Two words are misread: "modern" as "modem", and "eleven" as "e1even" |
| 2 | Painted, and under the picture |
| 3 | None. It is only a picture |
| 4 | As on page 1, with nothing misread. The file stores the page on its side |

The account number is 5520-7713-0846. The names are Whitcombe, Abernathy and Penhaligon.

## settlement.pdf

Made for M214, for the cases in [`REDACT.md`](../cases/REDACT.md). [`settlement.py`](settlement.py) makes it. Four pages, US
Letter: an agreement between a harbour and Imogen Harkness, a claimant. It looks like an ordinary file. The name
"Harkness" is on every page, and in each kind of place that a page does not show.

| Page | What the page shows | What it does not show |
| --- | --- | --- |
| 1 | The agreement. The name is in it five times, once as "HARKNESS" and once as "Harknesses" | A lawyer's remark in a layer that is off. The name of the layout program's file, below the edge of the page. A hidden comment. An old copy of the text box "Copy for the file" |
| 2 | A table of payments, with the name twice, and a sentence with it. The heading "SCHEDULE OF PAYMENTS" is spaced out, with "A" and "Y" close together | The end of "Abara & Finch Solicitors, for Imogen Harkness", cut off at the edge of its cell. "I. Harkness, 5520-1187-0346", under a black box |
| 3 | A claim form. "Full name" shows the name. The digits of the claim number, 44179902, stand apart | In the other fields: the end of a long address, a choice not made, the code of a choice, a default, a newer answer than the one that shows, a tip, a name, and a hidden field |
| 4 | A photograph, a paragraph that starts "Harkness" with a large "H", and a signature, which is a scanned picture | The photograph's description, and who took it. The signature's text. A tag for a second signature, which somebody deleted |

Page 1 also has a sticky note, with a reply by T. Harkness, and a highlight with a note. The file has bookmarks, a name
for a place on page 4, a name for page 4 ("Harkness-A"), a second copy of the form's answers in an older format, and
its title, keywords and an instruction in its details. "Tobias Harkness" is in the file five times, and no page shows
that name.

## overlaps.pdf

Made for M224, for the cases in [`FIND.md`](../cases/FIND.md). Four pages, US Letter. On each line, some text lies over
other text. The left of the line says how.

* Page 1, the same size: nine lines read "The rent is … a month". The page holds an amount from 1,101 to 1,109, and
  something lies over it. Over the first four is a filled text box, field or box with an amount on it, so only the new
  amount shows. Over the fifth is a blank white field. Over the last four is a see-through text box or field, so both
  amounts show. On lines 4, 8 and 9, the two amounts are the same.
* Page 2, larger and smaller: "FINAL" in a text box and "COPY" in a field, each over a line of small text. "see page
  nine" in a small text box, over a large "INVOICE". "tide", in tiny letters, wholly under a thick "I". A large "DRAFT"
  over the end of a line, where it hides the "i" of "Friday". A large "VOID" right after the end of another line.
* Page 3, other directions: a text box on its side, a slanted stamp and an upside-down word, each over ordinary lines,
  and two words that cross.
* Page 4, printed twice: PHONE, WALLET and PASSPORT, each printed twice to look bold, in three ways.

## two-labels.pdf

Made for M233, for FIND-50 in [`FIND.md`](../cases/FIND.md) and REDACT-59 in [`REDACT.md`](../cases/REDACT.md). One page,
US Letter. The heading is "Notes on the quay", and each line below it has "quay" once more, where the reader does not see
it, or not all of it. The left of the line says how. [`overlaps.py`](overlaps.py) makes it too.

| What the page shows | What it holds |
| --- | --- |
| A black box | A text box under it, "The owner of the quay has heard nothing yet" |
| Nothing | A text box with white letters, "The tenant of the quay" |
| "See page nine for this" on yellow, a text box | A stamp under it, "QUAY CLOSED" |
| "Mooring at the north qua" | A form field with "Mooring at the north quay" |
| A black box, and "is let" | "Q. 88" under the box. A tag gives it to screen readers as "Quay eighty-eight" |

## pieces.pdf

Made for M224 and M226, for the cases in [`FIND.md`](../cases/FIND.md) and [`TEXT.md`](../cases/TEXT.md). Three pages, US
Letter. They look like ordinary lines, but the file does not draw them from one end to the other. On page 1, small grey
text above each line says how:

| The line | How the file draws it |
| --- | --- |
| Your policy number is on page one. | Without "ur", "li", "mb" and " p", and then those |
| Claims are paid within ten days. | Word by word, from the last to the first |
| Chapter one, a row of dots, and 7 | The words, the 7, and then the dots |
| Rent, March and 950.00 | Three cells of a table, far apart, from right to left |
| Keep this page for your records. | As the first line. It runs up the right edge of the page |

Page 2 has a heading, "What your policy covers", a table with lines, and a highlight on "Pay the premium by Friday." The
heading, the cell "Flood cover" and the highlighted line are each drawn in two goes. On page 3, the letters of "(ii)" in
"Clause (ii) applies." are drawn from the last to the first, and everything else in the ordinary way.

## survey.pdf

Made for M215, for the cases in [`REDACT.md`](../cases/REDACT.md) about regions and about a signed file. Three pages, US
Letter: a surveyor's report on a quay. The surveyor, the trawler and the harbour are made up.

* Page 1: a table with a dark blue heading, and every second row on pale blue. At the foot is a digital signature with a
  picture: a drawn line, and "Signed by Edda Varn, 17 April 2026". The signature is real, and covers the whole file. Its
  certificate holds the made-up address edda.varn@harbour.example, and nobody vouches for it. So a viewer says that the
  signature is valid and that the signer is not known. The key is made when the file is made, and is not kept.
* Page 2: a photograph of a trawler, with the number "LM 417" on its bow. The number is part of the picture, so no search
  finds it on the page. The picture has these too:
  * a description for screen readers, "The trawler Corvina, LM 417, beside the fish quay";
  * the photographer's name, the place where it was taken, and a small preview;
  * a second version for printing, larger and in grey.

  The file also keeps a small picture of this page, as some programs do for their sidebar.
* Page 3: a chart of drawn shapes on a pale blue panel, with six bars, a grid and a red line. Beside it is the
  photograph of page 2 again, smaller. The file keeps the photograph once.

## downwards.pdf

Made for M215.6, for FIND-48 in [`FIND.md`](../cases/FIND.md) and REDACT-29 in [`REDACT.md`](../cases/REDACT.md). One
page, US Letter, with text written from top to bottom, as in Japanese and Chinese books. The letters come with the file,
so it looks the same on every computer.

| The column | What it holds |
| --- | --- |
| On the right | 東京都港区の魚市場, "the fish market of Minato in Tokyo" |
| In the middle | ZX4471, one letter below the other |
| On the left | 魚市場, a small 注 ("note") of half the size, and 東京都 |

At the foot is an ordinary line with "東京都港区の魚市場 ZX4471".

## released.pdf

Made for M215.7, for REDACT-30 in [`REDACT.md`](../cases/REDACT.md). Two pages, US Letter: a letter from a harbour trust,
and a list. Another program has marked nine places in it for redaction, and has not applied the marks. Each asks for
something in its place. It is a file of its own, because KlarPDF applies every mark that a file holds. In
`annotations.pdf`, these marks would change the cases that count its two.

| The mark is on | It asks for |
| --- | --- |
| "Edda Varn" | "(b)(6)" in white on black, in the middle |
| "lives at", and "14 Quay Street, Lower Meridian" on the next line | "Exemption 6", once |
| "555 0142" | "Ask Mr Holm" in yellow, with no size of its own |
| The line about the lawyer | "Exemption 5, the advice of a lawyer" in red. It asks for no colour for the bar |
| "417" | "Exemption 4", which is much longer than the number |
| The three lines about the crane | "WITHHELD", as often as there is room for, on grey |
| "the yard 48,200 crowns for the wall" | A drawing of its own: a blue bar with "Removed by the Records Office" |
| Page 2: "Brandt and Sons" | "Exemption 4" |
| Page 2: "the fund for the lighthouse" | 非公開, "not public", on the right |

The file stores page 2 turned a quarter turn. The two marks on it list the corners of a box as the PDF standard says, going
round it. The others list them as Acrobat does: the top side, and then the bottom one.

## berth-form.pdf

Made for M227, for the cases in [`FORM.md`](../cases/FORM.md). Two pages, US Letter: an application for a berth, partly filled
in. [`berth_form.py`](berth_form.py) makes it.

| Label | Name | What the page shows | What the file stores |
| --- | --- | --- | --- |
| Applicant | applicant | Eleanor Whitcombe, on both pages | The same. It is one field |
| Boat | boat | Meridian Star | The same |
| Type of boat | type | Motor boat | The words, as KlarPDF did before M227. The codes are SB, MB and FV |
| Quay | quay | Fish quay | The code Q2, as Chrome does. The codes are Q1, Q2 and Q3 |
| Length of stay | stay | Nothing | No answer. Its choices have no codes |
| Home port | port | Newport | The code US-NPT. "Newport" is there twice: the other has GB-NWP |
| Fuel | fuel | Rapeseed oil | The same. It takes an answer that is not in its list |
| Service wanted | service | A list with Power in white on blue | The code P. The codes are W, P and R |
| Insured | insured | An empty box | Not ticked |
| Remarks | remarks | Two lines | The same. It takes several lines |
| Postcode | postcode | NW1 4RY | The same. It takes 8 characters at most |
| Fee | fee | $1,200.00 | 1200 |
| Reference | reference | HB-2217 | The same. It is locked |
| Months the berth is needed, on page 2 | months | A list of the twelve months, with March, April and October in white on blue | The codes 03, 04 and 10. The codes are 01 to 12. It takes several answers |
| Flag of the boat, on page 2 | flag | Four rows of a list of 14 countries: Latvia, Netherlands, Norway and Poland. Norway is white on blue | The code NO. Each country has its two letters as code |
| How to pay, on page 2 | payment | Three round buttons, Cash, Card and Cheque. Cash has a dot | Cash. It is one field with three radio buttons |
| Been here before, on page 2 | before | Two empty tick boxes, Yes and No. A ticked one shows a cross | No answer. It is one field with two tick boxes |

## inspection.pdf

Made for M218, for the cases in [`FLATTEN.md`](../cases/FLATTEN.md). Three pages, US Letter: a report on a harbour crane, with
what people add to a report before they send it on. [`inspection.py`](inspection.py) makes it. The file certificate.txt is
attached to the whole document.

**Page 1: the report.** It is tagged for screen readers.

| What | What the page shows | What the file holds |
| --- | --- | --- |
| Field "inspector" | Nora Lindqvist | The same. Its tag says "Inspector" |
| Field "next" | An empty box | No answer |
| Field "usable" | A tick | The same. Its tag says "The crane may be used" |
| Field "signature" | An empty box. KlarPDF shows a small red "SIGN" there | A field for a signature. Nobody has signed |
| Field "case_id" | Nothing | CASE-0609-B. The field has no size |
| Field "discount" | Nothing | Ask for ten percent off. The field is to the right of the page |
| A highlight | "The left brake is worn" in yellow | The note "Worse than last year." |
| A sticky note, and a reply to it | An icon, left of the second sentence | "Does the insurer need a copy?" and "Yes, by Friday." |
| A drawn ring | A red ring around "The crane may be used" | The note "Only with half the load." |
| A text box | "Seen by the insurer, 12 June" in red | The same |
| An attached file | A paperclip | load-test.csv, with 2 lines |

**Page 2: a list of parts.** The file stores the page turned a quarter turn, and it looks upright.

* A field "supplier" with "Ashdown Marine", and a button, "Clear the form". The button shows on the screen, and is not set
  to be printed. Pressing it in Acrobat runs a script, resetForm, which empties the form.
* A text box "Delivery in week 27", a highlight on "Hoist rope, 40 metres", and a red line. None has a note.
* A paperclip. Its file is named load-test.csv too, and has 3 lines.

**Page 3: a plan.** Its paper is 60 points wider than the page.

| Text | Where it is | What the page shows |
| --- | --- | --- |
| Keep ten metres clear here | A text box, in the layer "Remarks of the engineer", which is on | All of it |
| The insurer has not been told | A text box, in the layer "For the office only", which is off | Nothing |
| Tell them after the repair. | A sticky note, in the layer that is off | Nothing |
| Repair: 9,400 | A field "price", in the layer that is off | Nothing |
| Turning circle, 14 metres | A text box, half of it past the right edge | It is cut off within its last word |
| Old plan | A text box to the right of the page | Nothing |

## mooring-permit.pdf

Made for M239, for [PAGES-25](../cases/PAGES.md) and [FORM-25](../cases/FORM.md). Three pages, US Letter: a form whose fields
are in groups, one for each page, as in the forms of many public offices. [`mooring_permit.py`](mooring_permit.py) makes it.

| Page | Label | Name | Answer |
| --- | --- | --- | --- |
| 1, 2 and 3 | Permit number | permit.number | MP-1187. It is one field, with a box on each page |
| 1 | Name | permit.page1.name | Eleanor Whitcombe |
| 2 | Boat | permit.page2.boat | Meridian Star |
| 3 | Reason | permit.page3.reason | Unpaid fines |

Page 1 also has a button, "To the office's page", which jumps to page 3. Page 3 has the word KESTREL in its text. Neither
KESTREL nor "Unpaid fines" is anywhere else in the file.

## offer.pdf

Made for M219, for the cases in [`SANITIZE.md`](../cases/SANITIZE.md). Four pages, US Letter: Ashdown Marine offers to mend
a quay. The firm made it from an older offer, to Pelican Dredging, and parts of that one are still in the file.
[`offer.py`](offer.py) makes it. The letterhead, "Ashdown Marine | Offer 26-118", is stored once, and every page draws it.

| Page | What the page shows | What it does not show |
| --- | --- | --- |
| 1 | The offer, with "48,200 crowns" | "39,500 crowns, as for Pelican Dredging", under a white box |
| 1 | The icon of a sticky note, on the word "twelve" | "Eleven, if the weather holds.", by N. Lindqvist |
| 1 | A stamp, "Approved" | Its author, N. Lindqvist, and its dates |
| 1 | Three lines under "Contents" | Each goes to its page. The first uses the name of a place, "work-for-pelican" |
| 1 | Five links under "More" | Two go to a web address and an email address. Three go to files on the author's computer |
| 2 | A photograph over the whole width of the page | The letterhead under it |
| 2 | The left half of a picture of a yard | The rest of it, cut off by a frame |
| 2 | The left half of a picture at the right edge | Its right half, past the edge of the page |
| 3 | The middle of the picture of the yard. The file keeps the picture once | The rest. The board on its right says "GATE CODE 4417", and neither page shows that |
| 3 | A photograph of the quay | A chart of four bars under it, and "Profit: 31 percent" |
| 3 | A scanned note, "Received by" and a black box | "Rosalind Penn", in the scan under the box |
| 3 | A signature, drawn as a line | An older one, a scanned picture, under a white box |
| 4 | A form: days, price, total and start, and two buttons | The scripts below |
| 4 | An empty box, "Remarks" | Its answer, "We can go down to 44,000 crowns.", in white letters |

| Script | What it does |
| --- | --- |
| Two for the file | When the file opens, they set the zoom, and show "For Pelican Dredging only." |
| One for the file, "sums" | It says how to add up the total |
| On the field "total" | It adds up the total, with "sums" |
| On the field "start" | It checks that the answer is a date, and formats it |
| On the button "Send the order" | It sends the form to a web address |
| On the button "Print" | It prints the file |

The file's title is "Offer 25-031 to Pelican Dredging", and its author is N. Lindqvist. It names two programs, as most
files do: the one that the text was written with, "make_pdfs.py", and the one that wrote the PDF, "Harbour Office 4.1". It has
three bookmarks.

## The PDFs for the scope table

Six PDFs, made for M213, hold the kinds of content in the scope table,
[`docs/redaction-scope.md`](../../docs/redaction-scope.md). Each kind has a word of its own that ends in
WORD, so a search for "WORD" shows everything a feature sees in that file. On most pages, the left of
each line says what is on its right. The cases for Redaction, Flatten and Sanitize can use them too.

### page-content.pdf

**Page 1: how text is drawn**

| Word | What it is |
| --- | --- |
| VISIBLEWORD | Ordinary text |
| WHITEWORD | White on the white page |
| BANNERWORD | White on a dark banner. It can be read |
| DARKWORD | Black on a black box |
| CLEARWORD | Fully see-through |
| GHOSTWORD | Set not to be painted, with no scan behind it |
| TINYWORD, ZEROWORD | In letters of 0.1 point, and of size 0 |
| NARROWWORD | Squeezed to no width |
| SPACEWORD, JOINERWORD, UNJOINEDWORD, GLUEDWORD | Ordinary text, each with a different invisible character inside |

**Page 2: text under something else**

| Word | What it is |
| --- | --- |
| ROOMYWORD | Under a black box |
| TIGHTWORD | Under a black box just as tall as the letters |
| BLANKWORD | Under a white box |
| PHOTOWORD | Under a picture |
| HALFWORD | A white box covers "WORD". The page shows "HALF" |
| FRAMEDWORD | Inside a frame, which covers nothing |

**Page 3: text cut off, and text outside the page.** The paper is 792 points wide, and the page shows its left 612.
The file holds every word whole:

| In the file | What the page shows | Why |
| --- | --- | --- |
| CUTWORD | Nothing | All of it is cut off |
| SNIPWORD | WORD | Its first half is cut off |
| supernatural | natural | "super" is cut off |
| OUTSIDEWORD | Nothing | It is past the right edge of the page |
| EDGEWORD | EDGE | "WORD" is past the right edge |
| Account 220885-1063303 | Account 220885-10 | "63303" is past the right edge |

**Page 4: scans, pictures and shapes**

| Word | What it is |
| --- | --- |
| SCANWORD | A scan, with the text a program read from it |
| TWICEWORD | Ordinary text, with a scan's text over it |
| PIXELWORD | A picture. No program can read it as text |
| SHAPEWORD | Drawn shapes that look like letters |

### layers.pdf

| Word | What it is |
| --- | --- |
| PLAINWORD | In no layer |
| ONWORD, OFFWORD | In a layer that is on, and in one that is off |
| SCREENWORD, PAPERWORD | In a layer for the screen only, and in one for paper only |
| SHADEDWORD | Under a black box in the layer that is on |
| BAREWORD | Under a black box in the layer that is off, so it can be read |
| BOXEDWORD, MUTEDWORD | A text box and a sticky note, both in the layer that is off |

### screen-reader.pdf

A page with tags for screen readers. Some of them say something else than the page shows.

| The tag says | What the page shows |
| --- | --- |
| Number United States | No. US |
| SPOKENWORD | DRAWNWORD |
| 123-45-6789 | see file |
| Doctor Lee | Dr. Lee |
| firmWORD | The same, with "fi" as one joined shape |
| Signed: John Smith | A signature drawn as lines |
| INLINEWORD | abbr. This one is written in the page itself, not in the tags |
| Photo of the ALTWORD bridge | A blue box. The tag describes a picture |
| Signed: LOSTWORD | Nothing. The tag points at nothing on the page |

### lease.pdf

A page of a lease, tagged for screen readers. It looks like an ordinary document. In it, tags give ActualText, the
text that a piece of the page reads as:

| What the page shows | What its tag says |
| --- | --- |
| A large "O" two lines high, drawn as shapes in a blue square, before "nce a year" | O |
| "fi" as one joined shape, in "office" | fi |
| A row of 40 dots, between "Rent for the first year" and "1,250" | A space |
| "the party named in the first schedule and its heirs", over two lines | Northgate Stone Ltd |
| "paid in full on 3 May" | The same |
| A signature drawn as lines, after "For the landlord:" | John Smith |

Two more tags say something that is not ActualText. "Dr. Lee" has its full form, "Doctor Lee". The red seal has a
description, "Seal of the ALTWORD Trust".

### annotations.pdf

| Word | What it is |
| --- | --- |
| NOTEWORD, REPLYWORD | A sticky note, and the reply to it |
| MARKEDWORD, REMARKWORD | Highlighted text, and the note of the highlight |
| ECHOWORD | Underlined text. The note of the underline says the same word |
| TYPEDWORD | A text box |
| SHOWNWORD, STALEWORD | A text box that shows the first. The file also keeps the second, an older copy of its text |
| STAMPWORD | A stamp |
| COVEREDWORD | Under a filled box drawn as a comment |
| OUTLINEDWORD, FILLEDWORD | Under two redaction marks never applied, one shown as an outline and one filled |

### form-fields.pdf

| Word | What it is |
| --- | --- |
| FIELDWORD | One text field, shown on both pages |
| SHOWNWORD, STOREDWORD | A field that shows the first, an old answer, and stores the second |
| $1,000 | A field that stores 1000.4375 |
| OVERFLOWWORD | The end of an answer too long for its field |
| SECRETWORD | A password field. The page shows stars |
| CHOSENWORD, EXPORTWORD, OTHERWORD | A dropdown: the choice made, the code stored for it, and a choice not made |
| UNPICKEDWORD | A dropdown with no choice made |
| LISTWORD, ROWWORD, BELOWWORD | A list: the row chosen, a row that shows, and a row further down |
| NAMEWORD, TIPWORD, DEFAULTWORD | A blank field: its name, its tip and its default answer |
| HIDDENWORD | A hidden field |

### whole-file.pdf

PAGEWORD is on page 1. The other words are elsewhere in the file:

| Word | Where it is |
| --- | --- |
| TITLEWORD, AUTHORWORD, KEYWORDWORD, XMPWORD | The file's details |
| BOOKMARKWORD | A bookmark |
| LINKWORD | The address of a web link |
| ATTACHEDWORD, LEAFWORD, INSIDEWORD | An attached file: its name, its description and its contents |
| SCRIPTWORD | A script |
| VIDEOWORD | The name of a video |
| DESTWORD, LABELWORD | The names of a place in the file, and of its pages |
| XFAWORD | Form data in an older format |
| INDEXWORD, PRIVATEWORD | Search data, and another program's data |
| EARLIERWORD | An earlier version of page 1 |
| UNUSEDWORD | A part of the file that nothing uses |

## harbour-chart.pdf

Made for M232, for the cases in [`EXPORT.md`](../cases/EXPORT.md). Two pages.

* Page 1 is a cover, US Letter, with "Harbour chart" at the top.
* Page 2 is a chart, 200 inches wide and 200 inches high. It has a pale line for each 10 inches, "Harbour chart" in letters
  that are more than a foot high, a dark blue coastline, and "Berth 4" in letters of ordinary size, just past the middle.

## harbour-bill.pdf

Made for M234, for REDACT-60 in [`REDACT.md`](../cases/REDACT.md). One page, a bill for a berth.

* The account number, 551203847, is at the top after "Berth Account #:", in the part to send back after "Berth Account #",
  and inside the long number at the foot.
* Each letter is a small picture in the file, in a font of the kind that PDF calls Type 3. The size that a letter states is
  wrong: a "9" says that it is 36 high, and draws 8.64. Some real bills are like this (#708).
* In the part to send back, the lines are 17.3 points apart. With the wrong size, the letters of one line seem to stand on
  the line above it.

## references.pdf

Made for M238, for LINK-03 in [`LINK.md`](../cases/LINK.md). Two pages, US Letter. [`references.py`](references.py) makes it.

* Page 1 is a short paper with three links, "[1]", "[2]" and "[3]". Each names the place that it goes to.
* Page 2 is a list with two references, 330 and 470 points down the page. "[1]" goes to the first and "[2]" to the second, and
  each lands 12 points above its line. There is no third, and no place with the name that "[3]" uses.
* Each name holds the text of the reference, as InDesign writes it: with a tab, a line break, and four marks that do not show
  (U+FEFF). The links of a real paper in Nature are like this (#517).

## edge-marks.pdf

Made for M238, for FOREIGN-01 in [`FOREIGN.md`](../cases/FOREIGN.md). One page, US Letter, with two marks by N. Lindqvist.
[`edge_marks.py`](edge_marks.py) makes it.

* A red rectangle at the left edge of the page, 200 points down.
* A blue pen stroke at the foot of the page.
* The box around each mark ends half a point from the edge of the paper. The file writes that number as ".5", without the 0.

## odd-link.pdf

Made for M236, for LINK-02 in [`LINK.md`](../cases/LINK.md) and NOTE-02 in [`NOTE.md`](../cases/NOTE.md). The file says that
the program "Offer `<b>`maker`</b>` 2" made it. It has one page, with one web link, "Search for a quay". Its address is
`https://ashdown.example/search?for=<b>quay</b>&amp;page=2`. In a web page, `<b>` and `</b>` make the word between them bold,
and `&amp;` stands for "&". Here they are only letters.

## named-place.pdf

Made for M239, for LINK-04 in [`LINK.md`](../cases/LINK.md). Four pages, A4. Page 1 has the link "To the tide table", which names
the place `tide-table`. That place is on page 3, 535 points down, just above the line "Tide table". The file's list of named
places is written inside its top-level object, and not as a part of its own.

## shared-mark.pdf

Made for M239, for FOREIGN-02 in [`FOREIGN.md`](../cases/FOREIGN.md). Two pages, US Letter, each with the line "Notice to
skippers". Both list one and the same yellow highlight, by N. Lindqvist, which lies on that line. Its `id` is "shared-by-both".

## marks-in-page.pdf

Made for M244, for FOREIGN-04 in [`FOREIGN.md`](../cases/FOREIGN.md). One page, US Letter, with the title "Notice to skippers"
and the line "The cutter Ashdown Rose leaves from berth 12." It has two marks by Priya: a sticky note to the right of the
line, "Ask which cutter is meant.", and a redaction mark on "berth 12". Both are written inside the page. In most files, a mark
is a part of its own, and the page points to it.

## pump-manual.pdf

Made for M248, for SANITIZE-27 in [`SANITIZE.md`](../cases/SANITIZE.md). Three pages, US Letter.
[`pump_manual.py`](pump_manual.py) makes it. Everything is a part of the page, and nothing is an annotation.

* Pages 1 and 2 have the same drawing of a pump, of 2,008 lines. Each line is a shape of its own, as in a technical drawing. Each
  of the 12 bolts has six rings and seven small lines, and over them a slot, which is one line, 4 points thick.
* Page 2 also has the word "Approved", and beside it a blue signature of 49 short lines. A white box lies over the signature, and
  "see the last page" is written on the box.
* Page 3 has two black lines, each 30 points thick. The name "Ines Moreau" lies under the first one, and a signature like that on
  page 2 under the second one.

## sightings.pdf

Made for M249, for SANITIZE-28 in [`SANITIZE.md`](../cases/SANITIZE.md). Two pages, US Letter.
[`dot_charts.py`](dot_charts.py) makes it. Everything is a part of the page, and nothing is an annotation.

* Page 1, "Porpoises seen from the quay, 2024", has a chart of 2,000 dots. Each is a small filled square, and a shape of its own. 1,200 of
  them lie on one place, within a point of each other. Below it, "Petra Vondrak" is under a black box. Beside "Approved", a white box lies
  over a blue signature of 49 short lines.
* Page 2, "Approval", has the same signature under the same white box.

## sea-map.pdf

Made for M249, for SANITIZE-29. Two pages, US Letter. [`dot_charts.py`](dot_charts.py) makes it. Page 1 has only its title, "Soundings
off the harbour". Page 2 has 20,000 dots like those of `sightings.pdf`, in a band across the page.
