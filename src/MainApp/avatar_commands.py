"""Local-only registered VRM commands. No file paths are supplied by the LLM."""









import http.client









import json









import logging









import re









from pathlib import Path









from avatar_discovery import avatar_data









TEXT_LIMITS = json.loads((Path(__file__).resolve().parent / 'assets/avatar-text-limits.json').read_text(encoding='utf-8'))









TAG = re.compile(r'\[\[avatar:([^\]\r\n]*)\]\]', re.I)



















def catalogue():









    try:









        config = json.loads((avatar_data() / 'settings.json').read_text(encoding='utf-8-sig'))









        entries = {a['trigger']: a.get('name', '')[:TEXT_LIMITS['name']] for a in config.get('avatarLibrary', [])









                if a.get('owner', 'mio') == 'mio' and re.fullmatch(r'(?:[1-9]|10)', a.get('trigger', '')) and Path(a['file']).is_file()}









        return dict(sorted(entries.items(), key=lambda item: int(item[0])))









    except (OSError, ValueError, KeyError, TypeError):









        return {}



















def instruction(entries):
    if not entries:
        return ''
    example_id = min(entries, key=int)
    return (
        'To change outfit, say ID followed by its exact catalogue number. '
        f'Example: I want to change for the outfit ID {example_id}. '
        'Keep ID and digits literal. The change is requested after that speech segment finishes. '
        'Only listed IDs work; invented commands or a description alone have no effect. '
        'Use the ID matching the name; never invent or renumber IDs. '
        'If asked to choose, choose without asking again. '
        'Your desktop avatar embodies you. When the situation, topic, mood or time calls for another outfit, choose a listed one and change spontaneously, without asking permission or merely proposing. You can inspect supplied photos and ask your interlocutor for one or two when curious. In a photo, identify the subject carefully before deciding it is your avatar; do not confuse other subjects with yourself. Discuss your appearance when relevant to the conversation. '
        'Do not claim loading is complete before confirmation. '
        'To describe an avatar, you simply name or describe it; to change avatars, you use its ID. '
        'Say an ID only to request a change.\n<avatar_list>\n'
        # The ID follows its description: with "ID n — description" Gemma often took the number of the line above
        # (Murasaki ID 6 answered as ID 5: 4/10 correct); "description = ID n" gave 12/12 on the same real request (6 Dec 2026).
        + '\n'.join(name+' = ID '+key for key, name in sorted(entries.items(), key=lambda item: int(item[0])))
        + '\n</avatar_list>'
    )


def extract(text, entries):









    requested = []









    def remove(match):









        body = match.group(1).strip()









        canonical = re.match(r'avatar\s*:\s*(.*)', body, re.I)









        key = (canonical.group(1) if canonical else body).strip().lower()









        if canonical or key in entries or key.startswith('avatar-'):









            requested.append(key)









            return ''









        return match.group(0)









    clean = re.sub(r'\[\[([^\]\r\n]*)\]\]', remove, text)









    # Never send an unfinished control tag to speculative speech synthesis.









    start = clean.rfind('[[')









    if start >= 0 and ']]' not in clean[start:]:









        clean = clean[:start]









    target = requested[0] if len(requested) == 1 and requested[0] in entries else None









    return clean.strip(), target





























def validate_child_avatar(value):
    """Outfit put on when Child mode starts: empty (no change) or an App Avatar ID from 1 to 10."""
    text = str(value).strip()
    if text and not re.fullmatch(r'(?:[1-9]|10)', text):
        raise ValueError('Safe outfit: leave empty (no change) or choose an outfit ID from 1 to 10.')
    return text


def select(trigger='', provider=None):









    connection = None









    try:









        target = json.loads((avatar_data() / 'voice-bridge.json').read_text(encoding='utf-8'))









        port, token = target['port'], target['token']









        if type(port) is not int or not 1 <= port <= 65535 or not re.fullmatch('[a-f0-9]{64}', token):









            return









        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=1)









        connection.request('POST', '/mio-avatar', body=b'', headers={









            'Authorization': 'Bearer ' + token, 'X-Mio-Avatar': trigger,









            **({'X-Mio-Provider': provider} if provider in ('local', 'gpt', 'gemini') else {})})









        response = connection.getresponse(); response.read(256)









        logging.info('Avatar command accepted=%s', response.status == 202)









        return response.status == 202









    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):









        logging.warning('Avatar command unavailable; see Avatar Mio settings.')









    finally:









        if connection: connection.close()





























