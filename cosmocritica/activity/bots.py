import re

_BOT = re.compile(
    r"bot\b|bot/|crawl|spider|slurp|mediapartners|facebookexternalhit|embedly|preview|"
    r"curl/|wget/|python-requests|python-urllib|httpx|go-http-client|okhttp|java/|libwww|"
    r"uptime|monitor|lighthouse|pingdom|scrapy|ahrefs|semrush|mj12",
    re.IGNORECASE,
)


def is_bot(user_agent: str) -> bool:
    return not user_agent or bool(_BOT.search(user_agent))
