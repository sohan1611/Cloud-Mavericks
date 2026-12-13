"""Tiny dependency-free PDF writer: one A4 landscape certificate page with a QR code."""
import qrcode

W, H = 842, 595  # A4 landscape in points
INK, GOLD, GREY = "0.11 0.17 0.29", "0.78 0.62 0.24", "0.36 0.39 0.46"


def _clean(s):
    return str(s).encode("latin-1", "replace").decode("latin-1")


def _esc(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _width(s, size, bold):
    """Rough Helvetica width, good enough for centring."""
    w = 0.0
    for ch in s:
        if ch == " ":
            w += 0.278
        elif ch in "il.,:;'|!":
            w += 0.28
        elif ch in "mwMW":
            w += 0.86
        elif ch.isupper():
            w += 0.72 if bold else 0.667
        elif ch.isdigit():
            w += 0.556
        else:
            w += 0.58 if bold else 0.53
    return w * size


def _fit(s, size, bold, max_w=700, min_size=14):
    while size > min_size and _width(s, size, bold) > max_w:
        size -= 2
    return size


def _text(s, size, y, bold=False, x=None, color=INK):
    s = _clean(s)
    if x is None:
        x = (W - _width(s, size, bold)) / 2
    font = "F2" if bold else "F1"
    return f"{color} rg BT /{font} {size} Tf {x:.1f} {y:.1f} Td ({_esc(s)}) Tj ET\n"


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
    name, event = _clean(rec["name"]), _clean(rec["event"])
    content = "".join([
        "0.98 0.97 0.94 rg 0 0 842 595 re f\n",
        f"{INK} RG 5 w 22 22 798 551 re S\n",
        f"{GOLD} RG 1.2 w 34 34 774 527 re S\n",
        _text("CERTIFICATE", 40, 470, bold=True),
        _text("THIS IS PROUDLY PRESENTED TO", 12, 440, color=GOLD),
        _text(name, _fit(name, 34, True), 382, bold=True),
        f"{GOLD} RG 1 w 250 368 m 592 368 l S\n",
        _text("for taking part in", 14, 336, color=GREY),
        _text(event, _fit(event, 22, True), 302, bold=True),
        _text(f"Issued by {rec['issuer']}  \xb7  {rec['date']}", 13, 262, color=GREY),
        _text(f"Certificate ID: {rec['id']}", 10, 104, x=60, color=GREY),
        _text("Scan the QR code or open the link to check this certificate is genuine.", 10, 88, x=60),
        _text(url, 9, 72, x=60),
        _text("Digitally signed with AWS KMS (ECDSA P-256)", 9, 56, x=60, color=GOLD),
        _qr(url, 690, 56, 100),
    ]).encode("latin-1")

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
