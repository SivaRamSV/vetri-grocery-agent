"""The made-up shop: products, customers and sample messages. Nobody here is a real person."""

# id, name, unit, price in rupees, stock, shelf
PRODUCTS = [
    ("R1", "Ponni rice", "kg", 48, 40, "Rack A1"),
    ("R2", "Idli rice", "kg", 42, 25, "Rack A1"),
    ("M1", "Aavin milk 500 ml", "packet", 28, 30, "Fridge"),
    ("S1", "Sugar", "kg", 45, 20, "Rack A2"),
    ("O1", "Sunflower oil 1 L", "bottle", 160, 3, "Rack B1"),
    ("O2", "Groundnut oil 1 L", "bottle", 210, 8, "Rack B1"),
    ("V1", "Rava", "kg", 55, 10, "Rack A2"),
    ("C1", "Coconut", "piece", 35, 15, "Basket"),
    ("D1", "Toor dal", "kg", 140, 12, "Rack A3"),
    ("T1", "Tea powder 250 g", "pack", 120, 6, "Rack C1"),
    ("P1", "Lifebuoy soap", "piece", 18, 24, "Rack D1"),
    ("P2", "Dettol soap", "piece", 45, 12, "Rack D1"),
    ("P3", "Colgate 100 g", "tube", 55, 9, "Rack D2"),
]

CUSTOMERS = [
    {"id": "C01", "name": "Lakshmi akka", "area": "Vadasery", "address": "14, Kamarajar Street, Vadasery",
     "landmark": "Near Vadasery bus stand", "phone": "00000 00001", "color": "#C9184A",
     "usual": [["R1", 2], ["M1", 1], ["P1", 1]], "last_week": []},
    {"id": "C02", "name": "Ravi", "area": "Kottar", "address": "7/22, Court Road, Kottar",
     "landmark": "Opposite the bank", "phone": "00000 00002", "color": "#3A86FF", "usual": [], "last_week": []},
    {"id": "C03", "name": "Fathima", "area": "Vadasery", "address": "3, Mosque Street, Vadasery",
     "landmark": "House with the green gate", "phone": "00000 00003", "color": "#6A994E", "usual": [], "last_week": []},
    {"id": "C04", "name": "Senthil anna", "area": "Ramanputhur", "address": "45, Main Road, Ramanputhur",
     "landmark": "Above the electrical shop", "phone": "00000 00004", "color": "#F4A259",
     "usual": [], "last_week": [["R2", 5], ["D1", 1], ["T1", 1]]},
    {"id": "C05", "name": "Meena teacher", "area": "Kottar", "address": "2nd floor, 9 Teachers Colony, Kottar",
     "landmark": "Behind the government school", "phone": "00000 00005", "color": "#6D597A", "usual": [], "last_week": []},
    {"id": "C06", "name": "Kumar", "area": "Vadasery", "address": "18, Temple Street, Vadasery",
     "landmark": "Near the temple", "phone": "00000 00006", "color": "#1F6F78", "usual": [], "last_week": []},
]

SAMPLES = {
    "C01": "Anna, vazhakkamaa vaangradhu anuppunga. Aana indha thadava paal rendu packet.",
    "C02": "Anna 2 kg ponni rice, 1 kg sugar, sunflower oil 1 litre. Saayangaalam 6 kulla veetuku venum",
    "C03": "Anna veetuku guest varaanga!! 1 kg rava, arai kilo sugar, 2 thengai. Urgent pls",
    "C04": "Anne, poona vaaram vaangunadhe thirumba anuppidunga.",
    "C05": "Dettol soap 3, Colgate 1. Naalaiku kaalaila paal 2 packet venum",
    "C06": "Anna sunflower oil 5 litre stock irukka? Function-ku venum",
}
