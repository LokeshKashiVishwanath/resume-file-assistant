from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
RESUMES = ROOT / "resumes"

TEXT_SAMPLES = {
    "resume_priya_sharma.txt": "Priya Sharma\nData analyst with Python and SQL experience.\nSkills: pandas, Python, SQL.\n",
    "resume_emily_chen.txt": "Emily Chen\nFrontend developer with React and TypeScript experience.\n",
    "resume_ahmed_khan.txt": "Ahmed Khan\nDevOps engineer with Python and Docker experience.\n",
    "resume_sofia_rossi.txt": "Sofia Rossi\nProduct manager with Agile and analytics experience.\n",
    "resume_li_wei.txt": "Li Wei\nMachine learning engineer with Python and PyTorch experience.\n",
}


def main() -> None:
    RESUMES.mkdir(parents=True, exist_ok=True)
    for filename, content in TEXT_SAMPLES.items():
        path = RESUMES / filename
        if not path.exists():
            path.write_text(content, encoding="utf-8")
            print("Created", path.name)

    pdf_path = RESUMES / "resume_john_doe.pdf"
    if not pdf_path.exists():
        pdf = canvas.Canvas(str(pdf_path), pagesize=A4)
        text = pdf.beginText(50, 790)
        for line in [
            "John Doe",
            "Backend developer with five years of Python experience.",
            "Skills: Python, Django, PostgreSQL, Docker.",
            "Built REST APIs and data processing systems.",
        ]:
            text.textLine(line)
        pdf.drawText(text)
        pdf.save()
        print("Created", pdf_path.name)

    docx_path = RESUMES / "resume_carlos_mendez.docx"
    if not docx_path.exists():
        doc = Document()
        doc.add_heading("Carlos Mendez", level=1)
        doc.add_paragraph("Java developer with enterprise software experience.")
        doc.add_paragraph("Skills: Java, Spring Boot, SQL, Docker.")
        doc.save(docx_path)
        print("Created", docx_path.name)


if __name__ == "__main__":
    main()