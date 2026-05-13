import imaplib
import smtplib
import email
import requests
import json
import logging
import re
import uuid
from email.mime.text import MIMEText

# Load configuration from config.json
with open("config.json", "r") as config_file:
    config = json.load(config_file)

# Load authorized users from authorized_users.json
with open("authorized_users.json", "r") as users_file:
    authorized_users_data = json.load(users_file)

EMAIL_HOST = config["EMAIL_HOST"]
SMTP_HOST = config["SMTP_HOST"]
EMAIL_USER = config["EMAIL_USER"]
EMAIL_PASS = config["EMAIL_PASS"]
CHATBOT_API_URL = config["CHATBOT_API_URL"]

AUTHORIZED_USERS = set(authorized_users_data["AUTHORIZED_USERS"])


def clean_message(text):
    """Cleans email message by removing extra spaces and special characters."""
    return " ".join(text.split())


def strip_html_tags(text):
    """Remove HTML tags from a string."""
    clean = re.compile('<.*?>')
    return re.sub(clean, '', text)


def fetch_unread_emails():
    """Fetch unread emails from Zoho Mail, authenticate sender, and mark them as read."""
    try:
        logging.info("Connecting to IMAP server...")
        mail = imaplib.IMAP4_SSL(EMAIL_HOST, 993)
        logging.info("Connected to IMAP server.")

        mail.login(EMAIL_USER, EMAIL_PASS)
        logging.info("Logged in.")

        mail.select("inbox")
        result, data = mail.search(None, "UNSEEN")
        email_ids = data[0].split()
        logging.info(f"Found {len(email_ids)} unread emails.")

        email_data = []

        for e_id in email_ids:
            result, msg_data = mail.fetch(e_id, "(RFC822)")
            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)

            sender = msg["From"]
            subject = msg["Subject"]
            message_id = msg["Message-ID"]
            sender_email = sender.split("<")[-1].replace(">", "").strip()

            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    content_type = part.get_content_type()
                    if content_type == "text/plain":
                        body = part.get_payload(decode=True).decode(errors="ignore")
                        break
                    elif content_type == "text/html" and not body:
                        html_body = part.get_payload(decode=True).decode(errors="ignore")
                        body = strip_html_tags(html_body)
            else:
                body = msg.get_payload(decode=True).decode(errors="ignore")

            clean_body = clean_message(body)

            logging.info(f"\nNew Email Received from {sender_email} - Subject: {subject}")

            if sender_email not in AUTHORIZED_USERS:
                logging.warning(f"Unauthorized sender: {sender_email}")
                send_email_reply(
                    sender_email,
                    "Access Denied",
                    "You are not authorized to interact with this chatbot.",
                    in_reply_to=message_id
                )
                continue

            email_data.append({
                "sender": sender_email,
                "subject": subject,
                "body": clean_body,
                "message_id": message_id
            })

            mail.store(e_id, '+FLAGS', '\\Seen')

        mail.logout()
        return email_data

    except Exception as e:
        logging.error("Error fetching emails: %s", str(e))
        return []


def send_to_chatbot(message, sender_email):
    """Send a message to the chatbot API with full payload and return the response."""
    try:
        payload = {
            "input": message,
            "chat_bot_mode": "normal",
            "context": {
                "user-agent": {
                    "browser": "chrome",
                    "browser_version": "Chrome 133"
                },
                "user-interface": "email",
                "app_type": "chatbot"
            },
            "user_name": sender_email,
            "session_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, sender_email))  # consistent session ID per user
        }

        response = requests.post(CHATBOT_API_URL, json=payload)
        if response.status_code != 200:
            return f"Chatbot API error: {response.status_code}"

        resp_json = response.json()
        output = resp_json.get("data", {}).get("output", {})

        dataviz_url = output.get("url")
        message = output.get("data") or output.get("response") or "No response from chatbot."

        # Send either URL or message — not both
        if dataviz_url:
            return f"View Report 📊: {dataviz_url}"
        else:
            return message.strip()
        
    except Exception as e:
        logging.error("Error communicating with chatbot: %s", str(e))
        return "Error: Unable to get a response from the chatbot."


def send_email_reply(to_email, subject, body, in_reply_to=None):
    """Send an email response via Zoho SMTP with optional threading support."""
    try:
        logging.info(f"Sending reply to {to_email}...")
        msg = MIMEText(body)
        msg["From"] = EMAIL_USER
        msg["To"] = to_email
        msg["Subject"] = f"Re: {subject}"

        if in_reply_to:
            msg["In-Reply-To"] = in_reply_to
            msg["References"] = in_reply_to

        server = smtplib.SMTP_SSL(SMTP_HOST, 465)
        server.login(EMAIL_USER, EMAIL_PASS)
        server.sendmail(EMAIL_USER, to_email, msg.as_string())
        server.quit()

        logging.info(f"Reply sent to {to_email}")

    except Exception as e:
        logging.error("Error sending email: %s", str(e))
