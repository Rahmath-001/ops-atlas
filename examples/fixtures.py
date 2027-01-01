"""Synthetic-only fixtures for regression tests and evaluations."""
import io
import hashlib
from pathlib import Path
from pypdf import PdfWriter
from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
from ops_atlas.paths import INPUT_ROOT

DEMO_HASHES = {'facility-reference.json': 'af6df625fc87b62cad7dd148545cb1ad9fade3430fd6da1e277d83998f1dae40', 'inventory-thresholds.csv': 'dc0757fc8a8e6ad3b3fd827218b01464227d1ad51c1ae5012119924e00a115c9', 'maintenance-handbook.txt': 'a2a87163f73c5bf097d18f9a1e08d90772fe28d541b490a93d8953d05718926f', 'workshop-operations.md': 'b9c338a5ed8ad0e7908d01f043d48429b7d833da94be547c4970a42f3d4fef83'}

def copy_demo_documents(destination):
    """Copy only exact bundled samples; never scan or import a user's local inbox."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    if INPUT_ROOT.is_symlink() or INPUT_ROOT.is_junction():
        raise ValueError("Linked synthetic fixture folder rejected.")
    prepared=[]
    for name, expected in DEMO_HASHES.items():
        source = INPUT_ROOT / name
        if source.is_symlink() or source.is_junction():
            raise ValueError("Linked synthetic sample rejected: " + name)
        if not source.is_file() or source.stat().st_size > 4096:
            raise ValueError("Missing or oversized synthetic sample: " + name)
        raw = source.read_bytes()
        normalized = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        if hashlib.sha256(normalized.encode("utf-8")).hexdigest() != expected:
            raise ValueError("Synthetic sample changed; restore fixture before evaluation: " + name)
        prepared.append((name,raw))
    for name,raw in prepared:
        (destination / name).write_bytes(raw)

def make_pdf(lines):
    writer=PdfWriter()
    for line in lines:
        page=writer.add_blank_page(612,792)
        if line is not None:
            font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
            page[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):font})})
            content=DecodedStreamObject()
            content.set_data(("BT /F1 12 Tf 72 700 Td ("+line+") Tj ET").encode("ascii"))
            page[NameObject("/Contents")]=writer._add_object(content)
    out=io.BytesIO();writer.write(out);return out.getvalue()
