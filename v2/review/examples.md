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

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; the ID numbers (digits only) paid to more than one PERSAL number; the accounts (digits only) paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Sport, Arts and Culture
Pay period end: 2025-04-30

HR register:
persal_no,name,appointment_date,termination_date,department,id_number
13393689,"Radebe, Karabo",17 April 2016,,"Sport, Arts and Culture",730501.7085.081
88619944,"Nkosi, Ayanda",28 June 2004,,"Sport, Arts and Culture",760610.4384.182
28786625,"Mokoena, Bongani",05 May 2003,,"Sport, Arts and Culture",841015.1323.188
53408673,"Moloi, Bongani",04 July 2003,,"Sport, Arts and Culture",950408.8771.086
71597055,"Zulu, Anele",15 February 2007,,"Sport, Arts and Culture",660224.7997.189
89343904,"Pillay, Johan",14 April 2002,,"Sport, Arts and Culture",991119.6698.087
98457642,"Govender, Precious",31 July 2009,,"Sport, Arts and Culture",610907.0884.187
27069562,"Botha, Karabo",23 September 2005,,"Sport, Arts and Culture",660417.4503.188
62629575,"Maseko, Themba",23 October 2010,,"Sport, Arts and Culture",890217.4413.186
37825888,"Mahlangu, Precious",10 February 2003,,"Sport, Arts and Culture",610426.8946.088
29841464,"van der Merwe, Tshepo",28 June 2020,,"Sport, Arts and Culture",870218.1498.182
20873560,"Zulu, Khanyisile",22 January 2010,,"Sport, Arts and Culture",920719.5625.183
20129304,"Zulu, Precious",12 January 2010,,"Sport, Arts and Culture",800730.7657.087
42192454,"Maseko, Khanyisile",14 June 2016,,"Sport, Arts and Culture",980303.0720.187
69564052,"Mokoena, Sipho",17 December 2007,,"Sport, Arts and Culture",610727.1213.081
77726393,"Mthembu, Naledi",02 March 2006,,"Sport, Arts and Culture",651014.5368.082
83437218,"Pillay, Bongani",29 April 2003,,"Sport, Arts and Culture",641214.9180.086
43225716,"Petersen, Tshepo",16 January 2005,,"Sport, Arts and Culture",790607.9224.086
64312131,"Shabalala, Thabo",07 November 2008,,"Sport, Arts and Culture",660814.6749.183
59991357,"Maseko, Refilwe",24 June 2006,,"Sport, Arts and Culture",950613.0704.189
95465797,"Cele, Ayanda",16 October 2014,,"Sport, Arts and Culture",780503.3735.189
23010071,"Botha, Zanele",22 February 2003,,"Sport, Arts and Culture",881221.8838.084
15342745,"Ntuli, Naledi",07 April 2004,,"Sport, Arts and Culture",890623.9416.183
44713385,"Moloi, Precious",14 November 2006,,"Sport, Arts and Culture",711223.1201.183
34013247,"Venter, Tshepo",29 June 2017,,"Sport, Arts and Culture",861002.3921.081
96528343,"Maseko, Ayanda",27 November 2004,,"Sport, Arts and Culture",630223.2785.083
84583643,"Cele, Sipho",16 January 2009,,"Sport, Arts and Culture",961211.6811.186
33374245,"Jacobs, Nomvula",23 December 2001,,"Sport, Arts and Culture",851229.8750.189
96107593,"van der Merwe, Kagiso",12 Ju
```

Gold answer:
```json
{
 "ghost_employees": [],
 "duplicate_id_numbers": [
  "45001744",
  "46334730",
  "54567818",
  "67805915"
 ],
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

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; the ID numbers (digits only) paid to more than one PERSAL number; the accounts (digits only) paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Agriculture
Pay period end: 2025-08-31

HR register:
persal_no,department,name,id_number,appointment_date,termination_date
85518276,Agriculture,"Mabaso, Bongani",651130.1834.180,18 August 2002,
23107057,Agriculture,"Venter, Bongani",731109.5338.087,24 January 2018,
19352620,Agriculture,"Pillay, Lindiwe",780718.9284.087,02 June 2011,
59901132,Agriculture,"van der Merwe, Andile",720813.5723.189,18 March 2020,
84075664,Agriculture,"Jacobs, Sipho",900721.8784.185,19 July 2006,
74613314,Agriculture,"Zulu, Kagiso",800609.9260.084,12 November 2015,
36642927,Agriculture,"Mthembu, Precious",891118.6443.081,03 June 2015,
90030315,Agriculture,"Mahlangu, Ayanda",681227.4262.189,27 January 2015,
91850134,Agriculture,"Molefe, Anele",780923.4333.083,10 December 2005,
79200535,Agriculture,"Pillay, Sibusiso",711023.3387.083,18 May 2008,
71332221,Agriculture,"Radebe, Sibusiso",990531.2056.188,11 June 2013,
78059151,Agriculture,"Moloi, Naledi",630203.7458.183,11 September 2013,
84817625,Agriculture,"Dlamini, Khanyisile",820122.6243.182,14 September 2005,
94725172,Agriculture,"Cele, Busisiwe",710917.2464.184,16 September 2022,20 February 2025
37321676,Agriculture,"Venter, Nomvula",860712.1252.088,01 December 2016,
41568983,Agriculture,"Jacobs, Lerato",990720.3027.187,07 February 2019,
49029015,Agriculture,"Ndlovu, Mpho",971020.9300.180,17 December 2022,
58776202,Agriculture,"Venter, Themba",660519.3844.081,04 May 2004,
55549628,Agriculture,"Mokoena, Nomvula",930914.6537.184,09 December 2003,
89650857,Agriculture,"Mthembu, Khanyisile",901005.6763.188,07 March 2016,
98402875,Agriculture,"Radebe, Zanele",870430.2257.083,17 January 2003,17 July 2025
13840404,Agriculture,"Mokoena, Tshepo",710420.6720.081,06 January 2025,
24424387,Agriculture,"Khumalo, Thabo",641108.6762.088,14 August 2022,
61120621,Agriculture,"Govender, Mpho",681009.2403.183,09 December 2001,
88150895,Agriculture,"Venter, Andile",660123.1772.186,15 April 2019,
34850973,Agriculture,"Pillay, Zanele",741214.2756.188,11 November 2022,
35431157,Agriculture,"Govender, Refilwe",621117.0285.081,09 April 2024,14 March 2025
22777745,Agriculture,"Petersen, Lindiwe",881221.9287.083,12 April 2015,
66863464,Agriculture,"Ndlovu, Pieter",820928.9728.189,24 April 2008,
97146340,Agriculture,"Ndlovu, Precious",670302.4259.189,25 December 2013,
75565491,Agriculture,"Mahlangu, Johan",700520.8600.082,10 December 2008,
99610449,Agriculture,"Radebe, Khanyisile",660917.9133.188,06 April 2011,
99754615,Agriculture,"Ndlovu, Lindiwe",910604.2213.088,07 February 2010,
33468023,Agric
```

Gold answer:
```json
{
 "ghost_employees": [],
 "duplicate_id_numbers": [
  "18188654",
  "59901132"
 ],
 "duplicate_bank_accounts": [],
 "paid_after_termination": []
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

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; the ID numbers (digits only) paid to more than one PERSAL number; the accounts (digits only) paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Community Safety
Pay period end: 2025-05-31

HR register:
persal_no,name,id_number,appointment_date,termination_date,department
74827660,"Naidoo, Lerato",911011.8582.087,13 August 2001,,Community Safety
28180864,"Mokoena, Andile",700928.7754.083,22 December 2021,,Community Safety
91655088,"Mthembu, Karabo",870512.9692.089,28 May 2013,,Community Safety
34569785,"Naidoo, Sibusiso",710809.5177.188,11 January 2023,,Community Safety
23859631,"Mokoena, Sibusiso",640404.8107.088,31 January 2022,,Community Safety
81865839,"Ntuli, Pieter",940327.7067.184,15 May 2018,,Community Safety
58233424,"Mahlangu, Palesa",760716.6926.084,29 May 2010,,Community Safety
53634228,"Petersen, Khanyisile",670206.9472.087,25 November 2019,,Community Safety
32420101,"Moloi, Thabo",660208.0937.185,25 March 2021,,Community Safety
51655053,"Petersen, Mpho",620127.5373.080,24 October 2009,,Community Safety
47016407,"Radebe, Lerato",791204.0556.184,19 July 2021,,Community Safety
11922525,"Khumalo, Themba",850508.4426.188,22 January 2005,,Community Safety
11844799,"Cele, Themba",610421.7302.185,09 November 2013,,Community Safety
25702182,"Mthembu, Tshepo",600727.9408.180,25 July 2021,,Community Safety
55279731,"Cele, Palesa",690831.7838.082,15 February 2001,,Community Safety
67176607,"Govender, Lindiwe",860222.8848.086,18 June 2018,,Community Safety
92220171,"Jacobs, Anele",661130.4567.181,25 January 2008,,Community Safety
59619626,"Cele, Bongani",850119.8255.084,08 February 2006,,Community Safety
56850014,"van der Merwe, Precious",651231.0818.081,28 June 2016,,Community Safety
96162995,"Dlamini, Bongani",950201.6222.081,24 October 2009,,Community Safety
44657896,"Sithole, Pieter",650903.7052.184,28 February 2012,,Community Safety
18584856,"Nkosi, Lindiwe",690906.8676.085,20 June 2005,,Community Safety
66722637,"Khumalo, Lindiwe",780413.6841.085,05 January 2022,,Community Safety
87594363,"Sithole, Willem",810427.1153.183,29 October 2024,,Community Safety
24769929,"Molefe, Palesa",960926.7668.183,18 June 2018,,Community Safety
19842670,"Molefe, Themba",910411.5923.089,26 December 2018,,Community Safety
86476401,"Maseko, Mpho",780905.1406.186,07 November 2015,,Community Safety
66979488,"Molefe, Bongani",710825.8086.184,11 September 2005,,Community Safety
82887416,"Moloi, Nomvula",621229.3018.086,22 July 2001,,Community Safety
85073114,"Nkosi, Lindiwe",680122.4742.184,19 July 2019,,Community Safety
81349782,"Botha, Pieter",920411.1380.084,20 November 2006,,Community Safety
46291895,"Dlamini, Sibusiso",871109.4238.080,01 May 2016,,Commun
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

## t4_payroll-heldout-00003 (payroll-set_b-3)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may contain separators such as spaces, dashes or other punctuation; compare digits only. Dates may be written in different formats.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; the ID numbers (digits only) paid to more than one PERSAL number; the accounts (digits only) paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Community Safety
Pay period end: 2025-02-28

HR register:
persal_no,department,name,id_number,appointment_date,termination_date
39451038,Community Safety,"Cele, Palesa",781003.6570.187,16 August 2017,
26678826,Community Safety,"Botha, Pieter",650515.8954.083,03 December 2021,
26308287,Community Safety,"Moloi, Lindiwe",870416.8263.084,28 December 2004,
71187585,Community Safety,"Molefe, Naledi",740405.7889.187,11 September 2020,
59586982,Community Safety,"Petersen, Sibusiso",641021.7853.188,24 October 2018,
52906366,Community Safety,"Sithole, Lerato",691130.4276.183,04 November 2011,
95078088,Community Safety,"Petersen, Tshepo",610702.9626.089,27 November 2003,
46325072,Community Safety,"Moloi, Palesa",760725.6909.180,12 June 2012,
79153211,Community Safety,"Moloi, Busisiwe",661027.2419.086,16 August 2019,
23490033,Community Safety,"van der Merwe, Themba",681220.4395.182,03 June 2018,
37507500,Community Safety,"Zulu, Andile",670812.3495.089,07 March 2023,
20754692,Community Safety,"Ntuli, Willem",631001.6632.082,19 March 2012,
71991029,Community Safety,"Venter, Thabo",750213.6467.089,19 November 2005,
22206030,Community Safety,"Venter, Busisiwe",680322.2463.185,04 March 2020,
38863408,Community Safety,"Mthembu, Karabo",940726.7797.189,07 May 2015,
83275961,Community Safety,"Ntuli, Pieter",620117.7062.187,13 November 2014,
44204080,Community Safety,"Venter, Naledi",910906.9298.180,13 April 2003,
34881999,Community Safety,"Mabaso, Palesa",900810.3984.187,16 May 2014,
44736644,Community Safety,"Nkosi, Busisiwe",820926.2800.088,10 February 2022,
70075096,Community Safety,"Khumalo, Nomvula",721228.8130.085,10 March 2004,
25041313,Community Safety,"Nkosi, Bongani",661226.4902.087,14 June 2017,
93317575,Community Safety,"Petersen, Tshepo",850211.9154.182,25 April 2016,
79860313,Community Safety,"Venter, Anele",690927.6071.087,18 January 2001,
43954328,Community Safety,"Botha, Busisiwe",781022.0912.187,19 July 2013,
67037208,Community Safety,"Moloi, Anele",730228.9476.189,22 February 2022,
25392850,Community Safety,"Petersen, Sibusiso",911215.9571.086,24 July 2019,
61969785,Community Safety,"Pillay, Karabo",820617.4200.084,29 April 2020,
26635033,Community Safety,"Maseko, Refilwe",660411.8477.184,12 December 2021,
73737850,Community Safety,"Maseko, Lindiwe",601107.7747.088,21 June 2004,
45719381,Community Safety,"Moloi, Andile",850111.7242.080,12 September 2006,
60357926,Community Safety,"van der Merwe, Lindiwe",621010.7949.082,11 November 2007,
25176140,Community Safety,"Nkosi, Bongani",900131.8857.181,02 O
```

Gold answer:
```json
{
 "ghost_employees": [],
 "duplicate_id_numbers": [],
 "duplicate_bank_accounts": [
  "31826729",
  "43406469",
  "70827826",
  "79153211",
  "92528404",
  "96217803"
 ],
 "paid_after_termination": []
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

Before the flags, write your checks in "work": list the PERSAL numbers paid but not on the HR register; the ID numbers (digits only) paid to more than one PERSAL number; the accounts (digits only) paid for more than one ID number; and every termination on the HR register with its date in YYYY-MM-DD form, whether it falls before the start of the pay period, and whether that person was paid.

Reply with only a JSON object:
{"work": "...", "ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Community Safety
Pay period end: 2025-07-31

HR register:
persal_no,name,termination_date,id_number,appointment_date,department
37680223,"Venter, Sipho",,950516.5364.083,24 October 2001,Community Safety
86378209,"Zulu, Nomvula",,760725.3703.081,02 September 2008,Community Safety
26647027,"Shabalala, Mpho",,960705.7343.082,26 February 2004,Community Safety
57165695,"Venter, Johan",,880131.6397.085,12 June 2022,Community Safety
91448289,"Dlamini, Willem",,820427.9544.084,12 January 2023,Community Safety
90887675,"Naidoo, Sipho",,870326.3183.189,04 April 2008,Community Safety
43263084,"Khumalo, Thabo",,951215.4215.086,18 September 2003,Community Safety
62096489,"Botha, Palesa",,750413.6968.082,15 December 2007,Community Safety
79544289,"Cele, Lerato",,641113.5403.189,16 December 2011,Community Safety
42817562,"van der Merwe, Lerato",,990220.5120.189,04 April 2007,Community Safety
19415708,"Petersen, Karabo",,670521.2787.087,10 February 2020,Community Safety
68468494,"Ndlovu, Lindiwe",,811107.2672.089,17 March 2009,Community Safety
18456990,"Cele, Lerato",,700922.3195.086,10 July 2003,Community Safety
71946147,"Venter, Themba",,941219.2881.181,01 January 2016,Community Safety
44628906,"Cele, Busisiwe",,940611.5901.183,20 June 2018,Community Safety
67688398,"Ntuli, Anele",,770207.3035.184,02 November 2012,Community Safety
95916028,"Mabaso, Pieter",,930204.8757.083,07 January 2015,Community Safety
21228966,"Moloi, Lerato",,921124.3994.088,31 May 2023,Community Safety
20295643,"Cele, Kagiso",,610428.2137.185,11 November 2010,Community Safety
47942850,"Jacobs, Kagiso",,860417.3946.188,31 October 2011,Community Safety
43640991,"Moloi, Thabo",,801019.9572.182,30 July 2018,Community Safety
79156549,"Govender, Refilwe",,700602.7815.182,13 June 2018,Community Safety
85750743,"Shabalala, Johan",,610212.4644.186,24 September 2022,Community Safety
19898090,"Jacobs, Sipho",,710203.9610.081,04 March 2003,Community Safety
60028854,"Naidoo, Anele",,820729.8694.186,29 November 2022,Community Safety
90115207,"Cele, Lindiwe",,900417.1821.187,25 February 2003,Community Safety
87337370,"Zulu, Zanele",,911117.9965.088,07 March 2024,Community Safety
76701293,"Mthembu, Anele",,770108.2488.186,06 October 2008,Community Safety
54159070,"Venter, Themba",,760806.8662.082,15 April 2022,Community Safety
35791656,"Sithole, Lerato",,660512.0373.188,10 February 2003,Community Safety
14530683,"Nkosi, Naledi",,820826.9986.189,27 February 2024,Community Safety
12622443,"Nkosi, Willem",04 December 2024,790326.7896.189,03 April 2011,Communi
```

Gold answer:
```json
{
 "ghost_employees": [
  "11564507",
  "12766560",
  "69263757"
 ],
 "duplicate_id_numbers": [
  "10977627",
  "14979965",
  "15973576",
  "21416857",
  "25698514",
  "37878545",
  "43412106",
  "47793771",
  "47942850",
  "52140014",
  "58576387",
  "77290390"
 ],
 "duplicate_bank_accounts": [
  "26428411",
  "71163044"
 ],
 "paid_after_termination": [
  "53080351",
  "67761086"
 ]
}
```

## t1_uifw-heldout-00000 (DC27)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Umkhanyakude

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,9784620.00
2021,irregular,Irregular Expenditure,,193344394.00
2021,unauthorised,Unauthorised Expenditure,,31857680.00
2022,fruitless,Fruitless and Wasteful Expenditure,,1546327.00
2022,irregular,Irregular Expenditure,,1523973457.00
2022,unauthorised,Unauthorised Expenditure,,48676681.00
2023,fruitless,Fruitless and Wasteful Expenditure,,865960.00
2023,irregular,Irregular Expenditure,,336284168.00
2023,unauthorised,Unauthorised Expenditure,,143490132.00
2024,fruitless,Fruitless and Wasteful Expenditure,,3201308.00
2024,irregular,Irregular Expenditure,,1183039160.00
2024,unauthorised,Unauthorised Expenditure,,171829616.00

Question: By how much did the amount reported for "Fruitless and Wasteful Expenditure" change from financial year 2020/21 to 2022/23? Give 2022/23 minus 2020/21.
```

Gold answer:
```json
{
 "value": -8918660.0
}
```

## t1_uifw-heldout-00001 (NC078)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Siyancuma

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,1714097.00
2021,irregular,Irregular Expenditure,,13173019.00
2021,unauthorised,Unauthorised Expenditure,,54068110.00
2022,fruitless,Fruitless and Wasteful Expenditure,,3445622.00
2022,irregular,Irregular Expenditure,,4546363.00
2022,unauthorised,Unauthorised Expenditure,,59744357.00
2023,fruitless,Fruitless and Wasteful Expenditure,,11141282.00
2023,irregular,Irregular Expenditure,,15737897.00
2023,unauthorised,Unauthorised Expenditure,,29085137.00
2024,fruitless,Fruitless and Wasteful Expenditure,,1565797.00
2024,irregular,Irregular Expenditure,,19737197.00
2024,unauthorised,Unauthorised Expenditure,,59238362.00

Question: By how much did the amount reported for "Fruitless and Wasteful Expenditure" change from financial year 2022/23 to 2023/24? Give 2023/24 minus 2022/23.
```

Gold answer:
```json
{
 "value": -9575485.0
}
```

## t1_uifw-heldout-00002 (LIM355)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Lepelle-Nkumpi

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,243505.00
2021,irregular,Irregular Expenditure,,10253198.00
2021,unauthorised,Unauthorised Expenditure,,257157237.00
2022,fruitless,Fruitless and Wasteful Expenditure,,11800.00
2022,irregular,Irregular Expenditure,,34221064.00
2022,unauthorised,Unauthorised Expenditure,,22719244.00
2023,fruitless,Fruitless and Wasteful Expenditure,,40097.00
2023,irregular,Irregular Expenditure,,72647516.00
2023,unauthorised,Unauthorised Expenditure,,3510730.00
2024,fruitless,Fruitless and Wasteful Expenditure,,0.00
2024,irregular,Irregular Expenditure,,56122997.00
2024,unauthorised,Unauthorised Expenditure,,0.00

Question: By how much did the amount reported for "Irregular Expenditure" change from financial year 2022/23 to 2023/24? Give 2023/24 minus 2022/23.
```

Gold answer:
```json
{
 "value": -16524519.0
}
```

## t1_uifw-heldout-00003 (MP322)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Mbombela

Table:
financial_year_end,item_code,item_label,amount_type,amount
2012,fruitless,Fruitless and Wasteful Expenditure,,4352000.00
2012,irregular,Irregular Expenditure,,1277000.00
2012,unauthorised,Unauthorised Expenditure,,6191000.00
2013,fruitless,Fruitless and Wasteful Expenditure,,13340000.00
2013,irregular,Irregular Expenditure,,77726000.00
2013,unauthorised,Unauthorised Expenditure,,7074000.00
2014,fruitless,Fruitless and Wasteful Expenditure,,52613182.00
2014,irregular,Irregular Expenditure,,103180413.00
2014,unauthorised,Unauthorised Expenditure,,41868726.00
2015,fruitless,Fruitless and Wasteful Expenditure,,11428911.00
2015,irregular,Irregular Expenditure,,107040519.00
2015,unauthorised,Unauthorised Expenditure,,103180413.00

Question: What was the amount reported for "Irregular Expenditure" in financial year 2011/12?
```

Gold answer:
```json
{
 "value": 1277000.0
}
```

## t1_uifw-heldout-00004 (EC109)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.

Reply with only a JSON object: {"work": "...", "value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Kou-Kamma

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,0.00
2021,irregular,Irregular Expenditure,,1174448.00
2021,unauthorised,Unauthorised Expenditure,,10703019.00
2022,fruitless,Fruitless and Wasteful Expenditure,,393396.00
2022,irregular,Irregular Expenditure,,57400090.00
2022,unauthorised,Unauthorised Expenditure,,27536187.00
2023,fruitless,Fruitless and Wasteful Expenditure,,375300.00
2023,irregular,Irregular Expenditure,,39678204.00
2023,unauthorised,Unauthorised Expenditure,,45659422.00
2024,fruitless,Fruitless and Wasteful Expenditure,,943858.00
2024,irregular,Irregular Expenditure,,11190068.00
2024,unauthorised,Unauthorised Expenditure,,6104709.00

Question: What was the amount reported for "Fruitless and Wasteful Expenditure" in financial year 2021/22?
```

Gold answer:
```json
{
 "value": 393396.0
}
```

## t3_budget-heldout-00000 (NC087)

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

Municipality: Dawid Kruiper
Financial year: 2023/24

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,390188248.00,376459400.00,388332717.00
0400,Service charges - Water,82922000.00,74165000.00,83902247.00
0500,Service charges - Waste Water Management,51942000.00,52263000.00,52739719.00
0600,Service charges - Waste Management,48148882.00,48811374.00,48074082.00
0700,Sale of Goods and Rendering of Services,8426092.00,8281161.00,9368806.00
0800,Agency services,2725000.00,2725000.00,2515461.00
1000,Interest earned from Receivables,7000000.00,23100000.00,13558063.00
1100,Interest earned from Current and Non Current Assets,1250000.00,3200000.00,3337940.00
1400,Rental from Fixed Assets,7572065.00,5795706.00,7059736.00
1600,Operational Revenue,1374700.00,8642101.00,9449884.00
1800,Property rates,138502709.00,139700720.00,144090086.00
2000,"Fines, penalties and forfeits",4683250.00,5748905.00,5160302.00
2100,Licences or permits,1889322.00,1962959.00,1884178.00
2200,Transfer and subsidies - Operational,138433608.00,133149130.00,143593782.00
2300,Interest Receivables,2500000.00,3000000.00,3750902.00
2500,Operational Revenue,2217120.00,500000.00,2471882.00
2600,Gains on Disposal of Fixed and Intangible Assets,5000000.00,500000.00,12025209.00
2700,Other Gains,84035000.00,84035000.00,28175204.00
2900,Total Revenue (excluding capital transfers and contributions),,,959490200.00
3100,Employee related costs,368329274.00,358031663.00,348098049.00
3200,Remuneration of councillors,13248033.00,13596902.00,13191233.00
3300,Bulk purchases - electricity,299200000.00,299200000.00,287830726.00
3400,Inventory consumed,40205000.00,45730846.00,60459100.00
3500,Debt impairment,43000000.00,43000000.00,39817878.00
3600,"Depreciation, Amortisation and Impairment",91247114.00,89831507.00,77895432.00
3700,"Interest, Dividends and Rent on Land",12480000.00,19314374.00,24495042.00
3800,Contracted services,28801472.00,25790387.00,18053361.00
3900,Transfers and subsidies,1075000.00,1224751.00,1203435.00
4000,Irrecoverable debts written off,3000000.00,7000000.00,4291611.00
4100,Operational Cost and Other Cost,62930925.00,53435526.00,46035274.00
4200,Disposal of Fixed and Intangible Assets,1600000.00,17000000.00,201380.00
4300,Other Losses,,,22383299.00
4400,Total Expenditure,,,943955820.00
4500,Surplus/(Deficit),,,15534380.00
4600,Transfers and subsidies - capital (monetary allocations),87722392.00,58116530.00,53842109.00
4800,Surplus/(Deficit) after capital transfers and contributions,,,69376489.00
5000,Surplus/(Deficit) after income tax,,,69376489.00
5300,Surplus/(Deficit) attributable to municipality,,,69376489.00
5600,Surplus/(Deficit) for the year,,,69376489.00

```

Gold answer:
```json
{
 "above_budget": [
  "0400",
  "0700",
  "1400",
  "2500",
  "2600",
  "3400",
  "3700"
 ],
 "below_budget": [
  "1000",
  "2700",
  "3600",
  "3800",
  "4000",
  "4100",
  "4200"
 ]
}
```

## t3_budget-heldout-00001 (EC141)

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

Municipality: Elundini
Financial year: 2019/20

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,34391016.00,34391016.00,33061651.00
0500,Service charges - Waste Water Management,,,985.00
0600,Service charges - Waste Management,7460748.00,3041000.00,708750.00
0700,Sale of Goods and Rendering of Services,998616.00,2210038.00,579561.00
0800,Agency services,519996.00,519996.00,
1000,Interest earned from Receivables,1368504.00,5618504.00,5058185.00
1100,Interest earned from Current and Non Current Assets,2567928.00,4500000.00,5418775.00
1400,Rental from Fixed Assets,9458556.00,9458556.00,6242510.00
1500,Licence or permits,2216532.00,2216532.00,784866.00
1600,Operational Revenue,29002368.00,39076268.00,4702576.00
1800,Property rates,29932188.00,29932188.00,30281414.00
2000,"Fines, penalties and forfeits",259464.00,259464.00,3132982.00
2200,Transfer and subsidies - Operational,159791400.00,181387396.00,162589235.00
2600,Gains on Disposal of Fixed and Intangible Assets,447888.00,447888.00,-1279351.00
3100,Employee related costs,100011756.00,104837366.00,107489133.00
3200,Remuneration of councillors,12736296.00,12736296.00,12561745.00
3300,Bulk purchases - electricity,30756516.00,30756516.00,22234942.00
3400,Inventory consumed,1704564.00,1882696.00,483240.00
3600,"Depreciation, Amortisation and Impairment",34497804.00,34497804.00,30067445.00
3700,"Interest, Dividends and Rent on Land",55968.00,55968.00,1970924.00
3800,Contracted services,47295096.00,72394130.00,59623279.00
3900,Transfers and subsidies,,,1552889.00
4000,Irrecoverable debts written off,1773288.00,1773288.00,19233190.00
4100,Operational Cost and Other Cost,54731520.00,53412354.00,42178902.00
4600,Transfers and subsidies - capital (monetary allocations),78305592.00,64905592.00,80829265.00

```

Gold answer:
```json
{
 "above_budget": [
  "2000",
  "3700",
  "4000",
  "4600"
 ],
 "below_budget": [
  "0600",
  "0700",
  "1400",
  "1500",
  "1600",
  "2200",
  "2600",
  "3300",
  "3400",
  "3600",
  "3800",
  "4100"
 ]
}
```

## t3_budget-heldout-00002 (EC444)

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

Municipality: Ntabankulu
Financial year: 2022/23

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0600,Service charges - Waste Management,668079.00,668079.00,662758.00
0700,Sale of Goods and Rendering of Services,597897.00,25677337.00,236677.00
0800,Agency services,,18323339.00,500000.00
1000,Interest earned from Receivables,,266010.00,866125.00
1100,Interest earned from Current and Non Current Assets,1768000.00,1700000.00,2950148.00
1400,Rental from Fixed Assets,677799.00,677799.00,65780.00
1500,Licence or permits,547014.00,746424.00,538400.00
1600,Operational Revenue,3654132.00,54132.00,172110.00
1800,Property rates,18000000.00,18000000.00,17309472.00
1900,Surcharges and Taxes,13200000.00,15800000.00,
2000,"Fines, penalties and forfeits",368056.00,108056.00,144374.00
2100,Licences or permits,572000.00,645576.00,1013525.00
2200,Transfer and subsidies - Operational,160031000.00,160031000.00,156471093.00
2300,Interest Receivables,500000.00,293190.00,3454676.00
2700,Other Gains,,,765299.00
2900,Total Revenue (excluding capital transfers and contributions),,,185150437.00
3100,Employee related costs,92647530.00,93731819.00,88009592.00
3200,Remuneration of councillors,16255967.00,15585967.00,12724283.00
3400,Inventory consumed,2120000.00,1115000.00,2092494.00
3500,Debt impairment,,,14391911.00
3600,"Depreciation, Amortisation and Impairment",35154839.00,55154838.00,19775516.00
3700,"Interest, Dividends and Rent on Land",1154367.00,1154367.00,1593575.00
3800,Contracted services,37270088.00,40871552.00,33031782.00
3900,Transfers and subsidies,5802461.00,5053475.00,2581039.00
4000,Irrecoverable debts written off,1040000.00,1040000.00,8048373.00
4100,Operational Cost and Other Cost,37667062.00,40044717.00,36549477.00
4200,Disposal of Fixed and Intangible Assets,312000.00,312000.00,15248512.00
4300,Other Losses,,500000.00,-2296650.00
4400,Total Expenditure,,,231749904.00
4500,Surplus/(Deficit),,,-46599467.00
4600,Transfers and subsidies - capital (monetary allocations),82902000.00,84702000.00,61954385.00
4800,Surplus/(Deficit) after capital transfers and contributions,,,15354918.00
5000,Surplus/(Deficit) after income tax,,,15354918.00
5300,Surplus/(Deficit) attributable to municipality,,,15354918.00
5500,Intercompany/Parent subsidiary transactions,43334104.00,71003104.00,3501084.00
5600,Surplus/(Deficit) for the year,,,18856002.00

```

Gold answer:
```json
{
 "above_budget": [
  "1100",
  "2300",
  "4000",
  "4200"
 ],
 "below_budget": [
  "0700",
  "0800",
  "3200",
  "3600",
  "3800",
  "3900",
  "4300",
  "4600",
  "5500"
 ]
}
```

## t3_budget-heldout-00003 (MP314)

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

Municipality: Emakhazeni
Financial year: 2023/24

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,88791461.00,69323703.00,77440004.00
0400,Service charges - Water,20134134.00,20134134.00,21915941.00
0500,Service charges - Waste Water Management,14925822.00,13410696.00,14423109.00
0600,Service charges - Waste Management,12029826.00,11679826.00,11359263.00
0700,Sale of Goods and Rendering of Services,3233563.00,1519340.00,911248.00
1000,Interest earned from Receivables,13610055.00,13610055.00,15114279.00
1100,Interest earned from Current and Non Current Assets,1727079.00,2209546.00,2349292.00
1300,Rent on Land,46255.00,46255.00,47551.00
1400,Rental from Fixed Assets,15663771.00,16648517.00,1911928.00
1500,Licence or permits,15000.00,15000.00,3478.00
1600,Operational Revenue,1603424.00,2860480.00,68909.00
1800,Property rates,77475700.00,85070630.00,74249416.00
2000,"Fines, penalties and forfeits",14195497.00,5335497.00,54936848.00
2200,Transfer and subsidies - Operational,94407050.00,94448050.00,129384262.00
2700,Other Gains,,,-3442461.00
2900,Total Revenue (excluding capital transfers and contributions),,,400673067.00
3100,Employee related costs,127880388.00,128130381.00,128803666.00
3200,Remuneration of councillors,8611188.00,7538136.00,7909285.00
3300,Bulk purchases - electricity,94146688.00,85146688.00,83488987.00
3400,Inventory consumed,31895745.00,21959686.00,12589293.00
3500,Debt impairment,51094693.00,91094693.00,67526134.00
3600,"Depreciation, Amortisation and Impairment",121937406.00,80030008.00,90063869.00
3700,"Interest, Dividends and Rent on Land",10000000.00,22000000.00,8742992.00
3800,Contracted services,44902042.00,41520652.00,48231565.00
4000,Irrecoverable debts written off,,,72761970.00
4100,Operational Cost and Other Cost,30406711.00,38344885.00,43382666.00
4200,Disposal of Fixed and Intangible Assets,,2600000.00,10716142.00
4300,Other Losses,,,372000.00
4400,Total Expenditure,,,574588569.00
4500,Surplus/(Deficit),,,-173915502.00
4600,Transfers and subsidies - capital (monetary allocations),49785950.00,50330950.00,51419289.00
4800,Surplus/(Deficit) after capital transfers and contributions,,,-122496213.00
5000,Surplus/(Deficit) after income tax,,,-122496213.00
5300,Surplus/(Deficit) attributable to municipality,,,-122496213.00
5600,Surplus/(Deficit) for the year,,,-122496213.00

```

Gold answer:
```json
{
 "above_budget": [
  "0300",
  "1000",
  "2000",
  "2200",
  "3600",
  "3800",
  "4100",
  "4200"
 ],
 "below_budget": [
  "1400",
  "1600",
  "1800",
  "3400",
  "3500",
  "3700"
 ]
}
```

## t3_budget-heldout-00004 (DC45)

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

Municipality: John Taolo Gaetsewe
Financial year: 2019/20

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0700,Sale of Goods and Rendering of Services,3798272.00,2612692.00,2226547.00
1000,Interest earned from Receivables,460640.00,871055.00,942435.00
1100,Interest earned from Current and Non Current Assets,705150.00,1112954.00,1363630.00
1400,Rental from Fixed Assets,128098.00,88098.00,100228.00
1600,Operational Revenue,282898.00,282898.00,209947.00
2200,Transfer and subsidies - Operational,98657001.00,101251483.00,100941282.00
2600,Gains on Disposal of Fixed and Intangible Assets,,,-296519.00
2700,Other Gains,,,550000.00
2800,Discontinued Operations,,,533722.00
3100,Employee related costs,64184314.00,63299351.00,63989776.00
3200,Remuneration of councillors,4388407.00,4722893.00,4864159.00
3400,Inventory consumed,1606466.00,1247152.00,1457635.00
3600,"Depreciation, Amortisation and Impairment",3574713.00,3738922.00,4079343.00
3700,"Interest, Dividends and Rent on Land",,9000.00,413775.00
3800,Contracted services,10513172.00,10893485.00,12808001.00
3900,Transfers and subsidies,,175327.00,208498.00
4000,Irrecoverable debts written off,229489.00,229489.00,109096.00
4100,Operational Cost and Other Cost,17584498.00,20166243.00,18558935.00
4200,Disposal of Fixed and Intangible Assets,,,200282.00
4300,Other Losses,,,963623.00

```

Gold answer:
```json
{
 "above_budget": [
  "3800"
 ],
 "below_budget": []
}
```

