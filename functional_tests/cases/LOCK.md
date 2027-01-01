# LOCK: Passwords and properties

Opening a file that needs a password, setting passwords and limits, and the properties of a document. In the app, these are in
the File menu. In the bridge, each tool takes a password, and keeps the limits of the file.

This group has two cases so far, written for [M240](../../docs/milestones/M240.md). The rest is written later. REDACT-40,
SANITIZE-17 and FLATTEN have cases of their own about files with a password.

Both use copies of [`six-pages.pdf`](../pdfs/README.md#six-pagespdf). For two of them, tide.pdf and quay.pdf, choose File ▸
Password Protection… and set a password to open the file: "tide-31" and "quay-58".

## LOCK-01: The password to open a file locks nothing (app, not built yet)

1. Open `six-pages.pdf`. Double-click tide.pdf in File Explorer. KlarPDF asks for its password. Do not answer yet.
2. In `six-pages.pdf`, turn a page, and choose File ▸ Properties… and then Cancel. All of that works.
3. Double-click tide.pdf again. There is still only one window that asks for its password, and it comes to the front.
4. Double-click quay.pdf. KlarPDF asks for its password too. Type "tide-31", and click OK. It says that the password is not
   right, and asks again.
5. Type "tide-31" for tide.pdf. It opens at once, while KlarPDF still asks about quay.pdf.
6. Choose Cancel for quay.pdf. Nothing opens, and quay.pdf is not under File ▸ Open Recent.
7. Close both documents. KlarPDF ends.
8. Start KlarPDF with a double-click on tide.pdf. Only the window for the password is there. Double-click `six-pages.pdf`. It
   opens. Choose Cancel for tide.pdf. `six-pages.pdf` stays open.
9. Close it, double-click tide.pdf once more, and choose Cancel. KlarPDF ends.

## LOCK-02: Pages from a file with a password (app, not built yet)

Here the password is for something that you do in a document. So it locks that document, and no other.

1. Open A.pdf and B.pdf, two copies of `six-pages.pdf`. In A.pdf, click page 2 in the Pages tab, choose Edit ▸ Insert Pages from
   File…, and choose tide.pdf. KlarPDF asks for its password. Do not answer yet.
2. Delete page 1 of B.pdf. That works. A.pdf cannot be used.
3. Type "tide-31". A.pdf has 12 pages now. The six new ones come after page 2. A message says that they will be saved without a
   password.
4. Drag quay.pdf from File Explorer onto the Pages tab of A.pdf. KlarPDF asks for its password. Choose Cancel. A.pdf still has
   12 pages.
