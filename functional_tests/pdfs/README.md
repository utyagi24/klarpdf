# The functional tests' PDFs

The cases in [`../cases/`](../cases/) use these files. We make them ourselves, with
[`make_pdfs.py`](make_pdfs.py), and keep them here (M212):

* **Only files we make.** A document such as a company's annual report is not ours to publish. Once
  added, it stays in the repository's history for good. A case can name a public document as an extra
  check, with its download link and its checksum.
* **Words that are easy to count.** We decide where each word is, so a person can check a result by
  eye.
* **Each file is made with the cases that need it**, by the milestone that writes them. Later cases
  use it again where it fits. Add a file to `make_pdfs.py`, run it, and describe the file below.
* **A run works on copies.** A test never changes these files.

To make them again, run `python functional_tests/pdfs/make_pdfs.py` from the repository's root. It
gives the same pages, but not the same bytes, because the file's ID and dates change. So make them
again only to change them.

## six-pages.pdf

Made for M212, for the cases in [`PAGES.md`](../cases/PAGES.md).

* Six pages. Each shows "Page 1" to "Page 6" in large letters at the top. Below that is a line about
  the page, and a line that names the file.
* Pages 1, 2, 3 and 5 are US Letter, upright: 612 by 792 points.
* Page 4 is wider than it is tall: 792 by 612 points.
* Page 6 looks upright, but the file stores it turned a quarter turn, as a scanner often does. Its
  paper is 792 by 612 points, its `/Rotate` is 90, and its text is drawn turned the other way.
* One bookmark for each page, named "Page 1" to "Page 6", each going to its page.
* No other content: no marks, no form fields, no password.
