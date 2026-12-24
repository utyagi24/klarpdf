# TEXT: Selecting and reading text

Selecting text with the mouse and copying it, in the app. In the bridge, reading a page's text with
`extract_text`. Both should give the same words.

**ActualText.** A tagged PDF can say that a piece of a page reads as something else than what is drawn there.
The PDF standard calls this ActualText. It is used for a letter drawn as a picture, for two letters joined in one
shape, and for a signature. It is the text of whatever it is attached to, so it is what copying gives. The scope
table, [`docs/redaction-scope.md`](../../docs/redaction-scope.md), decides this.

The cases use [`lease.pdf`](../pdfs/README.md#leasepdf), a page that looks like an ordinary lease.

"Drag from A to B" means: press the mouse button on A, move to B, and let go. Then press Ctrl+C, and paste into a
text editor to see what was copied. A line that starts with "Today" says what happens now, where that is
different.

## TEXT-01: Copy lines that hold ActualText (app, not built yet)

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

Then choose Edit ▸ Select All in `lease.pdf`, and copy. Each of the texts above is there once, in the order of the
page. The red seal at the bottom has a description for screen readers, "Seal of the ALTWORD Trust". That is not its
text, so "ALTWORD" is not in the copy.

Today, the drawn "O" and the signature are left out, the drag that starts on the "O" copies "cheque," and "at", and
"1,250" comes on a line of its own. The first line of `screen-reader.pdf` gives "Patent Number 8,301".

## TEXT-02: What a double-click selects (app, not built yet)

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

Today, a double-click on "named" copies "Stone", and one on "full" copies "in". Nothing is selected on the signature
or on the "O".

## TEXT-03: Read a page that holds ActualText (bridge, not built yet)

Scope table: `actualtext`, `abbreviation`, `alt-text`, `tags-to-nothing`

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

Today, the drawn "O" and both signatures are left out, and "1,250" and "for ten years." each start a new line.
