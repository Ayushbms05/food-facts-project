"""Bounded read-only search over the existing OFF catalogue."""
import unicodedata

MAX_QUERY = 80
MAX_PAGE = 50
MIN_ID = -(2**63)
MAX_ID = 2**63 - 1

class SearchInputError(ValueError):
    pass


def search_statement(q, scope='all', nova=None, india_only=False, limit=20, after_id=None):
    if not isinstance(q, str) or len(q) > MAX_QUERY or any(unicodedata.category(c).startswith('C') for c in q):
        raise SearchInputError('invalid query')
    q = q.strip()
    run = longest = 0
    for c in q:
        run = run + 1 if c.isalnum() else 0
        longest = max(longest, run)
    if longest < 3 or scope not in ('all', 'name', 'brand'):
        raise SearchInputError('invalid query or scope')
    if nova is not None and (type(nova) is not int or not 1 <= nova <= 4):
        raise SearchInputError('invalid NOVA filter')
    if type(india_only) is not bool or type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise SearchInputError('invalid filter or limit')
    if after_id is not None and (type(after_id) is not int or not MIN_ID <= after_id <= MAX_ID):
        raise SearchInputError('invalid cursor')
    # Literal substring semantics: escape wildcard characters before binding.
    pattern = '%' + q.replace('!', '!!').replace('%', '!%').replace('_', '!_') + '%'
    clauses = ['p.obsolete IS NOT TRUE']
    params = []
    terms = {'name': "p.product_name ILIKE %s ESCAPE '!'", 'brand': "p.brands ILIKE %s ESCAPE '!'"}
    fields = ('name', 'brand') if scope == 'all' else (scope,)
    clauses.append('(' + ' OR '.join(terms[f] for f in fields) + ')')
    params.extend([pattern] * len(fields))
    if nova is not None:
        clauses.append('p.recorded_nova = %s'); params.append(nova)
    if india_only:
        clauses.append('p.india_tagged IS TRUE')
    if after_id is not None:
        clauses.append('p.record_id > %s'); params.append(after_id)
    params.append(limit + 1)
    # Limit the records before joining the audited barcode-conflict table.
    # Search summaries never resolve conflicting barcodes to a single product.
    sql = '''SELECT s.*, (b.gtin14 IS NOT NULL) AS barcode_conflict
FROM (
    SELECT p.record_id, p.gtin14, left(p.product_name, 300) AS product_name,
           left(p.brands, 300) AS brands, p.recorded_nova, p.india_tagged
    FROM catalogue.off_products p
    WHERE ''' + ' AND '.join(clauses) + '''
    ORDER BY p.record_id
    LIMIT %s
) s
LEFT JOIN catalogue.barcode_conflicts b ON s.gtin14 = b.gtin14
ORDER BY s.record_id'''
    return sql, tuple(params)


def page(rows, limit):
    if len(rows) > limit + 1:
        raise RuntimeError('unexpected row count')
    items = [dict(r) for r in rows[:limit]]
    keys = [r['record_id'] for r in rows]
    if any(a >= b for a, b in zip(keys, keys[1:])):
        raise RuntimeError('unexpected record ordering')
    more = len(rows) > limit
    return {'status': 'ok', 'items': items, 'has_more': more,
            'next_after_id': items[-1]['record_id'] if more else None}
