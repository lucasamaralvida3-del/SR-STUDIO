"""Derive approved wholesale layout from original editable PowerPoint.

Keep all font faces, WordArt, fills, shape IDs and named engine fields.
The original installed asset remains untouched.
"""
from pathlib import Path
import hashlib
import os
import tempfile
import zipfile
from lxml import etree

from srstudio.core import safe_xml

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS = {"p": P, "a": A}
REVISION = "atacado-header-25-v1"
FIELDS = {"SR_ATACADO_" + x for x in ("NOME", "VAREJO", "PRECO", "TOTAL", "QUANTIDADE", "QUANTIDADE_2")}


def transform_model(source: Path, target: Path) -> None:
    with zipfile.ZipFile(source) as original:
        pres = safe_xml.lxml_fromstring(original.read("ppt/presentation.xml"))
        height = int(pres.find("p:sldSz", NS).get("cy"))
        slide = safe_xml.lxml_fromstring(original.read("ppt/slides/slide1.xml"))
        tree = slide.find(".//p:spTree", NS)
        entries = []
        for shape in list(tree):
            props = shape.find(".//p:cNvPr", NS)
            xfrm = shape.find("p:spPr/a:xfrm", NS)
            if xfrm is None:
                xfrm = shape.find("p:grpSpPr/a:xfrm", NS)
            if props is None or xfrm is None:
                continue
            off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
            if off is None or ext is None:
                continue
            name = props.get("name", "")
            text = " ".join(" ".join(shape.xpath(".//a:t/text()", namespaces=NS)).upper().split())
            y, h = int(off.get("y")), int(ext.get("cy"))
            entries.append((shape, name, text, off, ext, y, h))
        found = {entry[1] for entry in entries}
        if not FIELDS.issubset(found):
            raise ValueError("Modelo original Atacado sem campos oficiais: " + str(FIELDS - found))
        start = next(e[5] for e in entries if e[1] == "SR_ATACADO_NOME")
        if not 0 < start < height * .45:
            raise ValueError("Posição inesperada do nome no modelo original.")
        header = round(height * .25)
        scale = (height - header) / (height - start)
        for shape, name, text, off, ext, y, h in entries:
            protected = name in FIELDS
            notice = "OFERTAS" in text and "QUANTIDADE" in text and "ATACADO" in text
            guide = "LIMITE DE CIMA" in text or "ESPAÇO LOGO" in text or "ESPACO LOGO" in text
            logo = shape.tag == f"{{{P}}}pic" and y < start
            top_only = y < start and y + h <= start + height * .015
            if not protected and (notice or guide or logo or top_only):
                tree.remove(shape)
                continue
            if y < start and not protected:
                # A decorative shape crossing the reserved area must not cover it.
                if y + h > start and not text:
                    off.set("y", str(header))
                    ext.set("cy", str(max(0, round((y + h - start) * scale))))
                    continue
            off.set("y", str(max(header, round(header + (y - start) * scale))))
            ext.set("cy", str(max(0, round(h * scale))))
        payload = etree.tostring(slide, encoding="UTF-8", xml_declaration=True, standalone=True)
        with zipfile.ZipFile(target, "w") as output:
            for entry in original.infolist():
                output.writestr(entry, payload if entry.filename == "ppt/slides/slide1.xml" else original.read(entry))


def approved_wholesale_model(source: Path) -> Path:
    source = Path(source)
    if not source.is_file():
        return source
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:20]
    root = Path.home() / ".srstudio5" / "cache" / "poster-models" / REVISION / digest
    root.mkdir(parents=True, exist_ok=True)
    target = root / "ATACADO.pptx"
    if target.is_file():
        return target
    fd, tmp = tempfile.mkstemp(suffix=".pptx", dir=root)
    os.close(fd)
    try:
        transform_model(source, Path(tmp))
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return target
