"""Check an invoice from the native Woo PDF renderer.

Run with the Cart API test environment (pypdf installed):
    python tests/verify_invoice_currency_pdf.py invoice.pdf

Text extraction alone cannot catch a missing glyph: the broken PDF still maps
its box to U+20A6. Require the bundled currency font on every naira symbol.
"""
import sys

from pypdf import PdfReader


def verify(filename: str) -> int:
    symbols = []

    def visit(text, cm, tm, font, size):
        if "₦" in text:
            family = str((font or {}).get("/BaseFont", ""))
            assert "currencies" in family.lower(), f"Naira uses {family}; expected the bundled Currencies font"
            symbols.extend("₦" for _ in range(text.count("₦")))

    for page in PdfReader(filename).pages:
        page.extract_text(visitor_text=visit)
    assert symbols, "Invoice has no naira amounts to verify"
    return len(symbols)


if __name__ == "__main__":
    print(f"Verified {verify(sys.argv[1])} naira symbols in the currency font")
