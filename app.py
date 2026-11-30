"""
Plannd'It — AI travel planner website (Flask + HTML + CSS)
"""

import os
import json
import re
import uuid
from datetime import date, timedelta
from io import BytesIO
from urllib.parse import quote_plus

import requests
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, send_file, abort
from groq import Groq

load_dotenv()
from photos import photos_for_trip          # after load_dotenv, so it can see PEXELS_API_KEY

client = Groq(api_key=os.environ["GROQ_API_KEY"])
MODEL = "openai/gpt-oss-120b"
MAX_DAYS = 14          # longest plan we generate in one go
APP_NAME = "Plannd'It"

app = Flask(__name__)

INTERESTS = [
    "Luxury experiences", "Fine dining", "Food", "Beaches", "Wellness & spa", "Culture & history",
    "Art & museums", "Nightlife", "Shopping", "Nature & adventure", "Wildlife & safari",
    "Adventure sports", "Photography spots", "Local markets", "Relaxation",
]

# Extra guidance for the AI, so each interest is planned well
INTEREST_HINTS = {
    "Luxury experiences": "exclusive, hands-on luxury experiences such as perfume-making workshops, private chef "
                          "dinners, yacht or private boat charters, private guided tours, wine or tea tastings, "
                          "helicopter or hot-air-balloon rides, and high-end spa rituals",
    "Wellness & spa": "spas, hammams, massages, yoga or wellness retreats",
    "Fine dining": "acclaimed restaurants, chef's tables and tasting menus",
    "Photography spots": "the most photogenic viewpoints and the best times of day for photos",
}

TRIP_TYPES = {
    "Solo": ("🧳", "Solo adventure",
             "a solo traveller: safe, central areas, easy ways to meet people (walking tours, cooking classes), "
             "flexible days and solo-friendly dining"),
    "Girls": ("💃", "Girls' trip",
              "a girls' trip: beautiful brunch spots, spa time, shopping, Instagram-worthy places, rooftop bars "
              "and fun group experiences"),
    "Boys": ("🏄🏾‍♂️", "Boys' trip",
             "a boys' trip: adventure activities, sports, great food spots, lively nightlife and group experiences"),
    "Couple": ("💕", "Romantic getaway",
               "a romantic couple's getaway: sunset spots, intimate dinners, couples' spa treatments, "
               "private experiences and relaxed, unhurried days"),
    "Family": ("👨‍👩‍👧", "Family trip",
               "a family with children: kid-friendly attractions, easy pacing with rest breaks, family-friendly "
               "restaurants and safe, convenient areas to stay"),
}
STYLES = {
    "Budget": "Budget: hostels, guesthouses and street food",
    "Comfort": "Comfort: good hotels and restaurants",
    "Luxury": "Luxury: the best of everything",
}

# Trips are kept in memory while the app runs (they disappear when you restart it)
TRIPS = {}


# ---------------------------------------------------------------------------
# 1. Small helpers
# ---------------------------------------------------------------------------
def whole_number(value, default=0):
    """Turns '1,500,000' or '₦1500000' into 1500000. Returns default if it isn't a number."""
    try:
        return int(float(str(value).replace(",", "").replace("₦", "").strip()))
    except ValueError:
        return default


def money(amount):
    """1500000 -> '1,500,000'"""
    return f"{round(amount):,}"


def extract_json(text):
    """Pulls the JSON object out of the AI's reply, even if it added extra words."""
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        raise ValueError("The AI did not return JSON")
    return json.loads(match.group(0))


def ask_ai(prompt, max_tokens=7000):
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
    )
    return extract_json(response.choices[0].message.content)


app.jinja_env.filters["money"] = money


def interest_text(interests):
    if not interests:
        return "a good mix of everything"
    return "; ".join(f"{i} ({INTEREST_HINTS[i]})" if i in INTEREST_HINTS else i for i in interests)


# ---------------------------------------------------------------------------
# 2. The AI: itinerary + facts we need for weather, currency and flight links
# ---------------------------------------------------------------------------
DAY_SHAPE = """{"title": "short theme for the day",
      "morning": "what to do", "afternoon": "what to do", "evening": "what to do",
      "food": "what and where to eat", "tip": "one practical local tip",
      "photo_search": "3 to 5 words to find a beautiful photo of the day's main place, e.g. Stone Town alley"}"""


