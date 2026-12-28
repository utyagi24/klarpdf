# FLATTEN: Flattened PDF

Making a final copy of a file. What a page shows of its form fields and annotations becomes a part of the page, so
nobody can change it any more. In the app, this is File ▸ Export ▸ Flattened PDF…. In the bridge, it is `flatten`.

The cases are for [M218](../../docs/milestones/M218.md).

**"Flatten"** means this in every case here:

* In the app, choose File ▸ Export ▸ Flattened PDF…, and save under the name that KlarPDF suggests. For `survey.pdf`,
  that is "survey (flattened).pdf". Read the message, and close it. Then open the new file.
* In the bridge, call `flatten` with the file as `path` and a new name as `out`. Then look at the new file.

**"Search for"** means the same as in [`REDACT.md`](REDACT.md): with Find and Redact in the app, and with `mark_text` in
the bridge. It gives matches, which have a place on the page, and reports, which have none. In the app, do not mark the
matches. In the bridge, `mark_text` also writes a marked copy, and the cases here do not use that copy.

**The scope table decides what goes and what stays**: the Flatten column of
[`docs/redaction-scope.md`](../../docs/redaction-scope.md), and the decisions that a case names. This is the column in
short. Flatten keeps what the page shows on the screen, and removes the rest of each field and annotation:

| In the file | In the flattened file |
| --- | --- |
| A form field that shows, also an empty one | Its box and its answer are a part of the page. Everything else it held is gone: its name, its choices, its tip, its scripts, and a stored answer that differs from the one that shows |
| A button | It is a part of the page, also when it is set not to print. Pressing it does nothing |
| A highlight, an underline, a drawn shape, a text box or a stamp | It is a part of the page. Its note is gone |
| A sticky note, and the replies to it | Gone, with the icon. Nothing is drawn |
| A field or an annotation that does not show, because it is hidden, has no size or lies outside the page | Gone. Nothing is drawn |
| A paperclip, or another sign that a file is attached at this place | The paperclip is a part of the page. The file is now attached to the whole document, so another PDF program still lists it |
| A video | Its still picture is a part of the page. The video is gone |
| A field or an annotation in a layer that is off | As it was. Nobody sees it on the page, and only Sanitize removes it |
| The second copy of a form's answers, in an older format | Gone |
| A signature | What it shows is a part of the page. The signature itself is gone |
| A redaction mark that is not applied | It is applied, once you confirm. The words under it are gone |

Everything else stays: the text, the links, the bookmarks, the files attached to the whole document, and the file's
title and other details.

**What KlarPDF warns about first.** The scope table asks for a warning, and for the user to confirm it, in two cases:

| It says | When |
| --- | --- |
| Redaction marks | Marks are waiting: your own, or those of another program. They will be applied, and everything under them goes for good |
| Signature | The file is signed. It names who signed it. The new file will not have the signature. KlarPDF warns in the same way when Adobe has sealed the file, so that the free Adobe Reader may fill it in (Reader extensions). No test PDF has such a seal, so unit tests check it |

* **In the app**, a window asks. The buttons are Flatten and Save, and Cancel. When marks are waiting, the first is
  Apply and Save, as for every other export. Cancel writes nothing.
* **In the bridge**, `flatten` without `confirm` writes nothing, and answers with the warning. With `confirm` as true,
  it goes on. KlarPDF does not remember earlier calls.

The app also asks before it replaces the file that is open, as it does for a save with redaction marks. The window then
has a third button, which asks for another name.

**What KlarPDF says after.** A summary of everything that Flatten changed. The app shows it as a message. In the bridge
it is in the reply, which also lists each thing with its page, and each note with its text.

| It says | What it counts |
| --- | --- |
| Part of the pages now | Each kind has its own number: form fields, highlights, underlines, strikeouts, text boxes, stamps, drawn shapes, paperclips of attached files, and videos. A field with several boxes, such as three radio buttons, is one field. A button is a field too |
| Redaction marks applied | The marks, and the drawn shapes that were left whole, as after a save |
| Removed, because no page showed them | The fields, the text boxes and the others that were hidden, had no size or lay outside the page |
| Notes removed | Sticky notes, replies, hidden comments, and the notes on highlights, stamps and others |
| Files moved | The files that were attached to a place on a page. They are now attached to the whole document |
| Scripts removed | The scripts on form fields |
| Second copy of the answers removed | The form kept its answers in an older format too |
| Signature removed | Who had signed |
| Still in a layer that is off | What was left as it was. Somebody who turns the layer on sees it. The advice is Sanitize |

