# Thermal packing slip fonts

The approved `packingslip.pdf` uses Jost Regular (400), Medium (500), SemiBold
(600), and Bold (700). These static TrueType instances are bundled so the
ReportLab output uses the same typography without runtime downloads or host fonts.

Source: https://github.com/google/fonts/tree/main/ofl/jost

Source variable font SHA-256:
`6343b70971000b04c5d401c96ae08ce371086135e999d5e1e1413039c0213076`

Generated with fontTools `instantiateVariableFont` at the four weights above,
with `updateFontNames=True` to retain distinct PostScript names. FontTools is a
build-time tool only; the application uses ReportLab's existing TrueType support.

License: SIL Open Font License 1.1; see `Jost-OFL.txt`.
