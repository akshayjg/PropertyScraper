"""Cities, their fixed locality lists, and each site's codes for them. Add a city here to scrape it."""

CITIES = {
    "bengaluru": {
        "label": "Bengaluru",
        "center": (12.9716, 77.5946),
        "localities": [
            "Koramangala", "HSR Layout", "Indiranagar", "Whitefield", "Sarjapur Road", "Bellandur",
            "Marathahalli", "Electronic City", "BTM Layout", "Jayanagar", "JP Nagar", "Banashankari",
            "Bannerghatta Road", "Hebbal", "Yelahanka", "Hennur", "Thanisandra", "Kalyan Nagar", "HBR Layout",
            "Malleshwaram", "Rajajinagar", "Basavanagudi", "Frazer Town", "Ulsoor", "Domlur", "CV Raman Nagar",
            "KR Puram", "Mahadevapura", "Brookefield", "Kadugodi", "Varthur", "Hoodi", "Kundalahalli", "Begur",
            "Hosur Road", "Kanakapura Road", "Uttarahalli", "RR Nagar", "Vijayanagar", "Yeshwanthpur",
            "RT Nagar", "Sahakar Nagar", "Devanahalli",
        ],
        "magicbricks": {"city": "3327", "pg_slug": "bangalore"},
        "nobroker": {"city_slug": "bangalore"},
        "squareyards": {"city_slug": "bangalore"},
    },
    "pune": {
        "label": "Pune",
        "center": (18.5204, 73.8567),
        "localities": [
            "Baner", "Wakad", "Hinjewadi", "Kharadi", "Viman Nagar", "Kalyani Nagar", "Koregaon Park", "Hadapsar",
            "Magarpatta", "Aundh", "Pimple Saudagar", "Kothrud", "Bavdhan", "Balewadi", "Wagholi", "Undri", "Kondhwa",
            "Wanowrie", "Pashan", "Shivaji Nagar", "Hinjewadi Phase 1", "Ravet", "Tathawade", "Punawale", "Kesnand",
            "Dhanori", "Yerawada",
        ],
        "magicbricks": {"city": "4378", "pg_slug": "pune"},
        "nobroker": {"city_slug": "pune"},
        "squareyards": {"city_slug": "pune"},
    },
    "hyderabad": {
        "label": "Hyderabad",
        "center": (17.3850, 78.4867),
        "localities": [
            "Gachibowli", "Madhapur", "Kondapur", "Hitech City", "Kukatpally", "Banjara Hills", "Jubilee Hills",
            "Manikonda", "Miyapur", "Begumpet", "Ameerpet", "Secunderabad", "Kompally", "Nanakramguda", "Narsingi",
            "Tellapur", "LB Nagar", "Uppal", "Shamshabad", "Bachupally", "Puppalaguda", "Kokapet", "Nizampet",
            "Attapur", "Hafeezpet",
        ],
        "magicbricks": {"city": "2060", "pg_slug": "hyderabad"},
        "nobroker": {"city_slug": "hyderabad"},
        "squareyards": {"city_slug": "hyderabad"},
    },
    "chennai": {
        "label": "Chennai",
        "center": (13.0827, 80.2707),
        "localities": [
            "Adyar", "Anna Nagar", "T Nagar", "Velachery", "Porur", "Tambaram", "Sholinganallur", "Perungudi",
            "Thoraipakkam", "Mylapore", "Nungambakkam", "Guindy", "Medavakkam", "Pallikaranai", "Ambattur", "Kilpauk",
            "Besant Nagar", "Chromepet", "Perumbakkam", "Navalur", "Kelambakkam", "Valasaravakkam", "Kodambakkam",
            "Ashok Nagar", "Saidapet",
        ],
        "magicbricks": {"city": "5196", "pg_slug": "chennai"},
        "nobroker": {"city_slug": "chennai"},
        "squareyards": {"city_slug": "chennai"},
    },
    "mumbai": {
        "label": "Mumbai",
        "center": (19.0760, 72.8777),
        "localities": [
            "Andheri West", "Andheri East", "Bandra West", "Powai", "Goregaon East", "Goregaon West", "Malad West",
            "Borivali West", "Kandivali East", "Kandivali West", "Juhu", "Worli", "Lower Parel", "Chembur",
            "Ghatkopar East", "Mulund West", "Dadar West", "Santacruz East", "Khar West", "Kurla West", "Vikhroli",
            "Bhandup West", "Jogeshwari West", "Prabhadevi", "Wadala",
        ],
        "magicbricks": {"city": "4320", "pg_slug": "mumbai"},
        "nobroker": {"city_slug": "mumbai"},
        "squareyards": {"city_slug": "mumbai"},
    },
}
