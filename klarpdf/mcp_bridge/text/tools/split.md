# Summary

Split into several PDFs by page range.

# Description

Split the document into several PDFs written into `out_dir`.

`ranges` are print-dialog page-range strings — `["1-3", "4", "5-"]` gives three files; `"5-"`
means page 5 to the end. Omit `ranges` to write one file per page. Each part keeps its text
layer, its form fields, and the bookmarks whose targets landed in it.
