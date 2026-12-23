"""Deterministic synthetic dataset generator for FIXORA (Vizianagaram, AP).

Generates separated raw demonstration artifacts under datasets/:
- vizianagaram_complaints.json (520 diverse complaints: EN, TE, Mixed/Tanglish)
- vizianagaram_complaints.csv
- incident_groups.json (ground-truth incident groups)
- demo_users.csv (1 admin + 12 citizens, clearly marked synthetic)

Also creates clearly labeled synthetic demonstration evidence photographs under
static/demo_photos/ using Pillow so no unrelated photos are misrepresented as
real civic incidents.
"""
from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from backend.ai_engine import detect_language, preprocess_text
from backend.config import CATEGORY_COLORS, DATASETS_DIR, DEMO_PHOTOS_DIR

SEED = 20260417

# 14 realistic Vizianagaram neighborhoods with plausible coordinates (synthetic demo refs)
NEIGHBORHOODS: list[dict[str, Any]] = [
    {"name": "RTC Complex", "lat": 18.1124, "lon": 83.4018, "zone": "Central Transit", "landmarks": ["Main Bus Stand Gate 1", "RTC Out Gate Road", "Auto Stand Opposite RTC", "Platform Entry Lane"]},
    {"name": "Railway Station", "lat": 18.1173, "lon": 83.4121, "zone": "East Transit", "landmarks": ["Station Main Approach", "Reservation Counter Lane", "Parcel Office Road", "East Exit Parking"]},
    {"name": "Three Lantern Junction", "lat": 18.1066, "lon": 83.4052, "zone": "Commercial Core", "landmarks": ["Junction Circle North", "Old Post Office Road", "Signal Corner East", "Market Entry Street"]},
    {"name": "Clock Tower & Fort Area", "lat": 18.1029, "lon": 83.4129, "zone": "Heritage Core", "landmarks": ["Near Fort Main Gate", "Clock Tower Circle", "Moat Perimeter Road", "Maharajah College Lane"]},
    {"name": "Balaji Nagar", "lat": 18.1155, "lon": 83.3910, "zone": "Residential West", "landmarks": ["3rd Cross Road", "Community Park Gate", "Water Tank Street", "Sai Baba Temple Lane"]},
    {"name": "Dasannapeta", "lat": 18.1194, "lon": 83.3976, "zone": "Residential North", "landmarks": ["Main Bazaar Corner", "Primary School Road", "Milk Booth Junction", "East Colony 2nd Lane"]},
    {"name": "Phool Bagh", "lat": 18.0979, "lon": 83.3991, "zone": "Residential South", "landmarks": ["Phool Bagh Park Road", "Library Cross Street", "Hospital Link Road", "South Garden Gate"]},
    {"name": "Contonment", "lat": 18.0942, "lon": 83.4088, "zone": "Cantonment South", "landmarks": ["Parade Ground Road", "Police Quarters Lane", "Main Avenue Circle", "Cantonment Market"]},
    {"name": "Kotha Agraharam", "lat": 18.1092, "lon": 83.3948, "zone": "Old Residential", "landmarks": ["Temple Tank Street", "Vegetable Stall Lane", "Corner Pharmacy Road", "Narrow Heritage Cross"]},
    {"name": "Collectorate & Ring Road", "lat": 18.1241, "lon": 83.3887, "zone": "Civic Corridor", "landmarks": ["Collectorate Gate 2", "Ring Road Median", "Service Road West", "Bus Shelter Junction"]},
    {"name": "VUDA Colony", "lat": 18.1286, "lon": 83.4035, "zone": "Planned Residential", "landmarks": ["Phase 2 Park Corner", "Sector B Main Lane", "Overhead Tank Road", "Shopping Complex Front"]},
    {"name": "Gajularega", "lat": 18.1008, "lon": 83.3842, "zone": "West Outskirts", "landmarks": ["Gajularega Main Road", "School Bus Stop", "Sub-station Crossing", "Canal Bridge Approach"]},
    {"name": "Babametta", "lat": 18.1108, "lon": 83.4214, "zone": "East Residential", "landmarks": ["Babametta Arch Road", "Mosque Cross Lane", "Community Hall Front", "East Bypass Link"]},
    {"name": "Ayodhya Nagar", "lat": 18.1215, "lon": 83.4202, "zone": "North-East Colony", "landmarks": ["4th Lane Junction", "Mini Market Road", "Anganwadi Street", "Play Ground Corner"]},
]

# 1 Admin + 12 Realistic Synthetic Citizen Accounts
DEMO_USERS: list[dict[str, Any]] = [
    {"user_code": "ADM-001", "full_name": "K. Srinivas Rao (Municipal Commissioner Demo)", "email": "admin@fixora.demo", "phone": "+91-90000-00001", "role": "admin", "neighborhood": "Collectorate & Ring Road", "preferred_language": "en", "demo_password_hint": "FixoraAdmin@2026"},
    {"user_code": "CIT-001", "full_name": "Ravi Kumar Korada", "email": "ravi.kumar@fixora.demo", "phone": "+91-90000-00101", "role": "citizen", "neighborhood": "RTC Complex", "preferred_language": "en", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-002", "full_name": "Lakshmi Narayana P.", "email": "lakshmi.p@fixora.demo", "phone": "+91-90000-00102", "role": "citizen", "neighborhood": "RTC Complex", "preferred_language": "te", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-003", "full_name": "Ananya Devi Challa", "email": "ananya.challa@fixora.demo", "phone": "+91-90000-00103", "role": "citizen", "neighborhood": "Railway Station", "preferred_language": "en", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-004", "full_name": "Venkata Sai Reddy", "email": "venkat.reddy@fixora.demo", "phone": "+91-90000-00104", "role": "citizen", "neighborhood": "Balaji Nagar", "preferred_language": "te", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-005", "full_name": "Priya Darshini M.", "email": "priya.m@fixora.demo", "phone": "+91-90000-00105", "role": "citizen", "neighborhood": "Three Lantern Junction", "preferred_language": "en", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-006", "full_name": "Suresh Babu Gedela", "email": "suresh.gedela@fixora.demo", "phone": "+91-90000-00106", "role": "citizen", "neighborhood": "Dasannapeta", "preferred_language": "te", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-007", "full_name": "Swathi Kothapalli", "email": "swathi.k@fixora.demo", "phone": "+91-90000-00107", "role": "citizen", "neighborhood": "Phool Bagh", "preferred_language": "en", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-008", "full_name": "Naveen Teja Varma", "email": "naveen.varma@fixora.demo", "phone": "+91-90000-00108", "role": "citizen", "neighborhood": "Clock Tower & Fort Area", "preferred_language": "en", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-009", "full_name": "Bhavani Prasad N.", "email": "bhavani.n@fixora.demo", "phone": "+91-90000-00109", "role": "citizen", "neighborhood": "VUDA Colony", "preferred_language": "te", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-010", "full_name": "Harika Srikanth", "email": "harika.s@fixora.demo", "phone": "+91-90000-00110", "role": "citizen", "neighborhood": "Kotha Agraharam", "preferred_language": "en", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-011", "full_name": "Mahesh Chandra B.", "email": "mahesh.b@fixora.demo", "phone": "+91-90000-00111", "role": "citizen", "neighborhood": "Gajularega", "preferred_language": "en", "demo_password_hint": "Citizen@2026"},
    {"user_code": "CIT-012", "full_name": "Padmavathi S.", "email": "padmavathi.s@fixora.demo", "phone": "+91-90000-00112", "role": "citizen", "neighborhood": "Babametta", "preferred_language": "te", "demo_password_hint": "Citizen@2026"},
]