def budget_line(trip, amount, rates):
    """Describes the budget for the AI in naira and US dollars."""
    if rates and rates.get("NGN"):
        usd = amount / rates["NGN"]
        return (f"NGN {amount:,} in total for the WHOLE trip, all {trip['travellers']} traveller(s), flights included "
                f"(about USD {usd:,.0f} in total, or about USD {usd / trip['travellers']:,.0f} per person)")
    return f"NGN {amount:,} in total for the WHOLE trip, all {trip['travellers']} traveller(s), flights included"


def plan_trip_with_ai(trip, amount, rates):
    prompt = f"""You are a world-class travel planner. Plan this trip:
- Travelling from: {trip['origin']}
- Destination: {trip['destination']}
- Number of days: {trip['plan_days']}
- Travellers: {trip['travellers']}
- Travel style: {trip['style']}
- Type of trip: {TRIP_TYPES[trip['trip_type']][2]}
- Passport: {trip['passport']}
- Interests: {interest_text(trip['interests'])}
- BUDGET: {budget_line(trip, amount, rates)}

Rules:
- Suggest REAL, well-known places, neighbourhoods and dishes at the destination.
- Day 1 is arrival day and the last day is departure day, so keep those lighter.
- Shape every day around the type of trip, the travel style and the interests.
- PLAN AROUND THE BUDGET. Choose accommodation, restaurants, activities and transport the travellers can
  really afford within it. If the budget is generous, add upgrades and special experiences. If it is tight,
  choose great-value options (guesthouses, local eateries, free sights, public transport) and still make
  every day memorable. Mention the kind of accommodation in the plan.
- Cost figures are rough estimates in US dollars, PER PERSON.
- Reply with ONLY valid JSON, no other text, in exactly this shape:
{{
  "summary": "2 elegant sentences about why this destination suits them",
  "destination_city": "main city to use for weather, in English, e.g. Stone Town",
  "destination_country_code": "2-letter ISO country code, e.g. TZ",
  "currency_code": "3-letter ISO currency code used at the destination, e.g. TZS",
  "currency_name": "e.g. Tanzanian shilling",
  "origin_airports": [{{"name": "main international airport serving the origin", "code": "3-letter IATA code"}}],
  "destination_airports": [{{"name": "main airport(s) serving the destination", "code": "3-letter IATA code"}}],
  "visa": {{
    "requirement": "one of: No visa needed / Visa on arrival / e-Visa / Visa required (apply before travel)",
    "summary": "2 sentences on what a {trip['passport']} passport holder needs to enter the destination country",
    "how_to_apply": ["3 to 5 short steps"],
    "documents": ["usual documents, e.g. passport valid 6 months, photos, bank statements, hotel booking, return ticket, yellow fever card if needed"],
    "processing_time": "typical processing time",
    "fee": "typical fee, with currency",
    "stay_allowed": "how long they can usually stay",
    "where_to_apply": "name of the official website or embassy (no URL)"
  }},
  "flight_estimate_usd": 0,
  "daily_cost_usd": 0,
  "recommended_daily_cost_usd": 0,
  "photo_searches": ["6 short phrases to find stunning scenic photos of the destination, e.g. Zanzibar beach sunset, Stone Town rooftops"],
  "money_saving_tips": ["3 short ways this plan saves money"],
  "with_more_money": ["3 short upgrades they could enjoy with a bigger budget"],
  "days": [
    {DAY_SHAPE}
  ],
  "before_you_go": ["8 to 10 specific things to do before travelling, e.g. apply for the e-Visa, get a yellow fever card, tell your bank, buy travel insurance, book airport transfer, download offline maps"],
  "after_you_return": ["4 to 6 things to do after the trip, e.g. back up photos, check bank statements, claim any refunds, leave reviews, unpack and wash"],
  "packing": ["5 to 8 items worth packing"],
  "good_to_know": ["4 to 6 practical tips: transport, safety, customs, money"]
}}
"flight_estimate_usd" = typical round-trip economy flight per person from the origin (0 if no flight is needed).
"daily_cost_usd" = cost per person per day of THIS plan as you planned it (accommodation, food, activities, local transport).
"recommended_daily_cost_usd" = typical cost per person per day for a comfortable {trip['style']}-style trip there, without cutting corners.
Give 1 or 2 airports for each side. The "days" list must have exactly {trip['plan_days']} items."""
    return ask_ai(prompt)


