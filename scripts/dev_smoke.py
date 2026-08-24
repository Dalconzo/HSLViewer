import sys

from hslviewer.blocks import classify_lines, block_ranges, summarize_block


def run():
    sample = [
        "2024-01-01 10:00:00 Grip Get Plate: Carrier 1 Position 2;",
        "2024-01-01 10:00:01 Grip Place Plate: Carrier 2 Position 1;",
        "Aspirate channel 1: LabA, A1, 50 uL; channel 2: LabA, A2, 50 uL",
        "Dispense channel 1: LabB, B1, 50 uL; channel 2: LabB, B2, 50 uL",
        "Tip Pick Up complete; 8 Channel",
        "HSLHamHeaterShakerLib StartShaker; USB node (4)" ,
    ]
    cats = classify_lines(sample)
    ranges = block_ranges(cats)
    print("cats:", cats[1:])
    print("ranges:", ranges)
    for s, e, c in ranges:
        txt = summarize_block(sample[s-1:e], c)
        safe = (txt or "").replace("→", "->").replace("×", "x")
        print(f"{c} -> {safe}")


if __name__ == "__main__":
    run()
