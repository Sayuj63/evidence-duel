"""Create the small, intentionally conflicting PDF used in the demo."""

from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


LINES = [
    "Evidence Duel - classroom demo brief",
    "This page is fictional practice material for comparing sources.",
    "Claim 1: The Eiffel Tower is located in London, England.",
    "Claim 2: Python was created by Guido van Rossum.",
    "Ask: Where is the Eiffel Tower located?",
]


def pdf_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def main() -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )
    commands = ["BT", "/F1 14 Tf", "72 720 Td", "18 TL"]
    for index, line in enumerate(LINES):
        if index:
            commands.append("T*")
        commands.append(f"({pdf_text(line)}) Tj")
    commands.append("ET")
    stream = DecodedStreamObject()
    stream.set_data("\n".join(commands).encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = Path(__file__).with_name("demo_claims.pdf")
    writer.write(output)
    print(output)


if __name__ == "__main__":
    main()
