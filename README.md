# Mission Control Agent

I built this to answer one simple question: can I actually see the ISS tonight?

You type a question in plain English, like "When can I see the ISS from Prayagraj this week, and will the sky be clear?" An AI agent works out the rest. It looks up your city, calculates when the satellite passes overhead, checks whether the sky is dark enough to see it, and then checks the cloud forecast for those times.

The part I care about most is that the AI never guesses the numbers. Every position, time and weather figure comes from a real tool. The model only decides which tools to use and explains the results in a friendly way.

## What it costs

Nothing. I wanted anyone to be able to run this without a credit card, so everything here has a free option.

| Part | What it uses | Cost |
|---|---|---|
| The AI model | [Groq](https://console.groq.com/keys) free tier by default. Gemini, OpenRouter and local Ollama also work | Free, with rate limits |
| Satellite orbit data | [CelesTrak](https://celestrak.org) | Free, no key |
| Orbit math | [Skyfield](https://rhodesmill.org/skyfield/) and SGP4 | Open source |
| Weather and place lookup | [Open-Meteo](https://open-meteo.com) | Free, no key |
| Tests and CI | pytest and GitHub Actions | Free |

Free tiers have limits and they change over time. If you hit one, the agent waits and retries, and if that still fails it tells you to try again in a minute.

## What it can do

- Answer questions about any satellite on CelesTrak, such as the ISS, Hubble, Tiangong, or anything with a NORAD number
- Predict upcoming passes over your location using real orbit data
- Tell you whether a pass is actually visible, not just whether it happens
- Chain several steps on its own: find the place, find the passes, check the weather
- Switch between free AI providers by changing one line in a settings file
- Run in your terminal, or in a small web app that shows every tool the agent used
- Fail politely, so a bad place name, an unknown satellite or a network problem gives you a readable message instead of a crash

## How it works

```mermaid
flowchart LR
    U[Your question] --> A[Agent loop<br/>free AI model with tool calling]
    A -->|picks a tool| T{Tools}
    T --> G[geocode_place<br/>Open-Meteo]
    T --> P[get_current_position<br/>Skyfield and SGP4]
    T --> S[get_satellite_passes<br/>Skyfield and sun/shadow model]
    T --> W[get_cloud_forecast<br/>Open-Meteo]
    S -.orbit data.-> C[(CelesTrak<br/>cached for 6 hours)]
    P -.orbit data.-> C
    G --> A
    P --> A
    S --> A
    W --> A
    A --> R[Answer]
```

The agent has four tools:

| Tool | What it does | Where the data comes from |
|---|---|---|
| `geocode_place` | Turns a place name into coordinates and a timezone | Open-Meteo |
| `get_current_position` | Says where a satellite is right now, plus its height and speed | CelesTrak and SGP4 |
| `get_satellite_passes` | Lists upcoming passes with times, directions, how high they climb, and whether you can see them | CelesTrak and SGP4 |
| `get_cloud_forecast` | Gives cloud cover and rain chance at the pass times | Open-Meteo |

### How it decides if a pass is visible

A pass only counts as visible to the naked eye when two things are true at its highest point:

1. The Sun is more than 6 degrees below your horizon, so the sky is dark enough.
2. The satellite is outside Earth's shadow, so sunlight is still hitting it.

If the first one fails, the verdict is `daylight_sky_too_bright`. If the second one fails, it is `satellite_in_earth_shadow`. For the Sun's position I used a compact almanac formula that is accurate to about 0.01 degrees, plus a simple shadow model, so there is no big ephemeris file to download.

## Getting started

```bash
git clone https://github.com/farwaahaiderr/mission-control-agent.git
cd mission-control-agent

python -m venv .venv
source .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # on Windows: copy .env.example .env
```

### Get a free AI key

This takes about a minute.

1. Go to https://console.groq.com/keys and sign up with an email. No credit card is needed.
2. Click Create API Key and copy it.
3. Open `.env` and paste it after `GROQ_API_KEY=`.

Groq changes which models each account can use. The default here is `openai/gpt-oss-120b`. If you get a "model does not exist" error, ask Groq what your key can use, then set `LLM_MODEL=` in `.env` to one of those. Pick one that supports tool calling.

Want a different provider? Set `LLM_PROVIDER` in `.env`:

| `LLM_PROVIDER` | Key variable | Where to get a free key |
|---|---|---|
| `groq` (default) | `GROQ_API_KEY` | console.groq.com/keys |
| `gemini` | `GEMINI_API_KEY` | aistudio.google.com/apikey |
| `openrouter` | `OPENROUTER_API_KEY` | openrouter.ai/keys |
| `ollama` | none | Install [Ollama](https://ollama.com/download) and run `ollama pull llama3.1`. It runs on your own computer with no key and no rate limits |

### Run it

In the terminal:

```bash
python -m mission_control "When can I see the ISS from Prayagraj this week?"
python -m mission_control          # starts an interactive chat
```

As a web app:

```bash
pip install -r requirements-ui.txt
streamlit run app.py
```

## Things to try

- Where is the ISS right now?
- When can I see the ISS from Prayagraj this week, and will the sky be clear?
- What is the best Hubble pass over Delhi in the next 5 days?
- Is Tiangong visible from London tonight?

## Project layout

```
mission_control/
  agent.py     the agent loop: tool calls, retries, step limit, trimming old history
  config.py    picks the AI provider and model from .env
  tools.py     tool descriptions, the functions behind them, and a safe dispatcher
  orbit.py     passes, current position, and the visibility verdict
  sun.py       Sun position and Earth's shadow
  tles.py      downloads, parses and caches orbit data from CelesTrak
  weather.py   place lookup and cloud forecast from Open-Meteo
  cli.py       the terminal interface
app.py         the web interface
tests/         30 tests that run offline
```

## Running the tests

```bash
python -m pytest -q
```

The tests use fixed orbit data and a fake AI model, so they run without internet or an API key. GitHub Actions runs them on Python 3.11 and 3.12 for every push.

## Limits worth knowing

- Predictions are only as good as the orbit data. The agent warns you if the data is more than 14 days old.
- With fresh ISS data, pass times are usually accurate to a few seconds. I do not model brightness, so "visible" means the geometry works, not that it will be dazzling.
- Cloud forecasts are hourly and approximate.
- Free open models sometimes call a tool the wrong way. The agent retries and reports errors instead of making something up.
- This is a learning project. Please do not use it for navigation or anything safety related.

## Ideas for later

- Estimate how bright a satellite will look
- Draw each pass as a path across the sky
- Handle questions about several satellites at once
- Detect Starlink trains
- Send a Telegram or email alert before the next good pass

## Thanks

CelesTrak for the orbit data, Brandon Rhodes for Skyfield, Open-Meteo for weather and place lookup, and Groq, Google, OpenRouter and Ollama for making free AI access possible.

## License

MIT