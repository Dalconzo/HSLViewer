# Synthetic fixture design and privacy policy

## Policy

Committed traces must be deliberately generated synthetic examples. A real
production trace is not safe merely because obvious names or barcodes were
replaced: message ordering, paths, identifiers, timestamps, failure sequences,
or rare combinations can still disclose operational information.

Do not commit:

- production, customer, assay, validation, service, or incident traces;
- excerpts copied from such traces, even after search-and-replace redaction;
- real sample IDs, barcodes, user names, host names, network locations, serial
  numbers, instrument IDs, or local paths; or
- screenshots, state files, or error logs containing those values.

## Demonstration fixture design

`examples/synthetic_demo.trc` is the public demonstration and integration-test
fixture. `scripts/generate_synthetic_trace.py` constructs it deterministically
from fictional constants; it does not ingest or transform another trace. The
integration test compares the checked-in file byte-for-byte with generator
output. Its scenario intentionally exercises observable parser behavior:

- chronological full and/or time-of-day timestamps;
- routine system initialization and method boundary lines;
- a `USER : Trace` annotation;
- tip pick-up/eject plus multi-channel aspirate and dispense completion lines;
- CO-RE gripper movement and a fictional barcode;
- heater/shaker messages;
- warning, error, and abort vocabulary;
- repeated terms suitable for literal, case, whole-word, and regex search; and
- enough adjacent categories to exercise block boundaries and summaries.

Fictional identifiers should be conspicuous, for example `SYNTH_PLATE_001`, and
dates should not copy an actual run. Volumes, wells, and timing gaps should be
chosen to trigger parser branches, not to model an active laboratory protocol.

Malformed-input and encoding cases belong in small test-only byte fixtures or
in-memory values. They should be constructed byte by byte and must not be cut
from a real corrupt file.

After intentionally changing the fixture scenario, regenerate the public files
from the repository root and run the integration test:

```console
python scripts/generate_synthetic_trace.py
python -m unittest tests.test_synthetic_integration -v
```

## Preserving failure behavior safely

The fixture preserves a *behavioral shape*, not production content:

1. Identify the parser branch or UI behavior to exercise (for example, a
   critical phrase on a gripper line or a missing channel field).
2. Write the smallest fictional line that reaches that branch using invented
   devices, labware, wells, and IDs.
3. Add a test asserting the relevant category, structured event, fallback, or
   error result.
4. Review the fixture independently for copied phrases or identifiers that are
   not required by the public parser grammar.
5. Record any intentional format token in a test or comment so future editors
   know what must remain stable.

This approach keeps failure modes reproducible while avoiding a claim that the
fixture faithfully recreates a confidential run.

## Fixture verification checklist

- [x] The generator builds the fixture independently of production data.
- [x] Entities and identifiers are visibly fictional.
- [x] No real paths, people, organizations, customer/sample names, or serials
  are required by the fixture scenario.
- [x] Every line exists to demonstrate or test documented parser behavior.
- [x] Integration tests compare the committed fixture with generator output.
- [x] Public history begins with the independently generated fixture rather
  than an earlier trace corpus.
- [x] The interface preview uses synthetic values only.

These checks describe the published repository snapshot. Contributors must
repeat them whenever fixtures or screenshots change.
