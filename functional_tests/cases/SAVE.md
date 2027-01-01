# SAVE: Saving and file safety

Saving a document, and what KlarPDF does so that no work and no file is lost. In the app, these are File ▸ Save, Save As… and
Revert to Saved, undo, and the warnings. In the bridge, each tool that writes makes a new file.

This group has nine cases so far. SAVE-01 and SAVE-02 were written for [M237](../../docs/milestones/M237.md), SAVE-03 to
SAVE-08 for [M240](../../docs/milestones/M240.md), and SAVE-09 for [M241](../../docs/milestones/M241.md). The rest is written
later.

All use [`six-pages.pdf`](../pdfs/README.md#six-pagespdf). SAVE-09 also uses
[`form-fields.pdf`](../pdfs/README.md#form-fieldspdf).

SAVE-01 and SAVE-02 also use a folder where you may not make files. Make the folder, and put `six-pages.pdf` in it. Then take
away your right to make files there:

- On Linux: `chmod 555 folder`. To give it back: `chmod 755 folder`.
- On Windows: `icacls folder /deny *S-1-1-0:(WD,AD)`. To give it back: `icacls folder /remove:d *S-1-1-0`.

## SAVE-01: A folder where you may not write (app)

1. Open `six-pages.pdf` from that folder. Choose Edit ▸ Rotate Right, and save with Ctrl+S. A message says that six-pages.pdf
   was not saved, that KlarPDF is not allowed to write in the folder, and which folder it is. Click OK. The turn is still
   there and still not saved: File ▸ Revert to Saved can be chosen.
2. Choose File ▸ Save As…, and the name out.pdf in the same folder. The message says the same of out.pdf.
3. Do the same with File ▸ Export ▸ Selected Pages as PDF…, Flattened PDF… and Reduced Size PDF…. Each says the same.
4. Choose File ▸ Close. KlarPDF asks whether to save the changes. Click Save. The message comes again, and the window stays
   open with the turn in it.
5. The folder still has six-pages.pdf only, and that file is as it was.
6. Choose File ▸ Save As…, and a name in another folder. The new file has the turn.

No step may take longer than a few seconds.

## SAVE-02: An agent writes to a folder where it may not (bridge)

Call `rotate` with `six-pages.pdf`, `degrees` 90, and `out` as out.pdf in that folder. The bridge refuses within a few seconds.
It says that it is not allowed to write in the folder, and which folder it is. The folder still has six-pages.pdf only, and
that file is as it was.

## SAVE-03: Save As in one document, while you use others (app)

Make four copies of `six-pages.pdf`: A.pdf, B.pdf, C.pdf and D.pdf. Open C.pdf once and close it, so that it is under File ▸
Open Recent.

1. Open A.pdf and B.pdf. In A.pdf, choose Edit ▸ Rotate Right, and then File ▸ Save As…. Leave the window that asks for the
   name open until step 6.
2. In B.pdf, choose File ▸ Open Recent ▸ C.pdf. C.pdf opens. Turn a page in it.
3. Double-click D.pdf in File Explorer. It opens. Turn a page in it.
4. In B.pdf, choose Edit ▸ Rotate Left, and save with Ctrl+S. The file on the disk has the turn.
5. Try to use A.pdf: click Rotate Left in its toolbar, and the cross that closes its window. Nothing happens. Then choose
   A.pdf under File ▸ Open Recent in B.pdf. A.pdf comes to the front, and the window that asks for the name lies over it.
6. Type New.pdf, and click Save. The title of the window is New.pdf now, and the new file has the turn of step 1. A.pdf on the
   disk is as it was.
7. Turn a page in New.pdf. It can be used again.

## SAVE-04: Two documents ask at the same time (app)

Open A.pdf and B.pdf, two copies of `six-pages.pdf`. Delete page 2 of A.pdf, and page 5 of B.pdf.

1. In A.pdf, choose File ▸ Save As…. In B.pdf, do the same. Both windows that ask for a name are open.
2. Answer the one of A.pdf first, with A2.pdf. The file is there at once, while B.pdf still asks. It has no page 2.
3. In A2.pdf, turn page 1 and save with Ctrl+S. The file has the turn.
4. Answer the one of B.pdf, with B2.pdf. The file has no page 5, and no page is turned.
5. Do steps 1 to 4 once more with new names, and answer the one of B.pdf first.

## SAVE-05: Every window that asks or tells you something locks only its own document (app)

Open A.pdf and B.pdf, two copies of `six-pages.pdf`. Open each window in the table from A.pdf. While it is open, turn page 1 of
B.pdf and take that back with Edit ▸ Undo. Both work. A.pdf cannot be used. Then close the window with the button in the table.
A.pdf can be used again, and B.pdf is as it was.

| Title of the window | How to open it in A.pdf | Close it with |
| --- | --- | --- |
| Open PDF | File ▸ Open… | Cancel |
| Can't open document | File ▸ Open…, and a text file that you have renamed to notes.pdf | OK |
| Insert Pages from PDF | Edit ▸ Insert Pages from File… | Cancel |
| Document Properties | File ▸ Properties… | Cancel |
| Password Protection | File ▸ Password Protection… | Cancel |
| Go to Page | View ▸ Go to Page… | Cancel |
| Add Stamp or Watermark | Tools ▸ Stamp / Watermark… | Cancel |
| Mark colour | The colour button in that window. It locks that window too | Cancel |
| Place Signature or Image | Tools ▸ Signature / Image… | Cancel |
| Choose a signature or image | Choose Image… in that window. It locks that window too | Cancel |
| Ink colour | Other… in that window. It locks that window too | Cancel |
| Add Form Field | Tools ▸ Add Form Field ▸ Text Field… | Cancel |
| Border colour | Tools ▸ Rectangle, and then Custom Border… under the colours in the toolbar | Cancel |
| Text colour | Tools ▸ Add Text Box, a click on page 1, a few letters, and the button for the text's colour | Cancel. The letters are still there, and you can type on |
| Crop pages | Tools ▸ Crop Pages, and a drag over a part of page 1 | Cancel |
| Revert to saved | A turn, and then File ▸ Revert to Saved | Cancel |
| Unsaved changes | A turn, and then File ▸ Close | Cancel |
| Bake stamps into the pages? | A stamp, and then Ctrl+S | Cancel |
| Apply redactions? | A mark for redaction, and then Ctrl+S | Cancel |
| Apply the redaction marks first | A mark for redaction, and then File ▸ Print… | Cancel |
| Reduce File Size | File ▸ Export ▸ Reduced Size PDF… | Cancel |
| The name for an export | Each of the five items under File ▸ Export. Two of them open another window or panel first | Cancel |
| Export Image | File ▸ Export ▸ Image…, and a name | Cancel |
| File flattened | File ▸ Export ▸ Flattened PDF…, and a name | Close |
| About KlarPDF | Help ▸ About KlarPDF | Close |
| Open-Source Licenses | Help ▸ Open-Source Licenses | Close |

LINK-01 has the question about a web link, EXPORT-06 has Print, and LOCK-01 has the password to open a file.

## SAVE-06: Close one document while another one asks (app)

Open A.pdf and B.pdf, two copies of `six-pages.pdf`. Turn page 1 of both.

1. In A.pdf, choose File ▸ Close. KlarPDF asks whether to save the changes. Do not answer yet.
2. In B.pdf, choose File ▸ Close. It asks the same about B.pdf. Choose Discard. B.pdf closes, and the file is as it was. A.pdf
   still asks.
3. Choose Cancel in A.pdf. It stays open, and the turn is still there and not saved.
4. Choose File ▸ Close again, and then Save. The file has the turn, and the window closes. KlarPDF ends, because no document is
   open any more.

## SAVE-07: The file changes while its document asks something (app)

Open A.pdf and B.pdf, two copies of `six-pages.pdf`.

1. In A.pdf, choose File ▸ Properties…. Type "Harbour survey" as the title. Leave the window open.
2. Replace A.pdf on the disk with another PDF, such as `settlement.pdf`. Nothing new opens over A.pdf. Work in B.pdf, and come
   back to A.pdf. Still nothing new opens.
3. Click OK in Properties. Now KlarPDF says that A.pdf was changed by another program, and that loading it again discards your
   changes. Choose Keep My Version. The title is still "Harbour survey".

## SAVE-08: The name of a file that is open in another window (app)

Open A.pdf and B.pdf, two copies of `six-pages.pdf`. Delete page 1 of A.pdf. Turn page 1 of B.pdf. Save neither.

1. In A.pdf, choose File ▸ Save As…. Choose B.pdf, and say that it may be replaced. KlarPDF says that B.pdf is open in another
   window, and that nothing was saved. Click OK. Both files on the disk are as they were. Both documents still have their
   changes, not saved.
2. In A.pdf, choose File ▸ Export ▸ Flattened PDF…, and choose B.pdf again. An export may replace it. A.pdf keeps its name and its
   change, not saved. Go to B.pdf. KlarPDF says that it has replaced B.pdf with the file that you exported, and not that another
   program did. It asks whether to load it again. Choose Keep My Version. The turn is still there, and not saved.
3. Close B.pdf, and choose Discard. Do step 1 once more. Now the file is saved, and B.pdf has five pages.

Until M240, KlarPDF had two windows for B.pdf after step 1. When the second one was saved, the changes from A.pdf were gone.

## SAVE-09: Save, export or close while you are still typing (app)

What is on the screen is in the file, also when you have not clicked anywhere since you typed. So do not click after you type,
in any step below. Use the keys for File ▸ Save, as opening a menu is a click.

1. Open `six-pages.pdf`. Choose Tools ▸ Add Text Box, click page 1, and type "Seen by Ms Abara". Leave the pointer on the bar with
   the font and the colours, over the box. Press Ctrl+S. The file has the text box, and the title shows no unsaved change.
2. Double-click the text box, and type "Read by Mr Okoro" in its place. Press Ctrl+S. The file has the new text only.
3. Highlight "Page 2" on page 2. Right-click it, choose Add Note…, and type "Ask the harbour office". Press Ctrl+S. The file has the
   note. Open the note again, and press Ctrl+S without typing. The note stays open.
4. Type one more text box on page 1, with other words each time, and then choose each of these: File ▸ Save As…, and under File ▸
   Export Selected Pages as PDF…, Flattened PDF…, Reduced Size PDF…, Sanitized PDF… and Image…. Each new file has the words, and
   the picture shows them. For Image…, click page 2 in the Pages tab, Ctrl+click page 3, and type on page 3. There is a picture of
   each of the two pages.
5. Type "Closing remark" in one more text box, and close the window. KlarPDF asks whether to save the changes. Choose Cancel. The
   text box is on the page. Close the window again, and choose Save. The file has it.
6. Open `form-fields.pdf`. Click the field "client", type "Abara", and close the window. KlarPDF asks here too. Choose Save. The file
   has the answer.
7. Open `six-pages.pdf` again, and type a text box. Replace the file on the disk with another PDF while you type. KlarPDF says that
   another program changed it, and that loading it again discards your changes. Choose Keep My Version. The text box is still there.
8. Open another copy of `six-pages.pdf`. Go to page 6, choose Edit ▸ Insert Blank Page, and type a text box on the new page. Choose
   File ▸ Revert to Saved, and Discard. The page is gone, and the text box too.

Until M241, a text box was in none of these files. A note was not in a file saved with Ctrl+S. When the window was closed, KlarPDF did
not ask, and the text was lost, also an answer in a form. Step 8 ended in an error.
