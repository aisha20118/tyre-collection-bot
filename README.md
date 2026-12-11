# Tyre Collection Bot: bilingual lead capture and booking

A Python chatbot built for a German used-tyre collection business. Customers message the business on WhatsApp or Telegram in everyday German. The bot reads each message, pulls out the lead details, offers collection slots and books an appointment, so the owner doesn't have to do this admin by hand.

## What it does

- **Understands free-text German messages** using the Claude API and turns them into structured data: name, address, number of tyres, preferred date and email.
- **Holds a conversation over several messages** and asks follow-up questions when details are missing.
- **Geocodes the address** and works out the driving distance from the depot.
- **Offers available collection slots** based on working days and vehicle capacity, and books them into a SQLite database.
- **Groups nearby jobs** by finding appointments already booked close to a new customer.
- **Generates daily and weekly route schedules as PDFs** for the driver.
- **Logs every conversation turn** and includes a review script to spot extraction errors.

## Tech stack

Python · FastAPI · Claude API (Anthropic) · Telegram Bot API · WhatsApp Cloud API (Meta) · SQLite · Pydantic · geopy · fpdf2

## Architecture

```
WhatsApp / Telegram  ──webhook──▶  FastAPI (main.py)
                                      │
                                      ▼
                              src/extractor.py  ── Claude API (structured JSON extraction)
                                      │
                    ┌─────────────────┼──────────────────┐
                    ▼                 ▼                  ▼
            src/geocoder.py   src/appointments.py   src/logger.py
            (distance)        (slots + booking)     (conversation logs)
                                      │
                                      ▼
                              src/database.py (SQLite) ──▶ schedule_pdf.py (driver PDFs)
```

The messaging layer is separate from the extraction engine, so moving from Telegram (used for testing) to WhatsApp didn't require changes to the core logic.

## Running it locally

```bash
pip install -r requirements.txt
cp .env.example .env          # then add your own API keys
uvicorn main:app --reload --port 8000
ngrok http 8000               # expose the webhook
python setup_webhook.py https://<your-ngrok-url>
```

Test without a phone: `python run_scenarios.py` runs scripted German customer conversations through the extractor.

## Notes

Customer data, conversation logs and API keys are not included in this repository. All names and addresses in the test scripts are made up.
