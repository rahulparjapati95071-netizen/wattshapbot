"""Automatic Visual Content Planner for CBSE Class 10 chapters across all subjects."""

from __future__ import annotations

import re

from image_research.types import SubjectChapterInfo, VisualPlanItem
from pdf_templates import DiagramBlock, StudyDocument, StudySection

MAX_VISUALS_PER_PDF = 10

# Chapter -> curated educational visual plan templates.
# Each entry represents a genuine learning visual (never decorative fluff).
_CHAPTER_VISUAL_PLANS: dict[str, list[VisualPlanItem]] = {
    # --- MATHEMATICS ---
    "Real Numbers": [
        VisualPlanItem(
            concept="Prime Factorisation Tree (Fundamental Theorem of Arithmetic)",
            image_type="diagram",
            search_query="prime factorization factor tree diagram mathematics",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="fundamental theorem prime factor hcf lcm",
            caption="Prime factorisation tree showing decomposition into unique prime factors.",
            importance="useful",
            fallback_diagram_key="factor_tree",
            prefer_generated_diagram=True,
            keywords=("factor", "prime", "hcf", "lcm"),
        ),
    ],
    "Polynomials": [
        VisualPlanItem(
            concept="Geometrical Meaning of Zeroes of a Polynomial",
            image_type="graph",
            search_query="quadratic polynomial parabola x-intercepts graph",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="zeroes zeros geometric meaning graph parabola",
            caption="Graph of a quadratic polynomial y = ax² + bx + c showing x-intercepts as zeroes.",
            importance="essential",
            fallback_diagram_key="parabola",
            prefer_generated_diagram=True,
            keywords=("polynomial", "parabola", "zero", "graph"),
        ),
    ],
    "Pair of Linear Equations in Two Variables": [
        VisualPlanItem(
            concept="Intersecting, Parallel, and Coincident Lines",
            image_type="graph",
            search_query="system of linear equations intersecting parallel coincident lines graph",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="graphical method consistent inconsistent lines",
            caption="Graphical interpretation of pair of linear equations: unique, infinite, and no solution.",
            importance="essential",
            fallback_diagram_key="linear_system",
            prefer_generated_diagram=True,
            keywords=("linear", "intersecting", "parallel", "graph"),
        ),
    ],
    "Quadratic Equations": [
        VisualPlanItem(
            concept="Discriminant and Nature of Roots",
            image_type="graph",
            search_query="quadratic function discriminant roots parabola graph",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="discriminant nature of roots quadratic formula",
            caption="Parabola graphs illustrating D > 0 (two real roots), D = 0 (equal roots), and D < 0 (no real roots).",
            importance="essential",
            fallback_diagram_key="parabola",
            prefer_generated_diagram=True,
            keywords=("quadratic", "discriminant", "roots", "parabola"),
        ),
    ],
    "Arithmetic Progressions": [
        VisualPlanItem(
            concept="Arithmetic Progression Linear Growth Visual",
            image_type="graph",
            search_query="arithmetic progression sequence linear graph",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="nth term common difference arithmetic progression",
            caption="Step-by-step constant common difference (d) progression of terms in an AP.",
            importance="useful",
            fallback_diagram_key="ap_progression",
            prefer_generated_diagram=True,
            keywords=("arithmetic", "progression", "term", "difference"),
        ),
    ],
    "Triangles": [
        VisualPlanItem(
            concept="Basic Proportionality Theorem (Thales Theorem)",
            image_type="diagram",
            search_query="Thales theorem basic proportionality theorem triangle diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="thales basic proportionality bpt similarity",
            caption="Triangle ABC with DE parallel to BC illustrating AD/DB = AE/EC (Thales Theorem).",
            importance="essential",
            fallback_diagram_key="bpt_triangle",
            prefer_generated_diagram=True,
            keywords=("triangle", "thales", "proportionality", "similar"),
        ),
    ],
    "Coordinate Geometry": [
        VisualPlanItem(
            concept="Distance and Section Formula on Cartesian Plane",
            image_type="graph",
            search_query="distance formula coordinate plane right triangle diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="distance formula section formula midpoint cartesian",
            caption="Cartesian coordinate plane showing P(x₁, y₁), Q(x₂, y₂), and the right-triangle distance relation.",
            importance="essential",
            fallback_diagram_key="coordinate_distance",
            prefer_generated_diagram=True,
            keywords=("coordinate", "distance", "section", "cartesian"),
        ),
    ],
    "Introduction to Trigonometry": [
        VisualPlanItem(
            concept="Trigonometric Ratios in a Right-Angled Triangle",
            image_type="diagram",
            search_query="right triangle trigonometry sin cos tan opposite adjacent hypotenuse",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="trigonometric ratios sine cosine tangent angle",
            caption="Right-angled triangle showing Perpendicular, Base, and Hypotenuse relative to angle θ.",
            importance="essential",
            fallback_diagram_key="right_triangle",
            prefer_generated_diagram=True,
            keywords=("trigonometry", "triangle", "sin", "cos", "tan"),
        ),
    ],
    "Circles": [
        VisualPlanItem(
            concept="Tangent and Secant to a Circle",
            image_type="diagram",
            search_query="circle tangent perpendicular radius point of contact diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="tangent secant point of contact theorem",
            caption="Circle showing radius OP perpendicular to tangent at point of contact P and equal tangents from external point.",
            importance="essential",
            fallback_diagram_key="circle_tangent",
            prefer_generated_diagram=True,
            keywords=("circle", "tangent", "secant", "radius"),
        ),
    ],
    "Areas Related to Circles": [
        VisualPlanItem(
            concept="Sector and Segment of a Circle",
            image_type="diagram",
            search_query="circular sector and segment area diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="sector segment arc length area",
            caption="Major and minor sectors and segments of a circle with central angle θ.",
            importance="essential",
            fallback_diagram_key="circle_sector",
            prefer_generated_diagram=True,
            keywords=("sector", "segment", "arc", "circle"),
        ),
    ],
    "Surface Areas and Volumes": [
        VisualPlanItem(
            concept="3D Solids Combination (Cylinder, Cone, Hemisphere)",
            image_type="diagram",
            search_query="cylinder cone sphere surface area volume geometry diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="surface area volume cylinder cone hemisphere sphere",
            caption="Standard NCERT Class 10 3D solids with radius r, height h, and slant height l.",
            importance="essential",
            fallback_diagram_key="mensuration_solids",
            prefer_generated_diagram=True,
            keywords=("cylinder", "cone", "sphere", "hemisphere", "volume"),
        ),
    ],
    "Statistics": [
        VisualPlanItem(
            concept="Grouped Frequency Histogram & Cumulative Frequency Ogive",
            image_type="chart",
            search_query="histogram frequency distribution cumulative frequency ogive chart",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="mean median mode modal class grouped frequency",
            caption="Grouped frequency distribution visual illustrating modal class and cumulative frequency.",
            importance="essential",
            fallback_diagram_key="statistics_histogram",
            prefer_generated_diagram=True,
            keywords=("statistics", "histogram", "frequency", "median", "mode"),
        ),
    ],
    "Probability": [
        VisualPlanItem(
            concept="Probability Scale and Sample Space Visual",
            image_type="diagram",
            search_query="probability scale 0 to 1 diagram dice coins",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="probability sample space outcomes impossible sure",
            caption="Probability continuum from 0 (impossible event) to 1 (sure event) with P(E) + P(not E) = 1.",
            importance="useful",
            fallback_diagram_key="probability_scale",
            prefer_generated_diagram=True,
            keywords=("probability", "event", "outcome", "sample"),
        ),
    ],

    # --- SCIENCE: BIOLOGY ---
    "Life Processes": [
        VisualPlanItem(
            concept="Photosynthesis in Chloroplast",
            image_type="diagram",
            search_query="photosynthesis chloroplast diagram light reaction carbon dioxide",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="nutrition autotrophic photosynthesis chloroplast stomata",
            caption="Autotrophic nutrition: conversion of CO₂ and H₂O into glucose in chloroplasts using sunlight.",
            importance="essential",
            fallback_diagram_key="photosynthesis",
            keywords=("photosynthesis", "chloroplast", "autotrophic", "nutrition"),
        ),
        VisualPlanItem(
            concept="Human Digestive System",
            image_type="diagram",
            search_query="human digestive system diagram labelled organs",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="human digestive alimentary canal stomach intestine enzymes",
            caption="Human alimentary canal and associated glands (salivary glands, liver, pancreas).",
            importance="essential",
            fallback_diagram_key="digestive_system",
            keywords=("digestive", "alimentary", "stomach", "intestine"),
        ),
        VisualPlanItem(
            concept="Human Respiratory System & Alveoli",
            image_type="diagram",
            search_query="human respiratory system lungs trachea alveoli diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="respiration respiratory lungs alveoli diaphragm",
            caption="Human respiratory tract leading to alveoli for O₂ and CO₂ gas exchange.",
            importance="essential",
            fallback_diagram_key="respiratory_system",
            keywords=("respiratory", "lungs", "alveoli", "trachea"),
        ),
        VisualPlanItem(
            concept="Human Heart (Double Circulation)",
            image_type="diagram",
            search_query="human heart chambers blood circulation diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="transportation heart double circulation atrium ventricle",
            caption="Four-chambered human heart separating oxygenated and deoxygenated blood.",
            importance="essential",
            fallback_diagram_key="human_heart",
            keywords=("heart", "circulation", "atrium", "ventricle"),
        ),
        VisualPlanItem(
            concept="Structure of a Nephron",
            image_type="diagram",
            search_query="nephron kidney structure labelled diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="excretion kidney nephron urine filtration",
            caption="Nephron functional unit showing Bowman's capsule, glomerulus, tubule, and collecting duct.",
            importance="essential",
            fallback_diagram_key="nephron",
            keywords=("nephron", "kidney", "excretion", "urine"),
        ),
        VisualPlanItem(
            concept="Alveoli and Gas Exchange",
            image_type="diagram",
            search_query="alveoli gas exchange lungs diagram",
            preferred_sources=("Wikimedia Commons", "Openverse"),
            placement_hint="alveoli gas exchange oxygen carbon dioxide lungs",
            caption="Gas exchange between alveolar air and blood capillaries.",
            importance="useful",
            fallback_diagram_key="respiratory_system",
            keywords=("alveoli", "gas", "exchange", "capillary"),
        ),
        VisualPlanItem(
            concept="Human Excretory System",
            image_type="diagram",
            search_query="human excretory urinary system kidneys ureter bladder diagram",
            preferred_sources=("Wikimedia Commons", "Openverse"),
            placement_hint="excretory system kidneys ureters urinary bladder urethra",
            caption="Human excretory system showing kidneys, ureters, urinary bladder, and urethra.",
            importance="useful",
            fallback_diagram_key="excretory_system",
            keywords=("excretory", "kidneys", "ureter", "bladder"),
        ),
        VisualPlanItem(
            concept="Open and Closed Stomata",
            image_type="diagram",
            search_query="stomata guard cells chloroplast leaf epidermis diagram",
            preferred_sources=("Wikimedia Commons", "Openverse"),
            placement_hint="stomata guard cells transpiration gaseous exchange",
            caption="Stomatal pore flanked by guard cells controlling gas exchange and transpiration.",
            importance="useful",
            fallback_diagram_key="photosynthesis",
            keywords=("stomata", "guard", "transpiration", "pore"),
        ),
    ],
    "Control and Coordination": [
        VisualPlanItem(
            concept="Structure of a Neuron & Reflex Arc",
            image_type="diagram",
            search_query="neuron structure diagram axon dendrite synapse",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="neuron reflex arc impulse synapse nervous",
            caption="Neuron structure showing dendrites, cell body, axon, and nerve endings for impulse transmission.",
            importance="essential",
            fallback_diagram_key="neuron_reflex",
            keywords=("neuron", "axon", "dendrite", "synapse", "reflex"),
        ),
    ],
    "How do Organisms Reproduce?": [
        VisualPlanItem(
            concept="Longitudinal Section of a Flower",
            image_type="diagram",
            search_query="flower anatomy diagram pistil stamen anther ovary",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="sexual reproduction flowering plants pollination carpel stamen",
            caption="Parts of a bisexual flower: sepals, petals, stamen (anther, filament), and carpel (stigma, style, ovary).",
            importance="essential",
            fallback_diagram_key="flower_anatomy",
            keywords=("flower", "stamen", "pistil", "ovary", "pollination"),
        ),
    ],
    "Heredity": [
        VisualPlanItem(
            concept="Mendel's Monohybrid Cross & Sex Determination",
            image_type="diagram",
            search_query="Mendel monohybrid cross Punnett square diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="mendel monohybrid dihybrid trait sex determination",
            caption="Monohybrid inheritance pattern showing F₁ and F₂ phenotypic 3:1 ratio.",
            importance="essential",
            fallback_diagram_key="mendel_cross",
            prefer_generated_diagram=True,
            keywords=("mendel", "monohybrid", "punnett", "heredity"),
        ),
    ],
    "Our Environment": [
        VisualPlanItem(
            concept="Trophic Levels & 10% Energy Flow Pyramid",
            image_type="diagram",
            search_query="ecological energy pyramid trophic levels 10 percent law diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="food chain trophic level energy flow ecosystem",
            caption="Unidirectional 10% energy flow across producers and consumer trophic levels.",
            importance="essential",
            fallback_diagram_key="energy_pyramid",
            keywords=("trophic", "pyramid", "ecosystem", "food chain"),
        ),
    ],

    # --- SCIENCE: CHEMISTRY ---
    "Chemical Reactions and Equations": [
        VisualPlanItem(
            concept="Electrolysis of Water",
            image_type="diagram",
            search_query="electrolysis of water diagram hydrogen oxygen electrodes",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="decomposition electrolysis water hydrogen oxygen",
            caption="Electrolytic decomposition of water producing H₂ at cathode and O₂ at anode in 2:1 volume ratio.",
            importance="essential",
            fallback_diagram_key="electrolysis_water",
            keywords=("electrolysis", "water", "hydrogen", "oxygen", "decomposition"),
        ),
    ],
    "Acids, Bases and Salts": [
        VisualPlanItem(
            concept="pH Scale (0 to 14) & Common Substances",
            image_type="chart",
            search_query="pH scale diagram acid neutral base",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="ph scale strength acid base neutral indicator",
            caption="pH scale from 0 (strongly acidic) through 7 (neutral) to 14 (strongly alkaline).",
            importance="essential",
            fallback_diagram_key="ph_scale",
            keywords=("ph", "acid", "base", "neutral", "alkaline"),
        ),
    ],
    "Metals and Non-metals": [
        VisualPlanItem(
            concept="Reactivity Series of Metals",
            image_type="diagram",
            search_query="reactivity series of metals diagram potassium gold",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="reactivity series displacement extraction metallurgy",
            caption="Activity series arranging metals from most reactive (K, Na) to least reactive (Ag, Au).",
            importance="essential",
            fallback_diagram_key="reactivity_series",
            prefer_generated_diagram=True,
            keywords=("reactivity", "metal", "displacement", "potassium", "gold"),
        ),
    ],
    "Carbon and its Compounds": [
        VisualPlanItem(
            concept="Soap Micelle Formation & Covalent Bonding",
            image_type="diagram",
            search_query="soap micelle hydrophobic hydrophilic structure diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="soap detergent micelle cleansing action covalent",
            caption="Micelle structure showing hydrophilic ionic head in water and hydrophobic tail trapping oil.",
            importance="essential",
            fallback_diagram_key="soap_micelle",
            keywords=("micelle", "soap", "hydrophobic", "hydrophilic"),
        ),
    ],

    # --- SCIENCE: PHYSICS ---
    "Light – Reflection and Refraction": [
        VisualPlanItem(
            concept="Concave Mirror & Convex Lens Ray Diagrams",
            image_type="diagram",
            search_query="concave mirror ray diagram focus center of curvature",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="concave mirror convex lens ray diagram focus image formation",
            caption="Ray diagram illustrating principal axis, focus (F), centre of curvature (C), and image formation.",
            importance="essential",
            fallback_diagram_key="concave_mirror",
            prefer_generated_diagram=True,
            keywords=("mirror", "lens", "ray", "focus", "refraction", "reflection"),
        ),
    ],
    "The Human Eye and the Colourful World": [
        VisualPlanItem(
            concept="Human Eye Structure & Dispersion Through Prism",
            image_type="diagram",
            search_query="human eye anatomy diagram retina cornea lens",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="human eye retina cornea myopia hypermetropia prism dispersion",
            caption="Structure of the human eye showing cornea, iris, crystalline lens, retina, and optic nerve.",
            importance="essential",
            fallback_diagram_key="human_eye",
            keywords=("eye", "retina", "cornea", "myopia", "prism", "dispersion"),
        ),
    ],
    "Electricity": [
        VisualPlanItem(
            concept="Ohm's Law Verification Circuit & Series/Parallel Resistors",
            image_type="diagram",
            search_query="series and parallel resistor circuit diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="ohm series parallel circuit resistor ammeter voltmeter",
            caption="Electric circuit showing voltmeter in parallel, ammeter in series, and resistor combinations.",
            importance="essential",
            fallback_diagram_key="ohms_law",
            prefer_generated_diagram=True,
            keywords=("circuit", "ohm", "resistor", "series", "parallel"),
        ),
    ],
    "Magnetic Effects of Electric Current": [
        VisualPlanItem(
            concept="Magnetic Field Lines Around Bar Magnet & Solenoid",
            image_type="diagram",
            search_query="magnetic field lines bar magnet solenoid diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="magnetic field solenoid electromagnet fleming",
            caption="Magnetic field lines emerging from North pole to South pole and uniform field inside a solenoid.",
            importance="essential",
            fallback_diagram_key="magnetic_field",
            prefer_generated_diagram=True,
            keywords=("magnetic", "field", "solenoid", "magnet", "pole"),
        ),
    ],

    # --- SOCIAL SCIENCE: HISTORY ---
    "The Rise of Nationalism in Europe": [
        VisualPlanItem(
            concept="Frédéric Sorrieu's 1848 Vision of Democratic Republics",
            image_type="illustration",
            search_query="Sorrieu Democratic Social Republics 1848",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="background causes french revolution idea of the nation sorrieu",
            caption="Frédéric Sorrieu's 1848 print 'The Dream of Worldwide Democratic and Social Republics' showing peoples of Europe and America marching toward liberty.",
            importance="essential",
            fallback_diagram_key="",
            keywords=("sorrieu", "french", "revolution", "background", "nation"),
        ),
        VisualPlanItem(
            concept="Germania / Marianne Allegories & French Revolution Art",
            image_type="illustration",
            search_query="Germania Philipp Veit painting 1848",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="visualising the nation marianne germania allegory",
            caption="Philipp Veit's 1848 painting of Germania — allegory of the German nation with oak leaves, sword, and flag.",
            importance="essential",
            fallback_diagram_key="marianne_germania",
            keywords=("germania", "marianne", "allegory", "nationalism", "painting"),
        ),
        VisualPlanItem(
            concept="Unification of Germany and Italy (19th-Century Europe)",
            image_type="map",
            search_query="German Empire 1871 unification historical map",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="unification of germany italy bismarck cavour balkan",
            caption="Historical territorial context of 19th-century European unifications (Germany 1871 and Italy 1861).",
            importance="useful",
            fallback_diagram_key="europe_unification",
            keywords=("unification", "germany", "italy", "europe", "map"),
        ),
    ],
    "Nationalism in India": [
        VisualPlanItem(
            concept="Jallianwala Bagh & Non-Cooperation Movement (1919–1922)",
            image_type="photograph",
            search_query="Jallianwala Bagh Amritsar 1919",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="rowlatt act jallianwala bagh non cooperation khilafat champaran first world war रॉलेट जलियांवाला जलियाँवाला असहयोग खिलाफत चंपारण प्रथम विश्व युद्ध",
            caption="Jallianwala Bagh memorial site in Amritsar — turning point after the 13 April 1919 massacre that intensified the Non-Cooperation Movement.",
            importance="essential",
            fallback_diagram_key="",
            keywords=("jallianwala", "rowlatt", "non-cooperation", "khilafat", "amritsar", "रॉलेट", "जलियांवाला", "जलियाँवाला", "असहयोग", "खिलाफत", "चंपारण"),
        ),
        VisualPlanItem(
            concept="Dandi Salt March (1930) & Civil Disobedience",
            image_type="photograph",
            search_query="Mahatma Gandhi Salt March Dandi 1930",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="civil disobedience dandi salt march gandhi irwin poona pact सविनय अवज्ञा नमक यात्रा दांडी गांधी इरविन",
            caption="Archival historical photograph from the 1930 Dandi Salt March led by Mahatma Gandhi during the Civil Disobedience Movement.",
            importance="essential",
            fallback_diagram_key="",
            keywords=("gandhi", "salt", "dandi", "march", "1930", "civil", "disobedience", "नमक", "दांडी", "सविनय", "अवज्ञा", "गांधी"),
        ),
        VisualPlanItem(
            concept="Bharat Mata (1905) & Sense of Collective Belonging",
            image_type="illustration",
            search_query="Bharat Mata Abanindranath Tagore painting 1905",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="collective belonging cultural processes bharat mata abanindranath tagore swaraj flag vande mataram सामूहिक पहचान सांस्कृतिक प्रतीक भारत माता वंदे मातरम झंडा तिरंगा स्वदेशी",
            caption="Abanindranath Tagore's 1905 painting of Bharat Mata — iconic cultural symbol of India's anti-colonial nationalism.",
            importance="essential",
            fallback_diagram_key="",
            keywords=("bharat", "mata", "tagore", "cultural", "collective", "flag", "भारत माता", "सामूहिक", "सांस्कृतिक", "प्रतीक", "झंडा", "तिरंगा", "वंदे"),
        ),
    ],

    # --- SOCIAL SCIENCE: GEOGRAPHY ---
    "Resources and Development": [
        VisualPlanItem(
            concept="Soil Types Distribution & Soil Profile",
            image_type="map",
            search_query="India soil map alluvial black red laterite",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="soil alluvial black laterite arid classification",
            caption="Major soil types and profile layers studied in CBSE Class 10 Geography (Resources and Development).",
            importance="essential",
            fallback_diagram_key="soil_profile",
            keywords=("soil", "alluvial", "black", "laterite", "india"),
        ),
    ],
    "Water Resources": [
        VisualPlanItem(
            concept="Multi-Purpose River Valley Dams & Rainwater Harvesting",
            image_type="diagram",
            search_query="rainwater harvesting rooftop system diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="rainwater harvesting dam multi-purpose water conservation",
            caption="Rooftop rainwater harvesting and recharge structure for sustainable water conservation.",
            importance="essential",
            fallback_diagram_key="rainwater_harvesting",
            keywords=("rainwater", "harvesting", "dam", "water"),
        ),
    ],

    # --- SOCIAL SCIENCE: POLITICAL SCIENCE ---
    "Power Sharing": [
        VisualPlanItem(
            concept="Horizontal & Vertical Forms of Power Sharing",
            image_type="flowchart",
            search_query="separation of powers legislature executive judiciary diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="forms of power sharing horizontal vertical legislature executive judiciary",
            caption="Power sharing across Legislature, Executive, Judiciary (horizontal) and Union-State-Local levels (vertical).",
            importance="essential",
            fallback_diagram_key="power_sharing",
            prefer_generated_diagram=True,
            keywords=("power", "sharing", "legislature", "executive", "judiciary", "federal"),
        ),
    ],
    "Federalism": [
        VisualPlanItem(
            concept="Three-Tier Federal Structure of India",
            image_type="flowchart",
            search_query="three tier federalism union state local government structure",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="three-tier decentralisation panchayati raj union state list",
            caption="India's three-tier federal governance: Union Government, State Governments, and Panchayati Raj / Municipalities.",
            importance="essential",
            fallback_diagram_key="power_sharing",
            prefer_generated_diagram=True,
            keywords=("federalism", "union", "state", "local", "panchayati"),
        ),
    ],

    # --- SOCIAL SCIENCE: ECONOMICS ---
    "Development": [
        VisualPlanItem(
            concept="Human Development & Income Indicators Comparison",
            image_type="chart",
            search_query="Human Development Index indicators health education income diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="hdi human development per capita income sustainability",
            caption="Key development pillars: Per Capita Income, Health (Life Expectancy), and Education (Literacy/Schooling).",
            importance="essential",
            fallback_diagram_key="development_indicators",
            prefer_generated_diagram=True,
            keywords=("development", "hdi", "income", "health", "education"),
        ),
    ],
    "Sectors of the Indian Economy": [
        VisualPlanItem(
            concept="Primary, Secondary, and Tertiary Economic Sectors",
            image_type="flowchart",
            search_query="three sector model primary secondary tertiary economy diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="primary secondary tertiary gdp employment sectors",
            caption="Interdependence of Primary (agriculture), Secondary (manufacturing), and Tertiary (services) sectors.",
            importance="essential",
            fallback_diagram_key="economic_sectors",
            prefer_generated_diagram=True,
            keywords=("primary", "secondary", "tertiary", "sector", "economy"),
        ),
    ],
    "Money and Credit": [
        VisualPlanItem(
            concept="Formal vs Informal Credit & Banking Mediation",
            image_type="flowchart",
            search_query="banking depositors borrowers credit mediation diagram",
            preferred_sources=("Wikimedia Commons",),
            placement_hint="formal informal credit bank depositors borrowers rbi shg",
            caption="How banks mediate between depositors (surplus funds) and borrowers (credit needs) under RBI supervision.",
            importance="essential",
            fallback_diagram_key="credit_flow",
            prefer_generated_diagram=True,
            keywords=("credit", "bank", "formal", "informal", "rbi"),
        ),
    ],
}


