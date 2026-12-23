"""Minimal valid text-PDF fixtures, without adding a PDF-writing runtime dependency."""
def text_pdf(pages):
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    font_id = 3 + 2 * len(pages)
    page_ids = []
    for lines in pages:
        page_id, stream_id = len(objects) + 1, len(objects) + 2
        page_ids.append(page_id)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {stream_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>".encode())
        content = b"BT /F1 12 Tf 50 740 Td "
        for index, line in enumerate(lines):
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            content += ("0 -16 Td " if index else "").encode() + f"({escaped}) Tj ".encode()
        content += b"ET"
        objects.append(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream")
    objects[1] = f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{number} 0 R' for number in page_ids)}] >>".encode()
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    output, offsets = bytearray(b"%PDF-1.4\n"), [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(output)); output.extend(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        output.extend(f"{offset:010} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(output)


def table_pdf(pages, widths, *, row_height=16, left=40, top=740):
    """Ruled tables as word processors export them: cells hold one or more wrapped lines.

    Each page is (heading lines, rows); a row is a list of cells and a cell a list of lines.
    """
    streams = []
    edges = [left]
    for width in widths:
        edges.append(edges[-1] + width)
    for heading, rows in pages:
        y, content = top, ""
        write = lambda x, y, text: f"BT /F1 9 Tf {x} {y} Td ({text.replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) Tj ET\n"
        for line in heading:
            content += write(left, y, line); y -= row_height
        content += f"{left} {y + 11} m {edges[-1]} {y + 11} l S\n"
        for row in rows:
            height = row_height * max(len(cell) for cell in row)
            for x, cell in zip(edges, row):
                for index, line in enumerate(cell):
                    content += write(x + 3, y - index * row_height, line)
            content += "".join(f"{x} {y + 11} m {x} {y + 11 - height} l S\n" for x in edges)
            y -= height
            content += f"{left} {y + 11} m {edges[-1]} {y + 11} l S\n"
        streams.append(content.encode())
    template = text_pdf([[] for _ in pages])
    # Reuse the text fixture's document structure with drawn page content.
    import re
    parts = iter(streams)
    body = re.sub(rb"<< /Length \d+ >>\nstream\n.*?\nendstream", lambda _: (lambda s: b"<< /Length %d >>\nstream\n%s\nendstream" % (len(s), s))(next(parts)), template, flags=re.S)
    offsets = [match.start() for match in re.finditer(rb"(?m)^\d+ 0 obj$", body)]
    start = body.index(b"xref\n0 ")
    table = b"xref\n0 %d\n0000000000 65535 f \n" % (len(offsets) + 1) + b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return body[:start] + table + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(offsets) + 1, start)
