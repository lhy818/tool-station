# -*- coding: utf-8 -*-
"""办公工具箱 Toolbox — FastAPI 后端
本地运行: python server.py   (依赖: fastapi uvicorn pymupdf pikepdf pillow)
"""
import io, os, re, math, zipfile, base64, binascii, secrets, string, json, time
from pathlib import Path
from typing import Optional, List

import uvicorn
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import pymupdf  # PyMuPDF
import pikepdf
from PIL import Image

app = FastAPI(title="办公工具箱 Toolbox", version="1.0")
BASE = Path(__file__).parent
OUT_DIR = BASE / ".temp_out"
OUT_DIR.mkdir(exist_ok=True)
# 启动时清空临时输出目录（上次残留不带入）
for _stale in OUT_DIR.iterdir():
    try:
        if _stale.is_file():
            _stale.unlink()
    except OSError:
        pass

# ---------- 登录鉴权（与 file-station 同规矩：空用户名 + FILE_PASSWORD，失败即关） ----------
PASSWORD = os.environ.get("FILE_PASSWORD", "")


@app.middleware("http")
async def basic_auth_gate(request: Request, call_next):
    ok = False
    if PASSWORD:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Basic "):
            try:
                raw = base64.b64decode(auth[6:]).decode("utf-8", "replace")
                user, _, pw = raw.partition(":")
                ok = user == "" and secrets.compare_digest(pw, PASSWORD)
            except Exception:
                ok = False
    if not ok:
        return Response(
            "Unauthorized", status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="toolbox"'},
        )
    return await call_next(request)

# ---------- 工具清单（前端也按这个渲染） ----------
TOOLS = [
    {"id": "pdf-merge",     "cat": "PDF", "name": "PDF 合并",       "desc": "多个 PDF 合成一个，按选择顺序"},
    {"id": "pdf-split",     "cat": "PDF", "name": "PDF 拆分",       "desc": "每页拆成一个 PDF，或提取指定页"},
    {"id": "pdf-extract",   "cat": "PDF", "name": "PDF 提取页",     "desc": "输入页码范围（如 1-3,5,8-9）抽出成新 PDF"},
    {"id": "pdf-rotate",    "cat": "PDF", "name": "PDF 旋转",       "desc": "全部页顺时针旋转 90/180/270 度"},
    {"id": "pdf-compress",  "cat": "PDF", "name": "PDF 压缩",       "desc": "重采样图片压小体积（三档质量）"},
    {"id": "pdf-decrypt",   "cat": "PDF", "name": "PDF 解密",       "desc": "输入打开密码，另存为无密码副本"},
    {"id": "pdf-encrypt",   "cat": "PDF", "name": "PDF 加密",       "desc": "给 PDF 设置打开密码（AES-256）"},
    {"id": "pdf-info",      "cat": "PDF", "name": "PDF 信息",       "desc": "页数/尺寸/是否加密/元数据"},
    {"id": "img2pdf",       "cat": "转换", "name": "图片 → PDF",    "desc": "JPG/PNG/WebP 多张合成一个 PDF"},
    {"id": "pdf2img",       "cat": "转换", "name": "PDF → 图片",    "desc": "每页导出 PNG（可选 DPI）"},
    {"id": "img-convert",   "cat": "转换", "name": "图片格式转换",  "desc": "JPG/PNG/WebP/BMP 互转，可调质量"},
    {"id": "img-resize",    "cat": "转换", "name": "图片缩放",       "desc": "按比例或指定宽度等比缩放"},
    {"id": "img-compress",  "cat": "压缩", "name": "图片压缩",       "desc": "降低分辨率与质量，输出 JPG/WebP"},
    {"id": "zip-pack",      "cat": "压缩", "name": "打包 ZIP",      "desc": "多个文件打成一个 zip（可选密码）"},
    {"id": "zip-unpack",    "cat": "压缩", "name": "解压 ZIP",      "desc": "解包 zip（支持密码 zip）"},
    {"id": "txt-merge",     "cat": "文本", "name": "文本合并",      "desc": "多个 txt/csv 合成一个文件"},
    {"id": "txt-convert",   "cat": "文本", "name": "文本格式转换",   "desc": "TXT/CSV/JSON/MD 互转（结构感知）"},
    {"id": "txt-encode",    "cat": "文本", "name": "编码转换",      "desc": "UTF-8 / GBK / UTF-16 互转"},
    {"id": "txt-clean",     "cat": "文本", "name": "文本清洗",      "desc": "去空行/去重复行/去首尾空白/全角转半角"},
    {"id": "txt-count",     "cat": "文本", "name": "字数统计",      "desc": "字符/词/行/段落数与阅读时长"},
    {"id": "pass-gen",      "cat": "实用", "name": "密码生成",      "desc": "随机强密码，自定义长度与字符集"},
    {"id": "hash-gen",      "cat": "实用", "name": "文件哈希",      "desc": "MD5 / SHA1 / SHA256 校验值"},
    {"id": "qr-gen",        "cat": "实用", "name": "二维码生成",    "desc": "文本/URL 转二维码图片（内置生成器）"},
    {"id": "base64-io",     "cat": "实用", "name": "Base64 互转",   "desc": "文本或文件 ↔ Base64"},
    {"id": "watermark",     "cat": "图片", "name": "图片水印",      "desc": "文字水印（位置/透明度/字号）"},
    {"id": "img-thumb",     "cat": "图片", "name": "批量缩略图",    "desc": "多图同规格出缩略图"},
    {"id": "audio-cut",     "cat": "音视频", "name": "音频剪辑",    "desc": "截取片段（起止秒）(服务器 ffmpeg)"},
    {"id": "video-cut",     "cat": "音视频", "name": "视频剪辑",    "desc": "截取片段（起止秒）(服务器 ffmpeg)"},
    {"id": "video2gif",     "cat": "音视频", "name": "视频转 GIF", "desc": "片段转 GIF，可调宽度和帧率 (ffmpeg)"},
    {"id": "audio-extract", "cat": "音视频", "name": "视频提取音频", "desc": "从视频抽出音轨 (ffmpeg)"},
]