def _block_searchable_text(b: object) -> str:
    parts: list[str] = []
    for attr in ("text", "title", "term", "definition", "name", "question", "answer", "caption"):
        val = getattr(b, attr, None)
        if val:
            parts.append(str(val))
    items = getattr(b, "items", None)
    if isinstance(items, (list, tuple)):
        parts.extend(str(x) for x in items[:8])
    events = getattr(b, "events", None)
    if isinstance(events, (list, tuple)):
        parts.extend(" ".join(str(v) for v in ev) for ev in events[:8])
    return " ".join(parts)


_NON_VISUAL_SECTION_TOKENS = (
    "learning objectives",
    "syllabus checklist",
    "key definitions",
    "key formulas",
    "important dates",
    "comparison & reference",
    "ncert key facts",
    "practice questions",
    "exam tips",
    "revision summary",
    "quick revision",
    "references",
    "board exam tip",
    "examiner tip",
    "conclusion",
)


def _is_non_visual_section(heading: str) -> bool:
    low = (heading or "").lower()
    return any(tok in low for tok in _NON_VISUAL_SECTION_TOKENS)


def _match_section_index(item: VisualPlanItem, sections: list[StudySection]) -> tuple[int, int]:
    """Return (section_index, match_score) best suited for placing `item`."""
    if not sections:
        return 0, 0
    stop_words = {"human", "system", "diagram", "india", "indian", "class", "structure", "process"}
    hint_words = {
        w for w in re.findall(r"[a-z0-9\u0900-\u097f]{3,}", item.placement_hint.lower())
        if w not in stop_words
    }
    kw_words = {k.lower() for k in item.keywords if k.lower() not in stop_words}
    target_words = hint_words | kw_words

    has_explanatory = any(not _is_non_visual_section(s.heading) for s in sections)
    best_idx = 0
    best_score = 0
    for idx, sec in enumerate(sections):
        sec_low = sec.heading.lower()
        if has_explanatory and _is_non_visual_section(sec_low):
            continue
        if any(skip in sec_low for skip in ("revision summary", "quick revision", "references", "board exam tip", "examiner tip")):
            continue
        block_preview = " ".join(_block_searchable_text(b) for b in sec.blocks[:8]).lower()
        haystack = f"{sec_low} {block_preview}"
        if target_words and not any(w in haystack for w in target_words):
            continue
        score = sum(3 for w in kw_words if w in sec_low) + sum(1 for w in target_words if w in haystack)
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx, best_score


