---
name: financial-import
description: Ingestion, Docling/OCR routing, Polars normalization, and validation rules for CSV/XLSX statements and invoice PDFs.
---

# Financial Import & Validation

- **Primary Parser:** Use `docling` for PDF/XLSX/office documents and `polars` for CSV/XLSX normalization.
- **OCR Fallback:** Invoke `PaddleOCR` ONLY for scanned/image-heavy documents where text extraction yields sparse tokens.
- **Validation Rules:**
  1. Check `subtotal + tax == total` within `Decimal("0.01")`.
  2. Require valid ISO dates and explicit currency codes.
  3. Reject or flag duplicate `invoice_id` or `external_tx_id` within the same `tenant_id`.
  4. Verify opening-to-closing balance continuity on bank statements.
- **Provenance:** Always preserve raw file SHA-256, `source_file_id`, row/page number, and extraction confidence.