def adjust_plan_with_ai(trip, plan, request_text, amount, rates):
    current = {"summary": plan["summary"],
               "days": [{k: d.get(k, "") for k in ("title", "morning", "afternoon", "evening", "food", "tip", "photo_search")}
                        for d in plan["days"]]}
    prompt = f"""You are a world-class travel planner. Here is a {trip['plan_days']}-day plan for
{trip['travellers']} traveller(s) going from {trip['origin']} to {trip['destination']}
({trip['style']} style, {TRIP_TYPES[trip['trip_type']][1]}), planned for a budget of {budget_line(trip, amount, rates)}:

{json.dumps(current, ensure_ascii=False)}

The traveller asks: "{request_text}"

Update the plan to match the request. Keep everything else the same and stay within the budget.
Suggest REAL places only.
If the request has nothing to do with this trip, keep the plan unchanged and explain politely in "reply".
Reply with ONLY valid JSON in exactly this shape:
{{
  "reply": "one friendly sentence saying what you changed",
  "summary": "2 elegant sentences",
  "days": [
    {DAY_SHAPE}
  ]
}}
The "days" list must have exactly {trip['plan_days']} items."""
    return ask_ai(prompt)


# ---------------------------------------------------------------------------
# 3. Live data: weather (Open-Meteo) and exchange rates (open.er-api.com)
#    Both are free and need no key. If they fail, the page still works.
# ---------------------------------------------------------------------------
WEATHER_CODES = {
    0: ("Clear sky", "☀️"), 1: ("Mainly clear", "🌤️"), 2: ("Partly cloudy", "⛅"), 3: ("Overcast", "☁️"),
    45: ("Fog", "🌫️"), 48: ("Fog", "🌫️"), 51: ("Light drizzle", "🌦️"), 53: ("Drizzle", "🌦️"),
    55: ("Heavy drizzle", "🌧️"), 61: ("Light rain", "🌦️"), 63: ("Rain", "🌧️"), 65: ("Heavy rain", "🌧️"),
    71: ("Light snow", "🌨️"), 73: ("Snow", "🌨️"), 75: ("Heavy snow", "❄️"), 80: ("Rain showers", "🌦️"),
    81: ("Rain showers", "🌧️"), 82: ("Heavy showers", "⛈️"), 95: ("Thunderstorm", "⛈️"),
    96: ("Thunderstorm", "⛈️"), 99: ("Thunderstorm", "⛈️"),
}


def find_place(city, country_code):
    """Finds the latitude/longitude of a city."""
    response = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                            params={"name": city, "count": 10, "language": "en"}, timeout=10)
    results = response.json().get("results") or []
    for place in results:
        if place.get("country_code", "").upper() == (country_code or "").upper():
            return place
    return results[0] if results else None


def get_weather(city, country_code, start, days):
    """Forecast if the trip is within 16 days; otherwise last year's weather for the same dates."""
    try:
        place = find_place(city, country_code)
        if not place:
            return None
        end = start + timedelta(days=days - 1)
        params = {"latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto"}
        if (end - date.today()).days <= 15:
            mode = "forecast"
            url = "https://api.open-meteo.com/v1/forecast"
            params.update(daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                          start_date=start.isoformat(), end_date=end.isoformat())
        else:
            mode = "typical"
            url = "https://archive-api.open-meteo.com/v1/archive"
            last_year = lambda d: d.replace(year=d.year - 1) if not (d.month == 2 and d.day == 29) else d.replace(year=d.year - 1, day=28)
            params.update(daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum",
                          start_date=last_year(start).isoformat(), end_date=last_year(end).isoformat())
        daily = requests.get(url, params=params, timeout=10).json()["daily"]

        forecast = []
        for i in range(len(daily["time"])):
            description, icon = WEATHER_CODES.get(daily["weather_code"][i], ("Mixed", "🌤️"))
            rain = (f"{daily['precipitation_probability_max'][i]}% chance of rain" if mode == "forecast"
                    else f"{daily['precipitation_sum'][i]} mm rain")
            forecast.append({
                "date": (start + timedelta(days=i)).strftime("%a %d %b"),
                "icon": icon, "description": description,
                "high": round(daily["temperature_2m_max"][i]), "low": round(daily["temperature_2m_min"][i]),
                "rain": rain,
            })
        return {"mode": mode, "place": f"{place['name']}, {place.get('country', '')}", "days": forecast[:days]}
    except Exception as e:
        print("Weather error:", e)
        return None


