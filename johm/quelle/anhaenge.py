# SPDX-License-Identifier: AGPL-3.0-or-later
"""PDF attachments of a mail, shown to staff in a new browser tab (J47). Nothing is written to disk."""
import re


def pdf_parts(msg):
    """Every PDF in the mail, also inside attached or forwarded messages, in the order they appear."""
    found = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        name = part.get_filename() or ""
        if part.get_content_type() == "application/pdf" or name.casefold().endswith(".pdf"):
            found.append(part)
    return found


def clean_name(value, number):
    """A plain file name for the browser tab: letters, digits, dot, dash, underscore, space; at most 80 characters."""
    name = str(value or "")
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("Ä", "Ae"), ("Ö", "Oe"), ("Ü", "Ue"), ("ß", "ss")):
        name = name.replace(a, b)
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" ._")[:80]
    if not name:
        name = f"Anhang {number}"
    return name if name.casefold().endswith(".pdf") else name + ".pdf"


def names(msg):
    return [clean_name(part.get_filename(), i + 1) for i, part in enumerate(pdf_parts(msg))]


def content(msg, number):
    """Name and bytes of the PDF with this number. Only a real PDF is handed out."""
    parts = pdf_parts(msg)
    if type(number) is not int or not 0 <= number < len(parts):
        raise ValueError("Anhang nicht gefunden. Bitte die Mail neu öffnen.")
    data = parts[number].get_payload(decode=True) or b""
    if not data.lstrip()[:5] == b"%PDF-":
        raise ValueError("Der Anhang ist kein lesbares PDF. Bitte in Mailcow öffnen.")
    return clean_name(parts[number].get_filename(), number + 1), data
