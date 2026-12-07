import pytest

from pipeline import qco_gazette as gz
from pipeline import qco_register as qr
from pipeline import refresh as rf


BAR = 'Wrought aluminium and aluminium alloy bars, rods and sections (For General Engineering Purposes)'
WIRE = 'Wrought aluminium and aluminium alloy wire for general engineering purposes'
RIVET = 'Wrought aluminium and aluminium alloy rivet stock for general engineering purposes'


def row(product, code, note, status='upcoming'):
    return dict(product_name=product, is_codes='IS ' + code, notes=note, status=status,
                group='Upcoming QCOs', authority='DPIIT / BIS', source_url='https://www.bis.gov.in/',
                retrieved_on='2026-12-07')


def test_gazette_dates_and_citation_replace_conflicting_active_entry():
    upcoming = gz.apply(row(BAR, '733:1983', 'List serial 6 | Enforcement date: 01 March 2027'), '2026-12-04', qr.find_dates)
    active = row(BAR, '733:1983', 'QCO: previous order', 'active')
    other = row('Different product with same standard', '733:1983', 'QCO: unrelated order', 'active')
    data = {
        'qco_upcoming.csv': rf.csv_bytes(rf.A.COLS, [upcoming]),
        'isi_qco.csv': rf.csv_bytes(rf.A.COLS, [active, other]),
        'crs.csv': rf.csv_bytes(rf.A.COLS + ['enforcement_date'], [row('CRS sample', '1:2024', '', 'active')]),
    }
    register, events, products = qr.build(data, b'', {gz.URL: 'test-hash'})
    [r] = [r for r in register if r['title'] == BAR]
    [p] = [p for p in products if p['product_name'] == BAR]
    assert (p['status'], p['enforcement_date']) == ('upcoming', '2027-03-01')
    assert (r['first_date'], r['latest_date'], r['pdf_urls'], r['gazette_pdf_sha256']) == ('2027-03-01', '2027-09-01', gz.URL, 'test-hash')
    assert [(e['date'], e['text'], e['source_url']) for e in events if e['slug'] == r['slug']] == [
        (date, '%s: implementation for %s' % (gz.ORDER, tier), gz.URL)
        for tier, date in zip(gz.TIERS, ('2027-03-01', '2027-06-01', '2027-09-01'))]
    assert any(p['product_name'] == other['product_name'] and p['status'] == 'active' for p in products)


@pytest.mark.parametrize('name,source,official', [(WIRE, '740:1977', '739:1992'), (RIVET, '739:1992', '740:1977')])
def test_gazette_overrides_swapped_bis_wire_and_rivet_codes(name, source, official):
    future = row(name, source, 'Enforcement date: 01 December 2027')
    correct = gz.apply(future, '2026-12-04', qr.find_dates)
    assert correct['is_codes'] == 'IS ' + official
    assert gz.reviewed_dates(correct) == ('2027-12-01', '2028-03-01', '2028-06-01')
    assert gz.apply(correct, '2026-12-04', qr.find_dates) == correct
    assert gz.apply(future, '2026-10-22', qr.find_dates) == future
    newer = dict(future, notes='Enforcement date: 01 April 2028')
    assert gz.apply(newer, '2028-01-01', qr.find_dates) == newer
    other = dict(future, product_name='Another wire')
    assert gz.apply(other, '2026-12-04', qr.find_dates) == other


def test_large_documented_shrink_passes_but_mass_unexplained_disappearance_fails(tmp_path):
    ctx = rf.Ctx(tmp_path, '2026-12-07', False, None, True)
    old = [row('Product %d' % j, '123:2024', 'Enforcement date: 01 October 2026') for j in range(120)]
    ctx.stage.put('data/bis/isi_qco.csv', rf.csv_bytes(rf.A.COLS, [dict(r, status='active') for r in old[30:119]]))
    summary = {}
    new = rf.reconcile_upcoming(ctx, old, old[:30], summary)
    assert new[:30] == old[:30]
    assert len(new) == 31 and 'source_removed' in new[-1]['notes']
    assert rf.reconcile_upcoming(ctx, new, old[:30], {}) == new
    # Having only the same IS code is not sufficient, and new identities don't
    # offset lost prior coverage.
    ctx.stage.put('data/bis/isi_qco.csv', rf.csv_bytes(rf.A.COLS, [dict(old[30], status='active')]))
    fresh = [dict(r, product_name='Unrelated ' + r['product_name']) for r in old[30:90]]
    with pytest.raises(rf.Failure, match='unexplained shrink'):
        rf.reconcile_upcoming(ctx, old, old[:30] + fresh, {})


def test_older_or_inactive_evidence_cannot_retire_a_product(tmp_path):
    ctx = rf.Ctx(tmp_path, '2026-12-07', False, None, True)
    kept = row('Still listed', '123:2024', 'Enforcement date: 01 October 2026')
    future = row('Not yet effective', '124:2024', 'Enforcement date: 01 March 2027')
    gone = row('Uncertain', '125:2024', 'Enforcement date: 01 October 2026')
    ctx.stage.put('data/bis/isi_qco.csv', rf.csv_bytes(rf.A.COLS, [dict(future, status='active'), dict(gone, status='withdrawn')]))
    out = rf.reconcile_upcoming(ctx, [kept, dict(kept, product_name='Also listed'), future, gone],
                                [kept, dict(kept, product_name='Also listed')], {})
    assert all('source_removed' in r['notes'] for r in out[-2:])


def test_stale_scheme_i_cannot_explain_a_large_drop(tmp_path):
    ctx = rf.Ctx(tmp_path, '2026-12-07', False, None, True)
    old = [row('Product %d' % j, '123:2024', 'Enforcement date: 01 October 2026') for j in range(5)]
    ctx.stage.put('data/bis/isi_qco.csv', rf.csv_bytes(rf.A.COLS, [dict(r, status='active') for r in old]))
    with pytest.raises(rf.Failure, match='unexplained shrink'):
        rf.reconcile_upcoming(ctx, old, old[:1], {'lists': {'data/bis/isi_qco.csv': {'stale': True}}})
