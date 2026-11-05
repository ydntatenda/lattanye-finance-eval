# Source check

Municipal Money API reachable. Cubes: aged_creditor, audit_opinions, municipalities, grants_v2, repmaint, repmaint_v2, financial_position_v2, bsheet, aged_debtor, uifwexp, capital_v2, demarcation_changes, cflow, incexp_v2, capital, incexp, cflow_v2, officials, aged_creditor_v2, conditional_grants, aged_debtor_v2

## uifwexp
Dimensions: ['demarcation', 'item', 'financial_year_end']
Measures: ['amount']
Sample rows:
```
[
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "item.code": "fruitless",
  "item.label": "Fruitless and Wasteful Expenditure",
  "financial_year_end.year": 2012,
  "amount": 164781000
 },
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "item.code": "fruitless",
  "item.label": "Fruitless and Wasteful Expenditure",
  "financial_year_end.year": 2013,
  "amount": 8080000
 },
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "item.code": "fruitless",
  "item.label": "Fruitless and Wasteful Expenditure",
  "financial_year_end.year": 2014,
  "amount": 21985787
 }
]
```

## audit_opinions
Dimensions: ['demarcation', 'financial_year_end', 'opinion']
Measures: []
Sample rows:
```
[
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "financial_year_end.year": 2011,
  "opinion.code": "adverse",
  "opinion.label": "Adverse opinion",
  "opinion.report_url": "http://mfma.treasury.gov.za/Documents/07.%20Audit%20Reports/2010-11/01.%20Metros/BUF%20Buffalo%20City/EC125%20Buffalo%20City%20Consolidated%20Audit%20Report%202010-11.pdf"
 },
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "financial_year_end.year": 2012,
  "opinion.code": "qualified",
  "opinion.label": "Qualified",
  "opinion.report_url": "http://mfma.treasury.gov.za/Documents/07.%20Audit%20Reports/2011-12/01.%20Metros/BUF%20Buffalo%20City/BUF%20Buffalo%20City%20Consolidated%20Audit%20Report%202011-12.pdf"
 },
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "financial_year_end.year": 2013,
  "opinion.code": "qualified",
  "opinion.label": "Qualified",
  "opinion.report_url": "http://mfma.treasury.gov.za/Documents/07.%20Audit%20Reports/2012-13/01.%20Metros/BUF%20Buffalo%20City/BUF%20Buffalo%20City%20Audit%20report%202012-13.pdf"
 }
]
```

## municipalities
Dimensions: ['municipality']
Measures: ['area']
Sample rows:
```
[
 {
  "municipality.demarcation_code": "BUF",
  "municipality.name": "Buffalo City",
  "municipality.long_name": "Buffalo City, Eastern Cape",
  "municipality.parent_code": "EC",
  "municipality.province_name": "Eastern Cape",
  "municipality.province_code": "EC",
  "municipality.category": "A",
  "municipality.miif_category": "A",
  "municipality.postal_address_1": "PO BOX 134",
  "municipality.postal_address_2": "EAST LONDON",
  "municipality.postal_address_3": "5200",
  "municipality.street_address_1": "Trust Bank Centre",
  "municipality.street_address_2": "C/O Oxford & North Street",
  "municipality.street_address_3": "East London",
  "municipality.street_address_4": "5200",
  "municipality.phone_number": "043 705 2000",
  "municipality.fax_number": "043 743 8568",
  "municipality.url": "http://Www.Buffalocity.Gov.Za",
  "area": 975255
 },
 {
  "municipality.demarcation_code": "CPT",
  "municipality.name": "Cape Town",
  "municipality.long_name": "Cape Town, Western Cape",
  "municipality.parent_code": "WC",
  "municipality.province_name": "Western Cape",
  "municipality.province_code": "WC",
  "municipality.category": "A",
  "municipality.miif_category": "A",
  "municipality.postal_address_1": "PRIVATE BAG X9181",
  "municipality.postal_address_2": "CAPE TOWN",
  "municipality.postal_address_3": "8000",
  "municipality.street_address_1": "Civic Centre",
  "municipality.street_address_2": "12 Hertzog Boulevard",
  "municipality.street_address_3": "Cape Town",
  "municipality.street_address_4": "8001",
  "municipality.phone_number": "021 400 1111",
  "municipality.fax_number": " ",
  "municipality.url": "http://www.capetown.gov.za",
  "area": 4772846
 },
 {
  "municipality.demarcation_code": "DC1",
  "municipality.name": "West Coast",
  "municipality.long_name": "West Coast, Western Cape",
  "municipality.parent_code": "WC",
  "municipality.province_name": "Western Cape",
  "municipality.province_code": "WC",
  "municipality.category": "C",
  "municipality.miif_category": "C1",
  "municipality.postal_address_1": "PO BOX 242",
  "municipality.postal_address_2": "MOORREESBURG",
  "municipality.postal_address_3": "7310",
  "municipality.street_address_1": "58 Long Street",
  "municipality.street_address_2": "Moorreesburg",
  "municipality.street_address_3": "7310",
  "municipality.street_address_4": "7310",
  "municipality.phone_number": "022 433 8400",
  "municipality.fax_number": "086 692 6113",
  "municipality.url": "http://www.westcoastdm.co.za",
  "area": 497394
 }
]
```

