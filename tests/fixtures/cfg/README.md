# Original HighFunction capture examples

These are the exact four owned synthetic x86-64 packets and separate loop
recapture archived in Theseus Research #153 comments 7439160761 and
7439163425. The original manifest identifies Ghidra 12.2, BinaryLoader,
load base 0x1000 and the exporter source SHA. It contains the capture UUID,
target digest, language/compiler/procedure and raw byte digest for each of
the four original packets. The recapture is intentionally not an authorized
replacement for the first loop packet.

The tests exercise the importer on archived captures, not a new Ghidra run.
The manifest is independently trusted test data; the importer does not
authenticate it. Coverage means block membership, not complete execution.
These packets include the deliberately unresolved unique temporary from
the XCHG experiment (Ghidra upstream #10392). No firmware data is included.
