# FORM: Forms

Filling in a form's fields, and creating fields. In the app, a person clicks a field on the page and types, ticks or
chooses. In the bridge, an agent reads the fields with `get_form_fields` and fills them in with `fill_form`.

These cases were written for [M227](../../docs/milestones/M227.md). They are about filling in fields. FORM-24, written for
[M238](../../docs/milestones/M238.md), is the first about creating them. FORM-25, for
[M239](../../docs/milestones/M239.md), is about a form whose pages are moved and copied. FORM-26, for
[M241](../../docs/milestones/M241.md), is about what a new field shows before the file is saved. The rest is written later.

They use [`berth-form.pdf`](../pdfs/README.md#berth-formpdf), an application for a berth in a harbour that is partly filled
in. FORM-06, FORM-08, FORM-09 and FORM-22 also use [`form-fields.pdf`](../pdfs/README.md#form-fieldspdf).

**A choice and its code.** A dropdown or a list can keep two texts for each choice: the words the reader sees, and a short
code for the program that receives the form. The page always shows the words. The answer the file stores is the code. Chrome
does the same. Some programs, and KlarPDF until M227, stored the words as the answer. Such a file reads the same way.

"Nothing changed" means that Edit ▸ Undo and File ▸ Revert to Saved cannot be chosen.

## FORM-01: Choose from a dropdown (app)

Open `berth-form.pdf`. Click each of these fields. A list opens with the rows below, and the row of the current answer is
selected. Then choose another row:

| Field | Rows of the list | Selected at first | Choose | The page then shows | The file stores |
| --- | --- | --- | --- | --- | --- |
| Type of boat | Sailing boat, Motor boat, Fishing boat | Motor boat | Fishing boat | Fishing boat | FV |
| Quay | North quay, Fish quay, Long quay | Fish quay | Long quay | Long quay | Q3 |
| Length of stay | One week, One month, One year | No row | One month | One month | One month |
| Home port | Bergen, Newport, Newport | The second Newport | The first Newport | Newport | GB-NWP |

The file stores "Motor boat" in words, and the answers of Quay and Home port as codes. The choices of Length of stay have
no codes. The two rows "Newport" are two ports, and only their codes differ.

Choose Edit ▸ Undo four times. The fields show Motor boat, Fish quay, nothing and Newport again. Choose Edit ▸ Redo four
times, and save with Ctrl+S. In the saved file, each field shows and stores what the table says.

## FORM-02: Choose from a list (app and bridge)

In `berth-form.pdf`, the field "Service wanted" is a list that shows its three rows: Water, Power and Refuse. The row
chosen, Power, is white on blue.

In the app, click it, and choose Water. The page now shows Water in white on blue, and Power as an ordinary row. Save with
Ctrl+S. The saved file shows the same, and stores the code "W".

In the bridge, call `fill_form` with `values` {"service": "Refuse"} and a new file as `out`. Then draw page 1 of the new
file with `render_page`. Refuse is white on blue, and the two others are ordinary rows.

## FORM-03: Open a dropdown and choose nothing (app)

Open `berth-form.pdf`, and click "Length of stay". Its list opens, and no row is selected. Press Esc. The list closes, and
the field is empty, as before. Click the field again, and then click the page beside it. The field is empty.

Do the same with "Quay". It shows "Fish quay" each time.

Nothing changed.

## FORM-04: A dropdown that also takes your own answer (app)

Open `berth-form.pdf`, and click "Fuel". It shows its answer, "Rapeseed oil", which is not one of its choices. Its list has
Diesel and Petrol.

1. Type "Coal" in place of the answer, and press Enter. The page shows Coal.
2. Click the field again, and choose Diesel. The page shows Diesel.
3. Choose Edit ▸ Undo twice. The page shows Rapeseed oil.

## FORM-05: Type, tick and undo (app)

Open `berth-form.pdf`.

1. Click "Applicant", type "Tobias Reed" in place of the name, and press Enter. The field shows it on page 1 and on page 2,
   because it is one field on two pages.
2. Click "Insured". It is ticked.
3. Choose Edit ▸ Undo twice. First the tick goes, and then both pages show "Eleanor Whitcombe" again. Nothing changed.
4. Click "Applicant", delete the name, and press Enter. The field is empty on both pages.
5. Click "Boat", and type "Meridian Dawn" in place of the name. Do not press Enter. Press Ctrl+S. The saved file has
   "Meridian Dawn" in Boat, and nothing in Applicant.

## FORM-06: Click in a field and leave it (app)

Open `berth-form.pdf`. The field "Fee" shows "$1,200.00", and the file stores 1200. Click it, and then click the page beside
it. The field still shows "$1,200.00", and nothing changed.

Do the same with "Remarks", which has two lines, and with "A field that shows an old answer" in `form-fields.pdf`, which
shows SHOWNWORD. Each shows what it did before, and nothing changed.

## FORM-07: Esc puts the answer back (app)

Open `berth-form.pdf`. Click "Boat", type "Meridian Dawn" in place of the name, and press Esc. The field closes, and shows
"Meridian Star". Click another part of the page. It still shows "Meridian Star", and nothing changed.

## FORM-08: Fields that are not to be filled in (app)

KlarPDF paints a light blue over each field that can be filled in.

* In `berth-form.pdf`, the form's maker locked "Reference, set by the office". It has no blue, and a click on it opens
  nothing.
* In `form-fields.pdf`, the field beside "A hidden field" is hidden. The page shows nothing there: no field, no blue, and
  not its answer, HIDDENWORD. A click there opens nothing.

Nothing changed in either file.

## FORM-09: A password field never shows its answer (app and bridge)

In `form-fields.pdf`, "A field that shows stars" is a field for a password.

In the app, click it. It shows a star or a dot for each character, and not SECRETWORD. Type "harbour7" in its place, and
press Enter. The page shows a star or a dot for each character. Save with Ctrl+S. The saved file's page does not show
"harbour7" either.

In the bridge, call `fill_form` with `values` {"code": "harbour7"}, and draw page 1 of the new file with `render_page`. The
page does not show "harbour7".

## FORM-10: An answer longer than its field takes (app and bridge)

The person who makes a form can set the most characters a text field takes. Most fields have no such limit. In
`berth-form.pdf`, only "Postcode" has one: 8 characters.

In the app, click it, type "SW1A 1AA99" in place of the answer, and press Enter. The field takes the first 8 characters, and
shows "SW1A 1AA".

In the bridge, call `fill_form` with `values` {"postcode": "SW1A 1AA99"}. It refuses. The error names the field, and says that
it takes 8 characters and got 10. No file is written.

## FORM-11: An answer of several lines (app)

Open `berth-form.pdf`, and click "Remarks". Both of its lines show while you type: "Two masts." and "Arrives after dark."
Press Ctrl+End, press Enter, and type "Needs water." Enter starts a new line, and does not end the answer. Then click the
page beside the field. The page shows the three lines, each on its own. Save with Ctrl+S. The saved file has them too.

## FORM-12: Read what a dropdown holds (bridge)

Call `get_form_fields` on `berth-form.pdf`. For the dropdowns and the list, it gives:

| `name` | `value` | `choices` | `code` | `codes` | `other_allowed` |
| --- | --- | --- | --- | --- | --- |
| type | Motor boat | Sailing boat, Motor boat, Fishing boat | MB | SB, MB, FV | false |
| quay | Fish quay | North quay, Fish quay, Long quay | Q2 | Q1, Q2, Q3 | false |
| stay | Empty text | One week, One month, One year | null | null | false |
| port | Newport | Bergen, Newport, Newport | US-NPT | NO-BGO, GB-NWP, US-NPT | false |
| fuel | Rapeseed oil | Diesel, Petrol | null | null | true |
| service | Power | Water, Power, Refuse | P | W, P, R | false |

The two lists on page 2 are in FORM-16 and FORM-17.

`value` and `choices` are the words the page shows. `codes` has the code of each choice, in the same order, and `code` is the
code of the current answer. `other_allowed` is true for a dropdown that also takes an answer that is not in its list. Fields
of other kinds have null for `choices`, `code`, `codes` and `other_allowed`.

## FORM-13: Fill in dropdowns (bridge)

Call `fill_form` on `berth-form.pdf` with a new file as `out`, and these `values`. An answer can be the words of a choice or its
code. "Fuel" also takes an answer that is not in its list. Then call `get_form_fields` on the new file, and draw its page 1 with
`render_page`:

| Name | Value sent | The page shows | `value` | `code` |
| --- | --- | --- | --- | --- |
| type | Fishing boat | Fishing boat | Fishing boat | FV |
| quay | Q1 | North quay | North quay | Q1 |
| stay | One year | One year | One year | null |
| port | GB-NWP | Newport | Newport | GB-NWP |
| fuel | Coal | Coal | Coal | null |

Then call `fill_form` on the new file with {"quay": null}. The field is empty, and the others stay as they are.

## FORM-14: Answers the bridge refuses (bridge)

The person who makes a form decides whether a dropdown takes only the choices in its list, or also an answer of one's own. In
`berth-form.pdf`, only "Fuel" takes one (FORM-13). A list never does.

Call `fill_form` on `berth-form.pdf` with each of these `values`. It refuses each one, and no file is written:

| `values` | What the error says |
| --- | --- |
| {"type": "Submarine"} | It is not a choice of this field. It lists the three choices |
| {"stay": "A week"} | The same, with the choices of this field |
| {"port": "Newport"} | Two choices read "Newport". It gives the code of each, GB-NWP and US-NPT, and says to send one |
| {"service": ["Water", "Power"]} | This field takes one answer |
| {"months": ["June", "Juno"]} | "Juno" is not a choice of this field. It lists the twelve choices |
| {"boat": 42} | The answer has to be text. It says to send "42", in quotes |
| {"boat": "Meridian Dawn", "type": "Submarine"} | The same as the first. The boat's name is not written either |

## FORM-15: Choose several rows of a list (app)

On page 2 of `berth-form.pdf`, the field "Months the berth is needed" is a list of the twelve months. It takes several
answers. March, April and October are white on blue. Then:

| Step | Do this | Months chosen |
| --- | --- | --- |
| 1 | Hold Ctrl and click June | March, April, June, October |
| 2 | Hold Ctrl and click April | March, June, October |
| 3 | Click August | August |
| 4 | Hold Shift and click October | August, September, October |

After each step, the page shows the months chosen in white on blue, and the others as ordinary rows.

Choose Edit ▸ Undo four times. Each one takes back one step, and March, April and October are chosen again. Nothing changed.
Choose Edit ▸ Redo four times, and save with Ctrl+S. The saved file shows August, September and October in white on blue, and
stores their codes, 08, 09 and 10.

## FORM-16: Read and fill in a list that takes several answers (bridge)

Call `get_form_fields` on `berth-form.pdf`. For the field "months", `value` is ["March", "April", "October"] and `code` is
["03", "04", "10"]. `choices` has the twelve months, and `codes` has "01" to "12".

Call `fill_form` on `berth-form.pdf` with each of these `values` and a new file as `out`. The new answers take the place of the
old ones. Then call `get_form_fields` on each new file, and draw its page 2 with `render_page`. The page shows the months
in `value` in white on blue, and no others:

| `values` | `value` | `code` |
| --- | --- | --- |
| {"months": ["June", "July"]} | ["June", "July"] | ["06", "07"] |
| {"months": ["11", "June"]} | ["June", "November"], in the order of the list | ["06", "11"] |
| {"months": "August"} | ["August"] | ["08"] |
| {"months": []} | [] | [] |
| {"months": null} | [] | [] |

For such a field, `value` and `code` are always lists, also when there is one answer or none.

## FORM-17: A list with more rows than its box shows (app and bridge)

On page 2 of `berth-form.pdf`, the field "Flag of the boat" is a list of 14 countries. Its box shows four of them: Latvia,
Netherlands, Norway and Poland. The answer, Norway, is white on blue.

In the app, click Netherlands. It is now white on blue, Norway is an ordinary row, and Latvia is still the first row. Turn the
mouse wheel over the list until its last row, Sweden, shows. The page does not move. Click Sweden, and then click the page
beside the list. The box shows Sweden in white on blue. Save with Ctrl+S. The saved file shows the same, and stores the code
"SE".

In the bridge, call `fill_form` with `values` {"flag": "Belgium"} and a new file as `out`. Then draw page 2 of the new file
with `render_page`. The box shows Belgium in white on blue, though Belgium was out of sight before.

## FORM-18: Letters such as Ł and ř (app and bridge)

In the app, open `berth-form.pdf`. Click "Applicant", type "Zoë Dvořák" in place of the name, and press Enter. Click "Boat",
type "Łódź" in place of the name, and press Enter. Both answers show whole, in the middle of their fields, as "Eleanor
Whitcombe" and "Meridian Star" did. Save with Ctrl+S. The saved file shows the same.

In the bridge, call `fill_form` with `values` {"applicant": "Zoë Dvořák", "boat": "Łódź"} and a new file as `out`. Then draw
page 1 of the new file with `render_page`. It shows the same.

## FORM-19: Choose a radio button (app)

Radio buttons are round buttons that take one answer together. On page 2 of `berth-form.pdf`, "How to pay" has three: Cash,
Card and Cheque. Cash is chosen.

1. Click the button of Card. Card is chosen, and Cash and Cheque are not.
2. Click Card again. It stays chosen. Chrome does the same.
3. Click Cheque. Only Cheque is chosen.
4. Choose Edit ▸ Undo twice. Cash is chosen again, and nothing changed.
5. Click Card, and press Ctrl+S. In the saved file, only Card is chosen, and the answer it stores is Card.

The buttons keep the look the form gave them: the same ring, and the same dot in the chosen one.

## FORM-20: Tick boxes that are one question (app)

On page 2 of `berth-form.pdf`, "Been here before" has two tick boxes, Yes and No. They are one field, so only one of them can
be ticked. None is ticked at first.

1. Click Yes. Only Yes is ticked.
2. Click No. Only No is ticked.
3. Click No again. None is ticked. This is different from radio buttons, and Chrome does the same.
4. Click Yes, and press Ctrl+S. In the saved file, only Yes is ticked, and the answer it stores is Yes.

A ticked box shows a cross, as the form's maker drew it, and not a tick mark.

## FORM-21: Fill in radio buttons and tick boxes (bridge)

Call `get_form_fields` on `berth-form.pdf`. Each button is listed by itself. "payment" is there three times, and `on_state` is
the answer each button stands for: Cash, Card and Cheque. "before" is there twice, with Yes and No. `value` is Cash for the
first button of "payment", and Off for the others.

Call `fill_form` on `berth-form.pdf` with each of these `values` and a new file as `out`. Draw page 2 of each new file with
`render_page`:

| `values` | How to pay | Been here before |
| --- | --- | --- |
| {"payment": "Card"} | Only Card is chosen | None is ticked |
| {"payment": "Cheque", "before": "Yes"} | Only Cheque is chosen | Only Yes is ticked |
| {"before": "No"} | Only Cash is chosen | Only No is ticked |
| {"payment": null} | None is chosen | None is ticked |

`fill_form` refuses each of these, and no file is written:

| `values` | What the error says |
| --- | --- |
| {"payment": true} | The field has several buttons, and `true` does not say which. It lists Cash, Card and Cheque |
| {"before": true} | The same, with Yes and No |
| {"before": false} | The same. It could mean the answer No, or no answer. The error says to send null to empty the field |
| {"payment": "Bank"} | It is not an answer of this field. It lists the three |

`true` still ticks a tick box that is alone, such as "insured".

## FORM-22: A hidden field says that it is hidden (bridge)

Call `get_form_fields` on `form-fields.pdf`. The page shows nothing beside "A hidden field", but the file has a field there,
named "hidden". The reply lists it with its answer, HIDDENWORD, and `hidden` is true. For every other field, `hidden` is
false. The two dropdowns, the list, and the password field, which shows stars, are not hidden.

## FORM-23: A field on two pages, after a page is moved (app and bridge)

In `berth-form.pdf`, "Applicant" is on both pages, and it is one field. In FORM-05, typing in it on one page changes both.

1. Move page 2 above page 1. In the app, drag it in the Pages tab, save, close the window, and open the file again. In the
   bridge, call `organize_pages` with `pages` [2, 1].
2. Fill in "Applicant" with "Tobias Reed". In the app, type it on the page that is now first. In the bridge, call
   `fill_form` with `values` {"applicant": "Tobias Reed"}.
3. Both pages show "Tobias Reed".

## FORM-24: Add fields to a page that is turned (app)

Open [`six-pages.pdf`](../pdfs/README.md#six-pagespdf), and go to page 6. The page looks upright, but the file stores it turned
a quarter turn.

1. Choose Tools ▸ Add Form Field ▸ Text Field…. Type "name" for Name and "Priya Nair" for Default, and click OK. Drag a box in
   the middle of the page, about 2.5 inches wide and a third of an inch high.
2. Below it, add a Dropdown… with the name "quay" and the choices "North quay" and "Fish quay", in a box of the same size.
3. Save, close the window, and open the file again. "Priya Nair" and "North quay" are upright, each on one line in its box.
4. Click the first field, and type "Tom Whitcombe" in place of its answer. All of it shows while you type. Click beside the
   field. The page shows it upright.
5. Save, and open the file again. It still does.

## FORM-25: Move and copy the pages of a form whose fields are in groups (app and bridge)

`mooring-permit.pdf` is the form of [PAGES-25](PAGES.md). Its fields are in groups, one for each page, and "permit.number" is
on all three pages.

1. Move page 3 to the front. In the app, drag it in the Pages tab, save, close the window, and open the file again. In the
   bridge, call `organize_pages` with `pages` [3, 1, 2]. Every field has the name and the answer that it had. The button on
   the page that is now second jumps to the first.
2. In that file, fill in "permit.number" with "MP-2290" on one page. All three pages show it.
3. Take the first file again, and copy page 1. In the app, choose Edit ▸ Duplicate Pages, save, and open the file again. In
   the bridge, call `organize_pages` with `pages` [1, 1, 2, 3].
4. Fill in "Name" on the copy, which is page 2, with "Tobias Reed". Page 1 still shows "Eleanor Whitcombe".
5. The fields of the first page 1 have the names they had. The names of the copy's fields start with them.

Until M239.1, the answer in step 4 changed on both pages, and the fields of page 1 got other names.

## FORM-26: A new field shows its answer at once (app)

Open `six-pages.pdf`. Add three fields to page 1 with Tools ▸ Add Form Field, one below the other:

| Kind | Name | Default | Choices |
| --- | --- | --- | --- |
| Text Field… | name | Priya Nair | |
| Dropdown… | quay | | North quay, Fish quay |
| Checkbox… | power | yes | |

1. Each field shows its answer as soon as it is on the page: "Priya Nair", "North quay", and a tick.
2. Double-click the first field, type "Tom Whitcombe" in its place, and click beside it. The field shows the new name.
3. Drag the checkbox to another place. Its tick moves with it. Choose Edit ▸ Undo. It is back in its old place.
4. Add a text field with the default "Upright" to page 6, which the file stores turned a quarter turn. The word reads upright. Go to
   page 1, and turn it to the right and back. Go to page 6 again. The word is still there.
5. Save, close the window, and open the file again. Each field looks as it did before the save, and in the same place.

Until M241, every new field was an empty blue box until the file was saved and opened again.