## incexp_v2
Dimensions: ['demarcation', 'function', 'item', 'financial_year_end', 'period_length', 'financial_period', 'amount_type']
Measures: ['amount']
Sample rows:
```
[
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "function.code": "1110",
  "function.label": "Mayor and Council",
  "function.category_label": "Municipal governance and administration",
  "function.subcategory_label": "Executive and council",
  "item.code": "1600",
  "item.label": "Operational Revenue",
  "item.position_in_return_form": 18,
  "item.return_form_structure": "line_item",
  "item.composition": "",
  "financial_year_end.year": 2018,
  "period_length.length": "year",
  "financial_period.period": 2018,
  "amount_type.code": "AUDA",
  "amount_type.label": "Audited Actual",
  "amount": 102157
 },
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "function.code": "1110",
  "function.label": "Mayor and Council",
  "function.category_label": "Municipal governance and administration",
  "function.subcategory_label": "Executive and council",
  "item.code": "1600",
  "item.label": "Operational Revenue",
  "item.position_in_return_form": 18,
  "item.return_form_structure": "line_item",
  "item.composition": "",
  "financial_year_end.year": 2018,
  "period_length.length": "year",
  "financial_period.period": 2018,
  "amount_type.code": "PAUD",
  "amount_type.label": "Pre-audit",
  "amount": 102157
 },
 {
  "demarcation.code": "BUF",
  "demarcation.label": "Buffalo City",
  "function.code": "1110",
  "function.label": "Mayor and Council",
  "function.category_label": "Municipal governance and administration",
  "function.subcategory_label": "Executive and council",
  "item.code": "1600",
  "item.label": "Operational Revenue",
  "item.position_in_return_form": 18,
  "item.return_form_structure": "line_item",
  "item.composition": "",
  "financial_year_end.year": 2019,
  "period_length.length": "year",
  "financial_period.period": 2019,
  "amount_type.code": "AUDA",
  "amount_type.label": "Audited Actual",
  "amount": 8339
 }
]
```

Auditor-General report PDFs: report link field = opinion.report_url; 0 of 5 sampled PDFs have a text layer.
WARNING: no sampled Auditor-General PDF has extractable text. t2_audit will probably fall short and be dropped by the pre-registered rule.

Terms: Municipal Money data is subject to https://municipaldata.treasury.gov.za/terms. Read them before publishing.

## incexp_v2 (t3_budget)
Annual period_length value: year
Amount types: ACT = Actual; ADJB = Adjusted Budget; AUDA = Audited Actual; IBY1 = Forecast 1 year ahead of budget year; IBY2 = Forecast 2 years ahead of budget year; ITY1 = ITY1; ITY2 = ITY2; ORGB = Original Budget; PAUD = Pre-audit; RAUD = Restructured Audit; TABB = Tabled Budget
Financial years with annual figures: [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]

| Year | Municipalities with ADJB | with AUDA | with both |
|---|---|---|---|
| 2018 | 0 | 239 | 0 |
| 2019 | 0 | 231 | 0 |
| 2020 | 251 | 241 | 235 |
| 2021 | 256 | 245 | 244 |
| 2022 | 254 | 245 | 242 |
| 2023 | 251 | 240 | 236 |
| 2024 | 252 | 246 | 243 |
| 2025 | 0 | 246 | 0 |
| 2026 | 255 | 0 | 0 |

Best year 2021: 257 municipalities, 243 with 10 or more items having both an adjusted budget and an audited actual.

## Result
All sources usable.