"""Approximate per-100 g nutrition for the Christmas labels, from recipe weights and baked yield.

Same basis as every existing label: generic per-100 g ingredient data, recipe formula and an
estimated finished weight. Energy uses the FSSAI factors (4/4/9) plus 7 kcal/g for alcohol.
`calibration()` recomputes existing published labels so the table stays consistent with them.
"""
from __future__ import annotations

# protein, available carbohydrate, total sugars, added sugars, fat, saturated, trans, sodium mg, alcohol
INGREDIENTS = {
    'maida':            (10.4, 74.3, 0.3, 0.0, 0.8, 0.15, 0.0, 2, 0),
    'whole_flour':      (12.1, 64.2, 0.4, 0.0, 1.7, 0.3, 0.0, 2, 0),
    'vital_gluten':     (75.2, 13.8, 0.0, 0.0, 1.9, 0.3, 0.0, 29, 0),
    'butter':           (0.85, 0.06, 0.06, 0.0, 81.1, 51.4, 3.3, 11, 0),
    'condensed_milk':   (7.9, 54.4, 54.4, 43.5, 8.7, 5.5, 0.3, 127, 0),
    'sugar':            (0.0, 99.8, 99.8, 99.8, 0.0, 0.0, 0.0, 1, 0),
    'brown_sugar':      (0.1, 98.1, 97.0, 97.0, 0.0, 0.0, 0.0, 28, 0),
    'milk':             (3.2, 4.8, 4.8, 0.0, 3.6, 2.3, 0.1, 43, 0),
    'baking_powder':    (0.0, 28.0, 0.0, 0.0, 0.0, 0.0, 0.0, 10600, 0),
    'baking_soda':      (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 27360, 0),
    'salt':             (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 38758, 0),
    'vanilla':          (0.0, 12.7, 12.7, 12.7, 0.0, 0.0, 0.0, 9, 0),
    'cocoa':            (19.6, 11.5, 1.8, 0.0, 13.7, 8.1, 0.0, 21, 0),
    'dark_couverture':  (6.0, 47.0, 44.0, 44.0, 33.0, 20.0, 0.0, 15, 0),
    'white_couverture': (6.4, 54.0, 54.0, 48.0, 36.0, 22.0, 0.0, 80, 0),
    'walnuts':          (15.2, 7.0, 2.6, 0.0, 65.2, 6.1, 0.0, 2, 0),
    'almonds':          (21.2, 9.1, 4.4, 0.0, 49.9, 3.8, 0.0, 1, 0),
    'cashews':          (18.2, 27.0, 5.9, 0.0, 43.9, 7.8, 0.0, 12, 0),
    'raisins':          (3.1, 79.2, 59.2, 0.0, 0.5, 0.06, 0.0, 11, 0),
    'kimia_dates':      (1.8, 75.0, 66.5, 0.0, 0.15, 0.0, 0.0, 1, 0),
    'cranberries':      (0.1, 76.5, 65.0, 53.0, 1.1, 0.1, 0.0, 5, 0),
    'dried_orange':     (2.0, 60.0, 50.0, 0.0, 0.5, 0.0, 0.0, 10, 0),
    'orange_juice':     (0.7, 10.4, 8.4, 0.0, 0.2, 0.0, 0.0, 1, 0),
    'orange_zest':      (1.5, 14.0, 0.0, 0.0, 0.2, 0.0, 0.0, 3, 0),
    'spices':           (4.0, 27.0, 2.2, 0.0, 1.2, 0.3, 0.0, 10, 0),
    'yeast':            (40.4, 41.2, 0.0, 0.0, 7.6, 1.0, 0.0, 51, 0),
    'dark_rum':         (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1, 33.4),
    'cornflour':        (0.3, 91.3, 0.0, 0.0, 0.1, 0.0, 0.0, 9, 0),
    'water':            (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0),
    'flavouring':       (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0),
}

PLUM_BASE = {
    'maida': 105, 'butter': 65, 'condensed_milk': 90, 'sugar': 15, 'water': 15, 'brown_sugar': 5,
    'baking_powder': 2.5, 'baking_soda': 0.5, 'salt': 1, 'spices': 3, 'vanilla': 1,
    'walnuts': 15, 'almonds': 10, 'raisins': 70, 'kimia_dates': 15, 'cranberries': 15, 'orange_zest': 2,
}
LARGE_TOPPING = {'cranberries': 20, 'raisins': 40, 'kimia_dates': 15, 'dried_orange': 10, 'cashews': 10,
                 'almonds': 5, 'sugar': 10, 'orange_juice': 100}
BAKE_LOSS = 0.08  # tea-cake tins: about 410 g batter -> 375 g baked


