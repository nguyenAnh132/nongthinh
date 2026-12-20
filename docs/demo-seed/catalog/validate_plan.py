"""Offline-only fixture validation and API payload resolution. Never sends a request."""
import json,re,uuid
from pathlib import Path
FIELDS={'name','slug','sku','registrationNumber','manufacturerName','originCountry','shortDescription','description','ingredients','usageInstruction','dosageInstruction','safetyInstruction','storageInstruction','warning','form','unit','packageSpecification','purchaseUrl'}
def validate(plan):
    assert plan['format']=='nongthinh.catalog.demo-plan' and plan['version']==1
    assert plan['mode']=='OFFLINE_ONLY' and plan['liveWritesPerformed'] is False
    assert len(plan['brands'])==2 and len(plan['categories'])==2 and len(plan['products'])==12
    assert len({r['key'] for r in plan['brands']})==2
    brand_keys={b['key'] for b in plan['brands']}
    category_keys={c['key'] for c in plan['categories']}
    assert len(category_keys)==2
    for b in plan['brands']:
        assert b['state']=='CONCEPT_ONLY'
        assert not any(k in b for k in ['phone','taxCode','representativePhone','representativeEmail'])
    slugs=[]
    for c in plan['categories']:
        r=c['request']; assert r['parentId'] is None and r['displayOrder']>=0
        assert len(r['name'])<=150 and len(r['slug'])<=180
        assert 'DỮ LIỆU MẪU' in r['description']; slugs.append(r['slug'])
    for p in plan['products']:
        assert p['brandRef'] in brand_keys and p['categoryRef'] in category_keys
        assert p['expectedServerStatus']=='DRAFT'
        r=p['requestTemplate']; assert set(r)==FIELDS
        assert 'dữ liệu mẫu' in r['name'] and 'DỮ LIỆU MẪU' in r['warning']
        for k in ['purchaseUrl','registrationNumber','manufacturerName','originCountry','dosageInstruction','ingredients']: assert r[k] is None
        for k,n in {'name':255,'slug':280,'sku':100,'shortDescription':500,'unit':50}.items(): assert len(r[k])<=n
        slugs.append(r['slug'])
    assert len(set(slugs))==len(slugs)
    assert all(re.fullmatch(r'nt-demo-[a-z0-9-]+-v1',s) for s in slugs)
    return True

def product_payload(product, brand_users, categories):
    """Requires real authorized ROLE_BRAND user UUID and actual category UUID.
    This function validates UUID shape only, not authentication or authorization.
    """
    b=str(uuid.UUID(brand_users[product['brandRef']]))
    c=str(uuid.UUID(categories[product['categoryRef']]))
    assert b!='00000000-0000-0000-0000-000000000000'
    assert c!='00000000-0000-0000-0000-000000000000'
    r=product['requestTemplate']
    assert set(r)==FIELDS and product['expectedServerStatus']=='DRAFT'
    return {'brandId':b,'categoryId':c,**r}

def decide_create(payload, existing, product=False):
    """Needs complete authorized GET result including drafts. Never use public list.
    Existing dicts are normalized request-relevant values, not raw HTTP responses.
    Refuses differences; it does not update, delete, approve or publish.
    """
    matches=[r for r in existing if r.get('slug')==payload['slug'] and (not product or r.get('brandId')==payload['brandId'])]
    if len(matches)>1: raise ValueError('duplicate existing keys; manual review required')
    if not matches: return 'CREATE_DRAFT' if product else 'CREATE_CATEGORY'
    other=matches[0]
    if product and other.get('publicationStatus')!='DRAFT': raise ValueError('existing product is not a draft')
    if any(other.get(k)!=v for k,v in payload.items()): raise ValueError('existing record differs; do not overwrite')
    return 'SKIP_IDENTICAL'

if __name__=='__main__':
    validate(json.loads((Path(__file__).parent/'catalog-demo-plan.json').read_text()))
    print('VALID: 2 brand concepts, 2 category templates, 12 product draft templates; NO NETWORK/WRITES')