A line that would say 0 is not there.

**See this after every case**, unless it says otherwise:

* Each page looks as it did before, but for the icons of sticky notes.
* You can select and copy the text of each field and text box.
* No field can be filled in, and no annotation can be selected. The bridge's `get_form_fields` and `get_annotations`
  list nothing.
* The file that you flattened is unchanged.

[`pdfs/README.md`](../pdfs/README.md) says what each test PDF holds.

## FLATTEN-01: A filled form (app and bridge, not built yet)

Scope table: `field-filled`, `field-blank`, `flatten-summary`

1. Open `berth-form.pdf`. Search for "Belgium", "Sailing" and "1200". Each gives 1 report, Form data: two choices that
   were not made, and the number behind "$1,200.00".
2. Flatten it. KlarPDF asks nothing first. Afterwards it says that 17 form fields are part of the pages now, and nothing
   else.
3. Page 1 still shows "Eleanor Whitcombe", "$1,200.00", the empty box beside "Insured", and "Power" in white on blue.
   Page 2 shows a dot at "Cash". Nothing can be typed, ticked or chosen.
4. Select "Eleanor Whitcombe" on page 1, and copy it. You get the name.
5. Search again for the three words of step 1. There are no matches and no reports.

## FLATTEN-02: What fields hold and do not show (app and bridge, not built yet)

Scope table: `field-filled`, `field-blank`, `field-hidden`, `flatten-what-shows`

1. Open `form-fields.pdf`, and search for "WORD". There are 6 matches and 9 reports.
2. Flatten it. KlarPDF says that 9 form fields are part of the pages now. 1 field was removed, because no page showed
   it.
3. The long answer still reads "A long answer that runs on past the e", cut off at the edge of its box. The password
   still shows as stars.
4. Search for "WORD" again. There are the same 6 matches, and no reports. Search for "1000", which stood behind
   "$1,000". There is nothing.
5. Look through every part of the file. It does not hold NAMEWORD or TIPWORD, the name and the tip of a field, and it
   does not hold SECRETWORD or OVERFLOWWORD.

## FLATTEN-03: Notes, a highlight and a text box in an agreement (app and bridge, not built yet)

Scope table: `comments`, `highlight-marks`, `text-boxes-and-stamps`, `xfa-data`, `field-hidden`, `flatten-summary`

1. Open `settlement.pdf`, and search for "Harkness". There are 12 matches and 24 reports.
2. Flatten it. KlarPDF says this:
   * 7 form fields, 1 highlight and 1 text box are part of the pages now.
   * 1 field was removed, because no page showed it.
   * 4 notes were removed: the sticky note, the reply to it, a hidden comment, and the note on the highlight.
   * The second copy of the form's answers was removed.
3. On page 1, the icon of the sticky note is gone, and no other text or picture has changed. "the dates given there" is
   still yellow. "Copy for the file" is still in its place, and you can select it as ordinary text.
4. Search for "Harkness" again. There are the same 12 matches, and none has the label "Form field". There are 11
   reports: 4 Document properties, 2 Bookmark, and one each of Hidden layer, Outside the page, Cut off, Picture
   description and Deleted content.

   The other 13 are gone. They were in fields, in comments, in the old copy of the text box's text, and in the older
   copy of the form's answers.

## FLATTEN-04: Annotations of many kinds, and pages of other shapes (app and bridge, not built yet)

Scope table: `text-boxes-and-stamps`, `highlight-marks`, `comments`, `field-filled`, `field-hidden`, `flatten-summary`, `drawn-shapes`, `flatten-what-shows`

`inspection.pdf` is a report on a crane. The file stores page 2 on its side. The paper of page 3 is larger than the
page.

