# Summary

Write a copy without the named pages.

# Description

Write a copy of the document with `pages` (1-based) removed.

Bookmarks pointing at a deleted page are dropped and the survivors re-point at their new
positions, so the outline stays correct rather than dangling. Refuses to delete every page.