def get_rates():
    """Exchange rates against the US dollar, e.g. {'NGN': 1550.2, 'TZS': 2650.0, ...}"""
    try:
        data = requests.get("https://open.er-api.com/v6/latest/USD", timeout=10).json()
        return data["rates"] if data.get("result") == "success" else None
    except Exception as e:
        print("Currency error:", e)
        return None


# ---------------------------------------------------------------------------
# 4. Python does the money maths (never the AI)
# ---------------------------------------------------------------------------
DAILY_SPLIT = {"Accommodation": 0.45, "Food & drinks": 0.25, "Activities": 0.20, "Local transport": 0.10}


def build_budget(trip, plan, rates, amount):
    """Compares the customer's budget with what this plan costs and with a recommended budget."""
    budget = {"amount": amount, "currency_code": plan.get("currency_code", "").upper(),
              "currency_name": plan.get("currency_name", ""), "has_rates": False}
    if not rates or "NGN" not in rates:
        return budget

    usd_to_ngn = rates["NGN"]
    number = lambda key: max(float(plan.get(key) or 0), 0)
    flights_usd, daily_usd = number("flight_estimate_usd"), number("daily_cost_usd")
    recommended_daily_usd = number("recommended_daily_cost_usd") or daily_usd
    people, days = trip["travellers"], trip["days"]

    items = [("Flights", flights_usd * people * usd_to_ngn)]
    for name, share in DAILY_SPLIT.items():
        items.append((name, daily_usd * share * people * days * usd_to_ngn))
    plan_cost = sum(value for _, value in items)
    recommended = (flights_usd + recommended_daily_usd * days) * people * usd_to_ngn
    recommended = max(int(round(recommended, -4)), 10000)     # a neat round figure, e.g. 2,350,000

    # How does the customer's budget compare?
    if not plan_cost:
        status, message = "unknown", "We couldn't estimate costs for this trip."
    elif plan_cost <= amount * 1.05:
        status = "great" if amount >= recommended else "good"
        message = "This plan is built around your budget and fits it."
        if amount - plan_cost > 0:
            message += f" You should have about ₦{money(amount - plan_cost)} left over."
    else:
        status = "low"
        message = (f"Your budget is very tight for this trip. Even this money-saving plan costs about "
                   f"₦{money(plan_cost)}. Adding about ₦{money(plan_cost - amount)} would cover it.")

    if amount >= recommended:
        advice = f"Your budget meets our recommended budget of ₦{money(recommended)} for a {trip['style'].lower()} trip."
    else:
        advice = (f"For a more relaxed {trip['style'].lower()} trip without cutting corners, we recommend "
                  f"about ₦{money(recommended)}.")

    biggest = max(plan_cost, amount, recommended)
    budget.update({
        "has_rates": True,
        "items": [{"name": n, "amount": a, "width": round(a / biggest * 100, 1)} for n, a in items],
        "estimate": plan_cost,
        "estimate_width": round(plan_cost / biggest * 100, 1),
        "budget_width": round(amount / biggest * 100, 1),
        "recommended": recommended,
        "recommended_width": round(recommended / biggest * 100, 1),
        "status": status, "message": message, "advice": advice,
        "per_day_per_person": amount / days / people,
    })

    # Convert the budget into the destination's money
    code = budget["currency_code"]
    if code and code in rates and code != "NGN":
        one_naira = rates[code] / usd_to_ngn
        budget["local"] = {
            "code": code,
            "budget": amount * one_naira,
            "per_day_per_person": budget["per_day_per_person"] * one_naira,
            "thousand_naira": 1000 * one_naira,
        }
    return budget


