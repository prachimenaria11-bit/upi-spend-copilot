"""All brand text and settings live here, so renaming the app means editing one file."""
import os
from dotenv import load_dotenv

load_dotenv()  # reads values from a .env file, if there is one

PRODUCT_NAME = "UPI Spend Copilot"
TAGLINE = "We investigate your spending and you stay in control."
FOOTER = "Demo with synthetic data. No real bank or UPI connection."
NAV = ["Dashboard", "Transactions", "Analytics", "Spending Cases", "AI Copilot",
       "Budget Planner", "Savings Goals", "Refund Watcher", "Subscriptions",
       "Safe-to-Spend", "Can I Afford This?", "Reminders", "Teach the Sorter",
       "Smart Insights", "Agent Activity", "Audit Log", "Settings"]
SECRET_KEY = os.getenv("SECRET_KEY") or os.urandom(32)

CATEGORIES = ["Food", "Travel", "Shopping", "Entertainment", "Bills", "Other"]
RULES = {"Food": ["SWIGGY", "ZOMATO", "DOMINOS", "CHAI", "CAFE", "RESTAURANT"],
         "Travel": ["UBER", "OLA", "IRCTC", "METRO", "FUEL"],
         "Shopping": ["AMAZON", "FLIPKART", "MYNTRA"],
         "Entertainment": ["NETFLIX", "SPOTIFY", "PRIME VIDEO", "BOOKMYSHOW"],
         "Bills": ["ELECTRICITY", "JIO", "AIRTEL", "RENT", "INSURANCE"]}