# 32 rich, handcrafted multi-lingual incident groups across Vizianagaram
INCIDENT_GROUP_TEMPLATES: list[dict[str, Any]] = [
    {
        "gt_label": "GT-RTC-POTHOLE-01",
        "title": "Large Pothole Cluster Outside RTC Complex Gate",
        "category": "Roads & Potholes",
        "neighborhood": "RTC Complex",
        "lat": 18.1125, "lon": 83.4017,
        "is_recurring": True, "status": "In Progress",
        "items": [
            ("Large pothole near the RTC bus stand", "There is a large deep pothole right outside the RTC Complex bus stand gate causing bikes and autos to skid dangerously.", "en"),
            ("Road damaged beside bus station", "The asphalt road beside the main RTC bus station has cracked into a wide crater and poses an urgent accident risk.", "en"),
            ("ఆర్టీసీ బస్ స్టాండ్ పక్కన రోడ్డులో పెద్ద గుంత", "ఆర్టీసీ కాంప్లెక్స్ బస్ స్టాండ్ దగ్గర రోడ్డుపై పెద్ద గుంత ఏర్పడింది. వాహనదారులకు చాలా ప్రమాదం ఉంది.", "te"),
            ("RTC bus stand pakkana road lo pedda gunta", "RTC complex busstand pakkana road lo pedda gunta undi, night time accidents avutunnayi, urgent ga repair cheyandi.", "mixed"),
            ("Deep pot hole hurting autos at RTC out gate", "Massive pot hole near RTC complex out gate has filled with rainwater and auto rickshaws get stuck every morning.", "en"),
            ("RTC Complex road pit causing traffic jam", "Commuters near RTC Complex are facing severe traffic jam because vehicles swerve to avoid the deep crater on the main road.", "en"),
        ],
    },
    {
        "gt_label": "GT-RTC-GARBAGE-02",
        "title": "Overflowing Garbage Pile Behind RTC Auto Stand",
        "category": "Garbage Accumulation",
        "neighborhood": "RTC Complex",
        "lat": 18.1129, "lon": 83.4024,
        "is_recurring": True, "status": "Verified",
        "items": [
            ("Garbage pile overflowing near RTC auto stand", "Uncollected garbage dump near the RTC auto stand has been overflowing for 4 days with terrible bad smell.", "en"),
            ("RTC auto stand daggara chetha kuppa", "RTC Complex auto stand daggara chetha kuppa nindipoyindi, chala durvasana vastundi. Ventane clean cheyandi.", "mixed"),
            ("ఆర్టీసీ దగ్గర చెత్తకుప్ప దుర్వాసన", "ఆర్టీసీ బస్టాండ్ సమీపంలో చెత్తకుప్ప పేరుకుపోయి దుర్వాసన వస్తోంది. దోమలు ఎక్కువవుతున్నాయి.", "te"),
            ("Trash waste not lifted beside RTC complex", "Municipal trash bin beside RTC complex is overflowing onto the footpath creating foul odor for passengers.", "en"),
            ("Stinking rubbish heap near bus stand corner", "Rotting waste and plastic litter piled at the RTC complex corner attracting stray animals and mosquitoes.", "en"),
        ],
    },
    {
        "gt_label": "GT-RLY-DRAIN-03",
        "title": "Blocked Sewage Drain Overflowing at Railway Station Road",
        "category": "Drainage & Sewage",
        "neighborhood": "Railway Station",
        "lat": 18.1174, "lon": 83.4122,
        "is_recurring": True, "status": "Assigned",
        "items": [
            ("Sewage drain overflowing near Railway Station", "Blocked drainage channel in front of Vizianagaram Railway Station approach road is spilling dirty sewage onto the lane.", "en"),
            ("Railway station mundu murugu neeru pongutundi", "Railway station road lo drainage block ayyi murugu neeru road meeda pongutundi, chala vasana vastundi.", "mixed"),
            ("రైల్వే స్టేషన్ వద్ద మురుగు డ్రైనేజీ పొంగుతోంది", "రైల్వే స్టేషన్ ప్రధాన రోడ్డులో డ్రైనేజీ నిండిపోయి మురుగు నీరు రోడ్డుపై పారుతోంది. ప్రయాణికులు ఇబ్బంది పడుతున్నారు.", "te"),
            ("Clogged gutter at railway station exit", "Choked sewer gutter near the railway station parking exit is causing stagnant black water and foul smell.", "en"),
            ("Drainage water stagnation at station approach", "Dirty drainage water has stagnated for three days on the railway station main approach lane posing health hazard.", "en"),
            ("Open sewer spill outside parcel office", "Clogged drain outside railway station parcel office overflowing with sewage water every evening.", "en"),
        ],
    },
    {
        "gt_label": "GT-RLY-LIGHT-04",
        "title": "Dark Approach Road Due to Failed Streetlights at Railway Station",
        "category": "Streetlight Failures",
        "neighborhood": "Railway Station",
        "lat": 18.1168, "lon": 83.4116,
        "is_recurring": False, "status": "Under Review",
        "items": [
            ("Streetlights not working at Railway Station road", "Six consecutive streetlights on the Railway Station east exit road have been off for a week leaving it pitch dark.", "en"),
            ("Railway station road lo street lights velagatledu", "Railway station exit road lo street lights panicheyatledu, rathri chala cheekati ga undi, pramadam ga undi.", "mixed"),
            ("రైల్వే స్టేషన్ రోడ్డులో వీధి దీపాలు వెలగడం లేదు", "రైల్వే స్టేషన్ రోడ్డులో వీధిదీపాలు పనిచేయడం లేదు. రాత్రి వేళల్లో చాలా చీకటిగా ఉండి మహిళలకు ఇబ్బందిగా ఉంది.", "te"),
            ("Faulty lamps causing blackout near station parking", "Defective lamp posts near the railway station auto stand have caused complete darkness after 6 PM.", "en"),
            ("Pitch dark stretch near railway reservation lane", "Broken streetlight timers leaving the reservation counter lane completely dark every night.", "en"),
        ],
    },
    {
        "gt_label": "GT-TLJ-WATER-05",
        "title": "Burst Drinking Water Pipeline at Three Lantern Junction",
        "category": "Water Leakage",
        "neighborhood": "Three Lantern Junction",
        "lat": 18.1065, "lon": 83.4051,
        "is_recurring": True, "status": "In Progress",
        "items": [
            ("Major drinking water pipe burst at Three Lantern Junction", "A municipal drinking water pipeline burst near Three Lantern Junction wasting thousands of liters of clean water daily.", "en"),
            ("Three Lantern daggara water pipe pagilindi", "Three Lantern Junction daggara drinking water pipe pagilindi, road meeda neellu waste ga pravahistunnayi.", "mixed"),
            ("త్రీ లాంతర్ జంక్షన్ వద్ద తాగునీటి పైప్ పగిలింది", "త్రీ లాంతర్ జంక్షన్ వద్ద మంచినీటి పైపు పగిలిపోయి నీరు వృథాగా రోడ్డుపై పారుతోంది. అత్యవసరంగా బాగు చేయండి.", "te"),
            ("Clean water leaking heavily at signal corner", "Continuous high-pressure water leakage from an underground main pipe at Three Lantern signal corner.", "en"),
            ("Broken municipal pipe flooding junction street", "Ruptured water supply pipe beside the old post office at Three Lantern Junction is flooding the shop fronts.", "en"),
            ("Water wastage due to cracked supply line", "Cracked drinking water pipeline leaking non-stop near Three Lantern Junction north corner.", "en"),
        ],
    },
    {
        "gt_label": "GT-TLJ-SANITATION-06",
        "title": "Unhygienic Public Toilet at Three Lantern Market",
        "category": "Public Sanitation",
        "neighborhood": "Three Lantern Junction",
        "lat": 18.1069, "lon": 83.4057,
        "is_recurring": True, "status": "Submitted",
        "items": [
            ("Public toilet filthy and unusable at Three Lantern market", "The public washroom near Three Lantern market has no running water and is extremely dirty and unhygienic.", "en"),
            ("Market public toilet chala dirty ga undi", "Three Lantern market daggara public toilet lo water ledu, chala durvasana and unhygienic ga undi.", "mixed"),
            ("మార్కెట్ మరుగుదొడ్డి శుభ్రంగా లేదు", "త్రీ లాంతర్ మార్కెట్ వద్ద ఉన్న పబ్లిక్ మరుగుదొడ్డి చాలా మురికిగా ఉండి వాడటానికి వీలు లేకుండా ఉంది.", "te"),
            ("Broken restroom doors and bad smell at market", "Public restroom near Three Lantern market corner lacks sanitation maintenance, broken taps and terrible odor.", "en"),
            ("No cleaning at public urinal near market lane", "Shopkeepers and women visitors complain about pathetic sanitation at Three Lantern public urinal.", "en"),
        ],
    },
    {
        "gt_label": "GT-FORT-POTHOLE-07",
        "title": "Cracked Road & Deep Pits Near Fort Main Gate",
        "category": "Roads & Potholes",
        "neighborhood": "Clock Tower & Fort Area",
        "lat": 18.1028, "lon": 83.4130,
        "is_recurring": False, "status": "Resolved",
        "items": [
            ("Damaged road surface near Vizianagaram Fort gate", "Severe potholes and cracked tar road right in front of the Fort Main Gate causing danger to cyclists.", "en"),
            ("Fort gate daggara road padipoyindi", "Clock tower nundi fort gate velle road lo guntalu ekkuvaga unnayi, bikes slip avutunnayi.", "mixed"),
            ("కోట ప్రధాన ద్వారం వద్ద రోడ్డు గుంతలు", "విజయనగరం కోట ప్రధాన ద్వారం దగ్గర రోడ్డు బాగా దెబ్బతిని పెద్ద గుంతలు ఏర్పడ్డాయి.", "te"),
            ("Uneven road pits outside Maharajah College lane", "Several deep pits on the historic fort perimeter road slowing down college buses and students.", "en"),
        ],
    },
    {
        "gt_label": "GT-FORT-LIGHT-08",
        "title": "Clock Tower Circle Floodlights Outage",
        "category": "Streetlight Failures",
        "neighborhood": "Clock Tower & Fort Area",
        "lat": 18.1032, "lon": 83.4126,
        "is_recurring": False, "status": "Verified",
        "items": [
            ("Clock Tower streetlights turned off at night", "Four high-mast lamps around Clock Tower Circle are dead, creating heavy darkness during evening rush.", "en"),
            ("Clock tower circle lo street lights velagadam ledu", "Clock tower circle daggara lamps aaripoyayi, rathri chala cheekati ga untundi.", "mixed"),
            ("క్లాక్ టవర్ సర్కిల్ వద్ద లైట్లు పనిచేయట్లేదు", "క్లాక్ టవర్ సర్కిల్ చుట్టూ ఉన్న స్ట్రీట్ లైట్లు వారం నుండి వెలగడం లేదు.", "te"),
            ("No illumination at Clock Tower pedestrian crossing", "Pedestrian safety risk at Clock Tower junction because overhead streetlights are completely out.", "en"),
        ],
    },
    {
        "gt_label": "GT-BALAJI-WATER-09",
        "title": "Recurring Pipeline Leak at Balaji Nagar 3rd Cross",
        "category": "Water Leakage",
        "neighborhood": "Balaji Nagar",
        "lat": 18.1156, "lon": 83.3909,
        "is_recurring": True, "status": "Assigned",
        "items": [
            ("Water leakage from overhead tank valve in Balaji Nagar", "Continuous water leak at the 3rd Cross valve junction in Balaji Nagar flooding the residential lane every morning.", "en"),
            ("Balaji Nagar water tank street lo water leakage", "Balaji Nagar 3rd cross water pipe leakage malli start ayindi, chala neellu waste avutunnayi.", "mixed"),
            ("బాలాజీ నగర్ 3వ క్రాస్ లో నీటి లీకేజీ", "బాలాజీ నగర్ 3వ క్రాస్ లో పైప్ లైన్ నుండి రోజూ తాగునీరు లీక్ అవుతోంది.", "te"),
            ("Pipe joint leak causing muddy puddles in Balaji Nagar", "Leaking water pipe joint outside Sai Baba Temple lane turning the street slippery and muddy.", "en"),
            ("Low water pressure due to main leak Balaji Nagar", "Households losing pressure in Balaji Nagar because the 3rd cross distribution line is leaking continuously.", "en"),
        ],
    },
    {
        "gt_label": "GT-BALAJI-GARBAGE-10",
        "title": "Missed Garbage Collection Beside Balaji Nagar Park",
        "category": "Garbage Accumulation",
        "neighborhood": "Balaji Nagar",
        "lat": 18.1152, "lon": 83.3914,
        "is_recurring": False, "status": "Submitted",
        "items": [
            ("Garbage not collected near Balaji Nagar park gate", "Household waste bags dumped beside Balaji Nagar community park have not been cleared for five days.", "en"),
            ("Balaji Nagar park daggara chetha teyaledu", "Balaji Nagar community park gate pakkana chetha kuppaga padindi, domalu perigayi.", "mixed"),
            ("బాలాజీ నగర్ పార్క్ దగ్గర చెత్త తొలగించలేదు", "బాలాజీ నగర్ పార్క్ గేటు వద్ద చెత్త పేరుకుపోయి దుర్వాసన వస్తోంది.", "te"),
            ("Plastic waste littering children park entrance", "Stray dogs tearing open uncollected garbage sacks outside Balaji Nagar park entrance.", "en"),
        ],
    },
    {
        "gt_label": "GT-DASAN-DRAIN-11",
        "title": "Open Manhole & Blocked Drain Near Dasannapeta School",
        "category": "Drainage & Sewage",
        "neighborhood": "Dasannapeta",
        "lat": 18.1195, "lon": 83.3975,
        "is_recurring": True, "status": "In Progress",
        "items": [
            ("Open uncovered manhole near Dasannapeta school", "Urgent danger: an uncovered sewage manhole right outside Dasannapeta primary school road puts children at severe risk.", "en"),
            ("Dasannapeta school daggara manhole terichi undi", "Dasannapeta primary school road lo manhole cover virigipoyindi, pillalaku pedda pramadam undi, ventane fix cheyandi.", "mixed"),
            ("దాసన్నపేట పాఠశాల వద్ద మ్యాన్ హోల్ తెరిచి ఉంది", "దాసన్నపేట స్కూల్ రోడ్డులో మ్యాన్ హోల్ మూత పగిలిపోయి తెరిచి ఉంది. చిన్నపిల్లలకు చాలా ప్రమాదం.", "te"),
            ("Broken sewer lid and drain overflow at Dasannapeta", "Cracked manhole lid beside clogged drain on Dasannapeta school street needs immediate replacement.", "en"),
            ("Hazardous open drain slab outside primary school", "Missing concrete slab over sewage drain near Dasannapeta school gate causing daily hazard.", "en"),
        ],
    },
    {
        "gt_label": "GT-DASAN-POTHOLE-12",
        "title": "Road Erosion at Dasannapeta Main Bazaar",
        "category": "Roads & Potholes",
        "neighborhood": "Dasannapeta",
        "lat": 18.1191, "lon": 83.3979,
        "is_recurring": False, "status": "Under Review",
        "items": [
            ("Deep craters along Dasannapeta bazaar road", "After recent rains the Dasannapeta bazaar junction road eroded badly with three consecutive deep potholes.", "en"),
            ("Dasannapeta bazaar lo road guntalu", "Dasannapeta main bazaar corner lo road chala dabbathindi, vehicles velthunte skid avutunnayi.", "mixed"),
            ("దాసన్నపేట బజార్ రోడ్డులో లోతైన గుంతలు", "దాసన్నపేట ప్రధాన బజార్ వద్ద రోడ్డు పాడైపోయి పెద్ద గుంతలు పడ్డాయి.", "te"),
            ("Broken tar patch slowing Dasannapeta market traffic", "Crumbled road patch near Dasannapeta milk booth junction creating evening congestion.", "en"),
        ],
    },
    {
        "gt_label": "GT-PHOOL-SANITATION-13",
        "title": "Stagnant Mosquito Breeding Drain Behind Phool Bagh Hospital Link",
        "category": "Public Sanitation",
        "neighborhood": "Phool Bagh",
        "lat": 18.0978, "lon": 83.3992,
        "is_recurring": True, "status": "Verified",
        "items": [
            ("Heavy mosquito breeding near Phool Bagh hospital link", "Stagnant dirty water and unhygienic dumping beside Phool Bagh library cross is causing severe mosquito menace.", "en"),
            ("Phool Bagh daggara domalu chala perigayi", "Phool Bagh hospital link road lo stagnant water valla domalu perigi fever vastondi, fogging and cleaning cheyandi.", "mixed"),
            ("ఫూల్ బాగ్ వద్ద దోమలు మరియు అపరిశుభ్రత", "ఫూల్ బాగ్ ఆసుపత్రి రోడ్డులో మురుగు నీరు నిలిచి దోమలు విపరీతంగా పెరుగుతున్నాయి.", "te"),
            ("Unhygienic stagnant pool posing dengue risk", "Dirty stagnant water behind Phool Bagh library requires immediate sanitation drive and bleaching.", "en"),
            ("Foul public sanitation around Phool Bagh park corner", "Garbage and open urination near Phool Bagh garden wall creating serious health hazard for patients.", "en"),
        ],
    },
    {
        "gt_label": "GT-PHOOL-LIGHT-14",
        "title": "Dead Streetlights Along Phool Bagh Library Cross",
        "category": "Streetlight Failures",
        "neighborhood": "Phool Bagh",
        "lat": 18.0982, "lon": 83.3988,
        "is_recurring": False, "status": "Resolved",
        "items": [
            ("Streetlights dead on Phool Bagh library street", "Three consecutive LED streetlights near Phool Bagh library cross have stopped glowing.", "en"),
            ("Phool Bagh library lane cheekati ga undi", "Phool Bagh library street lo lights velagatledu, senior citizens walk cheyadaniki ibbandi ga undi.", "mixed"),
            ("ఫూల్ బాగ్ లైబ్రరీ వీధిలో చీకటి", "ఫూల్ బాగ్ లైబ్రరీ క్రాస్ రోడ్ లో వీధి దీపాలు పనిచేయడం లేదు.", "te"),
            ("Broken LED lamp near South Garden Gate", "Flickering and dead streetlight pole outside Phool Bagh South Garden gate.", "en"),
        ],
    },
    {
        "gt_label": "GT-CANT-OTHER-15",
        "title": "Damaged Footpath & Fallen Guard Rail at Contonment Avenue",
        "category": "Other Infrastructure",
        "neighborhood": "Contonment",
        "lat": 18.0943, "lon": 83.4089,
        "is_recurring": False, "status": "Assigned",
        "items": [
            ("Broken footpath slabs near Contonment Parade Ground", "Pedestrian footpath slabs near Contonment Parade Ground have collapsed leaving sharp iron rods exposed.", "en"),
            ("Contonment road footpath virigipoyindi", "Contonment avenue lo footpath slabs padipoyayi, walkers ki chala ibbandi undi.", "mixed"),
            ("కంటోన్మెంట్ రోడ్డులో ఫుట్ పాత్ దెబ్బతింది", "కంటోన్మెంట్ పరేడ్ గ్రౌండ్ వద్ద ఫుట్ పాత్ స్లాబ్స్ పగిలిపోయి నడవడానికి ప్రమాదకరంగా ఉంది.", "te"),
            ("Bent guard rail blocking sidewalk at Contonment circle", "Damaged pedestrian guard rail protruding into the sidewalk near police quarters lane.", "en"),
        ],
    },
    {
        "gt_label": "GT-CANT-POTHOLE-16",
        "title": "Water-Filled Pothole at Contonment Market Entry",
        "category": "Roads & Potholes",
        "neighborhood": "Contonment",
        "lat": 18.0940, "lon": 83.4084,
        "is_recurring": False, "status": "Submitted",
        "items": [
            ("Wide pothole at Contonment market entrance", "A wide pothole at the entrance to Contonment market stays hidden under muddy water after showers.", "en"),
            ("Contonment market mundu pedda gunta", "Contonment market entry daggara pedda gunta undi, scooters balance tappi padutunnaru.", "mixed"),
            ("కంటోన్మెంట్ మార్కెట్ వద్ద రోడ్డులో గుంత", "కంటోన్మెంట్ మార్కెట్ ప్రవేశం వద్ద రోడ్డులో పెద్ద గుంత ఏర్పడి ప్రమాదాలు జరుగుతున్నాయి.", "te"),
            ("Cracked asphalt corner near Contonment bus stop", "Damaged road edge creating deep depression near Contonment market bus stop.", "en"),
        ],
    },
    {
        "gt_label": "GT-KOTHA-DRAIN-17",
        "title": "Blocked Narrow Lane Drain in Kotha Agraharam",
        "category": "Drainage & Sewage",
        "neighborhood": "Kotha Agraharam",
        "lat": 18.1091, "lon": 83.3949,
        "is_recurring": True, "status": "Under Review",
        "items": [
            ("Narrow lane drain choked in Kotha Agraharam", "Plastic waste has completely choked the open drain near Kotha Agraharam temple tank street causing overflow.", "en"),
            ("Kotha Agraharam temple lane lo kalva block", "Kotha Agraharam vegetable stall lane lo murugu kalva block ayyi intlo daggara neeru nilichindi.", "mixed"),
            ("కొత్త అగ్రహారంలో డ్రైనేజీ కాలువ మూసుకుపోయింది", "కొత్త అగ్రహారం గుడి వీధిలో డ్రైనేజీ నిండి మురుగు నీరు ఇళ్ల ముందు నిలుస్తోంది.", "te"),
            ("Sewage backflow in Kotha Agraharam cross street", "Residents reporting sewage backflow and foul smell from clogged side drain near pharmacy road.", "en"),
        ],
    },
    {
        "gt_label": "GT-KOTHA-GARBAGE-18",
        "title": "Vegetable Waste Dumping at Kotha Agraharam Corner",
        "category": "Garbage Accumulation",
        "neighborhood": "Kotha Agraharam",
        "lat": 18.1095, "lon": 83.3945,
        "is_recurring": True, "status": "In Progress",
        "items": [
            ("Rotting vegetable waste pile in Kotha Agraharam", "Stall owners dump rotting vegetable waste daily at Kotha Agraharam corner attracting cattle and flies.", "en"),
            ("Kotha Agraharam vegetable waste kuppa", "Kotha Agraharam corner lo kooragayala chetha kuppa vesi chala durvasana vastundi.", "mixed"),
            ("కొత్త అగ్రహారం వద్ద కూరగాయల చెత్త పేరుకుంది", "కొత్త అగ్రహారంలో కూరగాయల వ్యర్థాలు రోడ్డుపై వేస్తుండటంతో దుర్వాసన వ్యాపిస్తోంది.", "te"),
            ("Organic trash spilling over lane near tank", "Large heap of organic garbage and plastic bags blocking half the street near Kotha Agraharam tank.", "en"),
        ],
    },
    {
        "gt_label": "GT-COLL-OTHER-19",
        "title": "Malfunctioning Traffic Signal at Collectorate Ring Road",
        "category": "Other Infrastructure",
        "neighborhood": "Collectorate & Ring Road",
        "lat": 18.1242, "lon": 83.3886,
        "is_recurring": True, "status": "Verified",
        "items": [
            ("Traffic signal light dead at Collectorate junction", "The green and red signal lights at Collectorate Ring Road junction are completely non-functional causing chaos.", "en"),
            ("Collectorate junction signal panicheyatledu", "Ring road Collectorate Gate 2 daggara traffic signal off ayyi heavy traffic jam avutundi.", "mixed"),
            ("కలెక్టరేట్ జంక్షన్ వద్ద ట్రాఫిక్ సిగ్నల్ పనిచేయట్లేదు", "కలెక్టరేట్ రింగ్ రోడ్ జంక్షన్ వద్ద ట్రాఫిక్ సిగ్నల్ ఆగిపోవడంతో ప్రమాదాలు జరుగుతున్నాయి.", "te"),
            ("Broken signal timer creating peak hour gridlock", "Traffic signal outage at Ring Road bus shelter junction needs urgent electrical repair.", "en"),
            ("Unregulated crossing due to faulty signal pole", "Signal pole showing blank screen at Collectorate Gate 2 during morning office hours.", "en"),
        ],
    },
    {
        "gt_label": "GT-COLL-LIGHT-20",
        "title": "Dark Ring Road Median Stretch Near Collectorate",
        "category": "Streetlight Failures",
        "neighborhood": "Collectorate & Ring Road",
        "lat": 18.1238, "lon": 83.3891,
        "is_recurring": False, "status": "Assigned",
        "items": [
            ("Ring Road median streetlights completely dark", "Around 200 meters of Ring Road median near Collectorate service road have no working lights at night.", "en"),
            ("Ring road lo lights levu chala cheekati", "Collectorate service road west lo street lights off lo unnayi, speeding cars ki dangerous.", "mixed"),
            ("రింగ్ రోడ్ మీడియన్ లైట్లు వెలగడం లేదు", "కలెక్టరేట్ సమీపంలోని రింగ్ రోడ్ డివైడర్ లైట్లు పనిచేయకపోవడంతో రాత్రి చీకటిగా ఉంటోంది.", "te"),
            ("High-speed corridor unsafe due to dark lamps", "Multiple faulty streetlight poles along Ring Road median near Collectorate crossing.", "en"),
        ],
    },
    {
        "gt_label": "GT-VUDA-WATER-21",
        "title": "Underground Supply Pipe Leak at VUDA Colony Sector B",
        "category": "Water Leakage",
        "neighborhood": "VUDA Colony",
        "lat": 18.1285, "lon": 83.4036,
        "is_recurring": False, "status": "In Progress",
        "items": [
            ("Water supply pipe leaking near VUDA Sector B", "Clean water gushing out from an underground cracked pipe beside VUDA Colony Phase 2 park corner.", "en"),
            ("VUDA colony water pipe leakage undi", "VUDA Colony sector B lane lo underground water pipe leak ayyi road antha neellu nilichayi.", "mixed"),
            ("వుడా కాలనీ సెక్టార్ బి లో నీటి లీకేజీ", "వుడా కాలనీ ఫేజ్ 2 పార్క్ వద్ద భూగర్భ మంచినీటి పైప్ లీక్ అవుతోంది.", "te"),
            ("Municipal line leak wasting drinking water VUDA", "Water seeping continuously onto Sector B main road near overhead tank in VUDA Colony.", "en"),
        ],
    },
    {
        "gt_label": "GT-VUDA-GARBAGE-22",
        "title": "Open Construction Debris & Trash Dump in VUDA Phase 2",
        "category": "Garbage Accumulation",
        "neighborhood": "VUDA Colony",
        "lat": 18.1289, "lon": 83.4031,
        "is_recurring": False, "status": "Resolved",
        "items": [
            ("Illegal trash and debris dumping near VUDA shopping complex", "Unattended garbage and construction waste dumped behind the VUDA Colony shopping complex front.", "en"),
            ("VUDA complex daggara chetha mariyu debris", "VUDA colony shopping complex pakkana chetha kuppaga padindi, clear cheyandi.", "mixed"),
            ("వుడా షాపింగ్ కాంప్లెక్స్ వద్ద చెత్త డంప్", "వుడా కాలనీ షాపింగ్ కాంప్లెక్స్ దగ్గర చెత్త, నిర్మాణ వ్యర్థాలు పేరుకుపోయాయి.", "te"),
            ("Garbage pile blocking walkway near Phase 2 park", "Household waste and plastic litter spilling over the corner near VUDA park.", "en"),
        ],
    },
    {
        "gt_label": "GT-GAJU-POTHOLE-23",
        "title": "Deep Potholes at Gajularega Canal Bridge Approach",
        "category": "Roads & Potholes",
        "neighborhood": "Gajularega",
        "lat": 18.1007, "lon": 83.3843,
        "is_recurring": True, "status": "Assigned",
        "items": [
            ("Large pothole near Gajularega canal bridge", "Deep road pothole at the Gajularega canal bridge approach causing two-wheeler accidents daily.", "en"),
            ("Gajularega bridge daggara road lo pedda gunta", "Gajularega canal bridge approach road lo pedda guntalu unnayi, school bus velthunte danger.", "mixed"),
            ("గజులరేగ వంతెన వద్ద రోడ్డులో పెద్ద గుంత", "గజులరేగ కాలువ వంతెన దగ్గర రోడ్డుపై పెద్ద గుంత ఉండి ప్రమాదాలు జరుగుతున్నాయి.", "te"),
            ("Severe road damage outside Gajularega school stop", "Damaged asphalt and craters right near Gajularega school bus stop slowing traffic badly.", "en"),
            ("Rainwater filled crater at Gajularega sub-station", "Wide deep crater filled with murky rainwater near Gajularega sub-station crossing.", "en"),
        ],
    },
    {
        "gt_label": "GT-GAJU-DRAIN-24",
        "title": "Overflowing Storm Drain Near Gajularega Main Road",
        "category": "Drainage & Sewage",
        "neighborhood": "Gajularega",
        "lat": 18.1011, "lon": 83.3839,
        "is_recurring": True, "status": "Submitted",
        "items": [
            ("Blocked storm drain overflowing onto Gajularega main road", "Silted drain on Gajularega main road overflows sewage water into roadside shops after light rain.", "en"),
            ("Gajularega main road lo drain pongutundi", "Gajularega road lo drainage block ayyi murugu neeru shops mundu pravahistundi.", "mixed"),
            ("గజులరేగ మెయిన్ రోడ్ పై డ్రైనేజీ పొంగుతోంది", "గజులరేగ ప్రధాన రహదారిపై డ్రైనేజీ నీరు దుకాణాల ముందు నిలుస్తోంది.", "te"),
            ("Foul drainage backflow at Gajularega bus stop", "Stagnant black sewage water overflowing from choked culvert near Gajularega crossing.", "en"),
        ],
    },
    {
        "gt_label": "GT-BABA-WATER-25",
        "title": "Water Main Leakage Near Babametta Arch Road",
        "category": "Water Leakage",
        "neighborhood": "Babametta",
        "lat": 18.1109, "lon": 83.4215,
        "is_recurring": False, "status": "Verified",
        "items": [
            ("Drinking water pipeline leaking at Babametta Arch", "Steady stream of drinking water leaking from damaged flange near Babametta Arch road since two days.", "en"),
            ("Babametta arch daggara neeru leak avutundi", "Babametta arch road lo drinking water pipe leak ayyi road antha water waste avutundi.", "mixed"),
            ("బాబామెట్ట ఆర్చ్ వద్ద మంచినీటి లీకేజీ", "బాబామెట్ట ఆర్చ్ రోడ్ లో తాగునీటి పైపు పగిలిపోయి నీరు వృథా అవుతోంది.", "te"),
            ("Burst feeder pipe near Babametta community hall", "High pressure water leak flooding the corner outside Babametta community hall.", "en"),
        ],
    },
    {
        "gt_label": "GT-BABA-LIGHT-26",
        "title": "Faulty Streetlights in Babametta Mosque Cross Lane",
        "category": "Streetlight Failures",
        "neighborhood": "Babametta",
        "lat": 18.1105, "lon": 83.4211,
        "is_recurring": False, "status": "Resolved",
        "items": [
            ("Streetlights out in Babametta mosque lane", "Multiple streetlamps stopped glowing in Babametta mosque cross lane causing dark evenings.", "en"),
            ("Babametta mosque lane lo lights off", "Babametta cross lane lo veedhi deepalu velagatledu, chala cheekati ga undi.", "mixed"),
            ("బాబామెట్ట మసీదు వీధిలో వీధి దీపాలు పనిచేయట్లేదు", "బాబామెట్ట మసీదు క్రాస్ రోడ్డులో వీధి దీపాలు వెలగక చీకటిగా ఉంది.", "te"),
            ("Dark alley behind Babametta community hall", "No working overhead lamp near Babametta bypass link road.", "en"),
        ],
    },
    {
        "gt_label": "GT-AYOD-SANITATION-27",
        "title": "Poor Sanitation Around Ayodhya Nagar Anganwadi Street",
        "category": "Public Sanitation",
        "neighborhood": "Ayodhya Nagar",
        "lat": 18.1216, "lon": 83.4201,
        "is_recurring": True, "status": "Assigned",
        "items": [
            ("Unhygienic waste near Ayodhya Nagar Anganwadi", "Open dumping and stagnant puddles right beside Ayodhya Nagar Anganwadi street risking toddlers' health.", "en"),
            ("Ayodhya Nagar anganwadi daggara sanitation ledu", "Anganwadi center pakkana murugu neeru mariyu chetha valla pillalaku health hazard undi.", "mixed"),
            ("అయోధ్య నగర్ అంగన్‌వాడీ వద్ద అపరిశుభ్రత", "అయోధ్య నగర్ అంగన్‌వాడీ వీధిలో మురుగు నీరు, చెత్త వల్ల చిన్నపిల్లలకు అనారోగ్యం వస్తోంది.", "te"),
            ("Bleaching and fogging urgently needed at Anganwadi", "Strong odor and dense mosquitoes outside Ayodhya Nagar playground and Anganwadi corner.", "en"),
        ],
    },
    {
        "gt_label": "GT-AYOD-GARBAGE-28",
        "title": "Overfilled Community Bin at Ayodhya Nagar Mini Market",
        "category": "Garbage Accumulation",
        "neighborhood": "Ayodhya Nagar",
        "lat": 18.1212, "lon": 83.4206,
        "is_recurring": False, "status": "Submitted",
        "items": [
            ("Overflowing municipal bin at Ayodhya Nagar market", "Blue and green waste bins at Ayodhya Nagar mini market have overflowed for 3 days straight.", "en"),
            ("Ayodhya nagar mini market chetha kuppa", "Mini market daggara dustbin nindipoyindi, chetha antha road meeda padindi.", "mixed"),
            ("అయోధ్య నగర్ మినీ మార్కెట్ వద్ద చెత్త నిండింది", "అయోధ్య నగర్ మినీ మార్కెట్ దగ్గర చెత్తకుండీలు నిండి రోడ్డుపైకి చెత్త వస్తోంది.", "te"),
            ("Stray cattle scattering uncollected trash", "Uncollected market garbage scattered across 4th lane junction in Ayodhya Nagar.", "en"),
        ],
    },
    {
        "gt_label": "GT-RTC-OTHER-29",
        "title": "Broken Bus Shelter Roof & Seating at RTC Out Gate",
        "category": "Other Infrastructure",
        "neighborhood": "RTC Complex",
        "lat": 18.1121, "lon": 83.4013,
        "is_recurring": False, "status": "Under Review",
        "items": [
            ("Damaged passenger shelter roof near RTC Complex", "Tin roof sheet of the passenger bus shelter near RTC Complex out gate is loose and dangerous in wind.", "en"),
            ("RTC complex bus shelter roof virigipoyindi", "RTC gate bayata bus shelter roof sheet loose ga undi, gaali vaste padipoye pramadam undi.", "mixed"),
            ("ఆర్టీసీ బస్ షెల్టర్ పైకప్పు దెబ్బతింది", "ఆర్టీసీ కాంప్లెక్స్ అవుట్ గేట్ వద్ద బస్ షెల్టర్ పైకప్పు విరిగి ప్రమాదకరంగా ఉంది.", "te"),
            ("Broken seating benches at RTC city bus stop", "Corroded iron benches and leaking shelter roof causing hardship to waiting elderly passengers.", "en"),
        ],
    },
    {
        "gt_label": "GT-RLY-POTHOLE-30",
        "title": "Deep Pothole Outside Railway Reservation Lane",
        "category": "Roads & Potholes",
        "neighborhood": "Railway Station",
        "lat": 18.1178, "lon": 83.4126,
        "is_recurring": False, "status": "Reopened",
        "items": [
            ("Large pothole near Railway Station reservation lane", "Huge pothole reappeared on Railway Station reservation counter lane right after patching failed last week.", "en"),
            ("Railway reservation road lo malli gunta", "Railway station reservation lane lo road patch padipoyi malli pedda gunta ayindi.", "mixed"),
            ("రైల్వే రిజర్వేషన్ రోడ్డులో మళ్లీ పెద్ద గుంత", "రైల్వే స్టేషన్ రిజర్వేషన్ లైన్ రోడ్డులో గతంలో వేసిన మరమ్మత్తు పోయి మళ్లీ గుంత పడింది.", "te"),
            ("Deep crater damaging vehicles near station gate", "Reopened deep pit on the east side lane outside Vizianagaram Railway Station.", "en"),
        ],
    },
    {
        "gt_label": "GT-FORT-WATER-31",
        "title": "Continuous Water Leakage Near Clock Tower Circle",
        "category": "Water Leakage",
        "neighborhood": "Clock Tower & Fort Area",
        "lat": 18.1030, "lon": 83.4133,
        "is_recurring": False, "status": "Resolved",
        "items": [
            ("Water pipe leak beside Clock Tower Circle", "Fresh water leaking steadily from the old supply line beside Clock Tower Circle shops.", "en"),
            ("Clock tower circle daggara neeru karutundi", "Clock tower shops pakkana pipe leak ayyi road meeda water flowing.", "mixed"),
            ("క్లాక్ టవర్ సర్కిల్ వద్ద నీరు కారుతోంది", "క్లాక్ టవర్ షాపుల దగ్గర మంచినీటి పైప్ నుండి నీరు లీక్ అవుతోంది.", "te"),
            ("Broken valve wasting clean water at Fort moat road", "Corroded municipal valve leaking continuously near Fort moat perimeter road.", "en"),
        ],
    },
    {
        "gt_label": "GT-COLL-DRAIN-32",
        "title": "Silted Culvert & Drainage Block at Collectorate Gate 2",
        "category": "Drainage & Sewage",
        "neighborhood": "Collectorate & Ring Road",
        "lat": 18.1245, "lon": 83.3883,
        "is_recurring": True, "status": "In Progress",
        "items": [
            ("Blocked culvert drain near Collectorate Gate 2", "Silt and plastic debris have blocked the roadside culvert near Collectorate Gate 2 causing sewage pooling.", "en"),
            ("Collectorate gate 2 daggara culvert block", "Collectorate gate 2 pakkana drainage culvert block ayyi murugu neeru nilustundi.", "mixed"),
            ("కలెక్టరేట్ గేట్ 2 వద్ద కల్వర్ట్ మూసుకుంది", "కలెక్టరేట్ గేట్ 2 దగ్గర కల్వర్ట్ డ్రైనేజీ పూడిపోయి మురుగు నీరు నిలుస్తోంది.", "te"),
            ("Standing dirty drain water at Collectorate entry", "Citizens visiting the Collectorate face foul smell from the overflowing culvert drain.", "en"),
        ],
    },
]