def budget_options(amount, recommended):
    """Quick 'what if' amounts to try, e.g. +₦250,000, +₦500,000, the recommended budget..."""
    step = 250_000 if amount < 3_000_000 else 500_000 if amount < 10_000_000 else 1_000_000
    options = []
    if amount - step >= 50_000:
        options.append({"label": f"−₦{money(step)}", "amount": amount - step})
    for times in (1, 2, 4):
        options.append({"label": f"+₦{money(step * times)}", "amount": amount + step * times})
    if recommended and abs(recommended - amount) > step / 2:
        options.append({"label": f"Recommended (₦{money(recommended)})", "amount": recommended, "recommended": True})
    return options


# ---------------------------------------------------------------------------
# 5. Flight-price and airport links
# ---------------------------------------------------------------------------
def build_links(trip, plan):
    start, end = trip["start"], trip["end"]
    origin_airports = [a for a in plan.get("origin_airports", []) if re.fullmatch(r"[A-Za-z]{3}", str(a.get("code", "")))]
    dest_airports = [a for a in plan.get("destination_airports", []) if re.fullmatch(r"[A-Za-z]{3}", str(a.get("code", "")))]

    google = ("https://www.google.com/travel/flights?q="
              + quote_plus(f"Flights from {trip['origin']} to {trip['destination']} on {start} through {end}"))
    flights = [{"name": "Google Flights", "url": google}]
    if origin_airports and dest_airports:
        o, d = origin_airports[0]["code"].upper(), dest_airports[0]["code"].upper()
        flights.append({"name": "Skyscanner",
                        "url": f"https://www.skyscanner.net/transport/flights/{o.lower()}/{d.lower()}/"
                               f"{start[2:].replace('-', '')}/{end[2:].replace('-', '')}/?adultsv2={trip['travellers']}"})
        flights.append({"name": "Kayak",
                        "url": f"https://www.kayak.com/flights/{o}-{d}/{start}/{end}/{trip['travellers']}adults"})

    def airport_links(airports):
        return [{"name": a.get("name", "Airport"), "code": a["code"].upper(),
                 "map": "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{a.get('name', '')} {a['code']} airport")}
                for a in airports[:2]]

    visa_check = ("https://www.google.com/search?q="
                  + quote_plus(f"official {trip['destination']} visa requirements for {trip['passport']} passport holders embassy"))
    return {"flights": flights, "origin_airports": airport_links(origin_airports),
            "destination_airports": airport_links(dest_airports),
            "visa": [{"name": "IATA Travel Centre", "url": "https://www.iatatravelcentre.com/"},
                     {"name": "Find the official embassy site", "url": visa_check}]}


# ---------------------------------------------------------------------------
# 6. Pages
# ---------------------------------------------------------------------------
def form_page(error=None, trip=None):
    return render_template("index.html", interests=INTERESTS, styles=STYLES, trip_types=TRIP_TYPES,
                           today=date.today().isoformat(), error=error, trip=trip)


@app.route("/")
def home():
    return form_page()


