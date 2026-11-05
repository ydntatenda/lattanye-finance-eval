# Five examples of each task type (held-out split)

## t4_payroll-heldout-00000 (payroll-set_b-0)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may contain separators such as spaces, dashes or other punctuation; compare digits only. Dates may be written in different formats.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; then every paid ID number, digits only, in sorted order; then every paid account number, digits only, in sorted order; then, from those sorted lists, the ID numbers paid to more than one PERSAL number and the accounts paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Community Safety
Pay period end: 2025-08-31

HR register:
persal_no,appointment_date,name,termination_date,department,id_number
81629308,18 November 2007,"Cele, Kagiso",,Community Safety,980729.5601.081
85306138,12 December 2009,"Moloi, Palesa",,Community Safety,631217.3871.081
96201626,08 March 2007,"Moloi, Themba",,Community Safety,941104.1486.085
29502059,17 December 2015,"Petersen, Karabo",,Community Safety,690924.8103.182
16041212,21 August 2020,"Botha, Busisiwe",,Community Safety,741231.8884.186
59941252,11 January 2004,"Maseko, Ayanda",,Community Safety,780301.1016.185
37493943,08 February 2021,"Petersen, Refilwe",,Community Safety,740328.7192.180
50171896,10 February 2002,"Jacobs, Karabo",,Community Safety,710107.8671.087
16688929,23 August 2004,"Jacobs, Tshepo",,Community Safety,760821.7153.082
97094186,21 June 2009,"Mabaso, Andile",,Community Safety,960106.2958.182
85364985,21 April 2019,"Sithole, Palesa",,Community Safety,650730.9762.183
55295024,28 January 2003,"van der Merwe, Pieter",,Community Safety,650428.3093.081
99827928,03 February 2017,"Ntuli, Lindiwe",,Community Safety,700216.9063.186
47595813,21 October 2019,"Mabaso, Thabo",,Community Safety,630731.9463.082
44526379,14 April 2001,"Zulu, Kagiso",,Community Safety,670221.7736.086
22237535,09 August 2021,"Maseko, Palesa",,Community Safety,740916.5674.181
83169526,06 July 2013,"Moloi, Andile",,Community Safety,890305.8364.081
74427119,03 July 2019,"Jacobs, Sibusiso",,Community Safety,980811.3798.083
78565469,10 October 2014,"Venter, Themba",,Community Safety,660829.5179.182
47869826,06 May 2011,"Mabaso, Johan",,Community Safety,690802.6390.185
19365613,19 August 2023,"Ndlovu, Andile",,Community Safety,941220.2677.082
40818060,28 October 2021,"Sithole, Zanele",,Community Safety,600831.3953.082
62127053,27 October 2008,"Shabalala, Sipho",,Community Safety,650310.3121.189
20701613,16 June 2005,"Jacobs, Andile",,Community Safety,990429.6380.185
90153646,27 February 2014,"Ntuli, Sipho",,Community Safety,720829.7661.185
88935465,11 October 2022,"Cele, Pieter",,Community Safety,770529.5019.183
43637231,04 October 2018,"Mabaso, Anele",,Community Safety,951228.5384.181
24008466,29 September 2006,"Jacobs, Andile",,Community Safety,890604.9471.188
91290540,08 July 2011,"Khumalo, Palesa",,Community Safety,720707.6433.188
10699808,10 June 2011,"Nkosi, Zanele",,Community Safety,751109.8330.086
21474940,16 December 2024,"Nko
```

Gold answer:
```json
{
 "ghost_employees": [],
 "duplicate_id_numbers": [],
 "duplicate_bank_accounts": [],
 "paid_after_termination": []
}
```

## t4_payroll-heldout-00001 (payroll-set_b-1)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may contain separators such as spaces, dashes or other punctuation; compare digits only. Dates may be written in different formats.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; then every paid ID number, digits only, in sorted order; then every paid account number, digits only, in sorted order; then, from those sorted lists, the ID numbers paid to more than one PERSAL number and the accounts paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Community Safety
Pay period end: 2025-07-31

HR register:
persal_no,id_number,name,termination_date,department,appointment_date
63748239,620820.3294.189,"Zulu, Refilwe",30 December 2024,Community Safety,18 May 2022
10615142,840821.1759.185,"Maseko, Precious",,Community Safety,29 April 2006
26620521,780130.9028.086,"Petersen, Andile",,Community Safety,10 August 2011
27024297,650425.8027.080,"Moloi, Sibusiso",,Community Safety,09 November 2022
92208296,900530.1581.088,"Radebe, Lerato",,Community Safety,21 June 2017
69680125,980918.5917.080,"Pillay, Anele",,Community Safety,20 August 2006
39412355,620718.8789.189,"Mokoena, Andile",,Community Safety,14 October 2007
97492989,931020.4597.086,"Jacobs, Kagiso",,Community Safety,24 July 2022
30323768,710614.3215.182,"Molefe, Lerato",,Community Safety,08 February 2010
43706330,850206.5740.182,"Govender, Sibusiso",,Community Safety,15 June 2009
39400245,620908.7541.182,"Molefe, Tshepo",,Community Safety,03 August 2006
33812852,630202.3198.082,"Shabalala, Karabo",,Community Safety,18 December 2008
31065583,901202.6111.183,"Ndlovu, Thabo",,Community Safety,25 August 2010
69578943,811129.2475.081,"Govender, Zanele",,Community Safety,20 May 2021
11664261,650828.1054.086,"Moloi, Khanyisile",,Community Safety,18 February 2006
24008894,960528.2441.085,"Mahlangu, Willem",,Community Safety,19 March 2021
86500910,791116.4697.188,"Ndlovu, Lindiwe",,Community Safety,01 April 2017
64040149,831005.1236.185,"Petersen, Thabo",,Community Safety,26 March 2012
40637912,640806.1039.086,"Cele, Palesa",,Community Safety,13 June 2009
13881905,710820.3092.188,"Naidoo, Thabo",,Community Safety,08 June 2018
39218315,971212.5797.085,"Sithole, Zanele",,Community Safety,07 March 2003
58240540,881209.3174.183,"Govender, Kagiso",27 March 2025,Community Safety,16 November 2005
89682652,770430.8704.188,"Mthembu, Mpho",,Community Safety,10 September 2008
45751927,620101.3830.185,"van der Merwe, Anele",,Community Safety,23 March 2013
20519177,851113.5287.082,"Botha, Willem",,Community Safety,09 June 2023
20209315,981022.9539.187,"Ndlovu, Pieter",,Community Safety,07 February 2021
94739317,670807.6605.189,"Maseko, Sipho",,Community Safety,15 September 2004
83227699,830626.2806.188,"Khumalo, Themba",,Community Safety,17 April 2001
64678953,710819.0542.088,"Khumalo, Zanele",,Community Safety,05 January 2007
16837117,981013.6512.186,"Sithole, Nomvula",,Community Safety,09 Decem
```

