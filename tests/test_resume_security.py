
import io
import unittest
import zipfile

import resume_parser as rp


def make_docx(xml):
    output = io.BytesIO()

    with zipfile.ZipFile(
        output,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as archive:
        archive.writestr("word/document.xml", xml)

    return output.getvalue()


class ResumeSecurityTests(unittest.TestCase):

    def test_valid_text_resume(self):
        text = rp.extract_text_from_bytes(
            "resume.txt",
            b"Python Docker Terraform",
        )

        self.assertIn("Terraform", text)

    def test_valid_markdown_resume(self):
        text = rp.extract_text_from_bytes(
            "resume.md",
            b"# Skills\nPython Azure",
        )

        self.assertIn("Azure", text)

    def test_valid_docx_text_extraction(self):
        xml = (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main">'
            "<w:body><w:p><w:r>"
            "<w:t>Python Terraform Azure</w:t>"
            "</w:r></w:p></w:body>"
            "</w:document>"
        )

        text = rp.extract_text_from_bytes(
            "resume.docx",
            make_docx(xml),
        )

        self.assertIn("Terraform", text)

    def test_malformed_docx_rejected(self):
        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.docx",
                b"Not a ZIP file",
            )

    def test_missing_docx_document_rejected(self):
        output = io.BytesIO()

        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("other.txt", "Python")

        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.docx",
                output.getvalue(),
            )

    def test_oversized_docx_xml_rejected(self):
        xml = b"x" * (rp.MAX_DOCX_XML_BYTES + 1)

        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.docx",
                make_docx(xml),
            )

    def test_docx_dtd_rejected(self):
        xml = '<!DOCTYPE document><document/>'

        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.docx",
                make_docx(xml),
            )

    def test_fake_pdf_rejected(self):
        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.pdf",
                b"Python Terraform",
            )

    def test_incomplete_pdf_rejected(self):
        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.pdf",
                b"%PDF-1.7\nPython Terraform",
            )

    def test_oversized_resume_rejected(self):
        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.txt",
                b"x" * (rp.MAX_RESUME_BYTES + 1),
            )

    def test_oversized_extracted_text_rejected(self):
        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.txt",
                b"x" * (rp.MAX_EXTRACTED_TEXT_CHARS + 1),
            )

    def test_invalid_utf8_rejected(self):
        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.txt",
                b"\xff\xfe\x00",
            )

    def test_unsupported_extension_rejected(self):
        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.exe",
                b"Python",
            )

    def test_email_redaction_preserved(self):
        text, count = rp.redact_pdpa_pii(
            "Python test@example.test"
        )

        self.assertEqual(count, 1)
        self.assertNotIn("test@example.test", text)

    def test_empty_resume_rejected(self):
        with self.assertRaises(ValueError):
            rp.extract_text_from_bytes(
                "resume.txt",
                b"   ",
            )


if __name__ == "__main__":
    unittest.main()
