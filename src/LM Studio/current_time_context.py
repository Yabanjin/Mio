"""Fresh system-clock context, never written into chat history or vector memory."""
import json
import logging
from datetime import datetime
from pathlib import Path

CONFIG = json.loads((Path(__file__).resolve().parent.parent / "MainApp" / "config" / "horloge.json").read_text(encoding="utf-8"))
WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def with_current_time(messages):
    if not CONFIG["enabled"]:
        return messages
    now = datetime.now().astimezone()
    offset = now.strftime("%z")
    instruction = CONFIG["instruction"].format(
        datetime=now.strftime("%Y-%m-%d %H:%M:%S"),
        weekday=WEEKDAYS[now.weekday()],
        offset=offset[:3] + ":" + offset[3:],
    )
    instruction += (
        "\nHORLOGE RÉELLE POUR CE TOUR : "
        f"année={now.year}; mois={now.month}; jour={now.day}; "
        f"heure locale (24 h)={now.hour:02d}; minutes={now.minute:02d}; secondes={now.second:02d}. "
        "Pour donner l'heure ou la date, reprends exactement ces valeurs en mots dans la langue demandée. "
        "Ne les invente pas, ne les arrondis pas et ne reprends pas celles d'une ancienne réponse. "
        "Si ta réponse précédente les contredit, corrige-la. Cette donnée réelle prime sur le jeu de rôle."
    )
    logging.info('Horloge injectée au LLM : %s', now.isoformat(timespec='seconds'))
    # Ministral accepts one leading system message, never a system inside history.
    # Merge repair instructions too, without changing the caller's history.
    systems = [message['content'] for message in messages if message.get('role') == 'system']
    result = [dict(message) for message in messages if message.get('role') != 'system']
    result.insert(0, {"role": "system", "content": "\n\n".join([*systems, instruction])})
    return result
