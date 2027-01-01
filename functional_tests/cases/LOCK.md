# LOCK: Passwords and properties

Opening a file that needs a password, setting passwords and limits, and the properties of a document. In the app, these are in
the File menu. In the bridge, each tool takes a password, and keeps the limits of the file.

This group has four cases so far, written for [M240](../../docs/milestones/M240.md). The rest is written later. REDACT-40,
SANITIZE-17 and FLATTEN have cases of their own about files with a password.

All use copies of [`six-pages.pdf`](../pdfs/README.md#six-pagespdf). For two of them, tide.pdf and quay.pdf, choose File ▸
Password Protection… and set a password to open the file: "tide-31" and "quay-58".

## LOCK-01: The password to open a file locks nothing (app)

1. Open `six-pages.pdf`. Double-click tide.pdf in File Explorer. KlarPDF asks for its password. Do not answer yet.
2. In `six-pages.pdf`, turn a page, and choose File ▸ Properties… and then Cancel. All of that works.
3. Double-click tide.pdf again. There is still only one window that asks for its password, and it comes to the front.
4. Double-click quay.pdf. KlarPDF asks for its password too. Type "tide-31", and click OK. It says that the password is not
   right, and asks again.
5. Type "tide-31" for tide.pdf. It opens at once, while KlarPDF still asks about quay.pdf.
6. Choose Cancel for quay.pdf. Nothing opens. The first file under File ▸ Open Recent is tide.pdf, and not quay.pdf.
7. Close both documents, and discard the turn. KlarPDF ends.
8. Start KlarPDF with a double-click on tide.pdf. Only the window for the password is there. Double-click `six-pages.pdf`. It
   opens. Choose Cancel for tide.pdf. `six-pages.pdf` stays open.
9. Double-click tide.pdf again, and close `six-pages.pdf`. KlarPDF still asks for the password. Choose Cancel. KlarPDF ends.
10. Double-click tide.pdf once more, and choose Cancel. KlarPDF ends.

## LOCK-02: Pages from a file with a password (app)

Here the password is for something that you do in a document. So it locks that document, and no other.

1. Open A.pdf and B.pdf, two copies of `six-pages.pdf`. In A.pdf, click page 2 in the Pages tab, choose Edit ▸ Insert Pages from
   File…, and choose tide.pdf. KlarPDF asks for its password. Do not answer yet.
2. Delete page 1 of B.pdf. That works. A.pdf cannot be used.
3. Type "tide-31". A.pdf has 12 pages now. The six new ones come after page 2. A message says that they will be saved without a
   password.
4. Drag quay.pdf from File Explorer onto the Pages tab of A.pdf. KlarPDF asks for its password. Choose Cancel. A.pdf still has
   12 pages.
5. Open tide.pdf, and type its password. Drag its page 1 onto the Pages tab of B.pdf, and close tide.pdf. Drag tide.pdf from File
   Explorer onto the same place. Its six pages are added. KlarPDF does not ask for the password, because B.pdf has a page of
   this file already.
6. In File Explorer, copy quay.pdf over tide.pdf. Drag tide.pdf onto the same place again. It is another file now, so KlarPDF
   asks. Type "quay-58". Six more pages are added.

## LOCK-03: Another file takes the place of one that is open (app)

Another program, or you in File Explorer, can put any file where the open one was.

1. Open tide.pdf, and turn page 1. In File Explorer, copy quay.pdf over tide.pdf. Go back to KlarPDF. It says that the file has
   changed on the disk. Choose Reload. It asks for a password. Choose Cancel. Your document is as it was, with the turn, and
   KlarPDF does not ask about the file again.
2. Choose File ▸ Revert to Saved, and then Discard. KlarPDF asks for the password again. Type "quay-58". The turn is gone, and
   there is nothing to save.
3. Turn page 1 again. Copy a text file over tide.pdf, go back to KlarPDF, and choose Reload. KlarPDF says that the file cannot
   be opened, and that it keeps your version. All pages are still there, with the turn.

## LOCK-04: KlarPDF starts without a file, or with one that cannot be opened (app)

1. Start KlarPDF from the Start menu. It asks which file to open. Do not answer yet. Double-click `six-pages.pdf` in File
   Explorer. It opens, and you can turn a page.
2. Close it, and discard the turn. The window that asks for a file is still there. Choose Cancel. KlarPDF ends.
3. Start it from the Start menu again, and choose `six-pages.pdf`. It opens. Close it. KlarPDF ends.
4. Rename a text file to notes.pdf, and start KlarPDF with a double-click on it. KlarPDF says that it cannot be opened. Click OK.
   KlarPDF ends.
