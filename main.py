import sys
sys.stdout.reconfigure(encoding='utf-8')

import time
import logging
from functions import fetch_unread_emails, send_to_chatbot, send_email_reply

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

if __name__ == "__main__":
    while True:
        logging.info("Checking for new emails...")
        emails = fetch_unread_emails()

        if emails:
            for email_data in emails:
                logging.info(f"Processing email from {email_data['sender']}")
                chatbot_reply = send_to_chatbot(email_data["body"], email_data["sender"])
                logging.info(chatbot_reply)
                send_email_reply(
                    email_data["sender"],
                    email_data["subject"],
                    chatbot_reply,
                    email_data.get("message_id")
                )

        logging.info("Waiting 30 seconds before next check...\n")
        time.sleep(30)
