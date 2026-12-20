"""Render only explicitly public demo fields into an isolated, static catalog."""
from html import escape
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[2] / 'apps/web/nongthinh/public/demo-catalog/index.html'
data = json.loads((HERE / 'catalog-demo-plan.json').read_text())
brands, categories, products = (data[k] for k in ('brands', 'categories', 'products'))
category_names = {c['key']: c['request']['name'].removesuffix(' — mẫu') for c in categories}
groups = {b['key']: [] for b in brands}
e = escape
for p in products:
    r = p['requestTemplate']
    assert p['expectedServerStatus'] == 'DRAFT' and not r['purchaseUrl']
    label = e(r['name'].removesuffix(' — dữ liệu mẫu'))
    detail = e(r['description'].split('\n\n', 1)[-1])
    cat = e(category_names[p['categoryRef']])
    groups[p['brandRef']].append(f'<li class="card"><span class="tag">{cat}</span><h3>{label}</h3><p>{detail}</p></li>')

nav, sections = [], []
for n,b in enumerate(brands,1):
    assert b['state'] == 'CONCEPT_ONLY'
    label = e(b['displayName'].split(' — ',1)[0])
    items = groups[b['key']]
    nav.append(f'<a href="#brand-{n}">{label} <span>{len(items)}</span></a>')
    sections.append(f'<section id="brand-{n}" aria-labelledby="brand-label-{n}"><div class="section-head"><h2 id="brand-label-{n}">{label}</h2><span class="tag">Thương hiệu hư cấu</span></div><ul class="grid">{"".join(items)}</ul></section>')

html = f'''<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, follow"><title>Danh mục demo | Nông Thịnh</title>
<link rel="icon" href="/favicon.ico"><link rel="stylesheet" href="/demo-catalog/demo.css">
</head><body><a class="skip" href="#main">Đến nội dung</a>
<header><div class="wrap top"><a href="/" aria-label="Trang chủ Nông Thịnh"><img src="/images/nongthinh_logo.png" width="40" height="40" alt="">Nông Thịnh</a><a href="/#pesticides">Về trang chủ <span aria-hidden="true">↗</span></a></div></header>
<main class="wrap" id="main"><div class="hero">
<p class="kicker"><span></span> PHIÊN BẢN MINH HỌA</p><h1>Danh mục demo</h1>
<p class="lead">Khám phá cách sản phẩm và thương hiệu sẽ được trình bày trên Nông Thịnh.</p>
<p class="note"><strong>Không bán hàng.</strong> Toàn bộ sản phẩm và thương hiệu trên trang là dữ liệu mẫu. Đây không phải gợi ý điều trị hay danh sách nhà cung cấp.</p>
</div><div class="browse"><p>{len(products)} sản phẩm mẫu · {len(brands)} thương hiệu hư cấu</p>
<nav aria-label="Chuyển tới thương hiệu mẫu">{"".join(nav)}</nav></div>{"".join(sections)}</main>
<footer><div class="wrap">Nông Thịnh <span>Danh mục minh họa · Tách riêng khỏi dữ liệu thật</span></div></footer></body></html>'''
OUTPUT.write_text(html, encoding='utf-8')
