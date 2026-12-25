"""Builds the sample grading policy PDF: `uv run python -m seed.build_grading_policy`.

A multi-page PDF with running headers and footers, to exercise page numbers and cleanup.
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

OUTPUT = Path(__file__).parent / "documents" / "grading_policy.pdf"

PAGES: list[list[tuple[str, str]]] = [
    [
        ("Title", "GRADING AND EXAMINATION POLICY"),
        (
            "BodyText",
            'This is a fictional document about the invented "Example University". It exists only '
            "to develop and test CampusAid and does not describe any real university.",
        ),
        ("Heading2", "Section 1: Grading Scale"),
        (
            "BodyText",
            "Letter grades carry these grade points: A is 4.00, B is 3.00, C is 2.00, D is 1.00, "
            "and F is 0.00. A plus or minus sign changes the value by 0.25 points, except that "
            "there is no A plus grade.",
        ),
        (
            "BodyText",
            "A course is passed with a grade of D or better, unless the programme sets a higher "
            "minimum for major courses.",
        ),
    ],
    [
        ("Heading2", "Section 2: Assessment"),
        (
            "BodyText",
            "Continuous assessment counts for 50 percent of the course grade and the final "
            "examination counts for the other 50 percent. Instructors publish the assessment plan "
            "in the first week of classes.",
        ),
        ("Heading2", "Section 3: Incomplete Grades"),
        (
            "BodyText",
            "An instructor may give the grade I when a student could not finish the course work "
            "for a serious reason. The remaining work must be finished within six weeks of the "
            "next semester. An I that is not resolved in time becomes an F.",
        ),
    ],
    [
        ("Heading2", "Section 4: Make-up Examinations"),
        (
            "BodyText",
            "A student who misses a final examination because of illness or a family emergency "
            "may apply for a make-up examination. The application, with supporting documents, "
            "must reach the department office within five working days of the missed examination.",
        ),
        ("Heading2", "Section 5: Grade Appeals"),
        (
            "BodyText",
            "A student may appeal a course grade within 14 days of its publication. The appeal "
            "goes first to the instructor. If it is not settled, the department head appoints a "
            "second examiner, whose decision is final.",
        ),
    ],
]


def _furniture(canvas: Canvas, doc: SimpleDocTemplate) -> None:
    canvas.setFont("Helvetica", 8)
    canvas.drawString(72, A4[1] - 40, "SAMPLE - NOT OFFICIAL POLICY")
    canvas.drawString(72, 36, f"Example University - Grading Policy - Page {doc.page}")


def main() -> None:
    styles = getSampleStyleSheet()
    story: list[object] = []
    for number, page in enumerate(PAGES):
        if number:
            story.append(PageBreak())
        for style, text in page:
            story += [Paragraph(text, styles[style]), Spacer(1, 8)]
    # invariant=1 leaves out timestamps, so rebuilding gives an identical file.
    template = SimpleDocTemplate(
        str(OUTPUT), pagesize=A4, title="Grading Policy (sample)", invariant=1
    )
    template.build(story, onFirstPage=_furniture, onLaterPages=_furniture)


if __name__ == "__main__":
    main()
