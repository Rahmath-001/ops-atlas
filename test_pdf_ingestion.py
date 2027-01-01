"""PDF ingestion synthetic-only tests, no user PDF data."""
import io,sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from pypdf import PdfWriter
from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
from app import ROOT,build,retrieve
from documents import import_directory,stats,MAX_PDF_PAGES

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

class TestPDF(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.input=Path(self.temp.name)/"in";self.input.mkdir()
        self.db=Path(self.temp.name)/"test.db";build(self.db,ROOT/"docs.json")
        self.p=patch("documents.INPUT_ROOT",self.input);self.p.start()
    def tearDown(self):
        self.p.stop();self.temp.cleanup()
    def test_page_provenance_and_revision(self):
        p=self.input/"synthetic.pdf"
        p.write_bytes(make_pdf(["Synthetic calibration: inspect the pressure gauge every 14 days.","Synthetic parcel custody: retrieve packages from locker seven."]))
        self.assertEqual(import_directory(self.db,self.input)["files"],1)
        r=retrieve(self.db,"parcel custody locker packages")["sources"][0]
        self.assertEqual(r["provenance"]["page"],2)
        self.assertIsNone(r["provenance"]["line_start"])
        self.assertIsNone(r["provenance"]["line_end"])
        p.write_bytes(make_pdf(["Synthetic parcel custody: retrieve packages from locker twelve."]))
        self.assertEqual(import_directory(self.db,self.input)["results"][0]["version"],2)
        r=retrieve(self.db,"parcel custody locker packages")["sources"][0]
        self.assertEqual(r["provenance"]["page"],1)
        self.assertIn("twelve",r["excerpt"])
        self.assertEqual(stats(self.db)["imported_chunks"],1)
    def test_refuse_blank_and_mixed_atomically(self):
        (self.input/"valid.txt").write_text("Synthetic stock inventory records.",encoding="utf8")
        (self.input/"mixed.pdf").write_bytes(make_pdf(["Synthetic valid passage.",None]))
        with self.assertRaisesRegex(ValueError,"no extractable text"):import_directory(self.db,self.input)
        self.assertEqual(stats(self.db)["imported_documents"],0)
    def test_refuse_excess_pages(self):
        (self.input/"long.pdf").write_bytes(make_pdf(["synthetic content"]*(MAX_PDF_PAGES+1)))
        with self.assertRaisesRegex(ValueError,"page limit"):import_directory(self.db,self.input)
    def test_refuse_bad_bytes(self):
        (self.input/"bad.pdf").write_bytes(b"not a PDF")
        with self.assertRaises(ValueError):import_directory(self.db,self.input)
    def test_read_legacy_schema(self):
        (self.input/"note.txt").write_text("Synthetic aquarium pump inspection weekly.",encoding="utf8")
        import_directory(self.db,self.input)
        with closing(sqlite3.connect(self.db)) as c:
            with c:c.execute("ALTER TABLE chunk_provenance DROP COLUMN page")
        r=retrieve(self.db,"aquarium pump inspection")["sources"][0]
        self.assertIsNone(r["provenance"]["page"])
        self.assertEqual(r["provenance"]["line_start"],1)
        (self.input/"new.pdf").write_bytes(make_pdf(["Synthetic forklift maintenance checklist."]))
        import_directory(self.db,self.input)
        self.assertEqual(retrieve(self.db,"forklift maintenance checklist")["sources"][0]["provenance"]["page"],1)

if __name__=="__main__":unittest.main()