# ---------- 通用小件 ----------
def _b(data: bytes, filename: str, media: str = "application/octet-stream"):
    return Response(content=data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{filename}"'})

def _save_temp(suffix: str) -> Path:
    name = f"{int(time.time()*1000)}-{secrets.token_hex(4)}{suffix}"
    return OUT_DIR / name

def _read_upload(f: UploadFile) -> bytes:
    return f.file.read()

def _parse_pages(spec: str, maxn: int) -> List[int]:
    """'1-3,5,8-9' → [0,1,2,4,7,8]（0基）"""
    out, seen = [], set()
    for part in spec.split(","):
        part = part.strip()
        if not part: continue
        m = re.match(r"^(\d+)\s*-\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a < 1 or b > maxn or a > b: raise HTTPException(400, f"页码范围非法: {part}（本文档共 {maxn} 页）")
            out += list(range(a-1, b))
        elif part.isdigit():
            p = int(part)
            if p < 1 or p > maxn: raise HTTPException(400, f"页码超出: {part}（共 {maxn} 页）")
            out.append(p-1)
        else:
            raise HTTPException(400, f"无法识别的页码: {part}")
    for p in out:
        if p not in seen: seen.add(p)
    return sorted(seen)

def _open_pdf(data: bytes, password: Optional[str] = None):
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise HTTPException(400, f"无法打开 PDF: {e}")
    if doc.needs_pass:
        if not password:
            raise HTTPException(400, "该 PDF 已加密，请提供打开密码（PDF 解密工具）")
        if not doc.authenticate(password):
            raise HTTPException(400, "密码错误")
    return doc

def _img_auto(im: Image.Image) -> Image.Image:
    if im.mode not in ("RGB", "RGBA"):
        return im.convert("RGB" if "A" not in im.mode and im.mode != "P" else "RGBA")
    return im

# ---------- 页面 ----------
@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE / "static" / "index.html").read_text(encoding="utf-8")

# ---------- PDF 工具 ----------
@app.post("/api/pdf-merge")
async def pdf_merge(files: List[UploadFile] = File(...)):
    if len(files) < 2: raise HTTPException(400, "至少两个 PDF")
    out = pymupdf.open()
    for f in files:
        doc = _open_pdf(_read_upload(f))
        out.insert_pdf(doc)
        doc.close()
    return _b(out.tobytes(), "merged.pdf", "application/pdf")

@app.post("/api/pdf-split")
async def pdf_split(file: UploadFile = File(...)):
    doc = _open_pdf(_read_upload(file))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, page in enumerate(doc):
            single = pymupdf.open()
            single.insert_pdf(doc, from_page=i, to_page=i)
            zf.writestr(f"page-{i+1:03d}.pdf", single.tobytes())
            single.close()
    doc.close()
    return _b(buf.getvalue(), "pdf-pages.zip", "application/zip")

@app.post("/api/pdf-extract")
async def pdf_extract(file: UploadFile = File(...), pages: str = Form("1")):
    data = _read_upload(file)
    doc = _open_pdf(data)
    idx = _parse_pages(pages, doc.page_count)
    out = pymupdf.open()
    out.insert_pdf(doc, from_page=idx[0], to_page=idx[-1])
    # 上面 from/to 是连续区间；逐页插入更稳
    out = pymupdf.open()
    for i in idx:
        out.insert_pdf(doc, from_page=i, to_page=i)
    doc.close()
    return _b(out.tobytes(), "extracted.pdf", "application/pdf")

@app.post("/api/pdf-rotate")
async def pdf_rotate(file: UploadFile = File(...), degrees: int = Form(90)):
    if degrees not in (90, 180, 270): raise HTTPException(400, "角度必须是 90/180/270")
    doc = _open_pdf(_read_upload(file))
    for page in doc:
        page.set_rotation((page.rotation + degrees) % 360)
    return _b(doc.tobytes(), "rotated.pdf", "application/pdf")

@app.post("/api/pdf-compress")
async def pdf_compress(file: UploadFile = File(...), quality: str = Form("mid")):
    qmap = {"low": (50, 72), "mid": (70, 110), "high": (85, 150)}
    jq, dpi = qmap.get(quality, (70, 110))
    src = _open_pdf(_read_upload(file))
    out = pymupdf.open()
    for page in src:
        pix = page.get_pixmap(dpi=dpi)
        imgbytes = pix.tobytes("jpeg", jpg_quality=jq)
        np = out.new_page(width=page.rect.width, height=page.rect.height)
        np.insert_image(np.rect, stream=imgbytes)
    # 文本层尽量保留不可行（重采样即位图化），直接交付位图版
    return _b(out.tobytes(), "compressed.pdf", "application/pdf")

@app.post("/api/pdf-decrypt")
async def pdf_decrypt(file: UploadFile = File(...), password: str = Form(...)):
    data = _read_upload(file)
    try:
        pdf = pikepdf.open(io.BytesIO(data), password=password)
    except pikepdf.PasswordError:
        raise HTTPException(400, "密码错误")
    except Exception as e:
        raise HTTPException(400, f"打开失败: {e}")
    buf = io.BytesIO()
    pdf.save(buf)
    return _b(buf.getvalue(), "decrypted.pdf", "application/pdf")

@app.post("/api/pdf-encrypt")
async def pdf_encrypt(file: UploadFile = File(...), password: str = Form(...)):
    data = _read_upload(file)
    try:
        pdf = pikepdf.open(io.BytesIO(data))
    except pikepdf.PasswordError:
        raise HTTPException(400, "该 PDF 已加密，请先用解密工具")
    buf = io.BytesIO()
    pdf.save(buf, encryption=pikepdf.Encryption(owner=password, user=password, R=6))
    return _b(buf.getvalue(), "encrypted.pdf", "application/pdf")

@app.post("/api/pdf-info")
async def pdf_info(file: UploadFile = File(...)):
    data = _read_upload(file)
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        encrypted = doc.needs_pass or doc.is_encrypted
        sizes = []
        if not encrypted:
            sizes = [f"{round(p.rect.width,1)}x{round(p.rect.height,1)}" for p in doc[:5]]
        info = {
            "pages": doc.page_count,
            "encrypted": encrypted,
            "metadata": {k: v for k, v in (doc.metadata or {}).items() if v},
            "sizes": sizes,
            "fileSize": len(data),
        }
        doc.close()
        return info
    except Exception as e:
        raise HTTPException(400, f"无法读取 PDF: {e}")

# ---------- 转换 ----------
@app.post("/api/img2pdf")
async def img2pdf(files: List[UploadFile] = File(...)):
    if not files: raise HTTPException(400, "至少一张图片")
    out = pymupdf.open()
    for f in files:
        try:
            im = Image.open(io.BytesIO(_read_upload(f)))
        except Exception as e:
            raise HTTPException(400, f"{f.filename} 不是有效图片: {e}")
        im = _img_auto(im)
        w, h = im.size
        # 以 72dpi 像素=点
        np = out.new_page(width=w*72/96, height=h*72/96)
        buf = io.BytesIO(); im.save(buf, format="JPEG", quality=92)
        np.insert_image(np.rect, stream=buf.getvalue())
    return _b(out.tobytes(), "images.pdf", "application/pdf")

@app.post("/api/pdf2img")
async def pdf2img(file: UploadFile = File(...), dpi: int = Form(150), password: str = Form("")):
    if dpi < 40 or dpi > 400: dpi = 150
    doc = _open_pdf(_read_upload(file), password or None)
    if doc.page_count > 60: raise HTTPException(400, "页数太多（>60），请先拆分")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            zf.writestr(f"page-{i+1:03d}.png", pix.tobytes("png"))
    doc.close()
    return _b(buf.getvalue(), "pdf-images.zip", "application/zip")

@app.post("/api/img-convert")
async def img_convert(file: UploadFile = File(...), target: str = Form("png"), quality: int = Form(90)):
    if target not in ("png", "jpg", "webp", "bmp"): raise HTTPException(400, "目标格式不支持")
    try:
        im = Image.open(io.BytesIO(_read_upload(file)))
    except Exception as e:
        raise HTTPException(400, f"无效图片: {e}")
    im = _img_auto(im)
    buf = io.BytesIO()
    if target in ("jpg",):
        im.convert("RGB").save(buf, format="JPEG", quality=quality)
    elif target == "webp":
        im.save(buf, format="WEBP", quality=quality)
    elif target == "bmp":
        im.convert("RGB").save(buf, format="BMP")
    else:
        im.save(buf, format="PNG")
    media = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp", "bmp": "image/bmp"}[target]
    return _b(buf.getvalue(), f"converted.{target}", media)

@app.post("/api/img-resize")
async def img_resize(file: UploadFile = File(...), mode: str = Form("w"), value: int = Form(1280)):
    try:
        im = Image.open(io.BytesIO(_read_upload(file)))
    except Exception as e:
        raise HTTPException(400, f"无效图片: {e}")
    w, h = im.size
    if mode == "w":
        nw = value; nh = round(h * value / w)
    elif mode == "h":
        nh = value; nw = round(w * value / h)
    elif mode == "pct":
        nw = round(w * value / 100); nh = round(h * value / 100)
    else:
        raise HTTPException(400, "mode 必须是 w/h/pct")
    im = im.resize((nw, nh), Image.LANCZOS)
    buf = io.BytesIO(); im = _img_auto(im)
    im.save(buf, format="PNG")
    return _b(buf.getvalue(), "resized.png", "image/png")

@app.post("/api/img-compress")
async def img_compress(file: UploadFile = File(...), quality: int = Form(70), maxw: int = Form(1920), target: str = Form("jpg")):
    try:
        im = Image.open(io.BytesIO(_read_upload(file)))
    except Exception as e:
        raise HTTPException(400, f"无效图片: {e}")
    w, h = im.size
    if w > maxw:
        im = im.resize((maxw, round(h * maxw / w)), Image.LANCZOS)
    im = _img_auto(im)
    buf = io.BytesIO()
    if target == "webp":
        im.save(buf, format="WEBP", quality=quality); ext, media = "webp", "image/webp"
    else:
        im.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True); ext, media = "jpg", "image/jpeg"
    return _b(buf.getvalue(), f"compressed.{ext}", media)