1. Flatten it. KlarPDF says this:
   * These are part of the pages now: 6 form fields, 2 highlights, 4 text boxes, 2 drawn shapes and 2 paperclips.
   * 2 fields and 1 text box were removed, because no page showed them: a field with no size, a field to the right of
     page 1, and "Old plan" to the right of page 3.
   * 4 notes were removed: the sticky note, the reply to it, the note on the highlight, and the note on the red ring.
   * 1 script was removed. It was on the button.
   * 2 files were moved. FLATTEN-05 looks at these.
   * 1 field, 1 text box and 1 note are still in a layer that is off. FLATTEN-06 looks at these.
2. Page 1 looks as it did, with the red ring around "The crane may be used", but for two things. The icon of the sticky
   note is gone. Beside "Harbour master, signature" is an empty box. Before, KlarPDF showed a small red "SIGN" of its
   own there, and other PDF programs showed the box.
3. Page 2 looks as it did, and still upright: the yellow words, the red line, "Delivery in week 27", "Ashdown Marine"
   and the button "Clear the form". Before, pressing the button in Acrobat emptied the form, and the button was not
   printed. Now pressing it does nothing, and it is printed, because it is a part of the page.
4. On page 3, "Turning circle, 14 metres" is still cut off at the right edge, within its last word.
5. Look through every part of the file. It does not hold "CASE-0609-B", "Ask for ten percent off", "Old plan" or "14
   metres", which were text that no page showed. It does not hold "resetForm", the script of the button.
6. Flatten `overlaps.pdf`. In it, some boxes hide what is under them, and some can be seen through. All 4 pages look the
   same as before. Search for "The rent is". There are 9 matches, as before.

## FLATTEN-05: Files attached to a page (app and bridge, not built yet)

Scope table: `attachments`

`inspection.pdf` has a paperclip on page 1 and one on page 2. Each holds a file named load-test.csv, and the two files
differ. One more file, certificate.txt, is attached to the whole document.

1. Flatten it. KlarPDF says that 2 files were moved, and are now attached to the whole document.
2. Both paperclips are still on their pages. A click on one does nothing.
3. Open the new file in another PDF program, and look at its list of attached files. It has three: certificate.txt, and
   two of load-test.csv. Save each one. Of the two, one has 2 lines, and the other has 3 and ends with "6 t,slipped".

## FLATTEN-06: Layers that are on, and layers that are off (app and bridge, not built yet)

Scope table: `layer-off`, `layer-on`

1. Flatten `inspection.pdf`. KlarPDF says that 1 field, 1 text box and 1 note are still in a layer that is off. It
   advises Sanitize.
2. Page 3 shows "Keep ten metres clear here", as before. It does not show "The insurer has not been told", "Repair:
   9,400" or the icon of a note.
3. Search for "insurer". There is 1 match, on page 1, and 1 report on page 3, Hidden layer. The bridge's
   `get_annotations` lists that text box and a note, and `get_form_fields` lists the field "price". They are in the
   layer that is off.
4. Open the new file in a program that can turn layers on and off, such as Acrobat. Turn off "Remarks of the engineer".
   "Keep ten metres clear here" goes. Turn on "For the office only". The other two texts show.
5. Flatten `layers.pdf`. KlarPDF says that nothing in the file had to be flattened, and that 1 text box and 1 note are
   still in a layer that is off. Search for "WORD". There are 5 matches and 4 reports, as before.

## FLATTEN-07: Tags for screen readers (app and bridge, not built yet)

Scope table: `tags-to-nothing`

Page 1 of `inspection.pdf` has tags for screen readers: one for each of its three sentences, and one each for the field
"Inspector", the tick box, the sticky note, the paperclip and the text box.

1. Flatten it, and look at the tags in the new file.
2. The tags of the two fields still say "Inspector" and "The crane may be used". Each now leads to what the page draws
   in that place, such as "Nora Lindqvist". So do the tags of the paperclip and of the text box.
3. The tag of the sticky note is gone. The three sentences have their tags as before.
4. No tag leads to a field or to an annotation that is no longer in the file.

## FLATTEN-08: Another program's redaction marks (app and bridge, not built yet)

