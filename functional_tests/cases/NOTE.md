# NOTE: Notes and the Annotations list

Sticky notes, and the **Annotations** tab of the sidebar. A sticky note stands on its own on the page: the
page shows a small icon, and the note's text is not on the page until someone opens it. Notes on a
highlight, an underline or a strikeout are in the group HUS.

KlarPDF cannot add or change a sticky note yet. The ones it shows were added in another program.

NOTE-01 uses [`annotations.pdf`](../pdfs/README.md#annotationspdf). At the top of its page is the icon of
a sticky note, beside the words "A sticky note". The note is Priya's, and Sam has replied to it. A reply
is stored as another note in the same place, so both are under the one icon. NOTE-02 uses
[`odd-link.pdf`](../pdfs/README.md#odd-linkpdf).

## NOTE-01: Open and close a sticky note (app)

Open `annotations.pdf`. Click the icon of the sticky note.

You should see the note open just below the icon, in grey, with both texts and who wrote each:

> Priya: Ask Priya about the NOTEWORD figure.
>
> Sam: The REPLYWORD figure is right.

Type a word. The note does not change, as it can only be read.

Close it in each of these ways, and click the icon to open it again after each:

1. Click the icon again.
2. Click an empty place on the page.
3. Press Esc.

Close it once more, then double-click the icon. The note opens and stays open. No message appears.

Choose Tools ▸ Grab, and click the icon twice. The note closes, then opens again. Do the same with Tools ▸
Objects.

Edit ▸ Undo is greyed out, because opening a note changes nothing in the file.

## NOTE-02: Words that look like the code of a web page show as they are (app)

In a web page, `<b>` and `<i>` make the words after them bold and slanted. In a note, they are only letters, and KlarPDF must
not leave them out.

Open `odd-link.pdf`. Highlight its title, "A link with an odd address". Right-click the highlight, and choose Add Note…. Type
`Use <b> here, not <i>.`, and click an empty place on the page. The note then shows letter for letter in each of these places:

1. Rest the mouse on the small icon beside the highlight, at the right edge of the page. The tip shows the note.
2. Open the **Annotations** tab of the sidebar, and rest the mouse on its row. The tip shows the note.
3. Choose Tools ▸ Find and Redact…, and search for "here". The note is listed under "Stays in the file". Rest the mouse on
   its row. The tip shows the note.

Choose File ▸ Properties…. Beside "Creator", the program that made the file, it says `Offer <b>maker</b> 2`.

## NOTE-03: The replies stay with their note when its page is moved (app and bridge)

At the top of `annotations.pdf` is Priya's note, and Sam has replied to it.

1. Put a page of [`six-pages.pdf`](../pdfs/README.md#six-pagespdf) in front of it. In the app, open both, and drag "Page 1"
   of `six-pages.pdf` above the page of `annotations.pdf` in its Pages tab. Save, close the window, and open the file again.
   In the bridge, call `merge` with `six-pages.pdf` and `annotations.pdf`.
2. Go to the page with the note, and click its icon. The note opens with both texts: "Priya: Ask Priya about the NOTEWORD
   figure." and "Sam: The REPLYWORD figure is right." In the bridge, `get_annotations` lists both.
3. Copy that page. In the app, choose Edit ▸ Duplicate Pages, save, and open the file again. In the bridge, call
   `organize_pages` with the page twice in `pages`. Each of the two pages has the note and its reply.
4. Delete the first of the two pages, and save. The other still has the note and its reply.

In every new file, Sam's text is stored as a reply to Priya's note on the same page. The test uses pypdf to see that.

## NOTE-04: A reply to your own highlight stays with it (app and bridge)

Somebody can answer a highlight that you made in KlarPDF. KlarPDF draws its own marks again at most saves, and the answer must
not get lost.

1. Highlight "Page 1" on page 1 of `six-pages.pdf`, and save. In the bridge, call `annotate`.
2. In another program, somebody replies to the highlight: "Agreed.". The test does this with pypdf.
3. Turn page 3. In the app, open the file again, click page 3 in the Pages tab, choose Edit ▸ Rotate Right, and save. In the
   bridge, call `rotate`. The file still has the reply, and it still answers the highlight on page 1.
4. Move page 1 to the end. In the app, drag it below page 6 in the Pages tab, and save. In the bridge, call `organize_pages`.
   The reply is on the last page, with the highlight.
5. Delete the highlight. In the app, right-click it, and click the dot with a line through it beside the colours of
   "Highlight". The icon of the reply goes with it. Edit ▸ Undo brings both back, and Edit ▸ Redo takes both away again. Save.
   In the bridge, call `edit_annotations`. Its `deleted` has the highlight and the reply. Neither is in the new file.

## NOTE-05: Move and delete a note together with its replies (app)

The icon at the top of `annotations.pdf` stands for Priya's note and for Sam's reply to it.

1. Drag the icon to the right, by about 2 inches. It is in the new place, and nothing is left in the old one. Click it. The
   note opens with both texts.
2. Choose Edit ▸ Undo, once. The icon is back in its old place, and opens both texts. Choose Edit ▸ Redo.
3. Save, close the window, and open the file again. The icon is where you let it go, and opens both texts. In the file, both
   notes have moved by the same distance, and Sam's is still a reply to Priya's.
4. Right-click the icon, and choose Copy Comment Text. Both texts are copied, as the open note shows them.
5. Right-click the icon, and choose Delete Text by Priya. The icon is gone. Edit ▸ Undo brings it back, with both texts.
   Choose Edit ▸ Redo, and save. Neither note is in the file.
