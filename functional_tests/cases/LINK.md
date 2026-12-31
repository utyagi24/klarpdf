# LINK: Bookmarks and links

The bookmarks of a document, in the **Outline** tab of the sidebar, and the links on its pages. The bridge has `get_outline`,
`set_outline` and `get_links`.

This group has one case so far, written for [M236](../../docs/milestones/M236.md). The rest is written later.

The case uses [`offer.pdf`](../pdfs/README.md#offerpdf). Page 1 has links under "Contents", which go to other pages of the
document, and links under "More". Of these, "Our website" goes to a web page, and "Write to us" to an email address. Both
addresses are made up, so the browser finds no page there.

## LINK-01: KlarPDF asks before it opens a web link (app)

Open `offer.pdf`.

1. Click "Our website". The browser does not open yet. A window, "Open this link?", says that the link goes to a web page,
   and shows its whole address: "https://ashdown.example/offers?customer=meridian&key=7f3a-9920". Its buttons are Open Link
   and Cancel, and Enter chooses Cancel.
2. Choose Cancel. The browser does not open. The page has not moved, no text is selected, and Edit ▸ Undo is greyed out.
3. Click "Our website" again, and choose Open Link. The browser opens that address, once.
4. Right-click "Our website", and choose Open Link in the menu. The same window opens. Choose Cancel, and the browser does
   not open. Do it again and choose Open Link, and the browser opens the address.
5. Click "Write to us". The window says that the link starts an email, and shows "mailto:offers@ashdown.example". Choose Open
   Link. The email program opens, with a new email to that address.
6. Click "The papers" under "Contents". KlarPDF goes to page 3 and asks nothing, because this link stays in the document.
