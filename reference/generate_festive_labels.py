"""Build the print-ready Christmas regulatory labels into Stickers/Regulatory (normal sticker workflow).

Outputs production SVGs that link the shared assets (logo, FSSAI, ordering QR) like every other label,
updates the reference data files, and writes a root-local review PDF plus preview PNGs. Printer PNGs
are rendered on the print machine with Convert-SvgFoldersToPrinterPng.ps1, never here.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from PIL import ImageFont
import pymupdf
import resvg_py

from festive_nutrition import per100, products as formulas

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
REGULATORY = ROOT / 'Regulatory'
REFERENCE = ROOT / 'reference'
INPUT = REFERENCE / 'festive-label-inputs.json'
PREVIEW = WORKSPACE / 'temp/festive-label-proofs'
PDF = WORKSPACE / 'FestiveSpecials/Christmas-Label-Proofs.pdf'
PRODUCTS = REFERENCE / 'RegulatoryLabels-Products.json'
NUTRITION = REFERENCE / 'RegulatoryLabels-Nutrition.json'
MATRIX = REFERENCE / 'RegulatoryLabels-ProductionMatrix.md'
SVG = 'http://www.w3.org/2000/svg'
XLINK = 'http://www.w3.org/1999/xlink'
ET.register_namespace('', SVG)
ET.register_namespace('xlink', XLINK)
OLIVE, BROWN, ALERT = '#6e7750', '#5a3e2b', '#9c342b'
ADDRESS = '35, Parkview Apartment, Sector 15, Gurgaon, Haryana 122001, India'


def node(tag, attrs=None, value=None):
    result = ET.Element(f'{{{SVG}}}{tag}', {k: str(v) for k, v in (attrs or {}).items()})
    result.text = value
    return result


def font(size, bold=False):
    return ImageFont.truetype(f'C:/Windows/Fonts/arial{"bd" if bold else ""}.ttf', size=size)


def text(parent, x, y, value, size=20, max_width=920, **attrs):
    # Every line is measured against its design zone so nothing can spill off the label.
    assert font(size, attrs.get('font-weight') == '700').getlength(value) <= max_width, f'Text exceeds zone: {value}'
    parent.append(node('text', {'x': x, 'y': y, 'font-size': size, **attrs}, value))


def wrapped(parent, x, y, value, width, size, leading, **attrs):
    measure = font(size, attrs.get('font-weight') == '700')
    lines, line = [], ''
    # Split on plain spaces only, so the no-break space keeps "INS 500(ii)" together.
    for word in value.replace('INS 500', 'INS\u00a0500').split(' '):
        candidate = f'{line} {word}'.strip()
        if line and measure.getlength(candidate) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    lines.append(line)
    for index, line in enumerate(lines):
        text(parent, x, y + index * leading, line, size, width, **attrs)
    return y + (len(lines) - 1) * leading


def nutrition_rows(n):
    return [('Energy', f'{n["energyKcal"]} kcal'), ('Protein', f'{n["proteinG"]} g'),
            ('Carbohydrate', f'{n["carbohydrateG"]} g'),
            ('Total sugars / Added sugars', f'{n["totalSugarsG"]} g / {n["addedSugarsG"]} g'),
            ('Total fat', f'{n["fatG"]} g'), ('Saturated fat / Trans fat', f'{n["saturatedFatG"]} g / {n["transFatG"]} g'),
            ('Sodium', f'{n["sodiumMg"]} mg')]


def portrait(product, nutrition, cross_contact):
    template = ET.parse(REGULATORY / product['template']).getroot()
    biscotti = product['layout'] == 'biscotti'
    height = 1427 if biscotti else 1500
    root = node('svg', dict(template.attrib))
    root.append(node('title', {'id': 'title'}, f'TRANCHE {product["name"]} regulatory label'))
    root.append(node('description', {'id': 'description'},
                     f'Christmas regulatory label for {product["name"]} with recipe-based approximate nutrition.'))
    root.append(node('rect', {'width': 1000, 'height': height, 'fill': '#faf7f2'}))
    root.append(node('rect', {'x': 20, 'y': 20, 'width': 960, 'height': height - 40, 'rx': 8, 'fill': 'none', 'stroke': BROWN, 'stroke-width': 2}))
    group = node('g', {'fill': '#2b2b2b', 'font-family': 'Arial, Helvetica, sans-serif'})
    root.append(group)
    original = template.find(f'{{{SVG}}}g')
    for child in list(original)[:2]:  # brand name lines
        group.append(deepcopy(child))
    group.append(deepcopy(next(e for e in original if e.get('transform') == 'translate(895 50)')))  # vegetarian mark
    text(group, 40, 151, product['name'], 38, fill=BROWN, **{'font-weight': '700', 'font-family': "Georgia, 'Times New Roman', serif"})
    text(group, 40, 183, product['description'], 19)
    alert = product['alert']
    group.append(node('rect', {'x': 40, 'y': 202, 'width': 920, 'height': 36, 'fill': '#f3e5dc' if alert else '#eef0e4'}))
    text(group, 50, 226, product['band'], 19, 900, fill=ALERT if alert else OLIVE, **{'font-weight': '700'})
    text(group, 40, 269, 'INGREDIENTS', 17, fill=OLIVE, **{'font-weight': '700', 'letter-spacing': '1.5'})
    end = wrapped(group, 40, 297, product['ingredients'], 920, 19, 24)
    assert end <= 465, f'Ingredient zone overflow: {product["code"]}'
    # Short ingredient lists pull the rest of the declarations up; the footer stays put.
    rest = node('g', {'transform': f'translate(0 {min(0, end + 44 - 497)})'})
    group.append(rest)
    text(rest, 40, 497, 'ALLERGEN INFORMATION', 17, fill=OLIVE, **{'font-weight': '700', 'letter-spacing': '1.5'})
    text(rest, 40, 525, product['allergens'], 20, **{'font-weight': '700'})
    text(rest, 40, 553, cross_contact, 18)
    text(rest, 40, 590, 'NUTRITION INFORMATION', 17, fill=OLIVE, **{'font-weight': '700', 'letter-spacing': '1.5'})
    text(rest, 960, 590, 'Approximate values per 100 g', 18, **{'text-anchor': 'end'})
    rest.append(node('rect', {'x': 40, 'y': 603, 'width': 920, 'height': 238, 'fill': '#fff', 'stroke': BROWN, 'stroke-width': 1.5}))
    for i, (label, value) in enumerate(nutrition_rows(nutrition)):
        y = 631 + i * 33
        if i:
            rest.append(node('line', {'x1': 40, 'y1': y - 23, 'x2': 960, 'y2': y - 23, 'stroke': '#eadfce', 'stroke-width': 1}))
        text(rest, 78 if '/' in label else 58, y, label, 20)
        text(rest, 940, y, value, 20, **{'text-anchor': 'end'})
    text(rest, 40, 878, 'STORAGE', 17, fill=OLIVE, **{'font-weight': '700', 'letter-spacing': '1.5'})
    for i, line in enumerate(product['storage']):
        text(rest, 40, 906 + i * 27, line, 19)
    box = 906 + len(product['storage']) * 27 - 8
    # The biscotti template's footer starts at y=1140, so its storage must stay on one line.
    assert box + 169 <= (1125 if biscotti else 1175), f'Batch box overlaps footer: {product["code"]}'
    rest.append(node('rect', {'x': 40, 'y': box, 'width': 920, 'height': 169, 'rx': 5, 'fill': '#fff', 'stroke': BROWN, 'stroke-width': 1.5}))
    text(rest, 60, box + 31, f'BATCH DETAILS · {product["pack"]}', 18, fill=OLIVE, **{'font-weight': '700'})
    text(rest, 60, box + 70, 'Batch / Lot ____________     Packed on ______________', 21)
    text(rest, 60, box + 110, 'Best before ____________     Net Qty. __________ g', 21)
    text(rest, 60, box + 149, 'MRP ₹ __________ (inclusive of all taxes)', 21)
    group.append(deepcopy(template.find(f'.//{{{SVG}}}g[@id="ordering-footer"]')))
    return root


def jar(product, nutrition):
    root = ET.parse(REGULATORY / product['template']).getroot()
    root.find(f'{{{SVG}}}title').text = f'Tranché {product["name"].lower()} — jar body label'
    root.find(f'{{{SVG}}}desc').text = '256 by 72 mm jar body label, with declarations, product panel and website ordering QR.'
    panel = root.find(f'.//{{{SVG}}}g[@id="product-section"]')
    words = list(panel.iter(f'{{{SVG}}}text'))
    for item, value in zip(words, ['HANDMADE', 'Cranberry', '& White Chocolate', 'COOKIES', product['description']]):
        item.text = value
    # Same cookie artwork as the chocolate jar, with ivory chunks and cranberry accents.
    cookie = root.find(f'.//{{{SVG}}}g[@id="chunk-cookie"]')
    for inner in cookie.findall(f'{{{SVG}}}g'):
        inner.set('fill', '#f4e4bb' if inner.get('fill') == BROWN else '#9c3d46')
    details = root.find(f'.//{{{SVG}}}g[@id="details-section"]')
    for child in list(details):
        details.remove(child)
    width = 720
    text(details, 880, 1025, 'THE DETAILS', 25, width, fill=OLIVE, **{'font-weight': '700', 'letter-spacing': '2'})
    text(details, 880, 1058, 'INGREDIENTS', 18, width, fill=OLIVE, **{'font-weight': '700'})
    y = wrapped(details, 880, 1082, product['ingredients'], width, 18, 22)
    y = wrapped(details, 880, y + 28, product['allergens'], width, 18, 22, **{'font-weight': '700'})
    text(details, 880, y + 30, 'NUTRITION per 100 g (approximate)', 18, width, fill=OLIVE, **{'font-weight': '700'})
    n = nutrition
    for i, line in enumerate([
            f'Energy {n["energyKcal"]} kcal · Protein {n["proteinG"]} g · Carbohydrate {n["carbohydrateG"]} g',
            f'Total sugars {n["totalSugarsG"]} g (added {n["addedSugarsG"]} g) · Total fat {n["fatG"]} g',
            f'Saturated fat {n["saturatedFatG"]} g · Trans fat {n["transFatG"]} g · Sodium {n["sodiumMg"]} mg']):
        text(details, 880, y + 54 + i * 22, line, 18, width)
    y += 54 + 2 * 22
    text(details, 880, y + 26, product['storage'][0], 18, width)
    y += 40
    details.append(node('path', {'d': f'M880 {y}H1600', 'stroke': '#c69c6d', 'stroke-width': 2}))
    text(details, 880, y + 30, 'Net qty. ______ g      Batch ______________', 20, width)
    text(details, 880, y + 58, 'Packed on __________   Best before __________', 20, width)
    text(details, 880, y + 86, 'MRP ₹ __________ (inclusive of all taxes)', 20, width)
    text(details, 880, y + 118, 'MANUFACTURED & PACKED BY TRANCHE', 17, width, fill=OLIVE, **{'font-weight': '700'})
    text(details, 880, y + 142, ADDRESS, 18, width)
    details.append(node('image', {'x': 880, 'y': y + 152, 'width': 130, 'height': 54, 'href': 'FSSAI_Logo-official.png',
                                  f'{{{XLINK}}}href': 'FSSAI_Logo-official.png', 'preserveAspectRatio': 'xMidYMid meet'}))
    text(details, 1025, y + 186, 'Lic. No. 20826005005996', 20, 575)
    text(details, 880, y + 230, 'Made in a kitchen that also handles tree nuts, soy, sesame and other seeds.', 17, width)
    assert y + 230 <= 1660, 'Jar details overflow'
    return root


def write_like(path: Path, content: str):
    """Keep the file's existing line endings so git shows only real changes."""
    crlf = path.exists() and b'\r\n' in path.read_bytes()
    path.write_bytes((content.replace('\n', '\r\n') if crlf else content).encode('utf-8'))