# Diverse templates for ungrouped singleton complaints (~375 records -> total ~520!)
SINGLETON_TEMPLATES: dict[str, list[tuple[str, str, str]]] = {
    "Roads & Potholes": [
        ("Cracked speed breaker at {lm}", "Unmarked damaged speed breaker near {lm} in {nb} is causing sudden braking and minor skids.", "en"),
        ("Loose gravel scattered on road near {lm}", "Construction gravel left across the turning at {lm}, {nb} poses a serious slipping hazard for two-wheelers.", "en"),
        ("{nb} {lm} daggara road chala uneven ga undi", "{nb} lo {lm} vadda road edge damage ayyi drive cheyadam kashtam ga undi, repair cheyandi.", "mixed"),
        ("{nb} {lm} వద్ద రోడ్డు దెబ్బతింది", "{nb} ప్రాంతంలోని {lm} దగ్గర రోడ్డుపై పగుళ్లు, గుంతలు ఏర్పడి రాకపోకలకు ఇబ్బందిగా ఉంది.", "te"),
        ("Sunken road patch near {lm}", "Utility trench dug last month near {lm} in {nb} has sunken below road level creating a rough bump.", "en"),
        ("Damaged concrete edge at {lm}", "Broken corner concrete slab beside {lm} in {nb} damages car tires during turning.", "en"),
        ("Missing zebra crossing paint near {lm}", "Faded zebra crossing markings at {lm}, {nb} make pedestrian crossing risky during busy hours.", "en"),
        ("Road caving in slowly beside {lm}", "A small section of road shoulder beside {lm} in {nb} appears to be hollowing out after rain.", "en"),
    ],
    "Garbage Accumulation": [
        ("Unattended household waste bags at {lm}", "Plastic garbage bags piled near {lm} in {nb} have not been picked up by the morning cart.", "en"),
        ("Dry leaves and plastic dumped at {lm}", "Heap of dry leaves mixed with plastic bottles accumulating at {lm}, {nb}.", "en"),
        ("{nb} {lm} pakkana chetha veyakunda dustbin pettandi", "{nb} lo {lm} daggara janalu chetha road meeda vestunnaru, clean chesi bin pettandi.", "mixed"),
        ("{nb} {lm} వద్ద చెత్త తొలగించండి", "{nb} లోని {lm} దగ్గర చెత్త పేరుకుపోయి దుర్వాసన వస్తోంది. మున్సిపల్ సిబ్బంది శుభ్రం చేయాలి.", "te"),
        ("Broken community dustbin near {lm}", "The municipal waste bin at {lm} in {nb} is cracked from the side spilling waste onto the street.", "en"),
        ("Hotel food waste dumped overnight at {lm}", "Leftover food waste dumped outside {lm}, {nb} is attracting stray dogs every morning.", "en"),
        ("Garden trimmings blocking corner at {lm}", "Large pile of cut tree branches and debris lying uncollected beside {lm} in {nb}.", "en"),
        ("Missed door-to-door collection in {nb}", "Waste collection vehicle skipped our lane near {lm} in {nb} for two consecutive days.", "en"),
    ],
    "Drainage & Sewage": [
        ("Slow-moving side drain near {lm}", "Roadside drain beside {lm} in {nb} needs desilting before the next rainfall.", "en"),
        ("Foul odor rising from storm grate at {lm}", "Strong sewage smell coming out of the drainage grating near {lm}, {nb} throughout the evening.", "en"),
        ("{nb} {lm} daggara drain lo silt perigindi", "{nb} lo {lm} pakkana side drain silt tho nindipoyindi, desilting cheyandi.", "mixed"),
        ("{nb} {lm} వద్ద డ్రైనేజీ శుభ్రం చేయాలి", "{nb} లోని {lm} దగ్గర డ్రైనేజీ కాలువలో పూడిక పేరుకుని నీరు నిలిచిపోతోంది.", "te"),
        ("Cracked drain cover slab at {lm}", "One concrete drain cover slab near {lm} in {nb} has developed a wide crack and wobbles when walked on.", "en"),
        ("Stagnant greywater puddle near {lm}", "Greywater from broken outlet pipe is pooling in front of homes near {lm} in {nb}.", "en"),
        ("Missing grill over rainwater pit at {lm}", "Iron grill covering the storm drain inlet near {lm}, {nb} is missing creating a trip hazard.", "en"),
    ],
    "Water Leakage": [
        ("Slow trickle from street tap at {lm}", "Public standpost tap at {lm} in {nb} keeps dripping continuously wasting water.", "en"),
        ("Wet patch indicating underground leak at {lm}", "Unexplained wet asphalt patch near {lm}, {nb} suggests a hidden underground water leak.", "en"),
        ("{nb} {lm} daggara public tap loose ga undi", "{nb} lo {lm} daggara public tap bandh avvatledu, roju neellu waste avutunnayi.", "mixed"),
        ("{nb} {lm} వద్ద నీటి ట్యాప్ లీక్ అవుతోంది", "{nb} లోని {lm} వద్ద ఉన్న పబ్లిక్ కుళాయి నుండి నిరంతరం నీరు వృథా అవుతోంది.", "te"),
        ("Muddy water supply reported near {lm}", "Residents near {lm} in {nb} received slightly muddy drinking water during morning supply.", "en"),
        ("Air valve seeping beside {lm}", "Small air release valve on the feeder line near {lm}, {nb} sprays water during peak pressure.", "en"),
        ("Damaged house service ferrule at {lm}", "Service connection joint right outside {lm} in {nb} is leaking onto the street gutter.", "en"),
    ],
    "Streetlight Failures": [
        ("Single flickering LED pole near {lm}", "Streetlight pole #4 near {lm} in {nb} flickers continuously all night disturbing nearby houses.", "en"),
        ("Light stays ON during daytime at {lm}", "Timer fault at {lm}, {nb} keeps streetlights switched on throughout the afternoon wasting power.", "en"),
        ("{nb} {lm} daggara okka pole light velagatledu", "{nb} lo {lm} vadda oka street light bulb off ayindi, night time chala dark ga undi.", "mixed"),
        ("{nb} {lm} వద్ద వీధి దీపం వెలగడం లేదు", "{nb} ప్రాంతంలోని {lm} వద్ద ఉన్న వీధి దీపం పనిచేయడం లేదు, దయచేసి మార్చండి.", "te"),
        ("Tilted streetlight pole near {lm}", "A streetlight pole beside {lm} in {nb} looks slightly tilted after a passing truck brushed it.", "en"),
        ("Exposed wire box on lamp pole at {lm}", "Junction box lid on the streetlight pole near {lm}, {nb} is missing leaving electrical wires exposed.", "en"),
        ("Dim streetlight bulb at {lm}", "Aging lamp near {lm} in {nb} gives very dim yellow light failing to illuminate the turning.", "en"),
    ],
    "Public Sanitation": [
        ("Need bleaching powder spray near {lm}", "Damp area beside {lm} in {nb} smells bad and requires bleaching powder and cleaning.", "en"),
        ("Mosquito fogging requested in {nb}", "Residents around {lm} in {nb} report rising mosquito count in the evening and request fogging.", "en"),
        ("{nb} {lm} daggara fogging cheyandi", "{nb} lo {lm} chuttu domalu chala perigayi, evening time bayataki ralekapotunnam.", "mixed"),
        ("{nb} {lm} వద్ద ఫాగింగ్ చేయాలి", "{nb} లోని {lm} ప్రాంతంలో దోమలు ఎక్కువయ్యాయి, దయచేసి ఫాగింగ్ చేయించండి.", "te"),
        ("Open urination nuisance beside wall at {lm}", "Lack of signage and lighting near {lm}, {nb} has led to open urination fouling the walkway.", "en"),
        ("Water tank cleaning overdue near {lm}", "Community water storage area near {lm} in {nb} needs periodic sanitation cleaning.", "en"),
        ("Unkempt public park corner at {lm}", "Overgrown weeds and littered wrappers in the corner near {lm} in {nb} need sweeping.", "en"),
    ],
    "Other Infrastructure": [
        ("Damaged road nameplate board at {lm}", "The street direction signboard at {lm} in {nb} is bent and barely readable.", "en"),
        ("Low-hanging unused cable near {lm}", "Tangled overhead cable hanging low across the lane near {lm} in {nb} catches tall autos.", "en"),
        ("{nb} {lm} daggara park bench virigipoyindi", "{nb} lo {lm} daggara oka bench virigipoyindi, elders kurchodaniki ibbandi.", "mixed"),
        ("{nb} {lm} వద్ద బోర్డు విరిగిపోయింది", "{nb} లోని {lm} వద్ద రోడ్డు సూచిక బోర్డు దెబ్బతింది, కొత్తది ఏర్పాటు చేయండి.", "te"),
        ("Faded reflective studs at divider near {lm}", "Cat-eye reflectors on the divider near {lm} in {nb} are missing reducing night visibility.", "en"),
        ("Damaged railing along park wall at {lm}", "Section of iron boundary railing beside {lm} in {nb} is rusted and broken.", "en"),
        ("Overgrown tree branch hiding sign at {lm}", "Low tree branches near {lm} in {nb} block visibility of the turning warning sign.", "en"),
        ("Cracked bus stop waiting tile at {lm}", "Flooring tiles under the waiting shelter at {lm} in {nb} are loose and uneven.", "en"),
    ],
}