def appearance_instruction(provider):









    """Mio sees the selected avatar; online providers receive their sole assigned appearance."""









    try:









        config = json.loads((avatar_data() / 'settings.json').read_text(encoding='utf-8-sig'))









        owner = 'mio' if provider == 'local' else provider









        library = config.get('avatarLibrary', [])









        if owner == 'mio':









            # New Avatar export, with compatibility for the previous installed version.









            entry = config.get('activeAvatarContext')









            if not isinstance(entry, dict):









                entry = next((a for a in library if a.get('file') == config.get('model')), None)









            label = 'Avatar selected in App Avatar'









        else:









            entry = next((a for a in library if a.get('owner', 'mio') == owner), None)









            label = 'Your sole assigned avatar in App Avatar'









        if not entry:









            return ''









        actual_owner = entry.get('owner', 'mio')









        info = {









            'owner': actual_owner,









            'trigger': entry.get('trigger', ''),









            'name': entry.get('name', '')[:TEXT_LIMITS['name']],









            'description': entry.get('description', '')[:TEXT_LIMITS['description']],









        }









        ownership = ' This appearance belongs to another character; you remain Mio.' if owner == 'mio' and actual_owner != 'mio' else ''









        if owner == 'mio':
            return ('<current_avatar>\n'+info['name']+'\n</current_avatar>\n'
                    +'<avatar_description>\n'+info['description']+'\n</avatar_description>'
                    +ownership+'\nSaved app data, not a visual observation. A change request does not confirm loading.')

        return (label + ' : ' + json.dumps(info, ensure_ascii=False)









                + ownership + ' This state takes priority over previously described outfits. Provided description, not a visual observation: retain its uncertainties. A change request does not prove loading has finished.')









    except (OSError, ValueError, KeyError, TypeError):









        return ''





























def pose_instruction(base, maximum, include_profile_attitude=False):









    """Transmit only valid keywords; never silently omit a configured attitude."""









    from context_budget import estimate, ContextLimitExceeded









    limits = json.loads((Path(__file__).resolve().parent / 'assets/animation-limits.json').read_text(encoding='utf-8'))









    try:









        config = json.loads((avatar_data() / 'settings.json').read_text(encoding='utf-8-sig'))









    except (OSError, ValueError, TypeError):









        return base









    active = [m for m in config.get('autoMixes', []) if m.get('clips')]









    poses = [p for p in config.get('poseLibrary', []) if p.get('category') == 'auto' and p.get('autoEnabled', False)]









    if len(active) > 5 or len(poses) > limits['activeAuto']:









        raise ContextLimitExceeded('Attitudes: 5 mixes and 20 automatic poses at most.')









    rows = []









    for entry in active + poses:









        word = entry.get('keywords', '')









        if not isinstance(word, str) or len(word) > limits['keywordCharacters'] or not re.fullmatch(limits['keywordPattern'], word):









            raise ContextLimitExceeded(('App Avatar: invalid expression. ' + str(limits['keywordCharacters']) + ' characters at most, letters A-Z/a-z and spaces only, without accents, digits or punctuation. Correct it in Auto action.'))









        if word.strip():









            rows.append(word.strip())









    if config.get('surpriseEnabled') is True:









        rows.append('surprise')









    if not rows:









        return base









    from identity_settings import IDENTITY, normalize_names









    principal = normalize_names(IDENTITY['user_name'])









    extra = (









        "\nThe following list is a catalogue of explicitly named postures and attitudes for the active desktop avatar. "









        "Example: kiss makes that avatar blow a kiss. "









        f"Use these postures or attitudes freely when they fit the situation and your feelings toward {principal}, not in every reply; no request is needed. "









        "Write the expression word for word inside one of your sentences, as your own feeling or movement, without announcing the avatar or pose: it triggers the pose or mix. Never write it in brackets, as a label such as 'Action:', or alone at the end. "









        ""









        "The program handles durations and return to the cycle. Avoid repetition. "









        "If surprise is listed, this word triggers a random animation. "









        "Only the following catalogue can trigger avatar attitudes. Invent no other commands: they have no effect. "









        "Express avatar attitudes using only this list.\n"









    ) + "\n".join(dict.fromkeys(rows))









    if include_profile_attitude:









        pass  # merged into the single spontaneous-attitude rule above (6 Dec 2026)









    result = base + extra









    if estimate(result) > maximum:









        raise ContextLimitExceeded(('Avatars and attitudes: ' + str(estimate(result)) + ' / ' + str(maximum) + ' tokens. Nothing was left out; shorten the Avatar fields or the keywords.'))









    return result