def update_reference_data(records):
    codes = {r['code'] for r in records}
    products = json.loads(PRODUCTS.read_text(encoding='utf-8'))
    products['products'] = [p for p in products['products'] if p['code'] not in codes] + [
        {'code': r['code'], 'name': r['name'], 'season': 'Christmas', 'description': r['description'],
         'ingredients': r['ingredients'], 'allergens': r['allergens'], 'pack': r['pack'],
         'yieldGrams': r['yield'], 'nutrition': r['nutrition']} for r in records]
    write_like(PRODUCTS, json.dumps(products, indent=2, ensure_ascii=False) + '\n')
    nutrition = json.loads(NUTRITION.read_text(encoding='utf-8'))
    nutrition['products'] = [p for p in nutrition['products'] if p['code'] not in codes] + [
        {'code': r['code'], 'yieldGrams': r['yield'], 'formulaGrams': r['formula'], 'nutritionPer100g': r['nutrition']}
        for r in records]
    write_like(NUTRITION, json.dumps(nutrition, indent=2, ensure_ascii=False) + '\n')
    lines = [line for line in MATRIX.read_text(encoding='utf-8').splitlines()
             if not line.startswith('| XS-') and not line.startswith('- Christmas labels')]
    rows = [f'| {r["code"]} | {r["name"]} | {r["yield"]} g* | {n["energyKcal"]} | {n["proteinG"]} | {n["carbohydrateG"]} | '
            f'{n["totalSugarsG"]} / {n["addedSugarsG"]} | {n["fatG"]} | {n["saturatedFatG"]} / {n["transFatG"]} | {n["sodiumMg"]} |'
            for r in records for n in [r['nutrition']]]
    anchor = next(i for i, line in enumerate(lines) if line.startswith('| BI-002 '))
    lines[anchor + 1:anchor + 1] = rows
    note = ('- Christmas labels (XS-*) are calculated by `festive_nutrition.py` from the locked recipes: tea-cake tins lose about 8% '
            'in the bake, rum cakes add the 50 g brushed rum (alcohol counted at 7 kcal/g), the large cakes add the glazed fruit '
            'topping with about half its juice evaporated, biscotti use the BI-001 dough-to-baked ratio and the babka loaf keeps '
            'about half its finishing syrup. Yields marked `*` are estimates; net quantity is weighed at packing.')
    boundary = next(i for i, line in enumerate(lines) if line.startswith('## Release Boundary'))
    lines[boundary - 1:boundary - 1] = [note]
    write_like(MATRIX, '\n'.join(lines) + '\n')


