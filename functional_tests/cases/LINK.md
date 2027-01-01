# LINK: Bookmarks and links

The bookmarks of a document, in the **Outline** tab of the sidebar, and the links on its pages. The bridge has `get_outline`,
`set_outline` and `get_links`.

This group has four cases so far: LINK-01 and LINK-02, written for [M236](../../docs/milestones/M236.md), LINK-03, written for
[M238](../../docs/milestones/M238.md), and LINK-04, written for [M239](../../docs/milestones/M239.md). The rest is
written later.

Before you write a case about copied pages: a link or a bookmark to a page that is in the document more than once goes to the
first one. That is the rule, and not a defect ([why](../../docs/closed-follow-ups.md)).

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

## LINK-03: Links that go to a place by its name (app and bridge)

Open [`references.pdf`](../pdfs/README.md#referencespdf). Page 1 has three links, "[1]", "[2]" and "[3]". Each names the place
that it goes to, and the names hold tabs, line breaks and marks that do not show. "[1]" and "[2]" go to lines of the list on
page 2. The place that "[3]" names is not in the file.

* **In the app**, click "[2]". KlarPDF goes to page 2. Go back to page 1, and click "[3]". Nothing happens, and no message
  appears.
* **In the bridge**, call `get_links`. It lists the three links:

  | `text` | `kind` | `target_page` | `target_top` |
  | --- | --- | ---: | ---: |
  | [1] | `named` | 2 | 318 |
  | [2] | `named` | 2 | 458 |
  | [3] | `named` | null | null |

  `links_with_unresolved_target` is 1, for "[3]".

## LINK-04: A link by name goes to the right height (app and bridge, known defect #518)

A file can keep its list of named places in more than one way. `named-place.pdf`, made with this case, has the list inside
its top-level object. It has three pages. Page 1 has the link "To the tide table", which names a place about two thirds down
page 3.

1. In the app, click the link. The line "Tide table" on page 3 is at the top of the window. In the bridge, call `get_links`.
   The link's `target_page` is 3, and its `target_top` is 535.
2. Move page 3 to the second place, and save. In the bridge, call `organize_pages` with `pages` [1, 3, 2].
3. The link in the new file goes to page 2, and to the same line. In the bridge, `target_top` is still 535.

Today `target_top` is null in step 1, and the link lands at 307 in step 3.