Gold answer:
```json
{
 "ghost_employees": [
  "22601155",
  "79592948"
 ],
 "duplicate_id_numbers": [
  "28555143",
  "30323768",
  "43767094",
  "57977572",
  "89923269",
  "96441049"
 ],
 "duplicate_bank_accounts": [
  "68375095",
  "86630719"
 ],
 "paid_after_termination": [
  "16300337",
  "52125168"
 ]
}
```

## t4_payroll-heldout-00002 (payroll-set_b-2)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may contain separators such as spaces, dashes or other punctuation; compare digits only. Dates may be written in different formats.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; then every paid ID number, digits only, in sorted order; then every paid account number, digits only, in sorted order; then, from those sorted lists, the ID numbers paid to more than one PERSAL number and the accounts paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Community Safety
Pay period end: 2025-02-28

HR register:
persal_no,id_number,department,appointment_date,name,termination_date
19873090,910606.8898.085,Community Safety,13 December 2004,"Mthembu, Andile",
37680520,870407.6799.088,Community Safety,30 January 2016,"Mthembu, Zanele",
44104163,731201.3462.082,Community Safety,17 December 2014,"Moloi, Karabo",
49251134,910301.5206.181,Community Safety,15 November 2022,"Ndlovu, Busisiwe",
39054991,861219.8005.187,Community Safety,11 November 2018,"Nkosi, Khanyisile",
59058224,861122.5881.081,Community Safety,05 June 2008,"Ndlovu, Karabo",
55628028,971116.2702.180,Community Safety,25 May 2011,"Mokoena, Kagiso",
93876594,910427.9359.088,Community Safety,03 October 2019,"Shabalala, Palesa",
25689573,690430.4390.187,Community Safety,17 August 2017,"Dlamini, Naledi",09 October 2024
64844039,950801.7562.185,Community Safety,28 January 2014,"Nkosi, Anele",
28467867,930317.7272.183,Community Safety,07 December 2012,"Jacobs, Johan",
77002573,750106.0781.085,Community Safety,30 October 2023,"Petersen, Refilwe",
86121695,791128.5092.087,Community Safety,13 August 2015,"Shabalala, Kagiso",
52895982,771213.8859.189,Community Safety,04 August 2008,"Shabalala, Willem",
17930421,610421.5026.083,Community Safety,24 September 2013,"Sithole, Johan",
19447925,621012.9811.088,Community Safety,11 January 2022,"van der Merwe, Naledi",
58022714,810122.0214.181,Community Safety,15 April 2006,"Venter, Johan",
11572894,830325.3793.186,Community Safety,24 June 2020,"Dlamini, Naledi",
54828550,980810.7079.086,Community Safety,05 October 2006,"Pillay, Willem",
60815302,840817.5900.080,Community Safety,26 January 2011,"Mahlangu, Johan",
88899779,600420.2508.186,Community Safety,09 November 2011,"Moloi, Sibusiso",
40561298,870314.3833.086,Community Safety,14 May 2021,"Jacobs, Pieter",
74275404,690328.3280.187,Community Safety,03 December 2001,"Nkosi, Andile",
34664590,800908.1499.082,Community Safety,13 August 2020,"van der Merwe, Precious",
45162329,801002.8946.185,Community Safety,16 February 2006,"Sithole, Themba",
64130994,601127.9723.085,Community Safety,15 September 2007,"Botha, Ayanda",
53492188,760724.9601.084,Community Safety,27 July 2022,"Nkosi, Tshepo",
26061395,890118.0868.086,Community Safety,18 March 2019,"Venter, Nomvula",
43034213,911218.0052.189,Community Safety,13 December 2005,"Khumalo, Anele",
88462445,941119.9802.182,Community Safety,07 August 
```

Gold answer:
```json
{
 "ghost_employees": [
  "72084562"
 ],
 "duplicate_id_numbers": [],
 "duplicate_bank_accounts": [
  "27130974",
  "29870568",
  "41649957",
  "45162329",
  "54828550",
  "60308946",
  "61160226",
  "78782313",
  "82776348",
  "88899779"
 ],
 "paid_after_termination": [
  "13571218",
  "26269537",
  "41793538",
  "91130374"
 ]
}
```

## t4_payroll-heldout-00003 (payroll-set_b-3)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may contain separators such as spaces, dashes or other punctuation; compare digits only. Dates may be written in different formats.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; then every paid ID number, digits only, in sorted order; then every paid account number, digits only, in sorted order; then, from those sorted lists, the ID numbers paid to more than one PERSAL number and the accounts paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Treasury
Pay period end: 2025-10-31

HR register:
persal_no,appointment_date,department,termination_date,id_number,name
53165322,09 July 2024,Treasury,,890806.2641.184,"Khumalo, Sibusiso"
34047320,25 March 2007,Treasury,,671120.2487.084,"Mabaso, Anele"
47996191,18 March 2018,Treasury,,641008.0286.086,"Mabaso, Themba"
11517501,17 September 2003,Treasury,,990423.1050.083,"Mthembu, Mpho"
51224676,03 September 2021,Treasury,,790103.5661.083,"Ndlovu, Khanyisile"
76633507,09 September 2024,Treasury,,610714.0445.088,"Moloi, Busisiwe"
15140090,29 July 2007,Treasury,,681208.9827.184,"Jacobs, Bongani"
83849485,15 January 2016,Treasury,,700615.8112.086,"Mabaso, Busisiwe"
42619668,13 January 2018,Treasury,,761201.8010.087,"Radebe, Bongani"
47311828,10 October 2012,Treasury,,681027.6110.083,"Nkosi, Bongani"
41337356,17 February 2004,Treasury,,730417.6793.080,"Mabaso, Ayanda"
98858877,25 July 2020,Treasury,,671009.5840.086,"Moloi, Sibusiso"
28036960,26 June 2004,Treasury,,990521.3279.186,"Mthembu, Nomvula"
49019670,15 April 2018,Treasury,,630404.4076.081,"Jacobs, Pieter"
60682226,17 April 2020,Treasury,27 February 2025,810904.0882.186,"Shabalala, Mpho"
72129765,23 April 2014,Treasury,,790928.4973.083,"Sithole, Thabo"
96214960,08 March 2006,Treasury,,601111.5181.084,"Pillay, Nomvula"
72176820,10 February 2018,Treasury,,880208.5966.183,"Sithole, Zanele"
38415594,30 May 2007,Treasury,,811229.9061.189,"Sithole, Refilwe"
98921136,08 November 2021,Treasury,,880229.6261.184,"Pillay, Naledi"
98832604,28 January 2012,Treasury,02 June 2025,960526.0767.188,"Naidoo, Andile"
17989887,21 September 2010,Treasury,,660211.5790.088,"Pillay, Mpho"
92115265,27 April 2014,Treasury,,740906.3631.085,"Shabalala, Sipho"
34070343,09 August 2008,Treasury,,930226.4225.187,"Shabalala, Themba"
81501760,14 December 2003,Treasury,,670504.1181.080,"Govender, Andile"
85509600,23 January 2002,Treasury,,620703.7798.084,"Shabalala, Andile"
47050645,23 December 2004,Treasury,,780715.6931.082,"Molefe, Busisiwe"
33139200,03 July 2004,Treasury,,810626.7370.085,"Shabalala, Lindiwe"
46342643,31 August 2012,Treasury,,841018.3600.181,"Pillay, Andile"
57273325,28 February 2025,Treasury,,761025.7479.187,"Ntuli, Pieter"
29151770,20 April 2007,Treasury,,920919.7243.080,"Mabaso, Ayanda"
44816125,15 July 2018,Treasury,,900206.0115.182,"Shabalala, Ayanda"
82245147,01 July 2004,Treasury,,821228.1136.088,"Zulu, Naledi"
30615390,25 September 
```