STATUS_CHOICES = [
    ("Submitted", 0.22),
    ("Under Review", 0.14),
    ("Verified", 0.10),
    ("Assigned", 0.12),
    ("In Progress", 0.14),
    ("Resolved", 0.20),
    ("Reopened", 0.04),
    ("Rejected", 0.04),
]


def _weighted_choice(rng: random.Random, choices: list[tuple[str, float]]) -> str:
    r = rng.random()
    acc = 0.0
    for val, w in choices:
        acc += w
        if r <= acc:
            return val
    return choices[-1][0]


def generate_demo_photos() -> dict[str, list[str]]:
    """Generate clearly labeled synthetic demonstration evidence images per category."""
    DEMO_PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    generated: dict[str, list[str]] = {}

    palette_details = {
        "Roads & Potholes": ("ROAD SURFACE ISSUE", "Synthetic Illustration: Pothole / Damaged Asphalt", (225, 29, 72)),
        "Garbage Accumulation": ("WASTE & GARBAGE", "Synthetic Illustration: Overflowing Refuse Area", (217, 119, 6)),
        "Drainage & Sewage": ("DRAINAGE & SEWAGE", "Synthetic Illustration: Blocked Drain / Overflow", (124, 58, 237)),
        "Water Leakage": ("WATER PIPELINE", "Synthetic Illustration: Drinking Water Leak", (2, 132, 199)),
        "Streetlight Failures": ("STREETLIGHT OUTAGE", "Synthetic Illustration: Non-Working Lamp Post", (202, 138, 4)),
        "Public Sanitation": ("PUBLIC SANITATION", "Synthetic Illustration: Hygiene & Cleaning Needed", (5, 150, 105)),
        "Other Infrastructure": ("CIVIC INFRASTRUCTURE", "Synthetic Illustration: Footpath / Signage Damage", (71, 85, 105)),
    }

    try:
        font_lg = ImageFont.truetype("arial.ttf", 28)
        font_md = ImageFont.truetype("arial.ttf", 18)
        font_sm = ImageFont.truetype("arial.ttf", 14)
    except Exception:
        font_lg = ImageFont.load_default()
        font_md = ImageFont.load_default()
        font_sm = ImageFont.load_default()

    for idx, (cat, (headline, subtitle, rgb)) in enumerate(palette_details.items(), start=1):
        slug = cat.lower().replace(" & ", "_").replace(" ", "_")
        paths: list[str] = []
        for variant in (1, 2):
            fname = f"demo_{slug}_{variant}.png"
            out_path = DEMO_PHOTOS_DIR / fname
            img = Image.new("RGB", (640, 400), (244, 247, 251))
            draw = ImageDraw.Draw(img)

            # Top banner
            draw.rectangle([0, 0, 640, 56], fill=rgb)
            draw.text((20, 14), f"FIXORA  |  {headline}", fill=(255, 255, 255), font=font_md)

            # Stylized civic scene card
            draw.rounded_rectangle([28, 82, 612, 310], radius=14, fill=(255, 255, 255), outline=(218, 224, 233), width=2)
            # Subtle road/ground band
            draw.rectangle([48, 215, 592, 290], fill=(228, 233, 240))

            if "Road" in cat:
                draw.ellipse([215, 230, 425, 278], fill=(55, 65, 81), outline=(30, 41, 59), width=4)
                draw.ellipse([245, 240, 390, 268], fill=(100, 116, 139))
                draw.polygon([(320, 120), (355, 185), (285, 185)], fill=rgb)
                draw.text((314, 142), "!", fill=(255, 255, 255), font=font_lg)
            elif "Garbage" in cat:
                draw.rectangle([250, 175, 390, 270], fill=(100, 116, 139))
                for ox, oy, r in [(270, 165, 22), (315, 155, 26), (360, 168, 20), (235, 260, 18), (400, 260, 18)]:
                    draw.ellipse([ox - r, oy - r, ox + r, oy + r], fill=rgb)
            elif "Drainage" in cat:
                draw.rectangle([160, 225, 480, 275], fill=(88, 28, 135))
                for x in range(180, 470, 34):
                    draw.line([(x, 225), (x, 275)], fill=(216, 180, 254), width=3)
                draw.ellipse([230, 258, 440, 286], fill=(147, 51, 234))
            elif "Water" in cat:
                draw.rectangle([110, 200, 530, 222], fill=(71, 85, 105))
                draw.polygon([(310, 222), (260, 282), (360, 282)], fill=(56, 189, 248))
                draw.ellipse([220, 265, 415, 288], fill=(2, 132, 199))
            elif "Streetlight" in cat:
                draw.rectangle([310, 115, 326, 280], fill=(71, 85, 105))
                draw.rectangle([310, 115, 395, 128], fill=(71, 85, 105))
                draw.ellipse([372, 126, 418, 148], fill=(203, 213, 225), outline=rgb, width=3)
                draw.text((388, 152), "X", fill=(225, 29, 72), font=font_md)
            elif "Sanitation" in cat:
                draw.rounded_rectangle([240, 140, 400, 270], radius=10, fill=(209, 250, 229), outline=rgb, width=3)
                draw.text((280, 188), "CLEAN", fill=rgb, font=font_md)
            else:
                draw.rectangle([140, 190, 500, 230], fill=(148, 163, 184))
                draw.polygon([(300, 175), (340, 230), (260, 230)], fill=rgb)
                draw.text((294, 195), "!", fill=(255, 255, 255), font=font_md)

            draw.text((48, 96), f"{cat} — Sample View #{variant}", fill=(15, 23, 42), font=font_md)
            draw.text((48, 122), subtitle, fill=(71, 85, 105), font=font_sm)
            draw.text((48, 294), "Location: Vizianagaram, AP (Synthetic Coordinates)", fill=(100, 116, 139), font=font_sm)

            # Prominent disclaimer badge
            draw.rounded_rectangle([28, 328, 612, 376], radius=8, fill=(254, 243, 199), outline=(245, 158, 11), width=2)
            draw.text(
                (52, 344),
                "SYNTHETIC DEMONSTRATION PHOTO  •  NOT A REAL CITIZEN EVIDENCE PHOTO",
                fill=(146, 64, 14),
                font=font_sm,
            )

            img.save(out_path, format="PNG")
            paths.append(f"/static/demo_photos/{fname}")
        generated[cat] = paths

    return generated


