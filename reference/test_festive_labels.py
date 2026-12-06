import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from PIL import Image
import zxingcpp

from festive_nutrition import calibration, festive
from generate_festive_labels import output_name

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SVG = '{http://www.w3.org/2000/svg}'
XLINK = '{http://www.w3.org/1999/xlink}'


def svg_text(path):
    return ' '.join(ET.parse(path).getroot().itertext())


class FestiveLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = {p['code']: p for p in json.loads((ROOT / 'reference/festive-label-inputs.json').read_text(encoding='utf-8'))['products']}
        cls.products = {p['code']: p for p in json.loads((ROOT / 'reference/RegulatoryLabels-Products.json').read_text(encoding='utf-8'))['products']}
        cls.nutrition = {p['code']: p for p in json.loads((ROOT / 'reference/RegulatoryLabels-Nutrition.json').read_text(encoding='utf-8'))['products']}
        cls.matrix = (ROOT / 'reference/RegulatoryLabels-ProductionMatrix.md').read_text(encoding='utf-8')

    def test_eight_labels_in_production_folder_at_template_size(self):
        self.assertEqual(len(self.inputs), 8)
        for product in self.inputs.values():
            label = ET.parse(ROOT / 'Regulatory' / output_name(product)).getroot()
            template = ET.parse(ROOT / 'Regulatory' / product['template']).getroot()
            self.assertEqual((label.get('width'), label.get('height')), (template.get('width'), template.get('height')))

    def test_print_ready_text_and_statutory_details(self):
        for product in self.inputs.values():
            text = svg_text(ROOT / 'Regulatory' / output_name(product))
            for banned in ('DRAFT', 'PENDING', 'NOT FOR PRINT', 'Van Houten'):
                self.assertNotIn(banned, text)
            for required in ('35, Parkview Apartment', '20826005005996', 'Net', 'MRP ₹', 'Best before', 'Batch',
                             product['allergens'], f'{self.products[product["code"]]["nutrition"]["energyKcal"]} kcal'):
                self.assertIn(required, text)

    def test_assets_linked_like_other_labels_and_qr_opens_website(self):
        for product in self.inputs.values():
            svg = ET.parse(ROOT / 'Regulatory' / output_name(product)).getroot()
            hrefs = {i.get(XLINK + 'href') or i.get('href') for i in svg.iter(SVG + 'image')}
            self.assertIn('WhatsApp-Order-QR.png', hrefs)
            self.assertIn('FSSAI_Logo-official.png', hrefs)
            preview = WORKSPACE / 'temp/festive-label-proofs' / output_name(product).replace('.svg', '.png')
            with Image.open(preview) as image:
                found = [r.text for r in zxingcpp.read_barcodes(image.convert('RGB'))]
            self.assertEqual(found, ['https://tranchebakery.in/breads.html'])

    def test_declarations(self):
        p = self.inputs
        for code in ('XS-001-R', 'XS-001-RL'):
            self.assertIn('CONTAINS ALCOHOL', p[code]['band'])
            self.assertIn('dark rum', p[code]['ingredients'])
        for code in ('XS-001-A', 'XS-001-AL'):
            self.assertIn('NO RUM USED', p[code]['band'])
            self.assertNotIn('rum', p[code]['ingredients'])
        for code in ('XS-001-R', 'XS-001-A', 'XS-001-RL', 'XS-001-AL'):
            self.assertIn('star anise', p[code]['ingredients'])
            self.assertIn('whole milk', p[code]['ingredients'])
            self.assertNotIn('water', p[code]['ingredients'])  # caramel water evaporates
        for code in ('XS-001-RL', 'XS-001-AL'):
            self.assertIn('cashews (tree nuts)', p[code]['ingredients'])
            self.assertIn('cashews', p[code]['allergens'])
            self.assertIn('dried orange', p[code]['ingredients'])
        self.assertIn('orange flavour', p['XS-002']['ingredients'])
        self.assertIn('soy', p['XS-004']['allergens'])
        self.assertIn('soy', p['XS-005']['allergens'])
        for product in p.values():
            for technical in ('lecithin', 'polyglycerol', 'vanillin', 'sugar syrup', 'INS ', 'nature-identical'):
                self.assertNotIn(technical, product['ingredients'])
        for product in p.values():
            for nut in ('walnuts', 'almonds', 'cashews'):
                if nut in product['ingredients']:
                    self.assertIn(f'{nut} (tree nuts)', product['ingredients'])

    def test_owner_keeping_times(self):
        storage = {code: ' '.join(p['storage']) for code, p in self.inputs.items()}
        for code in ('XS-001-R', 'XS-001-A', 'XS-001-RL', 'XS-001-AL', 'XS-003'):
            self.assertIn('2 weeks', storage[code])
        self.assertIn('5 days', storage['XS-002'])
        self.assertIn('4 days', storage['XS-005'])
        self.assertIn('1 week', storage['XS-004'])

    def test_reference_data_matches_calculation(self):
        calculated = festive()
        for code in self.inputs:
            self.assertEqual(self.products[code]['nutrition'], calculated[code])
            self.assertEqual(self.nutrition[code]['nutritionPer100g'], calculated[code])
            self.assertIn(f'| {code} |', self.matrix)

    def test_calculator_reproduces_published_labels(self):
        for code, published, mine in calibration(('BI-001', 'BW-001', 'TC-005')):
            self.assertLess(abs(mine['energyKcal'] - published['energyKcal']) / published['energyKcal'], 0.05, code)
            self.assertLess(abs(mine['fatG'] - published['fatG']), 1.5, code)


if __name__ == '__main__':
    unittest.main()
