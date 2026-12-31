# LINK: Bookmarks and links

The bookmarks of a document, in the **Outline** tab of the sidebar, and the links on its pages. The bridge has `get_outline`,
`set_outline` and `get_links`.

This group has two cases so far, written for [M236](../../docs/milestones/M236.md). The rest is written later.

LINK-01 uses [`offer.pdf`](../pdfs/README.md#offerpdf). Page 1 has links under "Contents", which go to other pages of the
document, and links under "More". Of these, "Our website" goes to a web page, and "Write to us" to an email address. Both
addresses are made up, so the browser finds no page there. LINK-02 uses [`odd-link.pdf`](../pdfs/README.md#odd-linkpdf).

## LINK-01: KlarPDF asks before it opens a web link (app)

Open `offer.pdf`.

1. Click "Our website". The browser does not open yet. A window, "Open this link?", says that the link goes to a web page,
   and shows its whole address: "https://ashdown.example/offers?customer=meridian&key=7f3a-9920". Its buttons are Open Link
   and Cancel, and Enter chooses Cancel.
2. Choose Cancel. The browser does not open. The page has not moved, no text is selected, and Edit ▸ Undo is greyed out.
3. Click "Our website" again, and choose Open Link. The browser opens that address, once.
4. Right-click "Our website". The menu's first line is the same address, in grey. Choose Open Link. The browser opens the
   address at once, with no question.
5. Click "Write to us". The window says that the link starts an email, and shows "mailto:offers@ashdown.example". Choose Open
   Link. The email program opens, with a new email to that address.
6. Click "The papers" under "Contents". KlarPDF goes to page 3 and asks nothing, because this link stays in the document.

## LINK-02: The tip of a link shows its address as it is (app)

Open `odd-link.pdf`, and rest the mouse on "Search for a quay". A small tip shows the address, letter for letter, in ordinary
letters: `https://ashdown.example/search?for=<b>quay</b>&amp;page=2`. It must not leave out `<b>` and `</b>`, and must not show
"quay" in bold.
