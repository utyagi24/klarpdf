# SAVE: Saving and file safety

Saving a document, and what KlarPDF does so that no work and no file is lost. In the app, these are File ▸ Save, Save As… and
Revert to Saved, undo, and the warnings. In the bridge, each tool that writes makes a new file.

This group has two cases so far, written for [M237](../../docs/milestones/M237.md). The rest is written later.

Both use [`six-pages.pdf`](../pdfs/README.md#six-pagespdf), and a folder where you may not make files. Make the folder, and put
`six-pages.pdf` in it. Then take away your right to make files there:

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
