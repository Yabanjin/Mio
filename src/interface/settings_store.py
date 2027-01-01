"""Configuration files used by the application, edited in place and atomically."""
import json
import math
import os
from pathlib import Path
import tempfile
from settings_pages import VIEWS, projected_read, projected_write, catalog as page_catalog

ROOT = Path(__file__).resolve().parent.parent
APPLICATION = ROOT / 'settings' / 'interface.json'
LOCAL_APPLICATION = ROOT / 'settings' / 'interface.local.json'


def read(path):
    path = Path(path)
    if path.resolve() in VIEWS:
        return projected_read(path, read)
    if path.resolve() == APPLICATION.resolve() and LOCAL_APPLICATION.is_file():
        path = LOCAL_APPLICATION
    text = path.read_text(encoding='utf-8-sig')
    return json.loads(text) if Path(path).suffix == '.json' else text


def validate(value, template, location=''):
    """Preserve required keys and scalar types; allow optional keys and list edits."""
    if isinstance(template, dict):
        if not isinstance(value, dict):
            raise ValueError(f'{location}: object expected')
        for key, old in template.items():
            if key not in value:
                raise ValueError(f'{location}.{key}: required field')
            validate(value[key], old, f'{location}.{key}')
    elif isinstance(template, list):
        if not isinstance(value, list):
            raise ValueError(f'{location}: list expected')
        if template:
            for i, item in enumerate(value):
                failures = []
                for candidate in template:
                    try:
                        validate(item, candidate, f'{location}[{i}]')
                        break
                    except ValueError as error:
                        failures.append(error)
                else:
                    raise failures[0]
    elif template is not None:
        expected = type(template)
        valid = type(value) is expected
        if expected is float:
            valid = type(value) in (float, int)
        if not valid or (type(value) is float and not math.isfinite(value)):
            raise ValueError(f'{location}: expected a value of type {expected.__name__}')


def write(path, value):
    path = Path(path).resolve()
    if path in VIEWS:
        return projected_write(path, value, read, write)
    if path == APPLICATION.resolve():
        path = LOCAL_APPLICATION.resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('File outside the project')
    if path == (ROOT/'MainApp/config/langues_reponse.json').resolve():
        from context_counter import validate_language_fields
        validate_language_fields(value)
    if path == (ROOT/'MainApp/config/contexte_reconnaissance.json').resolve():
        from recognition_config import validate as validate_recognition
        validate_recognition(value)
    if path == (ROOT/'MemoryReranker/config.json').resolve():
        from reranker_config import validate as validate_retrieval
        validate_retrieval(value)
    if path.parent == ROOT/'MemoireVectorielle' and path.name in ('identite_mio.json','famille_connue.json'):
        from memory_profile import check as check_profile
        check_profile({path.name:value})
    content = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) if path.suffix == '.json' else value
    path.parent.mkdir(parents=True, exist_ok=True)
    undo_rename = lambda: None
    if path == (ROOT/'MainApp/config/conditions_prompt.json').resolve():
        import mode_people
        from identity_settings import follow_mode_name
        mode_people.validate(value)
        undo_rename = follow_mode_name(value['woman_mode']['display_name'])  # the mode's text file follows its name
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         delete=False, suffix='.tmp') as handle:
            temporary = handle.name
            handle.write(content.rstrip() + '\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        undo_rename()  # settings not saved: the text file keeps the name of the saved mode
        raise
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


LABELS = {
    'images_enabled': 'Send images',
    'daily_greeting_enabled': 'Greeting at the first wake-up of each day',
    'daily_greeting_prompt': 'Internal message of the first wake-up — {name} = main user’s name',
    'face_context_confirm_seconds': 'Face delay shared by everyone (seconds)',
    'automatic_consultations': 'Allow user-directed model turns',
    'allow_mio_consultations': 'Allow Mio to initiate a consultation',
    'allow_gemini_consultations': 'Allow Gemini to initiate a consultation',
    'allow_gpt_consultations': 'Allow GPT to initiate a consultation',
    'remember_exchanges': 'Remember shared exchanges',
    'allow_mio_to_gemini': 'Allow Mio to consult Gemini',
    'allow_gemini_to_mio': 'Allow Gemini to consult Mio',
    'show_intermediate_messages': 'Show intermediate consultation messages',

    'local_llm_enabled': 'Local LLM enabled',
    'llm_model': 'Reply model API ID', 'tts_source': 'Speech source',
    'tts_model': 'Speech model API ID', 'tts_voice': 'API voice name',
    'MemoireVectorielle': 'Vector memory', 'Rewrite': 'Reply rewriting',
    'Common': 'Common', 'Normal': 'Normal', 'Child': 'Child', 'Adult': 'Adult',
    'annulation_mode': 'Mode cancellation', 'arrivee_enfant': 'Child greeting',
    'arrivee_femme': 'Adult greeting', 'bienvenue': 'Welcome', 'erreur': 'Error',
    'phrases': 'Phrases', 'reponse': 'Reply', 'pause': 'Sleep', 'stop': 'Stop',
    'couper_la_parole': 'Interrupt speech', 'fin_mode_enfant': 'Exit Child mode',
    'interrompre_mode_femme': 'Exit Adult mode', 'mise_en_sommeil': 'Sleep',
    'mots_a_retirer': 'Words to remove', 'wake_up': 'Wake up',
    'conditions_prompt': 'Mode selection', 'contexte_reconnaissance': 'Recognition context',
    'fonctionnement': 'Runtime', 'horloge': 'Clock', 'interface_chat': 'Chat appearance',
    'langues_reponse': 'Response languages', 'llm_generation': 'LLM generation',
    'memoire_vectorielle': 'Vector memory', 'peripheriques_audio': 'Audio devices',
    'unites_japonaises': 'Japanese units', 'connexion': 'Connections',
    'prononciation': 'Pronunciation', 'famille_connue': 'Known people',
    'identite_mio': 'Mio identity', 'vitesse': 'Speed', 'voix': 'Voice',
    'seuils': 'Thresholds', 'femme_block_seconds': 'Adult mode block seconds',
}


def display_label(value):
    """English presentation labels; existing file and protocol IDs stay stable."""
    text = str(value)
    return LABELS.get(text, text.replace('_', ' ').capitalize())


def catalog(section='Mio — Main settings'):
    return page_catalog(ROOT, section, APPLICATION)
