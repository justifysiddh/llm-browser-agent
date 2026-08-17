"""
Basic usage example: automate a search on a demo site using natural
language instructions instead of hardcoded selectors.

Requires:
    pip install playwright groq
    playwright install chromium

Set GROQ_API_KEY in your environment before running.
"""

import os
from playwright.sync_api import sync_playwright
from groq import Groq

from llm_browser_agent import BrowserAgent

groq_client = Groq(api_key=os.environ["GROQ_API_KEY"])


def llm_call(system_prompt: str, user_prompt: str) -> str:
    response = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0,
    )
    return response.choices[0].message.content


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto("https://www.saucedemo.com/")

        agent = BrowserAgent(page, llm_call=llm_call)

        agent.do("type 'standard_user' into the username field")
        agent.do("type 'secret_sauce' into the password field")
        agent.do("click the login button")

        page.wait_for_timeout(1500)

        agent.do("click 'Add to cart' for the Sauce Labs Backpack")
        agent.do("click the shopping cart icon")

        page.wait_for_timeout(2000)
        browser.close()


if __name__ == "__main__":
    main()