Gold answer:
```json
{
 "ghost_employees": [],
 "duplicate_id_numbers": [
  "13426935",
  "28036960",
  "29151770",
  "41337356",
  "51437903",
  "55264244"
 ],
 "duplicate_bank_accounts": [],
 "paid_after_termination": [
  "14567788",
  "19833607",
  "38705016"
 ]
}
```

## t4_payroll-heldout-00004 (payroll-set_b-4)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may contain separators such as spaces, dashes or other punctuation; compare digits only. Dates may be written in different formats.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; then every paid ID number, digits only, in sorted order; then every paid account number, digits only, in sorted order; then, from those sorted lists, the ID numbers paid to more than one PERSAL number and the accounts paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Agriculture
Pay period end: 2025-02-28

HR register:
persal_no,name,termination_date,id_number,appointment_date,department
60584088,"Shabalala, Precious",,691029.2925.082,05 May 2011,Agriculture
24494575,"Mabaso, Mpho",,721101.6708.188,17 November 2002,Agriculture
53226571,"Molefe, Thabo",,971120.6092.184,23 June 2012,Agriculture
85216721,"Mokoena, Tshepo",,960619.8369.089,16 January 2002,Agriculture
70708629,"Maseko, Naledi",,720307.3638.085,15 January 2021,Agriculture
10806200,"Naidoo, Thabo",,950115.7103.084,14 September 2018,Agriculture
64954062,"Zulu, Themba",07 September 2024,940601.8165.084,09 December 2001,Agriculture
64276156,"Cele, Zanele",,990909.7086.089,20 March 2014,Agriculture
27938742,"Venter, Kagiso",,920719.8243.182,19 April 2021,Agriculture
82769574,"Ndlovu, Busisiwe",,930120.2192.186,24 November 2009,Agriculture
59963486,"Radebe, Johan",24 March 2024,940216.9797.189,29 September 2011,Agriculture
85324424,"Nkosi, Khanyisile",,811120.4022.088,03 February 2008,Agriculture
34796905,"Pillay, Ayanda",,830329.9504.183,07 September 2001,Agriculture
93952636,"Govender, Nomvula",,831112.4606.081,25 November 2002,Agriculture
49586593,"Moloi, Andile",,860608.6335.086,04 November 2004,Agriculture
17967467,"van der Merwe, Karabo",,610307.0747.080,21 February 2022,Agriculture
98376795,"Molefe, Karabo",,710730.2598.087,14 April 2023,Agriculture
78896548,"Ntuli, Kagiso",,900426.1238.185,06 October 2007,Agriculture
83779502,"Venter, Precious",,971209.9431.083,11 October 2019,Agriculture
92340660,"Mokoena, Willem",,810625.1187.180,13 September 2000,Agriculture
56273136,"Ndlovu, Ayanda",,790624.6356.183,10 October 2008,Agriculture
56503787,"Mahlangu, Busisiwe",13 October 2024,750711.5365.188,01 November 2016,Agriculture
82049170,"Jacobs, Thabo",,650415.4313.188,30 July 2016,Agriculture
39655401,"Ndlovu, Palesa",,820825.7175.183,24 October 2015,Agriculture
42580344,"Mahlangu, Themba",,780224.3021.088,10 July 2019,Agriculture
38857806,"Botha, Naledi",,790331.6572.187,23 February 2023,Agriculture
25630003,"Mthembu, Mpho",,600831.2989.186,22 December 2017,Agriculture
43620684,"Radebe, Bongani",,890420.3736.181,29 May 2001,Agriculture
21047959,"Venter, Naledi",,600329.5866.089,12 February 2022,Agriculture
73994868,"Shabalala, Karabo",16 October 2024,720331.6974.081,10 December 2016,Agriculture
25079723,"Pillay, Precious",,720506.4929.084,26 July 2004,Agriculture
87779747,"Dlamini, 
```

Gold answer:
```json
{
 "ghost_employees": [
  "55705787",
  "81773577",
  "97781939"
 ],
 "duplicate_id_numbers": [],
 "duplicate_bank_accounts": [],
 "paid_after_termination": [
  "53553700"
 ]
}
```

## t1_uifw-heldout-00000 (KZN282)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: uMhlathuze

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,0.00
2021,irregular,Irregular Expenditure,,12480823.00
2021,unauthorised,Unauthorised Expenditure,,0.00
2022,fruitless,Fruitless and Wasteful Expenditure,,0.00
2022,irregular,Irregular Expenditure,,0.00
2022,unauthorised,Unauthorised Expenditure,,0.00
2023,fruitless,Fruitless and Wasteful Expenditure,,0.00
2023,irregular,Irregular Expenditure,,405057.00
2023,unauthorised,Unauthorised Expenditure,,0.00
2024,fruitless,Fruitless and Wasteful Expenditure,,0.00
2024,irregular,Irregular Expenditure,,0.00
2024,unauthorised,Unauthorised Expenditure,,0.00

Question: What was the amount reported for "Fruitless and Wasteful Expenditure" in financial year 2022/23?
```