@app.post("/api/watermark")
async def watermark(file: UploadFile = File(...), text: str = Form("水印"), pos: str = Form("br"), opacity: int = Form(30), size: int = Form(36)):
    try:
        im = Image.open(io.BytesIO(_read_upload(file))).convert("RGBA")
    except Exception as e:
        raise HTTPException(400, f"无效图片: {e}")
    from PIL import ImageDraw, ImageFont
    w, h = im.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", size)
    except Exception:
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/simhei.ttf", size)
        except Exception:
            font = ImageFont.load_default()
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
    margin = max(12, w // 30)
    posmap = {
        "tl": (margin, margin), "tc": ((w-tw)//2, margin), "tr": (w-tw-margin, margin),
        "ml": (margin, (h-th)//2), "mc": ((w-tw)//2, (h-th)//2), "mr": (w-tw-margin, (h-th)//2),
        "bl": (margin, h-th-margin), "bc": ((w-tw)//2, h-th-margin), "br": (w-tw-margin, h-th-margin),
    }
    if pos not in posmap: pos = "br"
    d.text(posmap[pos], text, font=font, fill=(255, 255, 255, opacity))
    out = Image.alpha_composite(im, layer)
    buf = io.BytesIO(); out.convert("RGB").save(buf, format="JPEG", quality=92)
    return _b(buf.getvalue(), "watermarked.jpg", "image/jpeg")

@app.post("/api/img-thumb")
async def img_thumb(files: List[UploadFile] = File(...), width: int = Form(320)):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            try:
                im = Image.open(io.BytesIO(_read_upload(f)))
            except Exception:
                continue
            w, h = im.size
            im = im.resize((width, round(h*width/w)), Image.LANCZOS)
            b = io.BytesIO(); im = _img_auto(im); im.convert("RGB").save(b, format="JPEG", quality=88)
            name = Path(f.filename or "img.png").stem + ".jpg"
            zf.writestr(name, b.getvalue())
    return _b(buf.getvalue(), "thumbs.zip", "application/zip")

# ---------- 压缩 ----------
@app.post("/api/zip-pack")
async def zip_pack(files: List[UploadFile] = File(...), password: str = Form("")):
    if not files: raise HTTPException(400, "没有文件")
    buf = io.BytesIO()
    if password:
        try:
            import pyzipper
        except ImportError:
            raise HTTPException(400, "服务器未装 pyzipper，暂不支持加密 zip")
        with pyzipper.AESZipFile(buf, "w", compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as zf:
            zf.setpassword(password.encode())
            for f in files:
                zf.writestr(f.filename, _read_upload(f))
    else:
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in files:
                zf.writestr(f.filename, _read_upload(f))
    return _b(buf.getvalue(), "bundle.zip", "application/zip")

@app.post("/api/zip-unpack")
async def zip_unpack(file: UploadFile = File(...), password: str = Form("")):
    data = _read_upload(file)
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except Exception as e:
        raise HTTPException(400, f"无效 zip: {e}")
    if password:
        zf.setpassword(password.encode())
    try:
        names = zf.namelist()
        if len(names) > 300: raise HTTPException(400, "文件数过多")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
            for n in names:
                if n.endswith("/"): continue
                zo.writestr(n, zf.read(n))
        return _b(out.getvalue(), "unpacked.zip", "application/zip")
    except RuntimeError as e:
        raise HTTPException(400, f"解压失败（密码?）: {e}")

# ---------- 文本 ----------
@app.post("/api/txt-merge")
async def txt_merge(files: List[UploadFile] = File(...), sep: str = Form("\n\n---\n\n")):
    if not files: raise HTTPException(400, "没有文件")
    texts = []
    for f in files:
        raw = _read_upload(f)
        for enc in ("utf-8", "utf-8-sig", "gbk", "utf-16", "latin1"):
            try: texts.append(raw.decode(enc)); break
            except UnicodeDecodeError: continue
        else: texts.append(raw.decode("utf-8", "replace"))
    return _b((sep.join(texts)).encode("utf-8"), "merged.txt", "text/plain; charset=utf-8")

@app.post("/api/txt-convert")
async def txt_convert(file: UploadFile = File(...), target: str = Form("json")):
    raw = _read_upload(file)
    for enc in ("utf-8", "utf-8-sig", "gbk", "utf-16"):
        try: text = raw.decode(enc); break
        except UnicodeDecodeError: continue
    else: text = raw.decode("utf-8", "replace")
    src_name = (file.filename or "input.txt").lower()
    # CSV → JSON / MD 表格 → JSON
    def csv_to_json(t):
        import csv
        t = t.lstrip("\ufeff")  # 剥 BOM
        rows = list(csv.reader(io.StringIO(t)))
        if not rows: return []
        head = [h.strip() for h in rows[0]]
        return [dict(zip(head, r)) for r in rows[1:] if any(x.strip() for x in r)]
    if target == "json":
        if src_name.endswith(".csv") or "," in text.split("\n")[0]:
            obj = csv_to_json(text)
        else:
            try: obj = json.loads(text)
            except Exception: raise HTTPException(400, "内容不是合法 JSON，且不是 CSV")
        return _b(json.dumps(obj, ensure_ascii=False, indent=2).encode(), "out.json", "application/json")
    if target == "csv":
        if src_name.endswith(".json"):
            try: obj = json.loads(text)
            except Exception: raise HTTPException(400, "不是合法 JSON")
            rows = obj if isinstance(obj, list) else [obj]
            if not rows: return _b(b"", "out.csv", "text/csv")
            keys = sorted({k for r in rows if isinstance(r, dict) for k in r})
            import csv as _csv
            buf = io.StringIO()
            w = _csv.writer(buf); w.writerow(keys)
            for r in rows:
                if isinstance(r, dict): w.writerow([r.get(k, "") for k in keys])
            return _b(buf.getvalue().encode("utf-8-sig"), "out.csv", "text/csv")
        raise HTTPException(400, "转 CSV 需要 JSON 源文件")
    if target == "md":
        if src_name.endswith(".csv"):
            obj = csv_to_json(text)
            if not obj: raise HTTPException(400, "CSV 空")
            keys = list(obj[0].keys())
            lines = ["| " + " | ".join(keys) + " |", "|" + "---|"*len(keys)]
            for r in obj: lines.append("| " + " | ".join(str(r.get(k, "")) for k in keys) + " |")
            return _b("\n".join(lines).encode(), "out.md", "text/markdown")
        raise HTTPException(400, "转 MD 需要 CSV 源文件")
    raise HTTPException(400, "未知目标格式")

@app.post("/api/txt-encode")
async def txt_encode(file: UploadFile = File(...), target: str = Form("utf-8")):
    raw = _read_upload(file)
    for enc in ("utf-8", "utf-8-sig", "gbk", "utf-16"):
        try: text = raw.decode(enc); break
        except UnicodeDecodeError: continue
    else: text = raw.decode("utf-8", "replace")
    cmap = {"utf-8": ("utf-8", "converted-utf8.txt"), "gbk": ("gbk", "converted-gbk.txt"), "utf-16": ("utf-16", "converted-utf16.txt")}
    if target not in cmap: raise HTTPException(400, "目标编码不支持")
    enc, name = cmap[target]
    try: out = text.encode(enc)
    except UnicodeEncodeError: raise HTTPException(400, f"目标编码 {enc} 无法表示部分字符")
    return _b(out, name, "text/plain")

@app.post("/api/txt-clean")
async def txt_clean(file: UploadFile = File(...), opts: str = Form("trim,blank,dup")):
    raw = _read_upload(file)
    for enc in ("utf-8", "utf-8-sig", "gbk", "utf-16"):
        try: text = raw.decode(enc); break
        except UnicodeDecodeError: continue
    else: text = raw.decode("utf-8", "replace")
    lines = text.split("\n")
    o = set(opts.split(","))
    if "trim" in o: lines = [l.strip() for l in lines]
    if "full2half" in o:
        table = {0xFF01+i: 0x21+i for i in range(94)}; table.update({0x3000: 0x20})
        lines = [l.translate(table) for l in lines]
    if "blank" in o: lines = [l for l in lines if l.strip()]
    if "dup" in o:
        seen = set(); outl = []
        for l in lines:
            if l not in seen: seen.add(l); outl.append(l)
        lines = outl
    return _b("\n".join(lines).encode(), "cleaned.txt", "text/plain")

@app.post("/api/txt-count")
async def txt_count(file: UploadFile = File(...)):
    raw = _read_upload(file)
    for enc in ("utf-8", "utf-8-sig", "gbk", "utf-16"):
        try: text = raw.decode(enc); break
        except UnicodeDecodeError: continue
    else: text = raw.decode("utf-8", "replace")
    words = len(re.findall(r"[\w]+", text, re.UNICODE))
    return {
        "chars": len(text), "charsNoSpace": len(re.sub(r"\s", "", text)),
        "words": words, "lines": text.count("\n")+1,
        "paras": len([p for p in re.split(r"\n\s*\n", text) if p.strip()]),
        "readMin": math.ceil(words/400*60/60),  # 400字/分钟→分钟
    }

# ---------- 实用 ----------
@app.post("/api/pass-gen")
def pass_gen(length: int = 16, upper: bool = True, lower: bool = True, digit: bool = True, symbol: bool = True, count: int = 5):
    pool = ""
    if upper: pool += string.ascii_uppercase
    if lower: pool += string.ascii_lowercase
    if digit: pool += string.digits
    if symbol: pool += "!@#$%^&*-_=+?"
    if not pool: pool = string.ascii_letters + string.digits
    return {"passwords": ["".join(secrets.choice(pool) for _ in range(length)) for _ in range(count)]}

@app.post("/api/hash-gen")
async def hash_gen(file: UploadFile = File(...)):
    import hashlib
    data = _read_upload(file)
    return {
        "md5": hashlib.md5(data).hexdigest(),
        "sha1": hashlib.sha1(data).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }

@app.post("/api/base64-io")
async def base64_io(file: UploadFile = File(...), mode: str = Form("encode")):
    data = _read_upload(file)
    if mode == "encode":
        out = base64.b64encode(data)
        return _b(out, "base64.txt", "text/plain")
    else:
        try: out = base64.b64decode(data, validate=False)
        except (binascii.Error, ValueError) as e:
            raise HTTPException(400, f"无效 Base64: {e}")
        return _b(out, "decoded.bin", "application/octet-stream")

# ---------- 二维码（纯 PIL 实现，无外部包） ----------
@app.post("/api/qr-gen")
def qr_gen(text: str = Form(...), size: int = Form(512), dark: str = Form("#111827"), light: str = Form("#ffffff")):
    # 简化实现：使用内置 segno？无 segno 则用 qrcode 库？都无 → 返回 501 提示装 segno
    try:
        import segno
    except ImportError:
        raise HTTPException(400, "服务器未安装 segno（二维码库）。运行: pip install segno")
    buf = io.BytesIO()
    qr = segno.make(text, error="m")
    try:
        scale = max(4, size // 33)
        qr.save(buf, kind="png", scale=scale, dark=dark, light=light, border=2)
    except TypeError:
        qr.save(buf, kind="png", scale=max(4, size//33), border=2)
    return _b(buf.getvalue(), "qrcode.png", "image/png")

# ---------- 音视频（ffmpeg 可用才开放） ----------
FFMPEG = None
def _ffmpeg():
    global FFMPEG
    if FFMPEG is not None: return FFMPEG
    import shutil, subprocess
    p = shutil.which("ffmpeg")
    if not p:
        # 常见备选路径
        for c in (r"C:\ffmpeg\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"):
            if Path(c).exists(): p = c; break
    FFMPEG = p
    return p

def _run_ff(args, inf: UploadFile) -> bytes:
    exe = _ffmpeg()
    if not exe: raise HTTPException(400, "服务器未安装 ffmpeg，音视频工具不可用")
    import subprocess
    data = _read_upload(inf)
    suffix = Path(inf.filename or "in.bin").suffix or ".bin"
    src = _save_temp(suffix); src.write_bytes(data)
    dst = _save_temp(".out")
    try:
        cmd = [exe, "-y", "-i", str(src)] + args + [str(dst)]
        r = subprocess.run(cmd, capture_output=True, timeout=120)
        if r.returncode != 0:
            err = r.stderr.decode("utf-8", "replace")[-400:]
            raise HTTPException(400, f"ffmpeg 失败: {err}")
        return dst.read_bytes()
    finally:
        for p in (src, dst):
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass

@app.post("/api/audio-cut")
async def audio_cut(file: UploadFile = File(...), start: float = Form(0), end: float = Form(0)):
    if end <= start: raise HTTPException(400, "end 必须大于 start")
    out = _run_ff(["-ss", str(start), "-t", str(end-start), "-c", "copy"], file)
    return _b(out, "clip" + (Path(file.filename or "a.mp3").suffix or ".mp3"), "audio/mpeg")

@app.post("/api/video-cut")
async def video_cut(file: UploadFile = File(...), start: float = Form(0), end: float = Form(0)):
    if end <= start: raise HTTPException(400, "end 必须大于 start")
    out = _run_ff(["-ss", str(start), "-t", str(end-start), "-c", "copy"], file)
    return _b(out, "clip" + (Path(file.filename or "v.mp4").suffix or ".mp4"), "video/mp4")

@app.post("/api/video2gif")
async def video2gif(file: UploadFile = File(...), start: float = Form(0), end: float = Form(3), width: int = Form(480), fps: int = Form(10)):
    if end <= start: raise HTTPException(400, "end 必须大于 start")
    exe = _ffmpeg()
    if not exe: raise HTTPException(400, "服务器未安装 ffmpeg")
    import subprocess
    data = _read_upload(file)
    src = _save_temp(Path(file.filename or "v.mp4").suffix or ".mp4"); src.write_bytes(data)
    dst = _save_temp(".gif")
    try:
        cmd = [exe, "-y", "-ss", str(start), "-t", str(end-start), "-i", str(src),
               "-vf", f"fps={fps},scale={width}:-1:flags=lanczos", "-loop", "0", str(dst)]
        r = subprocess.run(cmd, capture_output=True, timeout=120)
        if r.returncode != 0:
            raise HTTPException(400, "转 GIF 失败: " + r.stderr.decode("utf-8", "replace")[-300:])
        return _b(dst.read_bytes(), "clip.gif", "image/gif")
    finally:
        for p in (src, dst):
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass

@app.post("/api/audio-extract")
async def audio_extract(file: UploadFile = File(...)):
    out = _run_ff(["-vn", "-c:a", "libmp3lame", "-q:a", "2"], file)
    return _b(out, "audio.mp3", "audio/mpeg")

# ---------- 静态资源 ----------
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")

if __name__ == "__main__":
    _port = int(os.environ.get("PORT", "8768"))
    print(f"Toolbox 后端启动: http://0.0.0.0:{_port}/")
    uvicorn.run(app, host="0.0.0.0", port=_port, log_level="warning")
