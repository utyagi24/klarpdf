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

# Reply

- `count` (integer): how many entries `fields` holds.
- `fields` (array of objects): one entry for each place a field appears. A field on several pages is
  listed once for each, under the same `name`, and they share one value. Each one has:
  - `name` (string): the field's name, as `fill_form` takes it.
  - `type` (string): the kind of field, such as `Text`, `CheckBox`, `RadioButton`, `ComboBox` or
    `ListBox`.
  - `page` (integer): the page the field's box is on, numbered from 1.
  - `rect` (array of numbers): the field's box, `[x0, y0, x1, y1]` in page points.
  - `choices` (array of strings or null): the options of a list or combo box, or `null`.
  - `value` (any): the current value. Its type depends on the field.
  - `on_state` (string or null): for a checkbox or radio button, the value that ticks this box, or
    `null`.
  - `states` (array of strings or null): for a checkbox or radio button, every value it accepts, or
    `null`.
  - `read_only` (boolean): `true` when the form marks the field read-only. Such a field is part of
    how the form works, not one to offer the user.
  - `required` (boolean): `true` when the form marks the field required.
  - `multiline` (boolean): `true` for a text field that takes several lines.
  - `max_len` (integer or null): the most characters a text field takes, or `null` when there is no
    limit.