def build_visual_content_plan(
    info: SubjectChapterInfo,
    doc: StudyDocument,
    *,
    max_items: int = MAX_VISUALS_PER_PDF,
) -> list[tuple[int, VisualPlanItem]]:
    """Build an ordered list of (section_index, VisualPlanItem) placements for a StudyDocument.

    Rules enforced:
    - Never returns random decorative images.
    - Respects Critical Mathematics Rule (no web image replacement for specific problem figures).
    - Places images inline with their matching section explanations.
    """
    if info.is_math_problem_specific:
        return []

    candidates: list[VisualPlanItem] = []

    curated = _CHAPTER_VISUAL_PLANS.get(info.chapter, [])
    curated_by_fallback = {item.fallback_diagram_key: item for item in curated if item.fallback_diagram_key}

    # 1. Existing DiagramBlocks inside the document that lack raster/verified images
    seen_concepts: set[str] = set()
    seen_fallbacks: set[str] = set()
    for idx, sec in enumerate(doc.sections):
        for blk in sec.blocks:
            if isinstance(blk, DiagramBlock) and not blk.image_data_uri:
                matched_curated = curated_by_fallback.get(blk.diagram_key or "")
                if matched_curated is None and curated:
                    blk_hay = f"{blk.title} {blk.diagram_key} {blk.caption}".lower()
                    for c_item in curated:
                        if any(kw.lower() in blk_hay for kw in c_item.keywords):
                            matched_curated = c_item
                            break
                if matched_curated is not None:
                    cand_item = VisualPlanItem(
                        concept=matched_curated.concept,
                        image_type=matched_curated.image_type,
                        search_query=matched_curated.search_query,
                        preferred_sources=matched_curated.preferred_sources,
                        placement_hint=sec.heading or matched_curated.placement_hint,
                        caption=blk.caption or matched_curated.caption or blk.title,
                        importance=matched_curated.importance,
                        fallback_diagram_key=matched_curated.fallback_diagram_key,
                        allow_web_search=matched_curated.allow_web_search,
                        prefer_generated_diagram=matched_curated.prefer_generated_diagram,
                        keywords=matched_curated.keywords,
                    )
                else:
                    clean_words = [
                        w
                        for w in re.findall(r"[a-zA-Z0-9]+", f"{blk.diagram_key} {blk.title}")
                        if w.lower() not in {"schematic", "diagram", "visualising", "visualizing", "key", "vs", "labelled", "labeled"}
                    ][:6]
                    query_str = " ".join(clean_words) or blk.diagram_key or blk.title
                    cap_low = (blk.caption or "").lower()
                    inferred_type = (
                        "photograph"
                        if "(photograph)" in cap_low
                        else ("map" if "(map)" in cap_low else "diagram")
                    )
                    cand_item = VisualPlanItem(
                        concept=blk.title,
                        image_type=inferred_type,
                        search_query=query_str if info.subject.lower() in query_str.lower() else f"{query_str} {info.subject}".strip(),
                        preferred_sources=("Wikimedia Commons",),
                        placement_hint=sec.heading,
                        caption=blk.caption or blk.title,
                        importance="essential",
                        fallback_diagram_key="" if inferred_type in ("photograph", "map") else (blk.diagram_key or blk.title),
                        allow_web_search=(info.subject != "Mathematics"),
                        prefer_generated_diagram=(info.subject == "Mathematics"),
                        keywords=tuple(re.findall(r"[a-zA-Z\u0900-\u097f]{3,}", f"{blk.title} {blk.diagram_key}".lower())[:6]),
                    )
                c_key = cand_item.concept.lower()
                fb_key = cand_item.fallback_diagram_key
                if c_key in seen_concepts or (fb_key and fb_key in seen_fallbacks):
                    continue
                candidates.append(cand_item)
                seen_concepts.add(c_key)
                if fb_key:
                    seen_fallbacks.add(fb_key)

    # 2. Chapter-specific curated educational visual plan

    for item in curated:
        if item.concept.lower() in seen_concepts:
            continue
        if item.fallback_diagram_key and item.fallback_diagram_key in seen_fallbacks:
            continue
        candidates.append(item)
        seen_concepts.add(item.concept.lower())
        if item.fallback_diagram_key:
            seen_fallbacks.add(item.fallback_diagram_key)

    # 3. Dynamic subject-adaptive fallback plan when chapter wasn't in static catalog
    if not candidates and doc.sections:
        first_sec = doc.sections[0]
        non_lit_disciplines = {"history", "geography", "political science", "economics", "physics", "chemistry", "biology"}
        is_lang_only = info.subject in ("English", "Hindi") and (info.sub_discipline or "").strip().lower() not in non_lit_disciplines
        if is_lang_only:
            # Only add a meaningful literary/thematic diagram if chapter is a story/poem
            if info.sub_discipline and "grammar" not in info.sub_discipline.lower():
                candidates.append(
                    VisualPlanItem(
                        concept=f"{info.chapter} — Themes & Character Map",
                        image_type="illustration",
                        search_query=f"{info.chapter} {info.subject} literary illustration",
                        preferred_sources=("Wikimedia Commons",),
                        placement_hint=first_sec.heading,
                        caption=f"Conceptual theme and character relationship map for {info.chapter}.",
                        importance="useful",
                        fallback_diagram_key="",
                        allow_web_search=False,
                        prefer_generated_diagram=True,
                        keywords=tuple(re.findall(r"[a-zA-Z]{4,}", info.chapter.lower())[:4]),
                    )
                )
        elif info.subject in ("Information Technology", "Artificial Intelligence", "Computer Applications"):
            candidates.append(
                VisualPlanItem(
                    concept=f"{info.chapter} Workflow",
                    image_type="flowchart",
                    search_query=f"{info.chapter} architecture flowchart diagram",
                    preferred_sources=("Wikimedia Commons",),
                    placement_hint=first_sec.heading,
                    caption=f"Conceptual architecture and workflow diagram for {info.chapter}.",
                    importance="useful",
                    fallback_diagram_key="concept_flow",
                    allow_web_search=True,
                    prefer_generated_diagram=True,
                    keywords=tuple(re.findall(r"[a-zA-Z]{3,}", info.chapter.lower())[:4]),
                )
            )
        else:
            query_topic = re.sub(r"^\d+\.\s*", "", info.chapter or doc.title).strip()
            candidates.append(
                VisualPlanItem(
                    concept=query_topic,
                    image_type="diagram",
                    search_query=f"{query_topic} {info.sub_discipline or info.subject} diagram".strip(),
                    preferred_sources=("Wikimedia Commons",),
                    placement_hint=first_sec.heading,
                    caption=f"Educational visual diagram for {query_topic}.",
                    importance="useful",
                    fallback_diagram_key="",
                    allow_web_search=True,
                    prefer_generated_diagram=False,
                    keywords=tuple(re.findall(r"[a-zA-Z]{3,}", query_topic.lower())[:4]),
                )
            )

    # Map each planned item to its matching section index; keep essential/curated chapter visuals
    # even when fallback prose omits a specific keyword so key diagrams are never dropped.
    content_sec_indices = [
        i
        for i, s in enumerate(doc.sections)
        if not _is_non_visual_section(s.heading)
    ] or [
        i
        for i, s in enumerate(doc.sections)
        if not any(
            skip in s.heading.lower()
            for skip in ("revision summary", "quick revision", "references", "board exam tip", "examiner tip", "conclusion")
        )
    ] or [0]

    scored_items: list[tuple[int, int, VisualPlanItem]] = []
    for pos, item in enumerate(candidates):
        sec_idx, score = _match_section_index(item, doc.sections)
        if score == 0:
            sec_idx = content_sec_indices[min(pos, len(content_sec_indices) - 1)]
        scored_items.append((sec_idx, score, item))

    matched = [(sec_idx, item) for sec_idx, score, item in scored_items if score > 0]
    if len(matched) >= 2:
        return matched[:max_items]
    # Include matched items plus essential/curated chapter items up to max_items
    selected: list[tuple[int, VisualPlanItem]] = list(matched)
    selected_concepts = {item.concept.lower() for _, item in selected}
    for sec_idx, score, item in scored_items:
        if item.concept.lower() in selected_concepts:
            continue
        if score > 0 or item.importance == "essential" or item in curated:
            selected.append((sec_idx, item))
            selected_concepts.add(item.concept.lower())
        if len(selected) >= max_items:
            break
    if selected:
        return selected[:max_items]
    return [(sec_idx, item) for sec_idx, _score, item in scored_items[:min(2, max_items)]]