@app.route("/plan", methods=["POST"])
def plan():
    form = request.form
    trip = {
        "origin": form.get("origin", "").strip(),
        "destination": form.get("destination", "").strip(),
        "start": form.get("start", ""),
        "end": form.get("end", ""),
        "travellers": whole_number(form.get("travellers"), 1),
        "budget": whole_number(form.get("budget")),
        "style": form.get("style", "Comfort") if form.get("style") in STYLES else "Comfort",
        "interests": [i for i in form.getlist("interests") if i in INTERESTS],
        "trip_type": form.get("trip_type") if form.get("trip_type") in TRIP_TYPES else "Solo",
        "passport": form.get("passport", "").strip()[:60],
    }
    # Solo trips are for 1 person and romantic getaways for 2
    if trip["trip_type"] == "Solo":
        trip["travellers"] = 1
    elif trip["trip_type"] == "Couple":
        trip["travellers"] = 2

    # Python checks everything and explains any problem clearly
    problems = []
    if not trip["origin"]:
        problems.append("where you're travelling from")
    if not trip["destination"]:
        problems.append("your destination")
    try:
        start, end = date.fromisoformat(trip["start"]), date.fromisoformat(trip["end"])
    except ValueError:
        start = end = None
        problems.append("your departure and return dates")
    if trip["budget"] < 1000:
        problems.append("your total budget (e.g. 1,500,000)")
    if not trip["passport"]:
        problems.append("your passport country (for visa information)")
    if not 1 <= trip["travellers"] <= 20:
        problems.append("the number of travellers (1 to 20)")

    if problems:
        return form_page("Please fill in " + ", ".join(problems) + ".", trip)
    if start < date.today():
        return form_page("Your departure date can't be in the past.", trip)
    if end < start:
        return form_page("Your return date can't be before your departure date.", trip)

    trip["days"] = (end - start).days + 1
    trip["plan_days"] = min(trip["days"], MAX_DAYS)
    trip["start_pretty"] = start.strftime("%d %b %Y")
    trip["end_pretty"] = end.strftime("%d %b %Y")
    trip["trip_type_name"] = TRIP_TYPES[trip["trip_type"]][1]

    rates = get_rates()
    try:
        version = make_version(trip, trip["budget"], rates)
    except Exception as e:
        print("AI error:", e)
        return form_page("Sorry, we couldn't create your plan just now. Please try again in a moment.", trip)

    plan = version["plan"]
    trip_id = uuid.uuid4().hex[:10]
    TRIPS[trip_id] = {
        "trip": trip,
        "rates": rates,
        "weather": get_weather(plan.get("destination_city") or trip["destination"],
                               plan.get("destination_country_code"), start, min(trip["days"], 7)),
        "versions": [version],      # one itinerary per budget the customer tries
        "active": 0,
    }
    while len(TRIPS) > 200:                  # don't keep too many trips in memory
        TRIPS.pop(next(iter(TRIPS)))
    return redirect(url_for("show_trip", trip_id=trip_id))


def make_version(trip, amount, rates):
    """Asks the AI for an itinerary that fits this budget, then adds dates, costs and links."""
    plan = plan_trip_with_ai(trip, amount, rates)
    add_dates(plan, date.fromisoformat(trip["start"]), trip["plan_days"])
    add_checklists(plan)
    photos = photos_for_trip(trip["destination"], plan)
    attach_day_photos(plan, photos)
    return {"amount": amount, "plan": plan, "budget": build_budget(trip, plan, rates, amount),
            "links": build_links(trip, plan), "photos": photos, "chat": []}


def attach_day_photos(plan, photos):
    for day, photo in zip(plan["days"], photos["days"]):
        day["photo"] = photo


def add_dates(plan, start, plan_days):
    """Python adds the real dates to each day (the AI doesn't do dates)."""
    plan["days"] = plan.get("days", [])[:plan_days]
    for number, day in enumerate(plan["days"]):
        day["label"] = f"Day {number + 1}"
        day["date"] = (start + timedelta(days=number)).strftime("%a, %d %b %Y")


DEFAULT_BEFORE = [
    "Check your passport is valid for at least 6 months after your return date",
    "Sort out your visa and any vaccination certificates",
    "Buy travel insurance",
    "Tell your bank you're travelling and carry a card that works abroad",
    "Book your airport transfer or ride",
    "Check in online 24 hours before your flight",
    "Download offline maps and save your bookings on your phone",
    "Share your itinerary with a family member or friend",
]
DEFAULT_AFTER = [
    "Back up your photos and videos",
    "Check your bank statements for unexpected charges",
    "Claim any refunds or insurance if something went wrong",
    "Unpack, wash and store your travel gear",
    "Leave reviews for the places you loved",
]


def add_checklists(plan):
    """Makes sure every plan has a before-and-after checklist, even if the AI forgot."""
    plan["before_you_go"] = [i for i in plan.get("before_you_go") or [] if i][:10] or DEFAULT_BEFORE
    plan["after_you_return"] = [i for i in plan.get("after_you_return") or [] if i][:6] or DEFAULT_AFTER


def get_saved(trip_id):
    saved = TRIPS.get(trip_id)
    if not saved:
        abort(404)
    return saved