def output_name(product):
    if product['layout'] == 'cookie_jar':
        return f'JarLabel-{product["slug"]}-Body.svg'
    return f'RegulatoryLabel-{product["code"]}-{product["slug"]}.svg'


def generate():
    data = json.loads(INPUT.read_text(encoding='utf-8'))
    prices = json.loads((WORKSPACE / 'Costing/festive-inputs.json').read_text(encoding='utf-8'))['approved_prices']
    cross_contact = json.loads(PRODUCTS.read_text(encoding='utf-8'))['sharedCrossContact']
    recipes = formulas()
    outputs = {output_name(p) for p in data['products']}
    protected = {p: hashlib.sha256(p.read_bytes()).digest() for folder in ('Regulatory', 'Regulatory-png')
                 for p in (ROOT / folder).glob('*') if p.is_file() and p.name not in outputs}
    PREVIEW.mkdir(parents=True, exist_ok=True)
    pdf = pymupdf.open()
    records = []
    for product in data['products']:
        formula, weight = recipes[product['code']]
        nutrition = per100(formula, weight)
        svg = jar(product, nutrition) if product['layout'] == 'cookie_jar' else portrait(product, nutrition, cross_contact)
        filename = output_name(product)
        payload = ET.tostring(svg, encoding='unicode', xml_declaration=True)
        write_like(REGULATORY / filename, payload + '\n')
        width_mm, height_mm = (float(svg.get(k).removesuffix('mm')) for k in ('width', 'height'))
        png = resvg_py.svg_to_bytes(svg_string=payload, dpi=300, resources_dir=str(REGULATORY),
                                    width=round(width_mm / 25.4 * 300), height=round(height_mm / 25.4 * 300))
        (PREVIEW / filename.replace('.svg', '.png')).write_bytes(png)
        price = prices[product['recipe_code']]
        if isinstance(price, dict):
            price = price[product['size_key']][product['price_key']]
        landscape = width_mm > height_mm
        page = pdf.new_page(width=842 if landscape else 595, height=595 if landscape else 842)
        page.insert_text((32, 32), f'TRANCHE CHRISTMAS LABEL - {filename}', fontsize=11, color=(0.35, 0.24, 0.17))
        page.insert_text((32, 52), f'{product["code"]} | {product["pack"]} | {width_mm:g} x {height_mm:g} mm | price INR {price}', fontsize=10)
        page.insert_image(pymupdf.Rect(30, 70, page.rect.width - 30, page.rect.height - 30), stream=png, keep_proportion=True)
        records.append({**product, 'file': filename, 'nutrition': nutrition, 'yield': round(weight),
                        'formula': {k: round(v, 1) for k, v in formula.items()}})
    pdf.save(PDF, deflate=True)
    pdf.close()
    update_reference_data(records)
    for path, digest in protected.items():
        assert hashlib.sha256(path.read_bytes()).digest() == digest, f'Existing label changed: {path}'
    print(f'Wrote {len(records)} Christmas labels to {REGULATORY}, review PDF {PDF}')
    for r in records:
        print(f'  {r["file"]}: {r["yield"]} g basis, {r["nutrition"]["energyKcal"]} kcal/100 g')


if __name__ == '__main__':
    generate()
