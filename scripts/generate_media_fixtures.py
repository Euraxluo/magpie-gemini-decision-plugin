#!/usr/bin/env python3
"""Create synthetic, nonprivate fixtures; requires Pillow, ffmpeg and macOS say."""
import hashlib
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "test" / "fixtures" / "media"


def run(*args):
    subprocess.run(args, check=True, capture_output=True, timeout=60)


def write_pdf(path, lines):
    # A single-page, ASCII-only fixture with an explicit text layer and no external resources.
    text = "BT /F1 18 Tf 45 720 Td\n"
    for i, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        text += ("0 -55 Td\n" if i else "") + "(" + escaped + ") Tj\n"
    stream = (text + "ET\n").encode("ascii")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>", b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream"]
    data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(data)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"source": "Synthetic fixtures generated locally; no personal or business data", "files": {}}
    for name, color, shape in [("image-blue", "blue", "circle"), ("image-red", "red", "rectangle")]:
        image = Image.new("RGB", (640, 480), "white")
        draw = ImageDraw.Draw(image)
        if shape == "circle":
            draw.ellipse((160, 80, 480, 400), fill=color)
        else:
            draw.rectangle((140, 100, 500, 380), fill=color)
        image.save(OUT / (name + ".png"))
        manifest["files"][name + ".png"] = {"truth": {"color": color, "shape": shape}}

    for name, speech, status, refund in [
        ("audio-cancelled", "The order is cancelled and the refund has arrived.", "cancelled", 2),
        ("audio-active", "The order is active and no refund has been requested.", "active", 0),
    ]:
        aiff = OUT / (name + ".aiff")
        run("/usr/bin/say", "-v", "Samantha", "-r", "150", "-o", str(aiff), speech)
        run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(aiff), "-ar", "16000", "-ac", "1", str(OUT / (name + ".wav")))
        aiff.unlink()
        manifest["files"][name + ".wav"] = {"truth": {"transcript": speech, "status": status, "refund": refund}}

    for first, last in [("red", "blue"), ("blue", "red")]:
        name = f"video-{first}-{last}.mp4"
        run("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color=c={first}:s=640x360:d=2:r=10", "-f", "lavfi", "-i", f"color=c={last}:s=640x360:d=2:r=10", "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT / name))
        manifest["files"][name] = {"truth": {"first": first, "last": last, "changes": 1, "duration_seconds": 4}}

    for name, lines, category, po, amount in [
        ("pdf-cloud.pdf", ["Invoice", "Purchase Order: PO-2479", "Description: Cloud server hosting and storage", "Total due: USD 83.00"], "cloud", True, 83),
        ("pdf-travel.pdf", ["Invoice", "Reference: TR-832", "Description: Airfare and hotel accommodation", "Total due: USD 240.00"], "travel", False, 240),
    ]:
        write_pdf(OUT / name, lines)
        manifest["files"][name] = {"truth": {"lines": lines, "category": category, "has_po": po, "amount": amount}}

    for name, detail in manifest["files"].items():
        data = (OUT / name).read_bytes()
        detail.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"directory": str(OUT), "files": {name: row["bytes"] for name, row in manifest["files"].items()}}, indent=2))


if __name__ == "__main__":
    main()
