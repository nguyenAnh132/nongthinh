from pathlib import Path
import hashlib,json,unittest,copy
ROOT=Path(__file__).parent
FIELDS={'postTypeId','topicId','content','locationText','visibility','status','cropTypeIds'}
def validate(data):
    assert data['format']=='nongthinh.initial-posts' and data['version']==1
    assert data['mode']=='PREPARED_ONLY' and data['target']=='original-nongthinh'
    assert data['endpoint']=='POST /api/v1/posts'
    assert len(data['records'])==4
    keys=set(); contents=set()
    for r in data['records']:
        assert set(r)=={'seedKey','contentSha256','request'}
        assert r['seedKey'] not in keys; keys.add(r['seedKey'])
        p=r['request']; assert set(p)==FIELDS
        assert p['postTypeId'] is None and p['topicId'] is None and p['locationText'] is None
        assert p['visibility']=='PUBLIC' and p['status']=='DRAFT' and p['cropTypeIds']==[]
        text=p['content']; assert isinstance(text,str) and text==text.strip()
        assert 1<=len(text.encode('utf-16-le'))//2<=2000
        assert text.startswith('[Nội dung mẫu] ') and '<' not in text and '>' not in text
        assert '\x00' not in text and not any(ord(c)<32 and c not in '\n\t' for c in text)
        digest=hashlib.sha256(text.encode()).hexdigest()
        assert r['contentSha256']==digest and digest not in contents; contents.add(digest)
    return True
class SeedValidation(unittest.TestCase):
    def setUp(self):self.d=json.loads((ROOT/'posts.seed.json').read_text())
    def test_manifest(self):self.assertTrue(validate(self.d))
    def test_duplicate_rejected(self):
        self.d['records'][1]=copy.deepcopy(self.d['records'][0])
        with self.assertRaises(AssertionError):validate(self.d)
    def test_over_limit_rejected(self):
        self.d['records'][0]['request']['content']='x'*2001
        with self.assertRaises(AssertionError):validate(self.d)
    def test_astral_utf16_limit(self):
        self.d['records'][0]['request']['content']='[Nội dung mẫu] '+'😀'*1000
        with self.assertRaises(AssertionError):validate(self.d)
    def test_author_injection_rejected(self):
        self.d['records'][0]['request']['authorUserId']='invented'
        with self.assertRaises(AssertionError):validate(self.d)
    def test_published_rejected(self):
        self.d['records'][0]['request']['status']='PUBLISHED'
        with self.assertRaises(AssertionError):validate(self.d)
    def test_tamper_rejected(self):
        self.d['records'][0]['request']['content']+=' changed'
        with self.assertRaises(AssertionError):validate(self.d)
    def test_rendered_text_rejects_markup(self):
        self.d['records'][0]['request']['content']='<script>bad</script>'
        with self.assertRaises(AssertionError):validate(self.d)
if __name__=='__main__':unittest.main()
