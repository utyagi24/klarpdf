# Summary

List fillable form fields.

# Description

List the fillable form fields as `fields`: `name`, `type`, the 1-based `page`, the widget
`rect`, and the current `value`. Plus a `count`.

One entry per occurrence — a field that appears on several pages is listed several times
under the same `name` and shares one value.

Each entry also carries what it takes to *fill* it. For a checkbox or radio button,
`on_state` is the value that ticks **that** widget and `states` lists every value it
accepts: these are per-widget, not a convention — one form here uses `"1"` on one box and
`"2"` on another, and `"Yes"` on neither. Radio buttons under one name are one field, listed button by
button: `fill_form` takes the `on_state` of the one to choose. For a lone checkbox it also takes
`true`/`false`.

A dropdown or a list has `choices`: the words the page shows. When the file stores a code for each
instead, `codes` has them, row by row, and `code` is the code of the answer. `fill_form` takes
either. `other_allowed` says whether a dropdown also takes an answer of your own. In a list that
takes several answers, `value` is a list too.

`read_only`, `required`, `multiline` and `max_len` describe
the field: a `read_only` field is form plumbing, not something to offer the user — real
forms carry 3-pt slivers that are indistinguishable from real fields without it.

`hidden` is `true` for a field the page does not show. The user cannot see it or its `value`, so say
that it is hidden when you mention it or fill it in.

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
  - `choices` (array of strings or null): the choices of a dropdown or a list, as the page shows
    them, or `null` for any other field.
  - `codes` (array of strings or null): the code the file stores for each of `choices`, in the same
    order, or `null` when the choices have none.
  - `other_allowed` (boolean or null): `true` when a dropdown also takes an answer that is not among
    its `choices`, or `null` for a field without choices.
  - `value` (any): the current value. Its type depends on the field. For a dropdown it is the words
    the page shows. For a list that takes several answers it is a list of them, and `[]` when it has
    no answer.
  - `code` (string or array of strings or null): the code of `value`, or `null` when the choices
    have none. It is an array when `value` is one.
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
  - `hidden` (boolean): `true` when the form hides the field, so the page does not show it on screen.
    A few forms print such a field.
