"""Keep calendar facts in vector memory, separate from journal timestamps."""
import re

CALENDAR = re.compile(
    r"\b(?:dates?|naissance|anniversaires?|birthday|birthdate|born|né|née|nés|nées|janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|january|february|march|april|june|july|august|september|october|november|december|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|monday|tuesday|wednesday|thursday|friday|saturday|sunday|midi|minuit)\b"
    r"|\b\d{1,4}[-/]\d{1,2}(?:[-/]\d{1,4})?\b"
    r"|\b\d{1,2}(?:\s*h(?:eures?)?\s*\d{0,2}|:\d{2})\b"
    r"|\b(?:19|20)\d{2}\b|誕生日|生年月日|日付|\d{1,4}年|\d{1,2}月\d{1,2}日", re.I)
STAMP = re.compile(r'^\s*[*#]*\s*20\d\d-\d\d-\d\d(?:T[\d:+.-]+)?\s*[:—–]\s*')


def calendar_fact(text, settings):
    return settings['exclude_calendar_facts'] and bool(CALENDAR.search(STAMP.sub('',text,count=1)))


def entries(text):
    return [entry.strip() for entry in re.split(r'\n\s*\n|\n(?=\s*(?:[-*]\s*)?\[)',text.strip()) if entry.strip()]


def clean_summary(text, settings):
    return '\n\n'.join(entry for entry in entries(text) if not calendar_fact(entry,settings))
