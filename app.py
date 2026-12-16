import os
import secrets
import requests
from urllib.parse import urlencode
from flask import Flask, render_template, redirect, request, session, url_for
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

CLIENT_ID = os.getenv("DISCORD_CLIENT_ID")
CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI", "http://127.0.0.1:5000/callback")
API = "https://discord.com/api/v10"
GUILD_CACHE = {}
OAUTH_STATES = set()

if not app.secret_key or not CLIENT_ID or not CLIENT_SECRET:
    raise RuntimeError("Discord credentials or Flask secret missing from .env")

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/login")
def login():
    state = secrets.token_urlsafe(32)
    OAUTH_STATES.add(state)
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": "identify guilds",
        "state": state
    }
    return redirect("https://discord.com/oauth2/authorize?" + urlencode(params))

@app.route("/callback")
def callback():
    state = request.args.get("state")
    if not state or state not in OAUTH_STATES:
        return "Invalid login state. Please try again.", 400
    OAUTH_STATES.discard(state)

    code = request.args.get("code")
    if not code:
        return "Discord login was cancelled.", 400

    response = requests.post(
        "https://discord.com/api/v10/oauth2/token",
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=20
    )
    response.raise_for_status()
    token = response.json()["access_token"]
    headers = {"Authorization": "Bearer " + token}

    user = requests.get(API + "/users/@me", headers=headers, timeout=20)
    user.raise_for_status()
    guilds = requests.get(API + "/users/@me/guilds", headers=headers, timeout=20)
    guilds.raise_for_status()

    session.clear()
    session["user"] = user.json()
    guild_key = secrets.token_urlsafe(16)
    GUILD_CACHE[guild_key] = guilds.json()
    session["guilds_key"] = guild_key
    return redirect(url_for("dashboard"))

@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))
    return render_template(
        "dashboard.html",
        user=session["user"],
        guilds=GUILD_CACHE.get(session.get("guilds_key"), [])
    )

@app.route("/select-server/<guild_id>")
def select_server(guild_id):
    if "user" not in session:
        return redirect(url_for("login"))
    guild = next(
        (g for g in GUILD_CACHE.get(session.get("guilds_key"), []) if g.get("id") == guild_id),
        None
    )
    if not guild:
        return "Server not found or not accessible.", 404
    session["selected_guild"] = guild
    return redirect(url_for("dashboard"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