@app.route("/trip/<trip_id>")
def show_trip(trip_id):
    saved = get_saved(trip_id)
    version = saved["versions"][saved["active"]]
    return render_template(
        "itinerary.html", trip_id=trip_id, error=request.args.get("error"),
        trip=saved["trip"], weather=saved["weather"], plan=version["plan"], budget=version["budget"],
        links=version["links"], chat=version["chat"], amount=version["amount"], photos=version.get("photos") or {},
        versions=saved["versions"], active=saved["active"],
        options=budget_options(version["amount"], version["budget"].get("recommended")),
    )


@app.route("/trip/<trip_id>/budget", methods=["POST"])
def change_budget(trip_id):
    """'What if I change my budget?' Creates (or reopens) an itinerary for the new amount."""
    saved = get_saved(trip_id)
    amount = whole_number(request.form.get("custom")) or whole_number(request.form.get("amount"))
    if amount < 1000:
        return redirect(url_for("show_trip", trip_id=trip_id, error="Please enter a budget of at least ₦1,000.") + "#budget")

    for index, version in enumerate(saved["versions"]):       # already planned for this amount?
        if version["amount"] == amount:
            saved["active"] = index
            return redirect(url_for("show_trip", trip_id=trip_id) + "#budget")
    try:
        saved["versions"].append(make_version(saved["trip"], amount, saved["rates"]))
    except Exception as e:
        print("AI budget error:", e)
        return redirect(url_for("show_trip", trip_id=trip_id,
                                error="Sorry, we couldn't plan for that budget just now. Please try again.") + "#budget")
    if len(saved["versions"]) > 8:                              # keep the 8 most recent budgets
        saved["versions"].pop(1 if saved["active"] != 1 else 2)
    saved["active"] = len(saved["versions"]) - 1
    return redirect(url_for("show_trip", trip_id=trip_id) + "#budget")


@app.route("/trip/<trip_id>/version/<int:index>")
def switch_version(trip_id, index):
    saved = get_saved(trip_id)
    if 0 <= index < len(saved["versions"]):
        saved["active"] = index
    return redirect(url_for("show_trip", trip_id=trip_id) + "#budget")


@app.route("/trip/<trip_id>/adjust", methods=["POST"])
def adjust(trip_id):
    saved = get_saved(trip_id)
    version = saved["versions"][saved["active"]]
    request_text = request.form.get("message", "").strip()[:500]
    if not request_text:
        return redirect(url_for("show_trip", trip_id=trip_id) + "#adjust")
    try:
        updated = adjust_plan_with_ai(saved["trip"], version["plan"], request_text, version["amount"], saved["rates"])
        if len(updated.get("days", [])) < 1:
            raise ValueError("No days returned")
        version["plan"]["summary"] = updated.get("summary") or version["plan"]["summary"]
        version["plan"]["days"] = updated["days"]
        add_dates(version["plan"], date.fromisoformat(saved["trip"]["start"]), saved["trip"]["plan_days"])
        version["photos"] = photos_for_trip(saved["trip"]["destination"], version["plan"])
        attach_day_photos(version["plan"], version["photos"])
        version["chat"].append({"you": request_text, "us": updated.get("reply", "Done! Your plan has been updated.")})
    except Exception as e:
        print("AI adjust error:", e)
        return redirect(url_for("show_trip", trip_id=trip_id,
                                error="Sorry, we couldn't update your plan just now. Please try again.") + "#adjust")
    return redirect(url_for("show_trip", trip_id=trip_id) + "#plan")


@app.route("/trip/<trip_id>/pdf")
def download_pdf(trip_id):
    from pdf import make_pdf          # pdf.py lives next to app.py
    saved = get_saved(trip_id)
    version = saved["versions"][saved["active"]]
    view = {"trip": {**saved["trip"], "budget": version["amount"]}, "plan": version["plan"],
            "budget": version["budget"], "links": version["links"], "weather": saved.get("weather"),
            "photos": version.get("photos") or {}}
    pdf_bytes = make_pdf(view, APP_NAME)
    name = re.sub(r"[^A-Za-z0-9]+", "-", saved["trip"]["destination"]).strip("-") or "trip"
    return send_file(BytesIO(pdf_bytes), mimetype="application/pdf", as_attachment=True,
                     download_name=f"Planndit-{name}-NGN{version['amount']}.pdf")


