"""The question before KlarPDF opens a link that the reader clicked in a document (M236, #505).

A document can show one address and go to another, and a click can be an accident. So the reader sees the address first,
and chooses.

The address is shown as the browser gets it, which is not always how the document has it. "paypal.com" can be written
with a Russian "a", which looks the same. The browser gets "xn--pypal-4ve.com" for that, and the reader sees that too.

The menu of a right-click shows the address too, in one line, and its Open Link does not ask.
"""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QFontMetrics, QTextOption
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextEdit, QVBoxLayout, QWidget

from ui.redact_parts import wrapped_text

_WIDTH = 520
#: The most that the box for the address takes. A longer address, of about 1,000 letters, scrolls.
_HIGHEST = 220
_AS_THE_BROWSER_GETS_IT = QUrl.ComponentFormattingOption.FullyEncoded


class LinkQuestion(QDialog):
    """Where a link goes, and whether to open it."""

    def __init__(self, parent: QWidget | None, uri: str) -> None:
        super().__init__(parent)
        url = QUrl(uri)
        buttons = QDialogButtonBox()
        if url.isValid():
            self.setWindowTitle("Open this link?")
            says = ("This link starts an email. Open it in your email program?" if url.scheme() == "mailto"
                    else "This link goes to a web page. Open it in your browser?")
            buttons.addButton("Open Link", QDialogButtonBox.ButtonRole.AcceptRole).setAutoDefault(False)
            for_enter = buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        else:
            self.setWindowTitle("This link does not work")
            says = "KlarPDF cannot open this link, because there is a mistake in its address."
            for_enter = buttons.addButton(QDialogButtonBox.StandardButton.Close)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        said = wrapped_text(bold=True)
        said.setText(says)
        column = QVBoxLayout(self)
        margins = column.contentsMargins()
        address = url.toString(_AS_THE_BROWSER_GETS_IT) if url.isValid() else uri
        column.addWidget(said)
        column.addWidget(_box_with(address, _WIDTH - margins.left() - margins.right()))
        column.addStretch()
        column.addWidget(buttons)
        for_enter.setDefault(True)   # Qt forgets this for a button in no window yet
        for_enter.setFocus()
        self.setMinimumSize(_WIDTH, column.totalHeightForWidth(_WIDTH))
        self.resize(self.minimumSize())


def _box_with(address: str, width: int) -> QTextEdit:
    """A box as high as the address needs. The reader can select the address and copy it."""
    box = QTextEdit()
    box.setPlainText(address)   # an address can hold what looks like HTML
    box.setAccessibleName("The address of the link")
    box.setReadOnly(True)
    box.setTabChangesFocus(True)
    box.setWordWrapMode(QTextOption.WrapMode.WrapAnywhere)   # an address has no spaces
    frame = 2 * box.frameWidth()
    box.document().setTextWidth(width - frame)
    needs = ceil(box.document().size().height())
    if needs <= _HIGHEST:
        box.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    box.setFixedHeight(min(needs, _HIGHEST) + frame)
    return box


def may_open(parent: QWidget, uri: str) -> bool:
    """Show the reader where a link goes. True if they want to open it."""
    question = LinkQuestion(parent, uri)
    opens = question.exec() == QDialog.DialogCode.Accepted
    question.deleteLater()   # or the document's window keeps one for each click
    return opens


def in_one_line(uri: str, letters: QFontMetrics) -> str:
    """Where a link goes, for a menu. An address that is too long is cut, but never the end of the website's name: in
    "https://bank.example.evil.example/login", that is the part that says whose website it is."""
    url = QUrl(uri)
    if not url.isValid():
        return letters.elidedText(uri, Qt.TextElideMode.ElideRight, _WIDTH)
    address = url.toString(_AS_THE_BROWSER_GETS_IT)
    if letters.horizontalAdvance(address) <= _WIDTH:
        return address
    # What stands before an "@" is a name to sign in with. It can be long, and look like a website.
    address = url.toString(_AS_THE_BROWSER_GETS_IT | QUrl.UrlFormattingOption.RemoveUserInfo)
    website = url.host(_AS_THE_BROWSER_GETS_IT)
    if letters.horizontalAdvance(f"{url.scheme()}://{website}…") > _WIDTH:
        return letters.elidedText(website, Qt.TextElideMode.ElideLeft, _WIDTH)
    return letters.elidedText(address, Qt.TextElideMode.ElideRight, _WIDTH)
