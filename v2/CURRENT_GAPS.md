# Current implementation gaps

Source review, 17 December 2026. These are static findings; runtime and sample PDF behavior need verification during implementation.

| Priority | Finding | V2 response |
|---|---|---|
| P0 | `tax_invoice_id` is globally unique; bundled credit memos can collide with invoices. Totals sum positive amounts. | Separate document identity and adjustment links; agree sign rules. |
| P0 | Restore copies over the database and replaces the app connection while other screens retain old references. | Validate first, back up, restore safely and refresh connection consumers. |
| P1 | Display dates are sorted as text. | Store normalized dates with migration. |
| P1 | Parser assumes Maharashtra GSTIN and fixed biller details. | Define supported layouts and tax jurisdictions; flag unsupported documents. |
| P1 | Campaign line item parsing and storage exist but import does not connect them. | Persist full line items alongside documents. |
| P1 | Client history uses name substring matching. | Query by stable account identity. |
| P1 | Parse worker catches only some failures; a worker exception can interrupt completion. | Report failures per file and support retry. |
| P2 | Export UI exposes an All Invoices option and firm name that the exporter does not use; saved defaults are not applied consistently. | Make options effective and verify workbook contents. |

Sources: `core/parser.py`, `core/schema.py`, `core/database.py`, `core/exporter.py`, `ui/screens/import_screen.py`, `ui/screens/settings_screen.py`, `ui/screens/export_screen.py`, `ui/screens/clients.py`.