Scope table: `unapplied-redactions`, `flatten-confirm`, `flatten-summary`, `text-boxes-and-stamps`, `drawn-shapes`

`annotations.pdf` holds 2 redaction marks that another program made and did not apply. The words OUTLINEDWORD and
FILLEDWORD are under them.

1. In the app, choose File ▸ Export ▸ Flattened PDF…, and a new name. KlarPDF warns first: the file held 2 redaction
   marks before, they will be applied, and everything under them goes for good. Choose Cancel. No file is written.

   In the bridge, call `flatten`. The answer has the same warning, and says to call `flatten` again with `confirm`. No
   file is written.
2. In the app, do it again, and choose Apply and Save. In the bridge, call `flatten` again with `confirm` as true. Now
   the file is written.
3. There is one summary. It says that 2 redaction marks were applied. A highlight, an underline, 2 text boxes, a stamp
   and a drawn shape are part of the pages now. 5 notes were removed. The fifth is on the stamp, and a viewer shows it
   when you point at the stamp.
4. In the new file, OUTLINEDWORD and FILLEDWORD are under black shapes. Search for "WORD". There are 6 matches, and none
   is one of the two. There are no reports. COVEREDWORD is still a match, labelled "Covered text", because a filled box
   is not a redaction mark.
5. The file that you flattened still has its 2 marks.

## FLATTEN-09: Your own marks are waiting (app, not built yet)

Scope table: `unapplied-redactions`, `flatten-warning`, `flatten-summary`, `field-filled`, `xfa-data`, `export-while-marks-wait`

1. Open `settlement.pdf`, search for "Harkness", and mark all 12 matches.
2. Choose File ▸ Export ▸ Flattened PDF…, and a new name. One window asks, "Apply redactions?", as for a save. It
   speaks of 12 marks. It says that one is inside a longer word, "Harknesses". It names the field "claimant", which is
   under a mark. It leaves out one warning that a save gives here: that the form keeps a second copy of its answers.
   Flatten removes that copy.
3. Choose Apply and Save. There is one summary. It says that 12 redaction marks were applied, and everything that
   FLATTEN-03 says.
4. Search for "Harkness" in the new file. There are no matches, and the 11 reports of FLATTEN-03.
5. The document in the window still has its 12 marks, and its fields can be filled in.

## FLATTEN-10: A signed file (app and bridge, not built yet)

Scope table: `signatures`, `flatten-confirm`, `flatten-summary`

`survey.pdf` is signed by Edda Varn.

1. In the app, choose File ▸ Export ▸ Flattened PDF…, and a new name. KlarPDF warns first: Edda Varn signed the file,
   and the new file will not have the signature. Choose Cancel. No file is written.

   In the bridge, call `flatten`. The answer has the same warning, and says to call `flatten` again with `confirm`. No
   file is written.
2. In the app, do it again, and choose Flatten and Save. In the bridge, call `flatten` again with `confirm` as true. Now
   the file is written.
3. KlarPDF says that 1 form field is part of the pages now, and that the signature of Edda Varn was removed.
4. The new file still shows "Signed by Edda Varn, 17 April 2026" on page 1. Open it in another PDF program. It says
   nothing about a signature.
5. Look through every part of the new file. It does not hold the signer's email address, edda.varn@harbour.example.
6. Open `survey.pdf` in the other program. It says that the signature is valid, as before.

## FLATTEN-11: What stays, and nothing old is left (app and bridge, not built yet)

Scope table: `clean-file`, `earlier-versions`, `unused-objects`, `xfa-data`, `media`, `links`, `javascript`, `attachments`

1. Open `whole-file.pdf`, and search for "WORD". There is 1 match and 7 reports.
2. Flatten it. KlarPDF says that 1 video is part of the pages now, and that the second copy of the form's answers was
   removed.
3. Search for "WORD" again. There is the same match, and 6 reports. The one that is gone is the older copy of the form's
   answers.
4. The link on page 1 still goes to its web address, and both bookmarks work. The attached file is still there.
5. Look through every part of the file. It does not hold EARLIERWORD, from an earlier version of page 1, UNUSEDWORD,
   which nothing in the file used, XFAWORD or VIDEOWORD. It still holds SCRIPTWORD, LINKWORD, INSIDEWORD, INDEXWORD and
   PRIVATEWORD.

