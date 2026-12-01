# Summary

List fillable form fields.

# Description

List the fillable form fields as `fields`: `name`, `type`, the 1-based `page`, the widget
`rect`, any `choices`, and the current `value`. Plus a `count`.

One entry per occurrence — a field that appears on several pages is listed several times
under the same `name` and shares one value.

Each entry also carries what it takes to *fill* it. For a checkbox or radio button,
`on_state` is the value that ticks **that** widget and `states` lists every value it
accepts: these are per-widget, not a convention — one form here uses `"1"` on one box and
`"2"` on another, and `"Yes"` on neither. (`fill_form` also takes plain `true`/`false` and
resolves the on-state for you.) `read_only`, `required`, `multiline` and `max_len` describe
the field: a `read_only` field is form plumbing, not something to offer the user — real
forms carry 3-pt slivers that are indistinguishable from real fields without it.

# Parameters

- `path` (string, required): the PDF to read.
- `password` (string or null, default null): the password, if the file needs one to open.
