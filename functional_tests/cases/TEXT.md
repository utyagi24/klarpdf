# TEXT: Selecting and reading text

Selecting text with the mouse and copying it, in the app. In the bridge, reading a page's text with
`extract_text`. Both should give the same words, line by line (scope table, `extract-text-as-copied`).

**ActualText.** A tagged PDF can say that a piece of a page reads as something else than what is drawn there.
The PDF standard calls this ActualText. It is used for a letter drawn as a picture, for two letters joined in one
shape, and for a signature. It is the text of whatever it is attached to, so it is what copying gives. The scope
table, [`docs/redaction-scope.md`](../../docs/redaction-scope.md), decides this.

TEXT-01 to TEXT-03 use [`lease.pdf`](../pdfs/README.md#leasepdf), a page that looks like an ordinary lease. The others use
[`overlaps.pdf`](../pdfs/README.md#overlapspdf), whose text lies over other text.

"Drag from A to B" means: press the mouse button on A, move to B, and let go. Then press Ctrl+C, and paste into a
text editor to see what was copied.

## TEXT-01: Copy lines that hold ActualText (app)

Scope table: `actualtext`, `abbreviation`, `alt-text`

Open `lease.pdf`. Make each of these drags, and copy:

| Drag | What copying gives |
| --- | --- |
| From the large drawn "O" to "cheque," | Once a year the tenant pays the rent, in cash or by cheque, |
| From "at" to "quay." on the line below | at the harbour office on the quay. |
| From "Rent" to "1,250", over the dots | Rent for the first year 1,250 |
| From "The quay" to "ten years." on the line below | The quay is let to Northgate Stone Ltd for ten years. |
| From "The first payment" to "May." | The first payment was paid in full on 3 May. |
| From "Seen" to "master." | Seen by Dr. Lee, harbour master. |
| From "For the landlord:" to the end of the signature | For the landlord: John Smith |

While the first line is selected, the highlight covers the whole "O" and the words beside it. It does not cover the
line below, "at the harbour office on the quay."

In the fourth, the page shows "the party named in the first schedule and its heirs" where copying gives "Northgate
Stone Ltd". The copy does not hold "party" or "heirs".

Open `screen-reader.pdf`. Drag over its first line, "Patent No. US 8,301", and copy. You should get "Patent Number
United States 8,301".

Then press Ctrl+A in `lease.pdf`, and copy. Each of the texts above is there once, in the order of the
page. The red seal at the bottom has a description for screen readers, "Seal of the ALTWORD Trust". That is not its
text, so "ALTWORD" is not in the copy.

## TEXT-02: What a double-click selects (app)

Scope table: `actualtext`, `abbreviation`, `alt-text`

Open `lease.pdf`. Double-click each of these, and copy:

| Double-click | What is highlighted | What copying gives |
| --- | --- | --- |
| "named", in "the party named in the first" | "the party named in the first", and "schedule and its heirs" below it | Northgate Stone Ltd |
| "full", in "paid in full on 3 May" | "full" | full |
| The signature | The whole signature | John Smith |
| The large drawn "O" | The "O", and "nce" beside it | Once |
| "nce" | The same | Once |
| "office" | "office" | office |
| "Dr." | "Dr." | Dr. |
| The red seal | Nothing | Nothing is copied |

The tag of "the party named in the first schedule and its heirs" says something else than the page. The file does not
say which part of "Northgate Stone Ltd" belongs to which word, so it is one piece. The tag of "paid in full on 3 May"
says the same as the page, so its words are selected one by one.

Now choose Edit ▸ Rotate Right, and double-click the signature again. The whole signature is highlighted, and copying
gives "John Smith".

## TEXT-03: Read a page that holds ActualText (bridge)

Scope table: `actualtext`, `abbreviation`, `alt-text`, `tags-to-nothing`, `extract-text-as-copied`

Call `extract_text` on `lease.pdf`. The page's `text` should hold each of these once, in this order:

* Once a year the tenant pays the rent, in cash or by cheque,
* at the harbour office on the quay.
* Rent for the first year 1,250
* The quay is let to Northgate Stone Ltd for ten years.
* The first payment was paid in full on 3 May.
* Seen by Dr. Lee, harbour master.
* For the landlord: John Smith
* 24 March 2026

It holds none of "party", "heirs", "Doctor" and "ALTWORD".

Call it on `screen-reader.pdf`. The `text` holds "Patent Number United States 8,301" and "Signed: John Smith", once
each. It does not hold "LOSTWORD", which belongs to a tag that points at nothing on the page.

## TEXT-04: Read text that lies over other text (app and bridge)

Scope table: `visible-text`, `extract-text-as-copied`, `printed-twice`

In the app, open `overlaps.pdf`, press Ctrl+A, and copy. In the bridge, call `extract_text` on it. Both should give
these lines, each of them once and whole:

| Page | What the page shows | The line |
| --- | --- | --- |
| 2 | A thick "I" printed over a small word | tide |
| 2 | "DRAFT", large, over the end of a line | The next rent is due on Friday |
| 2 | The same | DRAFT |
| 2 | "VOID", large, right after the end of a line | The lease ends in October |
| 2 | The same | VOID |
| 4 | One word printed twice, to look bold | My PHONE is lost |
| 4 | Each letter printed twice | My WALLET is lost |
| 4 | The whole line printed twice | My PASSPORT is lost |

## TEXT-05: Words in text boxes, stamps and form fields are left out (app and bridge)

Scope table: `text-boxes-and-stamps`, `field-filled`, `extract-text-as-copied`, `extract-text-other-words`

In the app, open `overlaps.pdf`, press Ctrl+A, and copy. In the bridge, call `extract_text` on it. Neither should give any
of these words:

| Words | Page | What they are in | The tool that reads them |
| --- | --- | --- | --- |
| 8,201 and 8,206 | 1 | Text boxes | `get_annotations` |
| 8,202 and 8,207 | 1 | Form fields | `get_form_fields` |
| FINAL, and see page nine | 2 | Text boxes | `get_annotations` |
| COPY | 2 | A form field | `get_form_fields` |
| CHECKED | 3 | A text box | `get_annotations` |
| RECEIVED | 3 | A stamp | `get_annotations` |

"1,104" and "1,108" are printed on the page, and are also in a text box over it. "1,109" is on the page and in a form
field. Each should be there once, from the page.

The bridge's reply should say where the other words are. Its `other_text` names pages 1 and 2 for `get_form_fields`, and
pages 1, 2 and 3 for `get_annotations`. Call the two tools. Each should give the words the table says it reads. A text
box's words are in its `note`. The stamp shows RECEIVED, and its `note` is "Approved", so RECEIVED is in its `shows`. No other
mark has `shows`.

Call `extract_text` on page 4 alone, and on `lease.pdf`. Those pages have no such words, so neither reply should have
`other_text`.

## TEXT-06: Read a line the file draws in pieces (app and bridge)

Scope table: `visible-text`, `extract-text-as-copied`

In the app, open `pieces.pdf`, press Ctrl+A, and copy. In the bridge, call `extract_text` on it. Both should give each of
these once, as a line of its own:

* Your policy number is on page one.
* Claims are paid within ten days.
* Chapter one .............................. 7
* Keep this page for your records.

## TEXT-07: The cells of a table row, in order (app and bridge, known defect #582)

Scope table: `visible-text`

Page 1 of `pieces.pdf` shows a row of a table: "Rent", "March" and "950.00", from left to right. The file draws the last
cell first. In the app, open it, press Ctrl+A, and copy. In the bridge, call `extract_text` on it. Both should give each
cell once, in the order of the page: Rent, March, 950.00.

Today both give 950.00, March, Rent.

## TEXT-08: A table cell the file draws in pieces (bridge, known defect #631)

Call `get_tables` on page 2 of `pieces.pdf`. It should give one table, with these rows:

| Item | Amount |
| --- | --- |
| Flood cover | 120.00 |
| Fire cover | 450.00 |

Today the first cell of the second row has its letters mixed up.

## TEXT-09: A heading the file draws in pieces (bridge, known defect #631)

Call `get_heading_candidates` on `pieces.pdf`. One of the headings of page 2 should be "What your policy covers".

Today that heading has its letters mixed up.

## TEXT-10: Highlighted text the file draws in pieces (bridge, known defect #631)

Page 2 of `pieces.pdf` has a highlight on "Pay the premium by Friday." Call `get_annotations`. The `snippet` of the
highlight should be the whole line.

Today it is "P".

## TEXT-11: Text that is cut off or outside the page (bridge)

Scope table: `clipped-text`, `outside-visible-area`, `extract-text-hidden`

Look at page 3 of `page-content.pdf` with `render_page`, and call `extract_text` on that page. The text has only the
letters that show, such as "Account 220885-10". The others are apart, in `hidden_text`, in the order of the page. Each
has the reason, and the whole line that it is a part of:

| Letters | Reason | Line |
| --- | --- | --- |
| CUTWORD | Cut off (`clipped`) | CUTWORD |
| SNIP | Cut off | SNIPWORD |
| super | Cut off | supernatural |
| OUTSIDEWORD | Outside the page (`outside_visible_area`) | OUTSIDEWORD |
| WORD | Outside the page | EDGEWORD |
| 63303 | Outside the page | Account 220885-1063303 |

On page 1, every letter lies on the page, also the ones that are white or very small. So page 1 has no `hidden_text`.