def plum(rum: bool, large: bool) -> tuple[dict, float]:
    """Formula and estimated finished weight. Rum: 60 g soaks the fruit, 50 g is brushed on after baking."""
    batter = dict(PLUM_BASE, milk=30 if rum else 20)
    batter.update({'dark_rum': 60} if rum else {'orange_juice': 90})
    scale = 2 if large else 1
    formula = {k: v * scale for k, v in batter.items()}
    weight = sum(formula.values()) * (1 - BAKE_LOSS)
    post = {'dark_rum': 50 * scale} if rum else {}
    if large:
        # Simmered until the juice is absorbed: assume about half the juice water evaporates.
        post.update(LARGE_TOPPING)
        post.update({'dark_rum': post.get('dark_rum', 0) + 20} if rum else {})
        weight -= 50
    for key, grams in post.items():
        formula[key] = formula.get(key, 0) + grams
    weight += sum(post.values())
    return formula, weight


def products() -> dict[str, tuple[dict, float]]:
    tea = {'maida': 105, 'butter': 69, 'condensed_milk': 105, 'sugar': 23, 'milk': 63, 'baking_powder': 3,
           'salt': 1, 'vanilla': 1, 'flavouring': 1, 'orange_zest': 4, 'cranberries': 35}
    biscotti = {'maida': 105, 'sugar': 35, 'butter': 25, 'milk': 35, 'almonds': 20, 'cranberries': 20,
                'baking_soda': 1, 'salt': 1, 'vanilla': 1, 'orange_zest': 2}
    cookie = {'maida': 125, 'butter': 75, 'brown_sugar': 45, 'sugar': 20, 'milk': 20, 'cornflour': 8,
              'white_couverture': 50, 'cranberries': 20, 'vanilla': 2, 'baking_soda': 1, 'salt': 2}
    babka = {'maida': 151.8, 'whole_flour': 16.9, 'vital_gluten': 6.3, 'milk': 35, 'butter': 36, 'sugar': 14 + 20,
             'water': 61 + 20, 'yeast': 1.8, 'salt': 3.5, 'dark_couverture': 61, 'cocoa': 3.5, 'brown_sugar': 10.5}
    return {
        'XS-001-R': plum(rum=True, large=False),
        'XS-001-A': plum(rum=False, large=False),
        'XS-001-RL': plum(rum=True, large=True),
        'XS-001-AL': plum(rum=False, large=True),
        'XS-002': (tea, 375),
        'XS-003': (biscotti, 245 * 200 / 233),  # BI-001: 233 g dough -> 200 g twice-baked
        'XS-004': (cookie, 368 * 0.91),         # 55 g raw portions bake to about 50 g
        # 401 g dough loses about 10 %; about half the 40 g syrup is brushed on, its water mostly evaporates.
        'XS-005': ({k: (v - 20 if k == 'water' else v) for k, v in babka.items()}, 401.3 * 0.90 + 22),
    }


def per100(formula: dict, weight: float) -> dict:
    totals = [0.0] * 9
    for key, grams in formula.items():
        for i, value in enumerate(INGREDIENTS[key]):
            totals[i] += value * grams / 100
    p, c, s, a, f, sat, tr, na, alc = (t * 100 / weight for t in totals)
    return {
        'energyKcal': round(4 * p + 4 * c + 9 * f + 7 * alc),
        'proteinG': round(p, 1), 'carbohydrateG': round(c, 1),
        'totalSugarsG': round(s, 1), 'addedSugarsG': round(a, 1),
        'fatG': round(f, 1), 'saturatedFatG': round(sat, 1), 'transFatG': round(tr, 1),
        'sodiumMg': round(na),
    }


def festive() -> dict[str, dict]:
    return {code: per100(formula, weight) for code, (formula, weight) in products().items()}


ALIASES = {'castor_sugar': 'sugar', 'caster_sugar': 'sugar', 'lemon_essence': 'flavouring',
           'medium_cocoa': 'cocoa', 'dark_brown_cocoa': 'cocoa', 'syrup_sugar': 'sugar', 'white_flour': 'maida',
           'cinnamon': 'spices'}


def calibration(codes=('TC-001', 'TC-004', 'TC-005', 'BI-001', 'BW-001', 'BR-010')) -> list[tuple]:
    """(code, published, recalculated) for existing labels, using their stored formula and yield."""
    import json
    from pathlib import Path
    data = json.loads((Path(__file__).with_name('RegulatoryLabels-Nutrition.json')).read_text(encoding='utf-8'))
    rows = []
    for product in data['products']:
        if product['code'] in codes:
            formula = {ALIASES.get(k, k): v for k, v in product['formulaGrams'].items()}
            rows.append((product['code'], product['nutritionPer100g'], per100(formula, product['yieldGrams'])))
    return rows


if __name__ == '__main__':
    for code, published, mine in calibration():
        print(code, {k: (published[k], mine[k]) for k in published})
    for code, values in festive().items():
        print(code, values)