## FLATTEN-12: Changes that are not saved yet (app, not built yet)

Scope table: `field-filled`, `field-hidden`, `text-boxes-and-stamps`, `flatten-what-shows`

1. Open `berth-form.pdf`. Make these changes, and do not save:
   * type "Northern Light" in the field "Boat", and choose "One month" for "Length of stay";
   * on page 2, add a text box with "Paid at the counter" in an empty place;
   * turn page 2 with Edit ▸ Rotate Right, and drag it above page 1;
   * choose Tools ▸ Crop Pages, drag over the upper part of the page with "Application for a berth", down to just below
     "Rapeseed oil", and choose This Page.
2. Flatten it. KlarPDF says that 11 form fields and 1 text box are part of the pages now. 6 fields were removed, because
   no page showed them. They are in the part that you cropped.
3. The new file has the turned page first. Both pages look as they do in the window. The cropped page shows "Northern
   Light" and "One month".
4. Search for "Paid at the counter". There is 1 match, with no label. Search for "NW1", the answer beside "Postcode".
   There is nothing. Search for "Postcode". There is 1 report, Outside the page: cropping hides the words of a page, and
   Flatten does not remove them.
5. In the window, all your changes are still there, and still not saved. You can move the text box. Choose Tools ▸
   Remove Crop on the cropped page. The field "Postcode" is there, and can be filled in.

## FLATTEN-13: A file with a password (app and bridge, not built yet)

Scope table: `field-filled`, `lock-kept`

Use a copy of `settlement.pdf` that is protected as in step 1 of REDACT-40.

1. In the bridge, call `flatten` with no password. It is refused, and no file is written. Call it with "harbour-27".
2. In the app, open the file with the password, and flatten it.
3. The new file asks for a password too, and opens with "harbour-27". Copying text is still not allowed. No field can be
   filled in. KlarPDF said the same as in FLATTEN-03.

## FLATTEN-14: Nothing to flatten (app and bridge, not built yet)

Scope table: `flatten-summary`

1. Flatten `six-pages.pdf`. KlarPDF says that nothing in the file had to be flattened. It still writes the new file. It
   has the same 6 pages, and its bookmarks work.
2. Flatten `berth-form.pdf`, and flatten the new file again. The second time, KlarPDF says that nothing had to be
   flattened. The pages look the same.

## FLATTEN-15: The file that is open is replaced (app, not built yet)

Scope table: `clean-file`, `field-filled`, `replace-open-file`

1. Open `berth-form.pdf`. Choose File ▸ Export ▸ Flattened PDF…, and choose berth-form.pdf itself. Say that it may be
   replaced.
2. KlarPDF asks first, as in REDACT-46. It says that berth-form.pdf is replaced, that nobody can fill in the form
   afterwards, and that KlarPDF keeps no copy of it. The buttons are Flatten and Save, Flatten and Save As…, and Cancel.
   Enter would choose Flatten and Save As….
3. Choose Cancel. The file is unchanged.
4. Do it again, and choose Flatten and Save As…. The name in the window that opens is "berth-form (flattened).pdf".
   Leave it. The new file is there, and berth-form.pdf is unchanged. The window still has berth-form.pdf, and you can
   fill it in.
5. Do it once more, and choose Flatten and Save. The message comes as in FLATTEN-01. The window then shows the new file,
   so no field can be filled in. KlarPDF does not say that another program changed the file. Edit ▸ Undo is greyed out.

## FLATTEN-16: A tick reads as a tick (app and bridge, not built yet)

Scope table: `field-filled`, `signs-read-as-shown`

1. Flatten `inspection.pdf`. On page 1, the box beside "The crane may be used" still shows its tick.
2. In the app, select everything on page 1 with Ctrl+A, and copy it. In the bridge, call `extract_text` on page 1. The
   text has a "✓" for the tick, and no "3" in its place.

Today the tick reads as "3". The letters of the font that draws it, ZapfDingbats, are pictures, and its picture for "3"
is a tick.