def generate_all_datasets(target_total: int = 520) -> dict[str, Any]:
    """Deterministically generate raw datasets & demo photos."""
    rng = random.Random(SEED)
    DATASETS_DIR.mkdir(parents=True, exist_ok=True)
    photo_map = generate_demo_photos()

    citizen_codes = [u["user_code"] for u in DEMO_USERS if u["role"] == "citizen"]
    now = datetime(2026, 4, 17, 10, 0, 0, tzinfo=timezone.utc)

    complaints: list[dict[str, Any]] = []
    groups_out: list[dict[str, Any]] = []
    comp_idx = 1

    # 1. Build 32 ground-truth incident groups (~145 complaints)
    for g_idx, gt in enumerate(INCIDENT_GROUP_TEMPLATES, start=1):
        group_code = f"INC-{g_idx:03d}"
        base_days_ago = rng.randint(4, 38)
        base_created = now - timedelta(days=base_days_ago, hours=rng.randint(0, 20))
        groups_out.append({
            "group_code": group_code,
            "ground_truth_label": gt["gt_label"],
            "title": gt["title"],
            "category": gt["category"],
            "neighborhood": gt["neighborhood"],
            "latitude": gt["lat"],
            "longitude": gt["lon"],
            "status": gt["status"],
            "is_recurring": bool(gt["is_recurring"]),
            "member_count": len(gt["items"]),
            "created_at": base_created.isoformat(),
        })

        for item_i, (title, desc, lang) in enumerate(gt["items"]):
            # Realistic coordinate jitter (~30m to ~200m around the incident center)
            dlat = rng.uniform(-0.0014, 0.0014)
            dlon = rng.uniform(-0.0014, 0.0014)
            lat = round(gt["lat"] + dlat, 6)
            lon = round(gt["lon"] + dlon, 6)

            created_dt = base_created + timedelta(hours=item_i * rng.randint(3, 18))
            if created_dt > now:
                created_dt = now - timedelta(hours=rng.randint(1, 24))
            resolved_dt = None
            if gt["status"] == "Resolved":
                resolved_dt = (created_dt + timedelta(days=rng.randint(2, 6))).isoformat()
                if resolved_dt > now.isoformat():
                    resolved_dt = now.isoformat()

            # Pick varied citizens (keep RTC Group A deterministic for demo guide!)
            if gt["gt_label"] == "GT-RTC-POTHOLE-01" and item_i == 0:
                reporter = "CIT-001"
            elif gt["gt_label"] == "GT-RTC-POTHOLE-01" and item_i == 2:
                reporter = "CIT-002"
            else:
                reporter = rng.choice(citizen_codes)

            photo_url = None
            if item_i == 0 or (rng.random() < 0.35):
                photo_url = rng.choice(photo_map[gt["category"]])

            loc_desc = f"Near {gt['neighborhood']}" if rng.random() > 0.15 else ""
            complaints.append({
                "complaint_code": f"FXR-{comp_idx:04d}",
                "user_code": reporter,
                "title": title,
                "description": desc,
                "normalized_text": preprocess_text(desc, title, ""),
                "category": gt["category"],
                "language": lang,
                "status": gt["status"],
                "neighborhood": gt["neighborhood"],
                "location_description": loc_desc,
                "latitude": lat,
                "longitude": lon,
                "group_code": group_code,
                "ground_truth_label": gt["gt_label"],
                "is_recurring": bool(gt["is_recurring"]),
                "photo_url": photo_url,
                "created_at": created_dt.isoformat(),
                "resolved_at": resolved_dt,
                "is_synthetic": True,
            })
            comp_idx += 1

    # 2. Fill remaining complaints up to target_total (520) with diverse singleton complaints
    categories = list(SINGLETON_TEMPLATES.keys())
    uniq_idx = 1
    while len(complaints) < target_total:
        nb = rng.choice(NEIGHBORHOODS)
        lm = rng.choice(nb["landmarks"])
        cat = rng.choice(categories)
        tmpl_title, tmpl_desc, lang_tag = rng.choice(SINGLETON_TEMPLATES[cat])

        # Slight variation suffixes so descriptions are never identical
        en_suffixes = [
            "",
            " Kindly look into this at the earliest.",
            " Residents have requested attention twice already.",
            " This is especially troublesome during morning rush hour.",
            " Senior citizens and children are affected daily.",
            " Please assign a local field team soon.",
            " It worsened after light rain yesterday.",
        ]
        te_suffixes = [
            "",
            " దయచేసి త్వరగా చర్యలు తీసుకోండి.",
            " స్థానిక ప్రజలు చాలా ఇబ్బంది పడుతున్నారు.",
            " ఉదయం సమయంలో సమస్య ఎక్కువగా ఉంటుంది.",
        ]
        mix_suffixes = [
            "",
            " Dayachesi urgent ga solve cheyandi.",
            " Local residents ki chala ibbandi avutundi.",
            " Morning time ekkuva problem untundi.",
        ]
        suffix = rng.choice(en_suffixes if lang_tag == "en" else (te_suffixes if lang_tag == "te" else mix_suffixes))

        title = tmpl_title.format(nb=nb["name"], lm=lm)
        desc = tmpl_desc.format(nb=nb["name"], lm=lm) + suffix

        # Spread coordinates plausibly across neighborhood (avoiding exact cluster centers)
        lat = round(nb["lat"] + rng.uniform(-0.0042, 0.0042), 6)
        lon = round(nb["lon"] + rng.uniform(-0.0042, 0.0042), 6)

        days_ago = rng.randint(0, 44)
        created_dt = now - timedelta(days=days_ago, hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
        status = _weighted_choice(rng, STATUS_CHOICES)
        resolved_dt = None
        if status == "Resolved":
            res_dt = created_dt + timedelta(days=rng.randint(1, 8), hours=rng.randint(1, 12))
            resolved_dt = min(res_dt, now).isoformat()

        loc_desc = f"{lm}, {nb['name']}" if rng.random() > 0.18 else ""
        photo_url = rng.choice(photo_map[cat]) if rng.random() < 0.18 else None

        complaints.append({
            "complaint_code": f"FXR-{comp_idx:04d}",
            "user_code": rng.choice(citizen_codes),
            "title": title,
            "description": desc,
            "normalized_text": preprocess_text(desc, title, ""),
            "category": cat,
            "language": detect_language(desc) if lang_tag == "mixed" else lang_tag,
            "status": status,
            "neighborhood": nb["name"],
            "location_description": loc_desc,
            "latitude": lat,
            "longitude": lon,
            "group_code": None,
            "ground_truth_label": f"UNIQ_{uniq_idx:04d}",
            "is_recurring": bool(rng.random() < 0.11),
            "photo_url": photo_url,
            "created_at": created_dt.isoformat(),
            "resolved_at": resolved_dt,
            "is_synthetic": True,
        })
        uniq_idx += 1
        comp_idx += 1

    # Write raw JSON datasets
    (DATASETS_DIR / "vizianagaram_complaints.json").write_text(
        json.dumps(complaints, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATASETS_DIR / "incident_groups.json").write_text(
        json.dumps(groups_out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Write CSV complaints dataset (UTF-8 with BOM for clean Excel viewing of Telugu!)
    csv_fields = [
        "complaint_code", "user_code", "title", "description", "category",
        "language", "status", "neighborhood", "location_description",
        "latitude", "longitude", "group_code", "ground_truth_label",
        "is_recurring", "created_at", "resolved_at", "is_synthetic",
    ]
    with (DATASETS_DIR / "vizianagaram_complaints.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(complaints)

    # Write safe demo users CSV (no password hashes!)
    with (DATASETS_DIR / "demo_users.csv").open("w", newline="", encoding="utf-8-sig") as f:
        fields = ["user_code", "full_name", "email", "phone", "role", "neighborhood", "preferred_language", "demo_password_hint"]
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(DEMO_USERS)

    return {
        "total_complaints": len(complaints),
        "incident_groups": len(groups_out),
        "demo_users": len(DEMO_USERS),
        "demo_photos": sum(len(v) for v in photo_map.values()),
    }


if __name__ == "__main__":
    summary = generate_all_datasets(520)
    print("Generated FIXORA synthetic datasets:", summary)
