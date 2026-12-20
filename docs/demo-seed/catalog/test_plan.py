import copy,json,unittest
from pathlib import Path
from validate_plan import validate,product_payload,decide_create
P=json.loads((Path(__file__).parent/'catalog-demo-plan.json').read_text())
class PlanTest(unittest.TestCase):
 def test_shape(self): self.assertTrue(validate(P))
 def test_reject_transaction_link(self):
  x=copy.deepcopy(P);x['products'][0]['requestTemplate']['purchaseUrl']='https://example.com'
  with self.assertRaises(AssertionError): validate(x)
 def test_reject_fake_contact(self):
  x=copy.deepcopy(P);x['brands'][0]['phone']='0000000000'
  with self.assertRaises(AssertionError): validate(x)
 def test_missing_bindings(self):
  with self.assertRaises(KeyError): product_payload(P['products'][0],{}, {})
 def test_resolve_uuid_and_draft(self):
  r=product_payload(P['products'][0],{'demo-mam-lua':'11111111-1111-4111-8111-111111111111'},{'demo-dung-cu':'22222222-2222-4222-8222-222222222222'})
  self.assertNotIn('publicationStatus',r);self.assertEqual(decide_create(r,[],True),'CREATE_DRAFT')
  old={**r,'publicationStatus':'DRAFT'};self.assertEqual(decide_create(r,[old],True),'SKIP_IDENTICAL')
 def test_conflicts(self):
  r=P['categories'][0]['request']; old={**r,'name':'changed'}
  with self.assertRaises(ValueError): decide_create(r,[old])
  with self.assertRaises(ValueError): decide_create(r,[r,r])
 def test_no_publish(self):
  r={'slug':'nt-demo-x-v1','brandId':'x'}
  with self.assertRaises(ValueError): decide_create(r,[{**r,'publicationStatus':'PUBLISHED'}],True)
 def test_scope(self):
  r={'slug':'nt-demo-x-v1','brandId':'x'}
  self.assertEqual(decide_create(r,[{**r,'brandId':'y','publicationStatus':'DRAFT'}],True),'CREATE_DRAFT')
if __name__=='__main__': unittest.main()
