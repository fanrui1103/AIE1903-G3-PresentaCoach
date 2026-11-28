"""Lightweight .pptx text extractor using Python standard library only."""
import io
import re
import zipfile
import xml.etree.ElementTree as ET


_NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def parse_pptx_bytes(raw: bytes, max_slides: int = 25, max_chars: int = 2800) -> dict:
    """Extract per-slide text and candidate technical keywords from a .pptx file."""
    slides: list[dict] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        slide_names = [
            name
            for name in zf.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        ]
        slide_names.sort(key=lambda n: int(re.search(r"(\d+)", n).group(1)))

        for idx, name in enumerate(slide_names[:max_slides], start=1):
            xml_bytes = zf.read(name)
            root = ET.fromstring(xml_bytes)
            lines: list[str] = []
            # Group text by paragraph (<a:p>) so bullet lines stay readable
            for p in root.findall(".//a:p", _NS):
                parts = [t.text for t in p.findall(".//a:t", _NS) if t.text]
                line = "".join(parts).strip()
                if line:
                    lines.append(line)

            # Deduplicate identical lines while keeping order
            seen = set()
            clean_lines = []
            for ln in lines:
                if ln not in seen:
                    seen.add(ln)
                    clean_lines.append(ln)

            title = clean_lines[0] if clean_lines else f"Slide {idx}"
            body = " | ".join(clean_lines[1:6]) if len(clean_lines) > 1 else ""
            slides.append({"slide": idx, "title": title, "summary": body})

    outline_lines = []
    total_len = 0
    for s in slides:
        row = f"Slide {s['slide']}: {s['title']}"
        if s["summary"]:
            row += f" — {s['summary']}"
        if total_len + len(row) > max_chars:
            break
        outline_lines.append(row)
        total_len += len(row) + 1

    # Extract English domain terms / capitalized keywords to help ASR & prompt
    all_text = "\n".join(outline_lines)
    raw_terms = re.findall(r"\b[A-Za-z][A-Za-z0-9\-_]{2,}\b", all_text)
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "are", "was",
        "were", "will", "can", "not", "our", "your", "how", "what", "why",
        "slide", "into", "about", "more", "than", "also", "then", "use", "using",
    }
    terms: list[str] = []
    seen_lower = set()
    for term in raw_terms:
        low = term.lower()
        if low in stop or low in seen_lower:
            continue
        seen_lower.add(low)
        terms.append(term)
        if len(terms) >= 25:
            break

    return {
        "slide_count": len(slides),
        "slides": slides,
        "outline_text": "\n".join(outline_lines),
        "keywords": ", ".join(terms),
    }