Gold answer:
```json
{
 "value": 0.0
}
```

## t1_uifw-heldout-00001 (MP301)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Albert Luthuli

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,122284.00
2021,irregular,Irregular Expenditure,,16189484.00
2021,unauthorised,Unauthorised Expenditure,,9859613.00
2022,fruitless,Fruitless and Wasteful Expenditure,,16634.00
2022,irregular,Irregular Expenditure,,62838995.00
2022,unauthorised,Unauthorised Expenditure,,0.00
2023,fruitless,Fruitless and Wasteful Expenditure,,10777.00
2023,irregular,Irregular Expenditure,,42672831.00
2023,unauthorised,Unauthorised Expenditure,,0.00
2024,fruitless,Fruitless and Wasteful Expenditure,,7830.00
2024,irregular,Irregular Expenditure,,1907634.00
2024,unauthorised,Unauthorised Expenditure,,0.00

Question: What was the amount reported for "Irregular Expenditure" in financial year 2023/24?
```

Gold answer:
```json
{
 "value": 1907634.0
}
```

## t1_uifw-heldout-00002 (LIM341)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Musina

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,61569.00
2021,irregular,Irregular Expenditure,,23182105.00
2021,unauthorised,Unauthorised Expenditure,,0.00
2022,fruitless,Fruitless and Wasteful Expenditure,,12993.00
2022,irregular,Irregular Expenditure,,31296247.00
2022,unauthorised,Unauthorised Expenditure,,18927447.00
2023,fruitless,Fruitless and Wasteful Expenditure,,0.00
2023,irregular,Irregular Expenditure,,33278971.00
2023,unauthorised,Unauthorised Expenditure,,0.00
2024,fruitless,Fruitless and Wasteful Expenditure,,1483528.00
2024,irregular,Irregular Expenditure,,22584093.00
2024,unauthorised,Unauthorised Expenditure,,8688945.00

Question: What was the amount reported for "Irregular Expenditure" in financial year 2022/23?
```

