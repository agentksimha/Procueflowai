import io

import pytesseract
from PIL import Image


def ocr_page(page) -> tuple[str, float]:
    """Text and mean word confidence (0-100) for one PyMuPDF page. Needs Tesseract."""
    img = Image.open(io.BytesIO(page.get_pixmap(dpi=300).tobytes("png")))
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    lines, confs = {}, []
    for i, word in enumerate(data["text"]):
        if word.strip() and float(data["conf"][i]) >= 0:
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(word)
            confs.append(float(data["conf"][i]))
    text = "\n".join(" ".join(w) for w in lines.values())
    return text, sum(confs) / len(confs) if confs else 0.0
