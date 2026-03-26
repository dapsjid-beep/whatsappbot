from fastapi import FastAPI, Form, Request
from fastapi.responses import PlainTextResponse
from openai import OpenAI
from dotenv import load_dotenv
import os
import requests
import re

load_dotenv()

app = FastAPI()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

user_sessions = {}
custom_orders = {}

# 🧠 AI
def ask_ai(message):
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": """
You are a friendly WhatsApp assistant for Spakools Luxury Store.

Talk like a real human, be warm and professional.
Help customers choose products or describe what they want.
"""
            },
            {"role": "user", "content": message}
        ]
    )
    return response.choices[0].message.content


# 💰 Extract price
def extract_price(message):
    numbers = re.findall(r'\d+', message.replace(',', ''))
    if numbers:
        return int(numbers[0])
    return None


# 💳 Paystack
def create_payment_link(amount, phone, email="customer@email.com"):
    url = "https://api.paystack.co/transaction/initialize"

    headers = {
        "Authorization": f"Bearer {os.getenv('PAYSTACK_SECRET_KEY')}",
        "Content-Type": "application/json"
    }

    data = {
        "amount": amount * 100,
        "email": email,
        "currency": "NGN",
        "metadata": {
            "phone": phone
        }
    }

    response = requests.post(url, json=data, headers=headers)

    return response.json()["data"]["authorization_url"]


@app.get("/")
def home():
    return {"message": "Bot is running"}


# 🔥 WHATSAPP WEBHOOK
@app.post("/webhook")
def whatsapp_webhook(Body: str = Form(...), From: str = Form(...)):
    message = Body.lower()

    products = {
        "bag": {"price": 10000},
        "shoe": {"price": 15000},
        "cream": {"price": 12000}
    }

    # 🟢 First time user
    if From not in user_sessions:
        user_sessions[From] = {
            "product": None,
            "price": None,
            "custom": False
        }

        return PlainTextResponse(content="""
        <Response>
            <Message>Welcome to Spakools Luxury Store ✨

Where we bring all your desired fashion and skin dreams to reality.</Message>
            <Message>How can we help you today? 😊</Message>
        </Response>
        """, media_type="application/xml")

    # 👋 Greeting trigger
    if any(word in message for word in ["hello", "hi", "hey", "good morning", "good afternoon"]):
        return PlainTextResponse(content="""
        <Response>
            <Message>Welcome to Spakools Luxury Store ✨

Where we bring all your desired fashion and skin dreams to reality.</Message>
            <Message>How can we help you today? 😊</Message>
        </Response>
        """, media_type="application/xml")

    # 🔵 Detect custom request
    if any(word in message for word in ["custom", "formulate", "special", "mix", "blend"]):
        user_sessions[From]["custom"] = True

        return PlainTextResponse(content="""
        <Response>
            <Message>Nice 😊 We can create a custom product for you.

Please describe exactly what you want.</Message>
        </Response>
        """, media_type="application/xml")

    # 🔵 Handle custom request (FIXED)
    if user_sessions[From].get("custom"):
        custom_orders[From] = {
            "request": Body,
            "status": "pending"
        }

        print(f"🔥 NEW CUSTOM ORDER from {From}: {Body}")

        # ✅ FIX: reset custom mode
        user_sessions[From]["custom"] = False

        return PlainTextResponse(content="""
        <Response>
            <Message>Thank you 😊 Our specialist will contact you shortly.</Message>
        </Response>
        """, media_type="application/xml")

    # 🟢 Product detection
    for product in products:
        if product in message:
            user_sessions[From]["product"] = product
            user_sessions[From]["price"] = products[product]["price"]

            return PlainTextResponse(content=f"""
            <Response>
                <Message>Nice choice 😊 {product.title()} is ₦{products[product]['price']}. Would you like to order?</Message>
            </Response>
            """, media_type="application/xml")

    # 🟡 Negotiation
    custom_price = extract_price(message)
    if custom_price:
        user_sessions[From]["price"] = custom_price

        return PlainTextResponse(content=f"""
        <Response>
            <Message>We can proceed with ₦{custom_price} 😊 Would you like to complete your order?</Message>
        </Response>
        """, media_type="application/xml")

    # 🛠 Seller pricing command
    if message.startswith("price"):
        parts = message.split()

        if len(parts) >= 3:
            amount = int(parts[1])
            customer = parts[2]

            if customer in custom_orders:
                link = create_payment_link(amount, customer)

                return PlainTextResponse(content=f"""
                <Response>
                    <Message>Send this payment link to customer:

{link}</Message>
                </Response>
                """, media_type="application/xml")

    # 🔴 Payment for normal products
    if any(word in message for word in ["yes", "buy", "order", "okay"]):
        price = user_sessions[From].get("price")

        if price:
            link = create_payment_link(price, From)

            return PlainTextResponse(content=f"""
            <Response>
                <Message>Great 😊 Complete your payment of ₦{price} here:
{link}</Message>
            </Response>
            """, media_type="application/xml")

    # 🤖 AI fallback
    reply = ask_ai(Body)

    return PlainTextResponse(content=f"""
    <Response>
        <Message>{reply}</Message>
    </Response>
    """, media_type="application/xml")


# 💰 PAYSTACK WEBHOOK (ready)
@app.post("/paystack-webhook")
async def paystack_webhook(request: Request):
    data = await request.json()

    if data["event"] == "charge.success":
        amount = data["data"]["amount"] / 100
        phone = data["data"]["metadata"]["phone"]

        print(f"✅ Payment successful: ₦{amount} from {phone}")

    return {"status": "ok"}