Gold answer:
```json
{
 "value": 33278971.0
}
```

## t1_uifw-heldout-00003 (KZN284)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: uMlalazi

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,1275.00
2021,irregular,Irregular Expenditure,,35138579.00
2021,unauthorised,Unauthorised Expenditure,,0.00
2022,fruitless,Fruitless and Wasteful Expenditure,,28835.00
2022,irregular,Irregular Expenditure,,18708663.00
2022,unauthorised,Unauthorised Expenditure,,25543807.00
2023,fruitless,Fruitless and Wasteful Expenditure,,0.00
2023,irregular,Irregular Expenditure,,8126128.00
2023,unauthorised,Unauthorised Expenditure,,13193765.00
2024,fruitless,Fruitless and Wasteful Expenditure,,0.00
2024,irregular,Irregular Expenditure,,1441602.00
2024,unauthorised,Unauthorised Expenditure,,7546942.00

Question: By how much did the amount reported for "Fruitless and Wasteful Expenditure" change from financial year 2020/21 to 2021/22? Give 2021/22 minus 2020/21.
```

Gold answer:
```json
{
 "value": 27560.0
}
```

## t1_uifw-heldout-00004 (KZN254)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Dannhauser

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,0.00
2021,irregular,Irregular Expenditure,,21639030.00
2021,unauthorised,Unauthorised Expenditure,,0.00
2022,fruitless,Fruitless and Wasteful Expenditure,,400000.00
2022,irregular,Irregular Expenditure,,76462420.00
2022,unauthorised,Unauthorised Expenditure,,37743376.00
2023,fruitless,Fruitless and Wasteful Expenditure,,34376.00
2023,irregular,Irregular Expenditure,,4196372.00
2023,unauthorised,Unauthorised Expenditure,,64654101.00
2024,fruitless,Fruitless and Wasteful Expenditure,,81609.00
2024,irregular,Irregular Expenditure,,26398193.00
2024,unauthorised,Unauthorised Expenditure,,28824865.00

Question: By how much did the amount reported for "Irregular Expenditure" change from financial year 2020/21 to 2022/23? Give 2022/23 minus 2020/21.
```

