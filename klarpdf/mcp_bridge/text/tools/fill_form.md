# Summary

Fill AcroForm fields, keeping them editable.

# Description

Fill AcroForm fields and write the filled copy. The fields stay editable afterwards.

`values` maps field name to value. Call `get_form_fields` first: an unknown field name is an
error, not a silent no-op, so a typo cannot report success while writing nothing. A field
that appears on several pages is filled on all of them.

For a checkbox or radio button, send `true` / `false` and the widget's own on-state is
looked up for you — or send that export value (`get_form_fields` reports it as `on_state`)
if you would rather be explicit. Anything else is an **error** naming the states the widget
accepts, and nothing is written: a state the button does not have used to be resolved as
"off", so asking to tick a box with `"3"` on a form whose states are `"1"` and `"2"` cleared
it and reported success.

For a dropdown or a list, send the words of a choice, or its code. Send a list of them where
`get_form_fields` gives a list. What is not a choice is an **error**, unless the field has
`other_allowed`. A text field takes text only: send a number in quotes, as the page should show it.
A text longer than the field's `max_len` is an **error** too, and nothing is written.

Filling a field the document marks **read-only** is allowed — you may be stamping a value
into a signature line deliberately — but it comes back in `warnings`, because a reader
cannot edit or clear it afterwards.

The page set does not change, so the output keeps everything the original held: its tags,
its encryption and permissions, its links. The exception is an **XFA** (LiveCycle) form,
which stores a second copy of its values as XML: only the AcroForm side is filled, and the
result then carries `warnings` and an `xfa` block saying so. Pass that on to the user —
the page looks right, but a system that reads the XFA data will see an empty form.

# Parameters

- `path` (string, required): the PDF to fill. It is never changed.
- `values` (object, required): each field's name, as `get_form_fields` gives it, with the value to
  write. A checkbox or radio button takes `true`, `false` or its `on_state`. A dropdown or a list
  takes one of its `choices` or `codes`, and a list that allows it several, such as
  `["June", "July"]`. Any other field takes text. `null` empties any field. A field left out of
  `values` keeps its value.
- `out` (string, required): where to write the new PDF.
- `password` (string or null, default null): the password, if the file needs one to open.
- `overwrite` (boolean, default false): replace `out` if it already exists. The input is never
  replaced.

# Reply

- `out` (string): the full path of the new PDF.
- `pages` (integer): how many pages the new PDF has.
- `bytes` (integer): the size of the new PDF, in bytes.
- `source` (string): the full path of the input PDF.
- `source_unchanged` (boolean): always `true`: the input file was not changed.
- `filled` (array of strings): the names of the fields filled, in alphabetical order.
- `xfa` (object, sometimes): about the form's second copy of its values, in XFA. Only for an XFA
  form. It has:
  - `present` (boolean): always `true`: the form has XFA data.
  - `dynamic` (boolean): `true` when the form is dynamic XFA, which Acrobat draws from that data, so
    it may show the form unfilled.
  - `datasets_updated` (boolean): always `false`: only the ordinary fields were filled, not the XFA
    copy.
- `warnings` (array of strings, sometimes): what to tell the user: a read-only field was filled, or
  the XFA copy was not. Only when there is something.
