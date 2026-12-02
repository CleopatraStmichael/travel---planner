# ✈️ Plannd'It — AI Travel Planner

**Your journey, beautifully planned.**

Plannd'It turns a few details — where you're going, when, who with, and how much you want to spend — into a complete, personalised trip plan for anywhere in the world. It plans **around your budget**, shows what a well-suited budget would look like, and lets you see a new itinerary for every budget you try.

🔗 **Live site:** https://planndit.onrender.com
*(Hosted on Render's free tier — the first visit after a quiet spell can take up to a minute to wake up.)*

---

## ✨ Features

**Planning**
- Day-by-day itineraries (morning, afternoon, evening, food and a local tip) for trips up to 14 days
- Trip types: Solo, Girls' trip, Boys' trip, Romantic couple getaway and Family
- 15 interests, including luxury experiences like perfume-making workshops, private chefs and yacht days
- Budget, Comfort or Luxury travel styles
- Chat to adjust the plan ("make day 2 more relaxed", "add more food spots")

**Budget**
- Plans around the traveller's own budget in Naira (₦)
- Shows a recommended budget side by side, with clear advice on whether the budget is tight, right or generous
- "What if I change my budget?" buttons — every budget gets its own saved itinerary to switch between
- Full money breakdown, money-saving tips and ideas for spending more

**Travel info**
- Live weather forecast (or last year's weather for trips further away)
- Live currency conversion to the destination's currency
- Visa requirements based on the traveller's passport — documents, fees, processing time and where to apply
- Links to compare flight prices (Google Flights, Skyscanner, Kayak) and airport maps

**Extras**
- Scenic destination photos for the trip and each day
- Live countdown to the trip
- Airport reminder: enter your flight time and get a "be there by" time, plus a calendar file with alerts
- Before-you-go and after-you-return checklists that remember your ticks
- A beautifully designed PDF of the whole trip to download and share

**Design**
- Elegant navy, gold and white brand built to feel classy and trustworthy
- Mobile-first: a short trip overview with tiles that open each section on its own page

---

## 🛠️ Built with

| Part | Tools |
|---|---|
| Back end | Python, Flask |
| Front end | HTML, CSS, JavaScript (Jinja2 templates) |
| AI | Groq API (`openai/gpt-oss-120b`) |
| Weather | Open-Meteo (forecast, archive, geocoding) |
| Currency | open.er-api.com |
| Photos | Unsplash API, with Wikimedia Commons as a fallback |
| PDF | ReportLab, Pillow |
| Fonts | Cardo and Montserrat (SIL Open Font License) |
| Hosting | Render (Gunicorn) |

---



## 🙏 Credits

- Photos from [Unsplash](https://unsplash.com) and [Wikimedia Commons](https://commons.wikimedia.org), credited on each trip page
- Weather data by [Open-Meteo](https://open-meteo.com)
- Exchange rates by [ExchangeRate-API](https://www.exchangerate-api.com)