Gold answer:
```json
{
 "value": -17442658.0
}
```

## t3_budget-heldout-00000 (WC011)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Before the flags, write your check of every row in "work", one line per row: audited actual minus adjusted budget, that difference as a percentage of the absolute adjusted budget, and the verdict.

Reply with only a JSON object:
{"work": "...", "above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: Matzikama
Financial year: 2020/21

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,136980860.00,134019408.00,123617564.00
0400,Service charges - Water,30729633.00,28430421.00,23178349.00
0500,Service charges - Waste Water Management,17500638.00,17760225.00,17638097.00
0600,Service charges - Waste Management,18826965.00,19590485.00,19305234.00
0700,Sale of Goods and Rendering of Services,4824424.00,4674424.00,3283573.00
0800,Agency services,4198302.00,4498302.00,3731181.00
1000,Interest earned from Receivables,4538293.00,123164.00,38535.00
1100,Interest earned from Current and Non Current Assets,2100379.00,600379.00,285401.00
1400,Rental from Fixed Assets,2198864.00,1852864.00,1714240.00
1500,Licence or permits,57880.00,57880.00,10697.00
1600,Operational Revenue,1403207.00,1553207.00,2620064.00
1800,Property rates,62331625.00,60311625.00,52729677.00
2000,"Fines, penalties and forfeits",17363223.00,9363223.00,7985870.00
2100,Licences or permits,987202.00,987202.00,1104470.00
2200,Transfer and subsidies - Operational,88491550.00,84127284.00,82297948.00
2300,Interest Receivables,756826.00,5343.00,-2081.00
2600,Gains on Disposal of Fixed and Intangible Assets,,552250.00,158410.00
2700,Other Gains,52250.00,,14490276.00
3100,Employee related costs,169419523.00,167747269.00,166637118.00
3200,Remuneration of councillors,7245113.00,7163243.00,7263938.00
3300,Bulk purchases - electricity,94262390.00,107934285.00,110707673.00
3400,Inventory consumed,34827946.00,16932730.00,11923327.00
3500,Debt impairment,7935946.00,5882158.00,18881040.00
3600,"Depreciation, Amortisation and Impairment",16949979.00,20339979.00,19638833.00
3700,"Interest, Dividends and Rent on Land",8114553.00,9380553.00,10658931.00
3800,Contracted services,17532735.00,14543837.00,12164257.00
3900,Transfers and subsidies,1404643.00,1924667.00,1614474.00
4000,Irrecoverable debts written off,11003846.00,4657634.00,2599370.00
4100,Operational Cost and Other Cost,33573199.00,29572889.00,24737425.00
4200,Disposal of Fixed and Intangible Assets,,,360157.00
4300,Other Losses,,,22206.00
4600,Transfers and subsidies - capital (monetary allocations),84197450.00,72174108.00,53139766.00
4700,Transfers and subsidies - capital (in-kind),6000000.00,,

```

Gold answer:
```json
{
 "above_budget": [
  "1600",
  "3500",
  "3700"
 ],
 "below_budget": [
  "0400",
  "0700",
  "1800",
  "2000",
  "3400",
  "3800",
  "4000",
  "4100",
  "4600"
 ]
}
```

## t3_budget-heldout-00001 (LIM344)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Before the flags, write your check of every row in "work", one line per row: audited actual minus adjusted budget, that difference as a percentage of the absolute adjusted budget, and the verdict.

Reply with only a JSON object:
{"work": "...", "above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: Makhado
Financial year: 2022/23

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,496726000.00,528726000.00,371261780.00
0500,Service charges - Waste Water Management,,,866.00
0600,Service charges - Waste Management,14410002.00,14249002.00,14401819.00
0700,Sale of Goods and Rendering of Services,871104.00,871104.00,795457.00
1000,Interest earned from Receivables,30540000.00,39318000.00,14272417.00
1100,Interest earned from Current and Non Current Assets,6731000.00,9056000.00,9569147.00
1300,Rent on Land,,,97117.00
1400,Rental from Fixed Assets,315446.00,315446.00,223914.00
1500,Licence or permits,,,283975.00
1600,Operational Revenue,108792896.00,82584256.00,28179757.00
1800,Property rates,100453000.00,116094000.00,97299874.00
2000,"Fines, penalties and forfeits",4444568.00,4801568.00,6144857.00
2100,Licences or permits,4019624.00,3907624.00,3506875.00
2200,Transfer and subsidies - Operational,466925000.00,466925000.00,451098000.00
2300,Interest Receivables,,,23042009.00
2600,Gains on Disposal of Fixed and Intangible Assets,,,36609139.00
2700,Other Gains,,,19106312.00
2900,Total Revenue (excluding capital transfers and contributions),,,1075893315.00
3100,Employee related costs,355501361.00,320501361.00,339625330.00
3200,Remuneration of councillors,29443535.00,29443535.00,28208520.00
3300,Bulk purchases - electricity,328830000.00,345561620.00,299070654.00
3400,Inventory consumed,31841360.00,34841000.00,46356680.00
3500,Debt impairment,,,33940255.00
3600,"Depreciation, Amortisation and Impairment",120000000.00,140000000.00,144860376.00
3700,"Interest, Dividends and Rent on Land",9707129.00,12120129.00,3787094.00
3800,Contracted services,183326804.00,253327000.00,162119573.00
4000,Irrecoverable debts written off,60715160.00,60715160.00,1.00
4100,Operational Cost and Other Cost,85973996.00,69242195.00,66784477.00
4200,Disposal of Fixed and Intangible Assets,,,66306753.00
4300,Other Losses,,,89991.00
4400,Total Expenditure,,,1191149704.00
4500,Surplus/(Deficit),,,-115256389.00
4600,Transfers and subsidies - capital (monetary allocations),106890000.00,106890000.00,122717000.00
4800,Surplus/(Deficit) after capital transfers and contributions,,,7460611.00
5000,Surplus/(Deficit) after income tax,,,7460611.00
5300,Surplus/(Deficit) attributable to municipality,,,7460611.00
5600,Surplus/(Deficit) for the year,,,7460611.00

```

Gold answer:
```json
{
 "above_budget": [
  "2000",
  "3400",
  "4600"
 ],
 "below_budget": [
  "0300",
  "1000",
  "1600",
  "1800",
  "3300",
  "3700",
  "3800",
  "4000"
 ]
}
```

## t3_budget-heldout-00002 (KZN221)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Before the flags, write your check of every row in "work", one line per row: audited actual minus adjusted budget, that difference as a percentage of the absolute adjusted budget, and the verdict.

Reply with only a JSON object:
{"work": "...", "above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: uMshwathi
Financial year: 2023/24

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0600,Service charges - Waste Management,3022764.00,3022764.00,2891304.00
0700,Sale of Goods and Rendering of Services,252000.00,391000.00,581785.00
0800,Agency services,3202500.00,3302500.00,3541365.00
1000,Interest earned from Receivables,,,946390.00
1100,Interest earned from Current and Non Current Assets,3100000.00,7190000.00,10480918.00
1400,Rental from Fixed Assets,895000.00,695000.00,700883.00
1500,Licence or permits,6000.00,18000.00,13713.00
1600,Operational Revenue,,,962254.00
1800,Property rates,60634586.00,60634586.00,57751312.00
1900,Surcharges and Taxes,,11000000.00,
2000,"Fines, penalties and forfeits",20500.00,10350.00,337407.00
2200,Transfer and subsidies - Operational,141905700.00,140981538.00,141800819.00
2300,Interest Receivables,7500000.00,9500000.00,6308109.00
2600,Gains on Disposal of Fixed and Intangible Assets,,949461.00,947746.00
2900,Total Revenue (excluding capital transfers and contributions),,,227264005.00
3100,Employee related costs,97677222.00,101580340.00,96109924.00
3200,Remuneration of councillors,10506080.00,13082080.00,12609522.00
3400,Inventory consumed,3868025.00,10685540.00,5021533.00
3500,Debt impairment,5000000.00,30500000.00,-44265957.00
3600,"Depreciation, Amortisation and Impairment",33150000.00,23150000.00,23541042.00
3800,Contracted services,54243700.00,63010210.00,47077316.00
4000,Irrecoverable debts written off,,54400160.00,54538893.00
4100,Operational Cost and Other Cost,38769725.00,46050810.00,35575884.00
4400,Total Expenditure,,,230208157.00
4500,Surplus/(Deficit),,,-2944152.00
4600,Transfers and subsidies - capital (monetary allocations),31198300.00,32785462.00,32785462.00
4800,Surplus/(Deficit) after capital transfers and contributions,,,29841310.00
5000,Surplus/(Deficit) after income tax,,,29841310.00
5300,Surplus/(Deficit) attributable to municipality,,,29841310.00
5600,Surplus/(Deficit) for the year,,,29841310.00

```

Gold answer:
```json
{
 "above_budget": [
  "1100"
 ],
 "below_budget": [
  "2300",
  "3400",
  "3500",
  "3800",
  "4100"
 ]
}
```

## t3_budget-heldout-00003 (LIM473)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Before the flags, write your check of every row in "work", one line per row: audited actual minus adjusted budget, that difference as a percentage of the absolute adjusted budget, and the verdict.

Reply with only a JSON object:
{"work": "...", "above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: Makhuduthamaga
Financial year: 2021/22

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0600,Service charges - Waste Management,155600.00,155600.00,150252.00
0700,Sale of Goods and Rendering of Services,166500.00,166500.00,313085.00
1100,Interest earned from Current and Non Current Assets,1650000.00,1650000.00,3024286.00
1400,Rental from Fixed Assets,138300.00,138300.00,106779.00
1600,Operational Revenue,6800000.00,6800000.00,441322030.00
1800,Property rates,50076992.00,50076992.00,44418356.00
2000,"Fines, penalties and forfeits",155000.00,55000.00,287450.00
2200,Transfer and subsidies - Operational,299807000.00,319807000.00,300035314.00
2300,Interest Receivables,41872876.00,26872876.00,38354991.00
2600,Gains on Disposal of Fixed and Intangible Assets,,,40350.00
2700,Other Gains,,,465129.00
3100,Employee related costs,106419253.00,100063396.00,89505623.00
3200,Remuneration of councillors,25083784.00,23920006.00,24014911.00
3400,Inventory consumed,3500000.00,2500000.00,4194655.00
3600,"Depreciation, Amortisation and Impairment",29198791.00,35485869.00,32338548.00
3700,"Interest, Dividends and Rent on Land",,,2034557.00
3800,Contracted services,112661680.00,173775066.00,219642959.00
3900,Transfers and subsidies,5200000.00,7200000.00,6780692.00
4000,Irrecoverable debts written off,41872876.00,6872876.00,374764157.00
4100,Operational Cost and Other Cost,37339433.00,39252507.00,50154371.00
4600,Transfers and subsidies - capital (monetary allocations),85627000.00,65627000.00,81777288.00

```

Gold answer:
```json
{
 "above_budget": [
  "1100",
  "1600",
  "2300",
  "3400",
  "3800",
  "4000",
  "4100",
  "4600"
 ],
 "below_budget": [
  "1800",
  "3100"
 ]
}
```

## t3_budget-heldout-00004 (MP326)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Before the flags, write your check of every row in "work", one line per row: audited actual minus adjusted budget, that difference as a percentage of the absolute adjusted budget, and the verdict.

Reply with only a JSON object:
{"work": "...", "above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: City of Mbombela
Financial year: 2020/21

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,1188712238.00,1188712238.00,1137108485.00
0400,Service charges - Water,118180195.00,116180195.00,102311533.00
0500,Service charges - Waste Water Management,25255378.00,23829624.00,22701465.00
0600,Service charges - Waste Management,138389791.00,142389791.00,138650855.00
0700,Sale of Goods and Rendering of Services,11368867.00,11368867.00,13137549.00
0800,Agency services,,45000000.00,37770715.00
1000,Interest earned from Receivables,35378985.00,35378985.00,42780869.00
1100,Interest earned from Current and Non Current Assets,6328720.00,1828720.00,12524842.00
1400,Rental from Fixed Assets,8971531.00,3871531.00,8316057.00
1500,Licence or permits,6631360.00,6631360.00,46261.00
1600,Operational Revenue,46226048.00,46226048.00,29376254.00
1800,Property rates,680901599.00,700901599.00,708139708.00
2000,"Fines, penalties and forfeits",8585175.00,8585175.00,5633489.00
2100,Licences or permits,,,270.00
2200,Transfer and subsidies - Operational,934350000.00,934350000.00,995588278.00
2300,Interest Receivables,4206546.00,4206546.00,
2800,Discontinued Operations,5938.00,5938.00,
3100,Employee related costs,1086635464.00,1085415464.00,1147640887.00
3200,Remuneration of councillors,63592877.00,63592877.00,59255916.00
3300,Bulk purchases - electricity,813791132.00,801198132.00,886815769.00
3400,Inventory consumed,90006625.00,90448914.00,127475174.00
3500,Debt impairment,,,-61788414.00
3600,"Depreciation, Amortisation and Impairment",516566578.00,503546578.00,540367352.00
3700,"Interest, Dividends and Rent on Land",27978354.00,27978354.00,85678468.00
3800,Contracted services,425294466.00,539240675.00,685290698.00
3900,Transfers and subsidies,2080000.00,1029215.00,1135055.00
4000,Irrecoverable debts written off,430287840.00,339576910.00,298900045.00
4100,Operational Cost and Other Cost,162420000.00,158857608.00,289221844.00
4200,Disposal of Fixed and Intangible Assets,,,2347359.00
4300,Other Losses,,,299659.00
4600,Transfers and subsidies - capital (monetary allocations),368087000.00,439839576.00,422310957.00
4700,Transfers and subsidies - capital (in-kind),,,2416625.00

```

Gold answer:
```json
{
 "above_budget": [
  "0700",
  "1000",
  "1100",
  "1400",
  "3300",
  "3400",
  "3700",
  "3800",
  "4100"
 ],
 "below_budget": [
  "0400",
  "0800",
  "1500",
  "1600",
  "2000",
  "4000"
 ]
}
```

