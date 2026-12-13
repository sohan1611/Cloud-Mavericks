"""Tiny dependency-free PDF writer: one A4 landscape certificate page with a QR code."""
import qrcode

W, H = 842, 595  # A4 landscape in points
INK, GOLD, GREY = "0.11 0.17 0.29", "0.78 0.62 0.24", "0.36 0.39 0.46"

# Adobe Helvetica advances in 1/1000 em, ordered by WinAnsi byte (32–255).
_HELVETICA_WIDTHS = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584, 350,
    556, 350, 222, 556, 333, 1000, 556, 556, 333, 1000, 667, 333, 1000, 350, 611, 350,
    350, 222, 222, 333, 333, 350, 556, 1000, 333, 1000, 500, 333, 944, 350, 500, 667,
    278, 333, 556, 556, 556, 556, 260, 556, 333, 737, 370, 556, 584, 333, 737, 333,
    400, 584, 333, 333, 333, 556, 537, 278, 333, 333, 365, 556, 834, 834, 834, 611,
    667, 667, 667, 667, 667, 667, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278,
    722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611,
    556, 556, 556, 556, 556, 556, 889, 500, 556, 556, 556, 556, 278, 278, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 584, 611, 556, 556, 556, 556, 500, 556, 500,
)
_HELVETICA_BOLD_WIDTHS = (
    278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
    975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
    333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
    611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584, 350,
    556, 350, 278, 556, 500, 1000, 556, 556, 333, 1000, 667, 333, 1000, 350, 611, 350,
    350, 278, 278, 500, 500, 350, 556, 1000, 333, 1000, 556, 333, 944, 350, 500, 667,
    278, 333, 556, 556, 556, 556, 280, 556, 333, 737, 370, 556, 584, 333, 737, 333,
    400, 584, 333, 333, 333, 611, 556, 278, 333, 333, 365, 556, 834, 834, 834, 611,
    722, 722, 722, 722, 722, 722, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278,
    722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611,
    556, 556, 556, 556, 556, 556, 889, 556, 556, 556, 556, 556, 278, 278, 278, 278,
    611, 611, 611, 611, 611, 611, 611, 584, 611, 611, 611, 611, 611, 556, 611, 556,
)


def _clean(s):
    return str(s).encode("cp1252", "replace").decode("cp1252")


def _esc(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _width(s, size, bold, spacing=0):
    widths = _HELVETICA_BOLD_WIDTHS if bold else _HELVETICA_WIDTHS
    fallback = 611 if bold else 556
    glyphs = s.encode("cp1252", "replace")
    units = sum(widths[code - 32] if code >= 32 else fallback for code in glyphs)
    return units * size / 1000 + spacing * max(0, len(glyphs) - 1)


def _fit(s, size, bold, max_w=700, min_size=14):
    while size > min_size and _width(s, size, bold) > max_w:
        size -= 2
    return size


def _text(s, size, y, bold=False, x=None, color=INK, spacing=0):
    s = _clean(s)
    if x is None:
        x = (W - _width(s, size, bold, spacing)) / 2
    font = "F2" if bold else "F1"
    tracking = f"{spacing} Tc " if spacing else ""
    reset = "0 Tc " if spacing else ""
    return (f"{color} rg BT /{font} {size} Tf {tracking}"
            f"{x:.1f} {y:.1f} Td ({_esc(s)}) Tj {reset}ET\n")


def _qr(url, x, y, size):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0)
    qr.add_data(url)
    qr.make(fit=True)
    m = qr.get_matrix()
    n = len(m)
    cell = size / n
    ops = [f"1 1 1 rg {x - 8:.1f} {y - 8:.1f} {size + 16:.1f} {size + 16:.1f} re f\n0 0 0 rg\n"]
    for r, row in enumerate(m):
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                ops.append(f"{x + start * cell:.2f} {y + size - (r + 1) * cell:.2f} "
                           f"{(c - start) * cell:.2f} {cell + 0.02:.2f} re\n")
            else:
                c += 1
    ops.append("f\n")
    return "".join(ops)


def build_pdf(rec, url):
    name, event = str(rec["name"]), str(rec["event"])
    name_size = _fit(name, 34, True)
    underline_width = max(340, _width(name, name_size, True) + 60)
    underline_left = (W - underline_width) / 2
    underline_right = (W + underline_width) / 2
    content = "".join([
        "0.98 0.97 0.94 rg 0 0 842 595 re f\n",
        f"{INK} RG 5 w 22 22 798 551 re S\n",
        f"{GOLD} RG 1.2 w 34 34 774 527 re S\n",
        _text("CERTIFICATE", 40, 455, bold=True, spacing=4),
        _text("THIS IS PROUDLY PRESENTED TO", 12, 425, color=GOLD, spacing=2),
        _text(name, name_size, 365, bold=True),
        f"{GOLD} RG 1 w {underline_left:.1f} 352 m {underline_right:.1f} 352 l S\n",
        _text("for taking part in", 14, 318, color=GREY),
        _text(event, _fit(event, 22, True), 284, bold=True),
        _text(f"Issued by {rec['issuer']}  \xb7  {rec['date']}", 13, 246, color=GREY),
        _text(f"Certificate ID: {rec['id']}", 10, 104, x=60, color=GREY),
        _text("Scan the QR code or open the link to check this certificate is genuine.", 10, 88, x=60),
        _text(url, 9, 72, x=60),
        _text("Digitally signed with AWS KMS (ECDSA P-256)", 9, 56, x=60, color=GOLD),
        _qr(url, 690, 56, 100),
    ]).encode("cp1252")

    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
        b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)
