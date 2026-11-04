# Five examples of each task type (held-out split)

## t4_payroll-heldout-00000 (payroll-set_b-0)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may be formatted with spaces or dashes; compare digits only.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Reply with only a JSON object:
{"ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Agriculture
Pay period end: 2025-12-31

HR register:
persal_no,department,name,id_number,appointment_date,termination_date
63165327,Agriculture,"Mokoena, Palesa",820309 9543 185,14/08/2022,01/07/2025
82443420,Agriculture,"Maseko, Anele",720508 1233 080,31/08/2014,
70324805,Agriculture,"Venter, Ayanda",781215 1874 188,26/02/2020,
90289560,Agriculture,"Mokoena, Johan",720823 8036 083,25/05/2019,04/11/2025
29487619,Agriculture,"Botha, Andile",600929 8407 185,10/03/2015,
86876465,Agriculture,"Jacobs, Andile",970919 0627 080,30/04/2018,
80488658,Agriculture,"Dlamini, Themba",860110 6747 089,07/01/2022,
81014845,Agriculture,"Pillay, Lerato",800626 0746 184,18/01/2012,
23050704,Agriculture,"Moloi, Busisiwe",880121 3665 089,23/02/2017,
34844316,Agriculture,"Mthembu, Willem",921003 8146 185,06/08/2008,
49410230,Agriculture,"Ndlovu, Sipho",610828 6301 085,08/07/2003,
86794894,Agriculture,"van der Merwe, Willem",890623 3918 085,02/08/2011,
81923362,Agriculture,"Mahlangu, Lindiwe",640212 4144 082,15/11/2017,
73356661,Agriculture,"Petersen, Naledi",731230 2525 086,16/02/2004,
11767380,Agriculture,"Botha, Busisiwe",720107 8735 088,13/06/2021,
18844192,Agriculture,"Sithole, Zanele",840825 4850 180,05/08/2009,
76311083,Agriculture,"Petersen, Mpho",861111 1480 188,11/02/2017,
89671853,Agriculture,"Jacobs, Themba",691031 7983 082,17/08/2011,
69375328,Agriculture,"Naidoo, Naledi",980226 1302 087,12/04/2018,
52197106,Agriculture,"Petersen, Bongani",720623 4137 087,20/12/2022,
51547722,Agriculture,"Nkosi, Themba",690816 0910 186,11/07/2002,
72682336,Agriculture,"Mabaso, Kagiso",640412 7558 185,23/12/2021,
89279802,Agriculture,"Ndlovu, Lerato",891018 1292 188,19/06/2010,
56938971,Agriculture,"van der Merwe, Lindiwe",610625 6644 088,17/06/2018,
28745111,Agriculture,"Khumalo, Lindiwe",970823 9577 181,14/06/2011,
98661923,Agriculture,"Molefe, Palesa",820112 1445 189,23/06/2005,01/02/2025
51563652,Agriculture,"Mokoena, Bongani",871112 8054 180,05/08/2012,
62350874,Agriculture,"Mabaso, Willem",850828 8281 086,28/03/2024,
97794506,Agriculture,"Ntuli, Karabo",610727 2672 186,31/03/2004,
85179729,Agriculture,"Cele, Lindiwe",960708 3074 081,10/06/2019,
66561235,Agriculture,"Moloi, Lerato",871224 2460 188,01/12/2013,
79856833,Agriculture,"Dlamini, Lerato",870919 7447 186,21/03/2008,
10478380,Agriculture,"Dlamini, Willem",710501 4469 084,05/09/2019,
21399472,Agriculture,"Pillay, Refilwe",871109 7542 082,17/05/2002,
24831416,Agriculture,"Pillay, Lerato",841222 7210 084,19/02/2024,
56793398,Agriculture,"Venter, Andile",980726 8312 187,21/10/2006,
70473186,Agriculture,"Sithole, Zanele",621220 6712 080,25/12/2009,
53420068,Agriculture,"Zulu, Busisiwe",971013 1518 081,06/11/2023,
92653954,Agriculture,"Venter, Nomvula",740421 4238 187,19/11/2015,
70704425,Agriculture,"Petersen, Precious",630318 0270 185,21/03/2009,28/11/2025
33862792,Agriculture,"Cele, Themba",680822 8609 186,01/05/2015,
37122331,Agriculture,"Maseko, Sibusiso",800918 5846 188,12/12/2018,
91952597,Agriculture,"Jacobs, Thabo",990407
```

Gold answer:
```json
{
 "ghost_employees": [
  "17781234"
 ],
 "duplicate_id_numbers": [
  "10478380",
  "22191491",
  "35153076",
  "43000423",
  "49410230",
  "56938971"
 ],
 "duplicate_bank_accounts": [
  "85169091",
  "97464595"
 ],
 "paid_after_termination": [
  "34062233",
  "90289560"
 ]
}
```

## t4_payroll-heldout-00001 (payroll-set_b-1)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may be formatted with spaces or dashes; compare digits only.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Reply with only a JSON object:
{"ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Treasury
Pay period end: 2025-08-31

HR register:
persal_no,name,id_number,department,termination_date,appointment_date
30639427,"Petersen, Johan",980520 6905 088,Treasury,,16/08/2017
82106303,"Pillay, Karabo",600906 0687 188,Treasury,,21/03/2016
51625064,"Nkosi, Lerato",960123 8473 082,Treasury,,12/02/2019
64542188,"Khumalo, Palesa",990411 9644 189,Treasury,,08/05/2016
70543901,"Pillay, Anele",970203 6177 089,Treasury,,24/11/2005
67841105,"Molefe, Precious",800115 9885 185,Treasury,,28/06/2008
69896146,"Mabaso, Andile",601222 3136 085,Treasury,,14/01/2006
92996134,"Mabaso, Anele",870331 1027 180,Treasury,,30/03/2016
39430303,"Ndlovu, Mpho",830118 2692 081,Treasury,,14/07/2003
58605240,"Venter, Zanele",700904 0128 187,Treasury,,05/04/2002
41133305,"Shabalala, Mpho",880711 0617 180,Treasury,,01/05/2007
33100024,"Mabaso, Khanyisile",820726 5966 088,Treasury,,05/04/2015
63078491,"Maseko, Karabo",670127 1926 088,Treasury,,25/10/2010
83146010,"Mthembu, Precious",980403 3741 188,Treasury,,12/12/2008
37182430,"Pillay, Pieter",801102 1259 188,Treasury,,18/12/2003
25590549,"Molefe, Sipho",830507 4122 180,Treasury,,01/10/2001
60333485,"Petersen, Willem",720513 0700 188,Treasury,,06/10/2014
89157913,"Mahlangu, Khanyisile",890707 3577 189,Treasury,,07/08/2017
47683159,"Mokoena, Sibusiso",701120 0948 081,Treasury,,04/04/2013
67487554,"van der Merwe, Andile",800618 3866 085,Treasury,,17/03/2013
89468537,"Sithole, Themba",701228 5880 082,Treasury,,18/06/2020
34563158,"Zulu, Kagiso",830718 3766 188,Treasury,,17/09/2008
83425935,"Moloi, Khanyisile",800717 5156 188,Treasury,,27/12/2009
86034558,"Shabalala, Karabo",690925 8820 089,Treasury,,19/09/2011
28807783,"Shabalala, Andile",850304 8891 183,Treasury,,21/01/2008
90704913,"Venter, Pieter",891114 3036 085,Treasury,,21/04/2007
54139347,"Jacobs, Lindiwe",870310 4196 085,Treasury,,20/05/2011
82995176,"Shabalala, Willem",851127 2497 080,Treasury,,26/12/2012
37183862,"Mthembu, Johan",730114 0474 185,Treasury,,04/02/2022
11261904,"Govender, Tshepo",930506 6875 083,Treasury,,23/05/2013
72030717,"Pillay, Nomvula",981015 4535 085,Treasury,,17/12/2019
31584369,"Khumalo, Zanele",720410 3493 087,Treasury,,18/03/2007
65061479,"Ndlovu, Anele",890910 2181 181,Treasury,,04/06/2018
82698290,"Nkosi, Tshepo",600325 8194 081,Treasury,,01/12/2012
43916744,"Venter, Thabo",880224 1724 187,Treasury,,13/07/2011
51883891,"Mokoena, Refilwe",701030 9146 084,Treasury,,06/05/2004
31031900,"Sithole, Pieter",871106 4086 188,Treasury,,22/11/2021
14356594,"Zulu, Khanyisile",660213 1592 088,Treasury,,15/04/2004
18374050,"van der Merwe, Johan",710622 6808 184,Treasury,,03/12/2018
10980711,"Moloi, Johan",930529 7545 083,Treasury,,03/10/2013
22927457,"Radebe, Palesa",750906 0306 183,Treasury,,25/01/2017
48966103,"Sithole, Mpho",980916 8133 085,Treasury,,24/01/2012
44094121,"Botha, Andile",790630 1570 082,Treasury,,27/05/2013
48281879,"Venter, Nomvula",671222 3502 083,Treasury,,23/02/2017
51165291,"Jacobs, Precious",650501 6736 185,Treasury,,07/03/2023
77529270
```

Gold answer:
```json
{
 "ghost_employees": [
  "68635499"
 ],
 "duplicate_id_numbers": [],
 "duplicate_bank_accounts": [
  "25015357",
  "63078491"
 ],
 "paid_after_termination": [
  "74579410"
 ]
}
```

## t4_payroll-heldout-00002 (payroll-set_b-2)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may be formatted with spaces or dashes; compare digits only.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Reply with only a JSON object:
{"ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Agriculture
Pay period end: 2025-07-31

HR register:
persal_no,name,appointment_date,department,termination_date,id_number
35335416,"Moloi, Willem",22/02/2005,Agriculture,,790321 0236 087
58301987,"Radebe, Naledi",21/01/2011,Agriculture,,680217 2612 080
75788723,"Petersen, Johan",30/08/2010,Agriculture,,970330 0879 186
79764371,"Shabalala, Palesa",27/07/2024,Agriculture,,650805 0098 181
17211804,"Petersen, Precious",01/04/2017,Agriculture,,870306 8252 080
32980610,"Mabaso, Willem",27/02/2007,Agriculture,,971023 3247 084
98288913,"Ntuli, Zanele",13/11/2014,Agriculture,13/05/2025,610913 0450 086
20233968,"Cele, Anele",06/08/2013,Agriculture,,660609 9772 186
52140257,"Dlamini, Zanele",18/09/2001,Agriculture,,901028 5094 181
71133138,"Nkosi, Sibusiso",20/02/2014,Agriculture,,930629 4787 181
82966110,"van der Merwe, Busisiwe",05/03/2005,Agriculture,,870617 1547 189
99756867,"Jacobs, Khanyisile",25/02/2011,Agriculture,,600430 2962 184
21327123,"Jacobs, Pieter",23/05/2005,Agriculture,,740603 8050 185
55263866,"Pillay, Bongani",08/10/2019,Agriculture,,970506 4123 081
59477576,"Pillay, Khanyisile",03/03/2007,Agriculture,,841005 1283 185
39091072,"Mthembu, Pieter",20/10/2018,Agriculture,,790413 7870 081
82649615,"Cele, Lindiwe",05/02/2001,Agriculture,,870813 3496 083
35557793,"Maseko, Lerato",15/12/2000,Agriculture,,930114 2439 184
70421791,"Mabaso, Andile",22/03/2015,Agriculture,,911124 6605 188
20667957,"Jacobs, Naledi",03/12/2022,Agriculture,,620523 6977 186
65673515,"Mabaso, Pieter",14/08/2005,Agriculture,,600711 8897 080
25845419,"Govender, Johan",15/11/2008,Agriculture,,691102 8598 086
24681171,"Nkosi, Bongani",18/05/2018,Agriculture,,770707 7384 181
54319715,"Maseko, Thabo",05/08/2011,Agriculture,,960926 9887 187
29237393,"Mokoena, Sipho",24/04/2003,Agriculture,,811009 5411 186
55296993,"Sithole, Tshepo",07/09/2015,Agriculture,,980526 6292 088
66430138,"Molefe, Andile",16/04/2010,Agriculture,01/05/2025,751005 5635 081
34596690,"Dlamini, Anele",12/02/2022,Agriculture,,911018 9948 084
75746717,"Radebe, Johan",23/01/2015,Agriculture,,790629 0738 088
91141156,"Dlamini, Willem",17/09/2009,Agriculture,,901021 2566 186
71968030,"Dlamini, Karabo",25/08/2006,Agriculture,,710214 5091 184
47909128,"Mokoena, Kagiso",30/04/2011,Agriculture,,911218 5246 182
16337451,"Venter, Bongani",22/01/2012,Agriculture,,850514 1953 182
81991806,"Venter, Nomvula",25/04/2009,Agriculture,,841015 9079 188
10011184,"Maseko, Lerato",28/10/2005,Agriculture,,901026 4783 184
63295798,"Mahlangu, Mpho",26/12/2017,Agriculture,,950810 0021 081
18073501,"Cele, Busisiwe",12/07/2003,Agriculture,,880105 5801 180
67241446,"Venter, Kagiso",01/06/2004,Agriculture,,650514 4187 087
34717678,"Mahlangu, Sipho",14/09/2014,Agriculture,,730725 9325 084
88949407,"Jacobs, Naledi",01/03/2015,Agriculture,,710522 1658 180
21284164,"Jacobs, Palesa",23/03/2018,Agriculture,,850812 7681 181
35906874,"Govender, Willem",28/04/2021,Agriculture,,721013 6809 181
59278636,"Naidoo, Karabo",23/04/2007,Agriculture,,810120 3764 186

```

Gold answer:
```json
{
 "ghost_employees": [
  "21959287",
  "71696213",
  "82616191",
  "99853960"
 ],
 "duplicate_id_numbers": [],
 "duplicate_bank_accounts": [],
 "paid_after_termination": [
  "98288913"
 ]
}
```

## t4_payroll-heldout-00003 (payroll-set_b-3)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may be formatted with spaces or dashes; compare digits only.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Reply with only a JSON object:
{"ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Community Safety
Pay period end: 2025-04-30

HR register:
persal_no,name,termination_date,id_number,department,appointment_date
57504058,"Mahlangu, Pieter",,860126 1494 188,Community Safety,01/01/2019
28444052,"Botha, Ayanda",,790926 5331 087,Community Safety,29/12/2005
97741647,"Shabalala, Anele",,921211 1148 088,Community Safety,08/04/2006
76432562,"Zulu, Anele",,700205 0049 187,Community Safety,19/03/2015
59670840,"Govender, Andile",15/10/2024,651204 7866 189,Community Safety,02/07/2022
99398113,"van der Merwe, Sipho",,670418 6355 088,Community Safety,07/08/2004
53920845,"Naidoo, Willem",,990105 9947 085,Community Safety,22/02/2003
95930519,"Jacobs, Precious",,810420 1927 086,Community Safety,24/02/2023
72177704,"Petersen, Zanele",,630830 7078 080,Community Safety,03/06/2014
47070170,"Cele, Pieter",27/11/2024,881206 3725 089,Community Safety,08/04/2009
53872634,"Mokoena, Willem",,601026 2328 183,Community Safety,28/04/2023
58362470,"Jacobs, Karabo",,711005 6302 086,Community Safety,22/08/2002
78188720,"Mokoena, Zanele",,830825 2385 181,Community Safety,18/11/2007
42479119,"Dlamini, Sibusiso",,890926 8190 182,Community Safety,20/08/2012
53429731,"Naidoo, Precious",,960725 2352 185,Community Safety,27/12/2022
56724793,"Maseko, Sibusiso",,920626 1124 089,Community Safety,29/08/2008
64611438,"Govender, Refilwe",,770724 6564 085,Community Safety,07/05/2006
76224567,"Radebe, Lindiwe",,810218 6921 181,Community Safety,14/09/2020
97194396,"Ndlovu, Andile",,810928 0923 088,Community Safety,12/01/2020
56276868,"Sithole, Khanyisile",,860221 5250 189,Community Safety,29/10/2015
90612505,"van der Merwe, Khanyisile",,780511 4767 085,Community Safety,16/11/2003
47656794,"Petersen, Anele",,850623 1239 086,Community Safety,16/11/2005
51993668,"Nkosi, Refilwe",,650406 4446 086,Community Safety,11/12/2018
25345750,"Ndlovu, Refilwe",,611031 8689 081,Community Safety,11/06/2015
10989493,"Zulu, Mpho",,630110 4390 188,Community Safety,12/04/2002
65895466,"Sithole, Andile",,790319 8067 181,Community Safety,24/04/2019
34924875,"Mahlangu, Zanele",,920507 5157 186,Community Safety,15/05/2019
91136319,"Mokoena, Refilwe",,840829 6693 184,Community Safety,22/02/2014
62735759,"Govender, Lerato",,600222 9261 185,Community Safety,29/03/2015
87595171,"Mabaso, Zanele",,741023 8298 081,Community Safety,17/02/2019
77019960,"Shabalala, Kagiso",02/09/2024,921030 7395 182,Community Safety,11/01/2017
73901724,"Mahlangu, Pieter",,750324 3242 183,Community Safety,13/07/2015
92004303,"Shabalala, Karabo",,701216 3365 180,Community Safety,25/08/2015
33166291,"Naidoo, Karabo",,740110 1385 089,Community Safety,22/03/2023
93752560,"Mokoena, Andile",,930131 0354 082,Community Safety,10/01/2014
49043764,"Molefe, Johan",,710901 6600 183,Community Safety,22/09/2003
17248338,"Molefe, Anele",,840731 7033 081,Community Safety,11/04/2006
50896398,"Molefe, Ayanda",,831210 5024 187,Community Safety,07/07/2022
47296366,"Khumalo, Refilwe",,680426 8011 086,Community Safety,18/12/2023
81768985,"Radebe, Khanyisile",,60100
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

## t4_payroll-heldout-00004 (payroll-set_b-4)

```
You are reviewing a provincial department's payroll for one pay period.
You are given the HR register and the payroll run. ID numbers and account numbers may be formatted with spaces or dashes; compare digits only.

Flag every PERSAL number that meets each rule:
- ghost_employees: paid in the payroll run but not on the HR register.
- duplicate_id_numbers: two or more PERSAL numbers paid under the same ID number. List all of them.
- duplicate_bank_accounts: one bank account receiving pay for two or more different ID numbers. List every PERSAL number paid into it.
- paid_after_termination: paid in this period although the HR register shows a termination date before the start of the pay period.

Reply with only a JSON object:
{"ghost_employees": [...], "duplicate_id_numbers": [...], "duplicate_bank_accounts": [...], "paid_after_termination": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Department: Treasury
Pay period end: 2025-07-31

HR register:
persal_no,termination_date,appointment_date,department,id_number,name
37999815,,25/02/2012,Treasury,651020 5361 183,"Moloi, Anele"
36492782,03/07/2024,04/10/2019,Treasury,991002 9073 187,"Mokoena, Refilwe"
13668597,,16/10/2005,Treasury,971001 7168 084,"Botha, Refilwe"
38861637,,02/08/2008,Treasury,921108 8239 086,"Khumalo, Ayanda"
66373667,,25/01/2016,Treasury,920805 3254 082,"Molefe, Naledi"
68552990,,23/02/2019,Treasury,820628 9186 087,"Mokoena, Khanyisile"
25244602,22/11/2024,10/01/2017,Treasury,791201 9527 182,"Shabalala, Busisiwe"
12074135,,04/08/2008,Treasury,971122 1340 188,"Mokoena, Johan"
34728602,,01/10/2018,Treasury,830702 6757 089,"Shabalala, Themba"
47472410,,03/06/2006,Treasury,660120 5267 080,"Dlamini, Khanyisile"
96560206,,13/12/2018,Treasury,950215 3952 086,"Govender, Refilwe"
16036123,,05/10/2011,Treasury,700916 7978 083,"Ndlovu, Khanyisile"
86990422,,30/11/2024,Treasury,891206 9808 085,"Sithole, Lerato"
35509563,,02/07/2023,Treasury,940605 6525 181,"Khumalo, Sibusiso"
87567025,,25/09/2014,Treasury,830731 5270 182,"Naidoo, Zanele"
53094983,,30/05/2019,Treasury,680925 4308 180,"Dlamini, Palesa"
57896683,,29/03/2016,Treasury,890102 3119 085,"Ndlovu, Palesa"
16908297,,21/06/2003,Treasury,910526 8776 182,"Ndlovu, Willem"
25006537,,27/05/2005,Treasury,680209 3293 085,"Shabalala, Anele"
23449379,,05/03/2024,Treasury,650722 0640 187,"Ntuli, Ayanda"
90560419,,02/04/2018,Treasury,710919 3467 182,"Mahlangu, Lerato"
97457371,,02/07/2023,Treasury,800215 7499 185,"Pillay, Johan"
14343335,,21/02/2024,Treasury,920618 3831 084,"Dlamini, Khanyisile"
14738715,,15/03/2014,Treasury,970919 0480 183,"Botha, Zanele"
38470471,,13/07/2002,Treasury,760623 6695 182,"Mahlangu, Lerato"
96093170,,24/05/2010,Treasury,830720 8503 087,"Molefe, Sibusiso"
64934732,,23/08/2013,Treasury,800411 2196 088,"Radebe, Tshepo"
62855624,,03/04/2018,Treasury,740614 6184 082,"Venter, Willem"
79140658,,07/07/2019,Treasury,780522 6509 086,"Dlamini, Thabo"
18415977,,14/06/2012,Treasury,820506 3273 186,"Cele, Pieter"
24326777,,24/11/2004,Treasury,971028 1049 184,"Shabalala, Tshepo"
12846063,,21/05/2013,Treasury,990216 2599 086,"Mokoena, Lindiwe"
93838117,,13/07/2003,Treasury,771013 8836 082,"Zulu, Busisiwe"
24235216,,20/02/2002,Treasury,840608 0708 184,"Sithole, Lindiwe"
92634337,,29/05/2023,Treasury,910624 6607 085,"Mabaso, Lerato"
82838419,,30/10/2014,Treasury,730421 5068 080,"Mabaso, Khanyisile"
96422543,,31/01/2011,Treasury,880614 7631 081,"Molefe, Busisiwe"
48587743,,17/01/2011,Treasury,840918 7344 085,"Zulu, Zanele"
58673234,,04/05/2021,Treasury,680108 4310 080,"Ntuli, Johan"
83421018,,15/09/2011,Treasury,980824 7602 185,"Radebe, Mpho"
28960434,,29/10/2005,Treasury,910718 5781 089,"Shabalala, Palesa"
67428634,,01/09/2013,Treasury,641213 4650 184,"Mokoena, Palesa"
99900456,,24/09/2013,Treasury,900303 2690 187,"Petersen, Karabo"
81222379,,24/12/2021,Treasury,851007 2818 180,"Moloi, Andile"
49617816,,19/05/2005,Treasury,981002 2379 088,"M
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

## t1_uifw-heldout-00000 (WC015)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Reply with only a JSON object: {"value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Swartland

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,10767.00
2021,irregular,Irregular Expenditure,,15407005.00
2021,unauthorised,Unauthorised Expenditure,,13258009.00
2022,fruitless,Fruitless and Wasteful Expenditure,,0.00
2022,irregular,Irregular Expenditure,,0.00
2022,unauthorised,Unauthorised Expenditure,,11717297.00
2023,fruitless,Fruitless and Wasteful Expenditure,,0.00
2023,irregular,Irregular Expenditure,,435563.00
2023,unauthorised,Unauthorised Expenditure,,5556386.00
2024,fruitless,Fruitless and Wasteful Expenditure,,0.00
2024,irregular,Irregular Expenditure,,13870217.00
2024,unauthorised,Unauthorised Expenditure,,0.00

Question: What was the amount reported for "Irregular Expenditure" in financial year 2020/21?
```

Gold answer:
```json
{
 "value": 15407005.0
}
```

## t1_uifw-heldout-00001 (GT482)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Reply with only a JSON object: {"value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Randfontein

Table:
financial_year_end,item_code,item_label,amount_type,amount
2012,fruitless,Fruitless and Wasteful Expenditure,,4224000.00
2012,irregular,Irregular Expenditure,,17540000.00
2012,unauthorised,Unauthorised Expenditure,,22141000.00
2013,fruitless,Fruitless and Wasteful Expenditure,,8620000.00
2013,irregular,Irregular Expenditure,,41316000.00
2013,unauthorised,Unauthorised Expenditure,,31035000.00
2014,fruitless,Fruitless and Wasteful Expenditure,,48320584.00
2014,unauthorised,Unauthorised Expenditure,,80720.00
2015,fruitless,Fruitless and Wasteful Expenditure,,11245830.00
2015,irregular,Irregular Expenditure,,164556251.00

Question: By how much did the amount reported for "Fruitless and Wasteful Expenditure" change from financial year 2011/12 to 2013/14? Give 2013/14 minus 2011/12.
```

Gold answer:
```json
{
 "value": 44096584.0
}
```

## t1_uifw-heldout-00002 (KZN227)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Reply with only a JSON object: {"value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Richmond

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,464868.00
2021,irregular,Irregular Expenditure,,22583824.00
2021,unauthorised,Unauthorised Expenditure,,6731230.00
2022,fruitless,Fruitless and Wasteful Expenditure,,15221.00
2022,irregular,Irregular Expenditure,,1283501.00
2022,unauthorised,Unauthorised Expenditure,,2397647.00
2023,fruitless,Fruitless and Wasteful Expenditure,,6137.00
2023,irregular,Irregular Expenditure,,0.00
2023,unauthorised,Unauthorised Expenditure,,0.00
2024,fruitless,Fruitless and Wasteful Expenditure,,498295.00
2024,irregular,Irregular Expenditure,,0.00
2024,unauthorised,Unauthorised Expenditure,,0.00

Question: By how much did the amount reported for "Fruitless and Wasteful Expenditure" change from financial year 2020/21 to 2023/24? Give 2023/24 minus 2020/21.
```

Gold answer:
```json
{
 "value": 33427.0
}
```

## t1_uifw-heldout-00003 (EC108)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Reply with only a JSON object: {"value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Kouga

Table:
financial_year_end,item_code,item_label,amount_type,amount
2021,fruitless,Fruitless and Wasteful Expenditure,,37528.00
2021,irregular,Irregular Expenditure,,3540531.00
2021,unauthorised,Unauthorised Expenditure,,0.00
2022,fruitless,Fruitless and Wasteful Expenditure,,41005.00
2022,irregular,Irregular Expenditure,,382748.00
2022,unauthorised,Unauthorised Expenditure,,0.00
2023,fruitless,Fruitless and Wasteful Expenditure,,111999.00
2023,irregular,Irregular Expenditure,,0.00
2023,unauthorised,Unauthorised Expenditure,,92827502.00
2024,fruitless,Fruitless and Wasteful Expenditure,,0.00
2024,irregular,Irregular Expenditure,,0.00
2024,unauthorised,Unauthorised Expenditure,,0.00

Question: By how much did the amount reported for "Unauthorised Expenditure" change from financial year 2021/22 to 2022/23? Give 2022/23 minus 2021/22.
```

Gold answer:
```json
{
 "value": 92827502.0
}
```

## t1_uifw-heldout-00004 (EC127)

```
You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Reply with only a JSON object: {"value": <number>, "reason": "one sentence naming the row or rows used"}

Municipality: Nkonkobe

Table:
financial_year_end,item_code,item_label,amount_type,amount
2012,fruitless,Fruitless and Wasteful Expenditure,,15000.00
2012,irregular,Irregular Expenditure,,1808000.00
2012,unauthorised,Unauthorised Expenditure,,148000.00
2013,fruitless,Fruitless and Wasteful Expenditure,,2221000.00
2013,irregular,Irregular Expenditure,,2200000.00
2013,unauthorised,Unauthorised Expenditure,,630000.00
2014,fruitless,Fruitless and Wasteful Expenditure,,47890103.00
2014,irregular,Irregular Expenditure,,35917952.00
2014,unauthorised,Unauthorised Expenditure,,38459002.00
2015,fruitless,Fruitless and Wasteful Expenditure,,1106552.00
2015,irregular,Irregular Expenditure,,14117756.00
2015,unauthorised,Unauthorised Expenditure,,35917952.00

Question: What was the amount reported for "Irregular Expenditure" in financial year 2011/12?
```

Gold answer:
```json
{
 "value": 1808000.0
}
```

## t3_budget-heldout-00000 (DC31)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Reply with only a JSON object:
{"above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: Nkangala
Financial year: 2019/20

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0700,Sale of Goods and Rendering of Services,150000.00,250000.00,214014.00
1100,Interest earned from Current and Non Current Assets,25450000.00,25450000.00,40430724.00
1300,Rent on Land,45000.00,45000.00,44281.00
1600,Operational Revenue,170000.00,235000.00,427370.00
2000,"Fines, penalties and forfeits",800000.00,800000.00,1839812.00
2100,Licences or permits,960000.00,960000.00,794121.00
2200,Transfer and subsidies - Operational,26922001.00,31922001.00,30719562.00
2400,Fuel Levy,332483000.00,332483000.00,332483000.00
2600,Gains on Disposal of Fixed and Intangible Assets,,,2876.00
2700,Other Gains,,,28160.00
3100,Employee related costs,152389223.00,152419223.00,155958158.00
3200,Remuneration of councillors,15108111.00,15110049.00,14798294.00
3400,Inventory consumed,8022009.00,8391502.00,6282947.00
3600,"Depreciation, Amortisation and Impairment",16138991.00,16138991.00,15974715.00
3700,"Interest, Dividends and Rent on Land",173789.00,173789.00,142553.00
3800,Contracted services,58515761.00,55700033.00,44211794.00
3900,Transfers and subsidies,155420836.00,213108116.00,196943315.00
4100,Operational Cost and Other Cost,55362304.00,55107977.00,42263210.00
4200,Disposal of Fixed and Intangible Assets,,,95568.00
4600,Transfers and subsidies - capital (monetary allocations),2310000.00,12756815.00,2756815.00

```

Gold answer:
```json
{
 "above_budget": [
  "1100",
  "2000"
 ],
 "below_budget": [
  "3400",
  "3800",
  "4100",
  "4600"
 ]
}
```

## t3_budget-heldout-00001 (WC052)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Reply with only a JSON object:
{"above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: Prince Albert
Financial year: 2019/20

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,16549300.00,14968000.00,14851139.00
0400,Service charges - Water,4114600.00,4064600.00,4353877.00
0500,Service charges - Waste Water Management,3247000.00,3367000.00,3406468.00
0600,Service charges - Waste Management,1721200.00,1671200.00,1704452.00
0700,Sale of Goods and Rendering of Services,289000.00,289000.00,210713.00
0800,Agency services,200000.00,200000.00,218158.00
1000,Interest earned from Receivables,910000.00,910000.00,891677.00
1100,Interest earned from Current and Non Current Assets,2560000.00,3612000.00,3358732.00
1300,Rent on Land,89000.00,89000.00,136885.00
1400,Rental from Fixed Assets,397000.00,397000.00,352567.00
1600,Operational Revenue,,,46236.00
1800,Property rates,3936350.00,3936350.00,3743151.00
1900,Surcharges and Taxes,2100000.00,2100000.00,
2000,"Fines, penalties and forfeits",3089000.00,3089000.00,3935988.00
2100,Licences or permits,,,73421.00
2200,Transfer and subsidies - Operational,31600580.00,32780050.00,30419774.00
2300,Interest Receivables,90000.00,90000.00,553848.00
3100,Employee related costs,24674680.00,25155563.00,22921148.00
3200,Remuneration of councillors,3197300.00,3197300.00,3126956.00
3300,Bulk purchases - electricity,12124150.00,12124150.00,11377111.00
3400,Inventory consumed,672700.00,1727400.00,1483854.00
3600,"Depreciation, Amortisation and Impairment",3340000.00,3340000.00,4618182.00
3700,"Interest, Dividends and Rent on Land",1055000.00,1410000.00,673804.00
3800,Contracted services,8589000.00,9471570.00,6249104.00
3900,Transfers and subsidies,960000.00,1135935.00,373435.00
4000,Irrecoverable debts written off,5260000.00,5260000.00,8664198.00
4100,Operational Cost and Other Cost,11019610.00,10668450.00,9571735.00
4200,Disposal of Fixed and Intangible Assets,,,55071.00
4600,Transfers and subsidies - capital (monetary allocations),20247420.00,31266140.00,12368716.00

```

Gold answer:
```json
{
 "above_budget": [
  "3600",
  "4000"
 ],
 "below_budget": [
  "3800",
  "4100",
  "4600"
 ]
}
```

## t3_budget-heldout-00002 (EC138)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Reply with only a JSON object:
{"above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: Sakhisizwe
Financial year: 2021/22

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,12871082.00,12871091.00,14559110.00
0400,Service charges - Water,,1.00,
0500,Service charges - Waste Water Management,,2.00,5179.00
0600,Service charges - Waste Management,4872937.00,4872937.00,4391267.00
0700,Sale of Goods and Rendering of Services,579065.00,579076.00,252806.00
0800,Agency services,2409083.00,2409084.00,1108400.00
1000,Interest earned from Receivables,5956050.00,5956055.00,4028203.00
1100,Interest earned from Current and Non Current Assets,,2.00,810640.00
1300,Rent on Land,,1.00,
1400,Rental from Fixed Assets,1399190.00,1399196.00,677327.00
1500,Licence or permits,258029.00,258030.00,284263.00
1600,Operational Revenue,90943.00,90957.00,5935.00
1800,Property rates,9159822.00,9159832.00,6964477.00
2000,"Fines, penalties and forfeits",1512743.00,1512746.00,16040.00
2100,Licences or permits,4904.00,4906.00,673434.00
2200,Transfer and subsidies - Operational,79101667.00,79101679.00,78979625.00
2300,Interest Receivables,,1.00,3219976.00
2600,Gains on Disposal of Fixed and Intangible Assets,,,390000.00
3100,Employee related costs,37295887.00,31571464.00,42643762.00
3200,Remuneration of councillors,5126939.00,3676944.00,7046866.00
3300,Bulk purchases - electricity,15552710.00,15452709.00,15839635.00
3400,Inventory consumed,1458893.00,770900.00,1588829.00
3600,"Depreciation, Amortisation and Impairment",10831500.00,10831507.00,10585822.00
3700,"Interest, Dividends and Rent on Land",561589.00,652192.00,2129281.00
3800,Contracted services,17860891.00,17458402.00,14383924.00
3900,Transfers and subsidies,,,2065977.00
4000,Irrecoverable debts written off,3980262.00,3980264.00,13765042.00
4100,Operational Cost and Other Cost,17073181.00,17791902.00,13282204.00
4600,Transfers and subsidies - capital (monetary allocations),49434976.00,49434987.00,31685257.00

```

Gold answer:
```json
{
 "above_budget": [
  "0300",
  "2300",
  "3100",
  "3200",
  "3700",
  "4000"
 ],
 "below_budget": [
  "0800",
  "1000",
  "1800",
  "2000",
  "3800",
  "4100",
  "4600"
 ]
}
```

## t3_budget-heldout-00003 (WC013)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Reply with only a JSON object:
{"above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: Bergrivier
Financial year: 2023/24

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,168205528.00,149554528.00,146618983.00
0400,Service charges - Water,40832312.00,41747312.00,44528808.00
0500,Service charges - Waste Water Management,19207000.00,17374000.00,17211049.00
0600,Service charges - Waste Management,39604000.00,36462000.00,36959849.00
0700,Sale of Goods and Rendering of Services,8951000.00,9054000.00,9785481.00
0800,Agency services,4925000.00,4933000.00,4809673.00
1000,Interest earned from Receivables,,5738600.00,6201857.00
1100,Interest earned from Current and Non Current Assets,11533000.00,18033000.00,18498029.00
1400,Rental from Fixed Assets,1669000.00,1735000.00,1455640.00
1500,Licence or permits,82000.00,28000.00,10234.00
1590,Development Charges,,,543739.00
1600,Operational Revenue,1957000.00,2008105.00,993782.00
1800,Property rates,104433703.00,107033703.00,107400452.00
2000,"Fines, penalties and forfeits",24344000.00,24332000.00,24775830.00
2100,Licences or permits,,,6391.00
2200,Transfer and subsidies - Operational,92430391.00,83404706.00,83094335.00
2300,Interest Receivables,6200000.00,3305000.00,3311731.00
2500,Operational Revenue,,10454000.00,10912293.00
2600,Gains on Disposal of Fixed and Intangible Assets,500000.00,1000000.00,611696.00
2700,Other Gains,2800000.00,2800000.00,6058357.00
2900,Total Revenue (excluding capital transfers and contributions),,,523788209.00
3100,Employee related costs,182396121.00,173227504.00,167041923.00
3200,Remuneration of councillors,7272855.00,7336000.00,7328144.00
3300,Bulk purchases - electricity,129216000.00,139000000.00,144988077.00
3400,Inventory consumed,23235000.00,23923136.00,18428990.00
3500,Debt impairment,34208000.00,37720000.00,42265120.00
3600,"Depreciation, Amortisation and Impairment",32656000.00,27608000.00,25325645.00
3700,"Interest, Dividends and Rent on Land",26527300.00,26946000.00,27109398.00
3800,Contracted services,46526000.00,45912402.00,38162672.00
3900,Transfers and subsidies,9701000.00,9966210.00,10169390.00
4100,Operational Cost and Other Cost,45832000.00,48423772.00,38586380.00
4200,Disposal of Fixed and Intangible Assets,,,-500764.00
4300,Other Losses,2805000.00,2805000.00,
4400,Total Expenditure,,,518904975.00
4500,Surplus/(Deficit),,,4883234.00
4600,Transfers and subsidies - capital (monetary allocations),49870609.00,58594086.00,52885495.00
4800,Surplus/(Deficit) after capital transfers and contributions,,,57768729.00
5000,Surplus/(Deficit) after income tax,,,57768729.00
5300,Surplus/(Deficit) attributable to municipality,,,57768729.00
5600,Surplus/(Deficit) for the year,,,57768729.00

```

Gold answer:
```json
{
 "above_budget": [
  "2700",
  "3500"
 ],
 "below_budget": [
  "1600",
  "3400",
  "3800",
  "4100"
 ]
}
```

## t3_budget-heldout-00004 (LIM361)

```
You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
- below_budget: adjusted budget minus audited actual is more than 10% of the absolute adjusted budget, and the difference is at least R1,000,000.
List the item_code of every row that meets each rule.

Reply with only a JSON object:
{"above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}
Use empty lists where nothing applies.

Municipality: Thabazimbi
Financial year: 2019/20

Statement of financial performance:
item_code,item_label,original_budget,adjusted_budget,audited_actual
0300,Service charges - Electricity,88920068.00,75654972.00,70804110.00
0400,Service charges - Water,38692997.00,51645342.00,56562790.00
0500,Service charges - Waste Water Management,27446007.00,27447099.00,24856212.00
0600,Service charges - Waste Management,20485998.00,20485998.00,15151312.00
0700,Sale of Goods and Rendering of Services,611724.00,593362.00,455194.00
1000,Interest earned from Receivables,24388248.00,24333468.00,21908667.00
1100,Interest earned from Current and Non Current Assets,,54780.00,1465311.00
1400,Rental from Fixed Assets,465336.00,465336.00,422979.00
1500,Licence or permits,,,1823964.00
1600,Operational Revenue,275736.00,36600.00,44505.00
1800,Property rates,60349392.00,73145675.00,77048837.00
2000,"Fines, penalties and forfeits",130248.00,130248.00,1323262.00
2100,Licences or permits,3156000.00,930488.00,15370.00
2200,Transfer and subsidies - Operational,97364988.00,97364988.00,97663000.00
2600,Gains on Disposal of Fixed and Intangible Assets,,,-5526506.00
2700,Other Gains,,,-396800.00
3100,Employee related costs,136739796.00,127187270.00,124463520.00
3200,Remuneration of councillors,11204448.00,10215999.00,8897007.00
3300,Bulk purchases - electricity,92324988.00,81607485.00,81453849.00
3400,Inventory consumed,37120536.00,31398682.00,37717310.00
3500,Debt impairment,,,58350242.00
3600,"Depreciation, Amortisation and Impairment",28709472.00,28709472.00,13678190.00
3700,"Interest, Dividends and Rent on Land",12624000.00,10168969.00,14944418.00
3800,Contracted services,49650000.00,44950000.00,28576206.00
3900,Transfers and subsidies,,7211584.00,
4000,Irrecoverable debts written off,6991536.00,6991536.00,
4100,Operational Cost and Other Cost,21884772.00,17177000.00,22651666.00
4600,Transfers and subsidies - capital (monetary allocations),72228000.00,,94961067.00

```

Gold answer:
```json
{
 "above_budget": [
  "1100",
  "2000",
  "3400",
  "3700",
  "4100"
 ],
 "below_budget": [
  "0600",
  "3200",
  "3600",
  "3800"
 ]
}
```

