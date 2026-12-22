"""Motifs of the template library beyond the first 60, by category: key: (order, words that count as recognised).

Left out on purpose until the final test is done: everything close to the practice and test objects (trees, lamps,
tables, chairs, towers, carts, cars, houses, mugs, wells) and the twelve orders of blueprint.HITS.
"""

MOTIFS = {
    "vehicles on land": {
        "ambulance": ("einen Krankenwagen", "krankenwagen|rettungswagen|ambulanz|transporter|lkw"),
        "fireengine": ("ein Feuerwehrauto", "feuerwehr|lkw|lastwagen"), "tank": ("einen Panzer", "panzer"),
        "bicycle": ("ein Fahrrad", "fahrrad|rad"), "scooter": ("einen Motorroller", "roller|moped|motorrad"),
        "sleigh": ("einen Schlitten", "schlitten"), "excavator": ("einen Bagger", "bagger"),
        "forklift": ("einen Gabelstapler", "stapler"), "tram": ("eine Straßenbahn", "bahn|zug|tram")},
    "aircraft and ships": {
        "sailingship": ("ein Piratenschiff mit Segeln", "schiff|boot"), "submarine": ("ein U-Boot", "u-boot|uboot|unterseeboot"),
        "airship": ("einen Zeppelin", "zeppelin|luftschiff"), "balloon": ("einen Heißluftballon", "ballon"),
        "satellite": ("einen Satelliten", "satellit"), "ufo": ("ein UFO", "ufo|raumschiff|untertasse"),
        "canoe": ("ein Kanu mit Paddel", "kanu|boot|kajak")},
    "animals": {
        "pig": ("ein Schwein", "schwein"), "cow": ("eine Kuh", "kuh|rind"), "sheep": ("ein Schaf", "schaf"),
        "rabbit": ("einen Hasen", "hase|kaninchen"), "turtle": ("eine Schildkröte", "schildkröte"),
        "frog": ("einen Frosch", "frosch"), "snail": ("eine Schnecke", "schnecke"), "bee": ("eine Biene", "biene|wespe|insekt"),
        "spider": ("eine Spinne", "spinne"), "crab": ("eine Krabbe", "krabbe|krebs"), "giraffe": ("eine Giraffe", "giraffe"),
        "bear": ("einen Bären", "bär"), "snake": ("eine Schlange", "schlange"), "whale": ("einen Wal", "wal"),
        "dragon": ("einen Drachen", "drache")},
    "plants and nature": {
        "bush": ("einen Busch mit Beeren", "busch|strauch"), "rock": ("einen Felsen", "fels|stein"),
        "log": ("einen liegenden Baumstamm", "stamm|holz"), "crystal": ("eine Gruppe Kristalle", "kristall|edelstein"),
        "carrot": ("eine Karotte", "karotte|möhre"), "corn": ("einen Maiskolben", "mais"),
        "volcano": ("einen Vulkan", "vulkan|berg"), "haybale": ("einen runden Heuballen", "heu|stroh|ballen")},
    "buildings and structures": {
        "igloo": ("ein Iglu", "iglu"), "pyramid": ("eine Pyramide", "pyramide"), "temple": ("einen griechischen Tempel", "tempel"),
        "gate": ("ein Burgtor", "tor"), "doghouse": ("eine Hundehütte", "hütte"), "greenhouse": ("ein Gewächshaus", "gewächshaus"),
        "stonewall": ("eine Steinmauer", "mauer|wand"), "stairs": ("eine Treppe", "treppe|stufen"),
        "arch": ("einen Torbogen aus Stein", "bogen|tor"), "stage": ("eine Bühne mit Vorhang", "bühne|theater"),
        "marketstall": ("einen Marktstand", "stand|bude|kiosk"), "shack": ("eine Strandbude", "bude|kiosk|hütte"),
        "dock": ("einen Bootssteg", "steg"), "gravestone": ("einen Grabstein", "grab")},
    "furniture and household devices": {
        "wardrobe": ("einen Kleiderschrank", "schrank"), "dresser": ("eine Kommode", "kommode|schrank|schublade"),
        "bookcase": ("ein Regal mit bunten Büchern", "regal|bücher"), "nightstand": ("ein Nachtschränkchen", "schrank|kommode|nacht"),
        "washingmachine": ("eine Waschmaschine", "waschmaschine|trockner"), "microwave": ("eine Mikrowelle", "mikrowelle|ofen"),
        "toaster": ("einen Toaster", "toaster"), "fan": ("einen Ventilator", "ventilator"), "radio": ("ein altes Radio", "radio"),
        "sink": ("ein Waschbecken", "waschbecken|spüle"), "toilet": ("eine Toilette", "toilette|wc|klo"),
        "fireplace": ("einen Kamin", "kamin|ofen"), "mirror": ("einen Standspiegel", "spiegel"), "globe": ("einen Globus", "globus"),
        "gramophone": ("ein Grammophon", "grammophon|plattenspieler"), "computer": ("einen Computer mit Monitor", "computer|pc|monitor"),
        "arcade": ("einen Spielautomaten", "automat|arcade"), "vending": ("einen Getränkeautomaten", "automat")},
    "containers and dishes": {
        "crate": ("eine Holzkiste mit Latten", "kiste|box"), "basket": ("einen Korb", "korb"),
        "backpack": ("einen Rucksack", "rucksack|tasche"), "suitcase": ("einen Koffer", "koffer"),
        "cauldron": ("einen Hexenkessel", "kessel|topf"), "potion": ("einen Zaubertrank in einer runden Flasche", "trank|flasche|phiole"),
        "trashcan": ("eine Mülltonne", "tonne|müll|eimer"), "wineglass": ("ein Weinglas", "glas|kelch"),
        "gift": ("ein Geschenk mit Schleife", "geschenk|paket"), "urn": ("eine antike Amphore", "amphore|vase|krug"),
        "plate": ("einen Teller mit Besteck", "teller"), "watertank": ("einen Wassertank auf Stelzen", "tank|wasserturm|speicher")},
    "food": {
        "pizza": ("eine Pizza", "pizza"), "donut": ("einen Donut", "donut|ring"), "apple": ("einen Apfel", "apfel"),
        "cheese": ("ein Stück Käse", "käse"), "sushi": ("ein Sushi", "sushi"), "cupcake": ("einen Cupcake", "cupcake|muffin|kuchen"),
        "hotdog": ("einen Hotdog", "hotdog|hot dog|wurst"), "lollipop": ("einen Lutscher", "lutscher|lolli")},
    "tools, weapons and small items": {
        "pickaxe": ("eine Spitzhacke", "hacke|pickel"), "shovel": ("eine Schaufel", "schaufel|spaten"),
        "bow": ("einen Bogen mit Pfeil", "bogen"), "spear": ("einen Speer", "speer|lanze"), "staff": ("einen Zauberstab", "stab|zepter"),
        "bomb": ("eine runde Bombe mit Zündschnur", "bombe"), "magnet": ("einen Hufeisenmagneten", "magnet|hufeisen"),
        "saw": ("eine Handsäge", "säge"), "anvil": ("einen Amboss", "amboss"), "trophy": ("einen Pokal", "pokal|kelch"),
        "ring": ("einen Ring mit Edelstein", "ring"), "book": ("ein dickes Buch", "buch"), "dice": ("einen Würfel mit Augen", "würfel"),
        "camera": ("eine Fotokamera", "kamera"), "microscope": ("ein Mikroskop", "mikroskop"), "bell": ("eine Glocke", "glocke"),
        "helmet": ("einen Ritterhelm", "helm"), "hourglass": ("eine Sanduhr", "sanduhr"), "candle": ("eine Kerze im Halter", "kerze"),
        "football": ("einen Rugbyball", "ball"), "dumbbell": ("eine Hantel", "hantel"), "violin": ("eine Geige", "geige|gitarre|cello"),
        "trumpet": ("eine Trompete", "trompete|horn"), "umbrella": ("einen Regenschirm", "schirm")},
    "things on a pole": {
        "trafficlight": ("eine Ampel", "ampel"), "flag": ("eine Flagge am Mast", "flagge|fahne"),
        "scarecrow": ("eine Vogelscheuche", "vogelscheuche|kreuz|figur"), "signpost": ("einen Wegweiser", "wegweiser|schild"),
        "birdhouse": ("ein Vogelhaus auf einem Pfosten", "vogelhaus|vogelhäuschen|haus"),
        "basketballhoop": ("einen Basketballkorb", "basketball|korb"), "hydrant": ("einen Hydranten", "hydrant"),
        "parkingmeter": ("eine Parkuhr", "parkuhr|uhr|automat"), "weathervane": ("einen Wetterhahn", "wetter|hahn")},
    "figures": {
        "robot": ("einen Roboter", "roboter|robot"), "knight": ("einen Ritter", "ritter|soldat|krieger|figur"),
        "astronaut": ("einen Astronauten", "astronaut"), "ghost": ("ein Gespenst", "gespenst|geist"),
        "wizard": ("einen Zauberer mit spitzem Hut", "zauberer|magier|figur"), "teddy": ("einen Teddybären", "teddy|bär"),
        "alien": ("einen Außerirdischen", "alien|außerirdisch"), "gnome": ("einen Gartenzwerg", "zwerg|wichtel")},
}
ORDERS = {k: f"Baue {order}." for group in MOTIFS.values() for k, (order, _) in group.items()}
WORDS = {k: words for group in MOTIFS.values() for k, (_, words) in group.items()}
