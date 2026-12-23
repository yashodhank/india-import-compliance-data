"""Reviewed, product-scoped corrections backed by a superseding Gazette.

Do not infer an implementation date from a Scheme-I listing, the publication
date, or the order of rows on the BIS upcoming page.
"""
import re

ORDER = 'S.O. 6559(E)'
URL = 'https://egazette.gov.in/WriteReadData/2026/278410.pdf'
ISSUED = '2026-12-03'
MARCH = ('2027-03-01', '2027-06-01', '2027-09-01')
DECEMBER = ('2027-12-01', '2028-03-01', '2028-06-01')
# S.O. 6559(E), table rows 8–17, keyed by product, not by the BIS page serial.
# The BIS summary swaps IS 739 and IS 740 relative to the Gazette.
PREFIX = 'wrought aluminium and aluminium '
ROWS = {
    PREFIX + 'alloys, forging stock and forgings for general engineering purposes': ('734:1975', DECEMBER),
    PREFIX + 'alloy wire for general engineering purposes': ('739:1992', DECEMBER),
    PREFIX + 'alloy rivet stock for general engineering purposes': ('740:1977', DECEMBER),
    'wrought aluminium wire for electrical purposes': ('2067:1975', DECEMBER),
    PREFIX + 'alloy bars, rods and sections (for general engineering purposes)': ('733:1983', MARCH),
    PREFIX + 'alloy plate for general engineering purposes': ('736:1986', MARCH),
    PREFIX + 'alloy sheet and strip for general engineering purposes': ('737:2008', MARCH),
    PREFIX + 'alloys- extruded round tube and hollow section for general engineering purposes': ('1285:2002', MARCH),
    PREFIX + 'alloys for manufacture of utensils': ('21:1992', MARCH),
    PREFIX + 'alloy bars, rods, tubes, sections, plates and sheets for electrical applications': ('5082:1998', MARCH),
}
SWAPPED = {'739:1992': '740:1977', '740:1977': '739:1992'}
TIERS = ('general (excluding small and micro enterprises)', 'small enterprises', 'micro enterprises')
DATE_FIELD = re.compile(r'Enforcement date:\s*([^|]+)')
MARKER = ' | Gazette: ' + ORDER


def standard(code):
    return re.sub(r'\s+', '', re.sub(r'^IS\s*', '', code.strip().upper()))


def product(name):
    return ' '.join(name.casefold().split()).rstrip('.')


def key(row):
    return standard(row['is_codes']), product(row['product_name'])


def upcoming_date(notes, find_dates):
    hit = DATE_FIELD.search(notes)
    dates = find_dates(hit.group(1)) if hit else []
    return dates[0][2] if len(dates) == 1 else ''


def apply(row, page_date, find_dates):
    """Trust this reviewed order only for matching post-Gazette BIS rows.

    A later BIS summary with a different date or unexpected product/standard
    combination must not be overwritten by this fixed order.
    """
    code, name = key(row)
    entry = ROWS.get(name)
    if not entry or not page_date or page_date < ISSUED:
        return row
    expected, dates = entry
    if code not in (expected, SWAPPED.get(expected)) or upcoming_date(row['notes'], find_dates) != dates[0]:
        return row
    notes = row['notes'].split(MARKER, 1)[0]
    return dict(row, is_codes='IS ' + expected, notes=notes + MARKER + ' (' + URL + ')' +
                ' | Implementation by enterprise size: ' + '; '.join(tier + ' ' + date for tier, date in zip(TIERS, dates)))


def reviewed_dates(row):
    code, name = key(row)
    entry = ROWS.get(name)
    if entry and code == entry[0] and MARKER in row['notes']:
        return entry[1]
    return ()
