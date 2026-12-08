import csv, io, re, html, warnings
from urllib.parse import urlsplit
from bs4 import BeautifulSoup, Comment
from PIL import Image, ImageOps
from .config import MAX_UPLOAD

PATTERNS = {'email':r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b', 'phone':r'(?<!\w)(?:\+91[- ]?)?[6-9]\d{9}(?!\w)|(?<!\w)\+\d{1,3}[ -]\d[\d ()-]{7,15}\d(?!\w)', 'aadhaar_candidate':r'(?<!\d)[2-9]\d{3}[ -]\d{4}[ -]\d{4}(?!\d)', 'card_candidate':r'(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)', 'secret':r'(?i)\b(?:api[_ -]?key|password|secret|token)\s*[:=]\s*[^\s,;<>]+'}

def redact(text):
    counts = {}
    for name, pattern in PATTERNS.items():
        text, n = re.subn(pattern, f'[REDACTED_{name.upper()}]', text)
        if n: counts[name] = n
    return text, counts

def clean_html(raw):
    soup = BeautifulSoup(raw, 'html.parser')
    for comment in soup.find_all(string=lambda t: isinstance(t, Comment)): comment.extract()
    for node in soup(['script','style','iframe','object','embed','svg','math','template','form','noscript','head']): node.decompose()
    allowed = {'p','h1','h2','h3','h4','ul','ol','li','a','strong','em','b','i','blockquote','br','hr','pre','code','table','thead','tbody','tr','th','td','div','span','img'}
    for node in list(soup.find_all(True)):
        if node.name not in allowed:
            node.unwrap(); continue
        href = node.get('href','') if node.name == 'a' else ''
        src = node.get('src','') if node.name == 'img' else ''
        alt = node.get('alt','') if node.name == 'img' else ''
        node.attrs = {}
        if node.name == 'img':
            if not re.fullmatch(r'/media/[1-9]\d*', src):
                node.decompose(); continue
            node['src'] = src
            node['alt'] = redact(alt)[0][:500]
            continue
        if href and not any(ord(c)<32 or c=='\\' for c in href):
            try:
                url = urlsplit(href)
                if url.scheme.lower() in ('http','https') and url.netloc or href.startswith('/') and not href.startswith('//') or href.startswith('#'):
                    node['href'] = href
            except ValueError: pass
    return str(soup)

def sanitize(raw):
    safe = BeautifulSoup(clean_html(raw), 'html.parser')
    total = {}
    for node in list(safe.find_all(string=True)):
        new, counts = redact(str(node))
        if counts: node.replace_with(new)
        for k,v in counts.items(): total[k] = total.get(k,0)+v
    for node in safe.find_all('a', href=True):
        _, counts = redact(node['href'])
        if counts: del node['href']
        for k,v in counts.items(): total[k] = total.get(k,0)+v
    return str(safe), total

def plain(raw): return BeautifulSoup(raw,'html.parser').get_text(' ',strip=True)
def slugify(s): return re.sub(r'[^a-z0-9]+','-',s.lower()).strip('-')[:220] or 'page'
def text_html(s): return ''.join('<p>'+html.escape(x)+'</p>' for x in s.splitlines() if x.strip())

def import_records(name, data):
    ext = name.lower().rsplit('.',1)[-1]
    title = name.rsplit('.',1)[0][:250]
    if ext == 'csv':
        rows = csv.DictReader(io.StringIO(data.decode('utf-8-sig')))
        if not rows.fieldnames or not {'title','body'}.issubset(rows.fieldnames): raise ValueError('CSV requires title and body columns')
        result = []
        for i,row in enumerate(rows):
            if i>=200: raise ValueError('Maximum 200 CSV rows per import')
            result.append({'title':row['title'] or 'Untitled','body':row['body'] or '', 'description':row.get('description') or '', 'tags':(row.get('tags') or '').split('|')})
        return result
    if ext in ('html','htm'): return [{'title':title,'body':data.decode('utf-8-sig')}]
    if ext == 'txt': return [{'title':title,'body':text_html(data.decode('utf-8-sig'))}]
    if ext == 'pdf':
        import pymupdf
        with pymupdf.open(stream=data,filetype='pdf') as doc:
            if len(doc)>100: raise ValueError('Maximum 100 PDF pages')
            text = '\n'.join(p.get_text() for p in doc)
        if not text.strip(): raise ValueError('No extractable PDF text; OCR is not supported')
        return [{'title':title,'body':text_html(text)}]
    if ext == 'docx':
        import zipfile
        from docx import Document
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(x.file_size for x in z.infolist())>40*1024*1024: raise ValueError('Expanded DOCX exceeds limit')
        doc = Document(io.BytesIO(data))
        text = '\n'.join([p.text for p in doc.paragraphs]+[' | '.join(c.text for c in row.cells) for table in doc.tables for row in table.rows])
        return [{'title':title,'body':text_html(text)}]
    raise ValueError('Supported formats: CSV, HTML, TXT, PDF, DOCX')

def optimize(data, max_width=1600, quality=82):
    Image.MAX_IMAGE_PIXELS = 20_000_000
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(data)) as source:
            if source.format not in ('PNG','JPEG','WEBP','GIF'): raise ValueError('Unsupported image format')
            image = ImageOps.exif_transpose(source).convert('RGBA' if 'A' in source.getbands() or 'transparency' in source.info else 'RGB')
            image.thumbnail((max_width,max_width))
            out = io.BytesIO(); image.save(out,'WEBP',quality=quality,method=4)
            return out.getvalue(), image.width, image.height
