import importlib.util
import unittest
from pipeline.evidence import document, parse


@unittest.skipUnless(importlib.util.find_spec("bs4"), "requires BeautifulSoup")
class HtmlTest(unittest.TestCase):
    def test_table(self):
        body = b"<main><table><tr><td>Annual fee</td><td>INR 200</td></tr></table></main>"
        self.assertEqual(parse(document(body))[0]["annual_fee"],200)


@unittest.skipUnless(importlib.util.find_spec("pdfplumber"), "requires pdfplumber")
class PdfTest(unittest.TestCase):
    def test_pdf_text(self):
        stream = b"BT /F1 12 Tf 20 100 Td (Annual fee: INR 200) Tj ET"
        objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
                   b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                   b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 250 150] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
                   b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
                   b"<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"\nendstream"]
        buf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for i,obj in enumerate(objects,1):
            offsets.append(len(buf))
            buf.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
        xref = len(buf)
        buf.extend(b"xref\n0 6\n0000000000 65535 f \n")
        for offset in offsets[1:]:
            buf.extend(f"{offset:010d} 00000 n \n".encode())
        buf.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
        self.assertEqual(parse(document(bytes(buf), pdf=True))[0]["annual_fee"],200)