@app.route("/trip/<trip_id>/reminders.ics")
def calendar_reminders(trip_id):
    """
    A calendar file with the flight and reminders (works with Google Calendar, iPhone and Outlook).
    If the traveller gives their flight time, the reminders are timed around it.
    """
    saved = get_saved(trip_id)
    trip = saved["trip"]
    start, end = date.fromisoformat(trip["start"]), date.fromisoformat(trip["end"])
    flight_time = request.args.get("time", "")
    airports = saved["versions"][saved["active"]]["links"].get("origin_airports") or []
    airport = airports[0]["name"] if airports else f"the airport in {trip['origin']}"
    stamp = date.today().strftime("%Y%m%d") + "T000000Z"

    def ics_text(text):
        """Calendar files need commas and semicolons escaped."""
        return str(text).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")

    def alarm(trigger, text):
        return ["BEGIN:VALARM", f"TRIGGER:{trigger}", "ACTION:DISPLAY", f"DESCRIPTION:{ics_text(text)}", "END:VALARM"]

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Plannd'It//Trip reminders//EN", "CALSCALE:GREGORIAN"]
    if re.fullmatch(r"[0-2]\d:[0-5]\d", flight_time):
        hour, minute = map(int, flight_time.split(":"))
        when = f"{start.strftime('%Y%m%d')}T{hour:02d}{minute:02d}00"
        finish = f"{start.strftime('%Y%m%d')}T{min(hour + 1, 23):02d}{minute:02d}00"
        lines += ["BEGIN:VEVENT", f"UID:{trip_id}-flight@planndit", f"DTSTAMP:{stamp}", f"DTSTART:{when}", f"DTEND:{finish}",
                  f"SUMMARY:{ics_text('✈️ Flight to ' + trip['destination'])}",
                  f"LOCATION:{ics_text(airport)}",
                  f"DESCRIPTION:{ics_text(f'Plannd' + chr(39) + f'It reminder: be at {airport} at least 3 hours before your international flight.')}",
                  *alarm("-P1D", f"Tomorrow you fly to {trip['destination']}! Check in online and pack your documents."),
                  *alarm("-PT4H", f"Time to leave for {airport}. Aim to arrive 3 hours before your flight."),
                  "END:VEVENT"]
    else:
        lines += ["BEGIN:VEVENT", f"UID:{trip_id}-depart@planndit", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{start.strftime('%Y%m%d')}",
                  f"DTEND;VALUE=DATE:{(start + timedelta(days=1)).strftime('%Y%m%d')}",
                  f"SUMMARY:{ics_text('✈️ Travel day: ' + trip['origin'] + ' to ' + trip['destination'])}",
                  f"DESCRIPTION:{ics_text(f'Plannd' + chr(39) + f'It reminder: be at {airport} at least 3 hours before an international flight.')}",
                  *alarm("-PT6H", f"Tomorrow you fly to {trip['destination']}! Check in online and pack your documents."),
                  *alarm("PT5H", f"Travel day! Leave early and aim to be at {airport} 3 hours before your flight."),
                  "END:VEVENT"]
    lines += ["BEGIN:VEVENT", f"UID:{trip_id}-return@planndit", f"DTSTAMP:{stamp}",
              f"DTSTART;VALUE=DATE:{end.strftime('%Y%m%d')}",
              f"DTEND;VALUE=DATE:{(end + timedelta(days=1)).strftime('%Y%m%d')}",
              f"SUMMARY:{ics_text('🏠 Return from ' + trip['destination'])}",
              *alarm("-PT6H", "Tomorrow you travel home. Check in online and leave early for the airport."),
              "END:VEVENT", "END:VCALENDAR"]
    name = re.sub(r"[^A-Za-z0-9]+", "-", trip["destination"]).strip("-") or "trip"
    return app.response_class("\r\n".join(lines) + "\r\n", mimetype="text/calendar",
                              headers={"Content-Disposition": f"attachment; filename=Planndit-{name}-reminders.ics"})


@app.errorhandler(404)
def not_found(_):
    return render_template("not_found.html"), 404


@app.context_processor
def add_app_name():
    return {"app_name": APP_NAME, "year": date.today().year}


if __name__ == "__main__":
    app.run(debug=True)
