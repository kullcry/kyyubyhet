"""Make a new copy of the bundled template with a supplied logo or no logo."""
import argparse
import re
import zipfile
from pathlib import Path
from xml.dom.minidom import parseString

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "assets" / "research-layouts.pptx"
MEDIA = {"ppt/media/logo.png", "ppt/media/cover-logo.png"}


def read_logo(path):
    import fitz
    data = path.read_bytes()
    if not data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise ValueError("请使用 PNG 或 JPEG 格式的标志。")
    pix = fitz.Pixmap(data)
    if pix.colorspace and pix.colorspace.n > 3:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    return pix.tobytes("png"), pix.width, pix.height


def apply(output, logo=None, cover=None):
    if output.suffix.lower() != ".pptx":
        raise ValueError("输出文件请以 .pptx 结尾。")
    body_image = read_logo(logo) if logo else None
    cover_image = read_logo(cover) if cover else body_image
    with zipfile.ZipFile(TEMPLATE) as src:
        files = {name: src.read(name) for name in src.namelist()}
    if not MEDIA.issubset(files):
        raise ValueError("请使用随附的原始模板。")
    for part in MEDIA:
        image = cover_image if "cover-" in part else body_image
        if image:
            files[part] = image[0]
        else:
            del files[part]
    count = 0
    for part in list(files):
        match = re.fullmatch(r"ppt/slides/slide(\d+)\.xml", part)
        if not match:
            continue
        image = cover_image if match.group(1) == "1" else body_image
        slide = parseString(files[part])
        for pic in list(slide.getElementsByTagName("p:pic")):
            if pic.getElementsByTagName("p:cNvPr")[0].getAttribute("name") != "Logo":
                continue
            count += 1
            if not image:
                pic.parentNode.removeChild(pic)
                continue
            tr = pic.getElementsByTagName("a:xfrm")[0]
            off = tr.getElementsByTagName("a:off")[0]
            ext = tr.getElementsByTagName("a:ext")[0]
            width, height = (int(ext.getAttribute(k)) for k in ("cx", "cy"))
            scale = min(width / image[1], height / image[2])
            for key, old, new in (("x", width, round(image[1]*scale)),
                                  ("y", height, round(image[2]*scale))):
                align = .5 if key == "y" else (0 if match.group(1) == "1" else 1)
                off.setAttribute(key, str(int(off.getAttribute(key)) + round((old-new)*align)))
                ext.setAttribute("c"+key, str(new))
        files[part] = slide.toxml(encoding="utf-8")
    if not logo:
        for part in list(files):
            if not part.startswith("ppt/slides/_rels/"):
                continue
            rel = parseString(files[part])
            for item in list(rel.getElementsByTagName("Relationship")):
                if "ppt/"+item.getAttribute("Target").removeprefix("../") in MEDIA:
                    item.parentNode.removeChild(item)
            files[part] = rel.toxml(encoding="utf-8")
    if count != 15:
        raise ValueError("请核对随附模板的 Logo 对象。")
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as out:
        for name, data in files.items():
            out.writestr(name, data)
    print(f"已处理 {count} 个 Logo 位，已另存为 {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="新文件名，保留原模板")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--logo", type=Path, help="全套使用的 PNG 或 JPEG")
    mode.add_argument("--remove", action="store_true", help="删除全部标志")
    parser.add_argument("--cover", type=Path, help="另给深蓝封面配浅色标志")
    args = parser.parse_args()
    if args.remove and args.cover:
        parser.error("删除标志时请勿传入封面图。")
    apply(args.output, args.logo, args.cover)
