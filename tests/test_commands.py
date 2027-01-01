"""Voice commands for the PC: both original lists, numbers, answers and the timer tag. Nothing is opened, closed or changed."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'src/PcCommands'), str(ROOT / 'src/MainApp')]
import pc_commands

SCREENS = [(1, (0, 0, 10, 10)), (2, (10, 0, 20, 10))]


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        for name, value in (('CONFIG', Path(self.folder.name) / 'pc_commands.json'), ('CONFIRMING', False), ('screens', lambda: SCREENS),
                            ('screen_names', lambda: {1: 'Left', 2: 'Right'}), ('outputs', lambda: [('a', 'Speakers', True), ('b', 'Headset', False)])):
            patcher = patch.object(pc_commands, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(pc_commands.follow_language)

    def speak(self, code):
        with patch.object(pc_commands, 'language', lambda: code):
            pc_commands.follow_language()
        return pc_commands.Commands()

    def test_both_lists_are_complete_and_valid(self):
        for code in pc_commands.DEFAULTS:
            self.speak(code)
            self.assertEqual(set(pc_commands.validate(pc_commands.original(code))['sentences']), set(pc_commands.ACTIONS))

    def test_words_and_numbers_of_each_language(self):
        for code, said in (('en', {'open chrome on screen two': 'app.open_on:Chrome:2', 'volume twenty five': 'volume.set', 'output two': 'output.use:b', 'shut down': 'mio.stop'}),
                           ('fr', {'ouvre chrome sur écran deux': 'app.open_on:Chrome:2', 'volume vingt cinq': 'volume.set', 'sortie deux': 'output.use:b', 'shut down': 'mio.stop'})):
            commands = self.speak(code)
            for sentence, action in said.items():
                self.assertEqual(commands.match(sentence)[0], action, sentence)
            self.assertEqual(commands.match('Volume 25.'), ('volume.set', 25))

    def test_an_ordinary_sentence_is_not_a_command(self):
        commands = self.speak('en')
        for sentence in ('write me a poem', 'can you stop joking', 'open the window please', 'yes'):
            self.assertIsNone(commands.match(sentence), sentence)

    def test_a_changed_word_survives_a_change_of_language(self):
        self.speak('en')
        value = pc_commands.load()
        value['sentences']['mio.stop'] = ['good night computer']
        pc_commands.CONFIG.write_text(json.dumps(value), encoding='utf-8')
        commands = self.speak('fr')
        self.assertEqual(commands.match('good night computer')[0], 'mio.stop')
        self.assertEqual(commands.match('volume plus')[0], 'volume.up')

    def test_answers_count_only_during_a_question(self):
        commands = self.speak('en')
        self.assertIsNone(commands.match('okay'))
        with patch.object(pc_commands, 'CONFIRMING', True):
            self.assertEqual(commands.match('okay')[0], 'confirm.yes')


class AskToSpeakTests(unittest.TestCase):
    def test_timer_asked_by_the_model(self):
        from ask_to_speak import wait_seconds
        self.assertEqual([wait_seconds(text) for text in ('[WAIT 0h10]', '[WAIT 1h05] Fine.', '[WAIT]', 'In ten minutes')], [600, 3900, 300, None])

    def test_the_floor_comes_back_once(self):
        from ask_to_speak import AskToSpeak
        ask = AskToSpeak()
        ask.listen(['Ana'], 'do you know a cookie recipe', 0)
        ask.heard(True, 'Ana', True, 'do you know a cookie recipe', 0)
        self.assertIsNone(ask.due(1, active=True, busy=False))  # never cuts anybody off
        name, main_user, heard, _urgent = ask.due(4, active=True, busy=False)
        ask.said(name, heard, 'May I?', 4)
        self.assertIn('cookie recipe', ask.answers('Ana', 'wait ten minutes', 6))
        self.assertTrue(ask.wait(600, 6))
        self.assertIsNone(ask.timer_ended(605, active=True, busy=False))
        self.assertEqual(ask.timer_ended(610, active=True, busy=False)[0], 'Ana')
        self.assertIsNone(ask.timer_ended(700, active=True, busy=False))


class TextTests(unittest.TestCase):
    @staticmethod
    def commands():
        return pc_commands.Commands()

    def test_original_texts_fit_their_ceilings(self):
        from context_budget import estimate, read_json
        allocations = read_json(ROOT / 'src/MainApp/config/context_allocations.json')['local']
        languages = read_json(ROOT / 'src/MainApp/config/langues_reponse.json')
        for field, maximum in allocations['internal_instruction_fields'].items():
            if field in languages:
                self.assertLessEqual(estimate(languages[field]), maximum, field)

    def test_live_settings_match_the_original_ones(self):
        for name in ('MainApp/config/context_allocations.json', 'Speechbrain/execution.json', 'VoskServer/seuils.json', 'settings/components/decision.json'):
            self.assertEqual(json.loads((ROOT / 'src' / name).read_text(encoding='utf-8')),
                             json.loads((ROOT / 'src/settings/defaults' / name).read_text(encoding='utf-8')), name)

    def test_everything_is_emptied_after_a_command(self):
        """Closed, done, emptied, opened again: every place that keeps sound or words is in the same function."""
        engine = (ROOT / 'src/MainApp/mio_main_app.py').read_text(encoding='utf-8')
        order = engine[engine.index('def empty_after_command('):engine.index('def start_vosk_trigger(')]
        steps = ['action.join(', 'emptied_phrases.append(', 'shown_sentence = whisper_pending_phrase', 'progressive_stt.empty()', 'microphone.clear()',
                 'SLEEP_SEARCH.empty()', 'vosk_heard.clear()', 'vosk_pending_audio.clear()', 'recent_microphone_audio.clear()', "struct.pack('<I', 0)", 'command_running = False']
        places = [order.index(step) for step in steps]
        self.assertEqual(places, sorted(places))
        closed = engine[engine.index('def on_microphone_chunk('):]
        self.assertLess(closed.index('if command_running:'), closed.index('feed_vosk_trigger('))

    def test_a_command_said_by_halves_is_not_a_sentence(self):
        """What the speech-to-text wrote, and what Vosk heard: real cases, words of a command only."""
        french = pc_commands.LANGUAGE == 'fr'
        whole = 'claude zone de texte' if french else 'claude message box'
        if not any(pc_commands.fold(s) == pc_commands.fold(whole) for s in self.commands().sentences):
            self.skipTest('list changed')
        commands = self.commands()
        self.assertTrue(commands.attempt(('Cloud text, Cloud zone the text.' if french else 'Cloud message, cloud message box.'),
                                         [('claude texte ' if french else 'claude message ') + whole]))
        self.assertEqual(commands.attempt('I would like to know what the weather is like tonight, please.', [whole]), '')
        self.assertEqual(commands.attempt(whole, []), '')

    def test_the_guide_lists_every_original_sentence(self):
        guide = (ROOT / 'VOICE-COMMANDS.md').read_text(encoding='utf-8')
        missing = [phrase for code in ('en', 'fr') for phrases in pc_commands.original(code)['sentences'].values() for phrase in phrases
                   if f'`{phrase}`' not in guide]
        self.assertEqual(missing, [])

    def test_an_application_that_is_not_installed_is_said(self):
        import apps
        commands = pc_commands.Commands()
        with patch.object(pc_commands, 'windows_of', return_value=[]), patch.object(apps, 'launch_target', return_value=None):
            self.assertEqual(commands.run('claude.write', 'hello'), (False, 'Claude: not installed on this PC'))
            name = commands.config['apps'][0]['name']
            for identifier in (f'app.front:{name}', f'app.open_on:{name}:1', f'chat.write:{name}'):
                self.assertEqual(commands.run(identifier, 'hello'), (False, name + ': not installed on this PC'))
            self.assertEqual(commands.open_box(f'chat.write:{name}'), (False, name + ': not installed on this PC'))

    def test_an_update_never_takes_a_sentence_already_used(self):
        first = pc_commands.original('en')['sentences']
        value = json.loads(json.dumps(pc_commands.original('en')))
        value['sentences'] = {action: said for action, said in value['sentences'].items() if not action.startswith('claude.')}
        value['apps'] = [item for item in value['apps'] if item['name'] != 'Claude']
        value['sentences']['media.next'] = ['claude left']
        pc_commands.add_new(value, first)
        pc_commands.validate(value)
        self.assertEqual(value['sentences']['media.next'], ['claude left'])
        self.assertEqual(value['sentences']['claude.left'], [])
        self.assertEqual(value['sentences']['claude.right'], first['claude.right'])
        commands = pc_commands.Commands(value)
        self.assertEqual(commands.match('claude left'), ('media.next', None))
        self.assertEqual(commands.match('claude right'), ('claude.right', None))

    def test_a_sentence_said_for_two_commands_is_refused_when_saving(self):
        for code in ('en', 'fr'):
            pc_commands.validate(pc_commands.original(code), ('stop',))
        for changes in ({'media.next': ['claude left']}, {'media.next': ['claude message box']}, {'media.next': ['stop']},
                        {'google.search': ['find {text}'], 'youtube.search': ['find {text}']}):
            value = json.loads(json.dumps(pc_commands.original('en')))
            value['sentences'].update(changes)
            with self.assertRaises(pc_commands.SaidTwice) as caught:
                pc_commands.validate(value, ('stop',))
            self.assertEqual(len(caught.exception.uses), 2)

    def test_only_the_square_beside_the_message_box_is_pressed(self):
        import tabs
        from types import SimpleNamespace as Place

        def page_with(buttons, answers=True):
            pressed = []

            class Page:
                __enter__, __exit__ = lambda self: self, lambda self, *_: None
                root = staticmethod(lambda window: 'root')
                rectangle = staticmethod(lambda item: Place(left=100, top=700, right=600, bottom=720) if item == 'box' else buttons[item])

                def inside(self, _root, kind, _name):
                    return ['box'] if kind == 50004 else [name for name in buttons if not (answers and name in pressed)]

                def read(self, item, number):
                    return {tabs.NAME: item, 30010: True, 30009: True}.get(number)

                def press(self, item):
                    pressed.append(item)
                    return True
            with patch.object(tabs, 'Strip', Page), patch.object(pc_commands, 'windows_of', return_value=[1]), patch.object(pc_commands, '_release'), \
                    patch.object(pc_commands, '_user', return_value=Place(IsIconic=lambda _window: False)):
                return pc_commands.stop_answer(pc_commands.CLAUDE), pressed
        square, elsewhere = Place(left=620, top=697, right=648, bottom=725), Place(left=620, top=100, right=648, bottom=128)
        self.assertEqual(page_with({'Send': square, 'Stop': square}), ((True, 'Claude: stopped'), ['Stop']))
        self.assertEqual(page_with({'Stop task': elsewhere, 'Send': square}), ((False, 'Claude: nothing to stop'), []))
        self.assertEqual(page_with({'Stop': square}, answers=False)[0], (False, 'Claude: its stop button did not answer'))

    def test_the_words_only_go_in_the_message_box(self):
        import tabs
        from types import SimpleNamespace as Place
        kinds = {'terminal': 'xterm-helper-textarea', 'message': 'tiptap ProseMirror', 'search': 'field'}

        def write(what, obeys=True):
            state, typed = {'focus': 'terminal'}, []

            class Page:
                __enter__, __exit__ = lambda self: self, lambda self, *_: None
                root = staticmethod(lambda window: 'root')
                rectangle = staticmethod(lambda item: Place(left=0, top=0, right=10 if item == 'message' else 900, bottom=20))
                inside = staticmethod(lambda _root, _kind, _name: list(kinds))
                read = staticmethod(lambda item, number: {tabs.CLASS: kinds.get(item), tabs.FOCUSED: state['focus'] == item, 30009: True}.get(number))

            def focus(item, _method, *_rest, **_types):
                state['focus'] = item if obeys else 'terminal'
            user = Place(IsIconic=lambda _window: False, GetForegroundWindow=lambda: 1, keybd_event=lambda key, *_: typed.append(key), SetForegroundWindow=lambda _window: None)
            with patch.object(tabs, 'Strip', Page), patch.object(pc_commands, 'windows_of', return_value=[1]), patch.object(pc_commands, '_release'), \
                    patch.object(pc_commands, '_call', focus), patch.object(pc_commands, '_user', return_value=user), \
                    patch.object(pc_commands, 'type_text', lambda text: typed.append((state['focus'], text))):
                return pc_commands.chat(what, pc_commands.CLAUDE, None, 'hello'), typed
        self.assertEqual(write('write'), ((True, 'Claude: written'), [('message', 'hello')]))  # no Alt key: the window is already in front
        self.assertEqual(write('send'), ((True, 'Claude: sent'), [0x0D, 0x0D]))
        self.assertEqual(write('clear'), ((True, 'Claude: message box erased'), [0x11, 0x41, 0x41, 0x11, 0x2E, 0x2E]))
        for what in ('write', 'send', 'clear'):
            self.assertEqual(write(what, obeys=False), ((False, 'Claude: the cursor is not in its message box'), []))

    def test_the_alt_key_never_opens_a_menu(self):
        from types import SimpleNamespace as Place
        keys = []
        user = Place(IsIconic=lambda _window: False, GetForegroundWindow=lambda: 2, keybd_event=lambda key, _scan, state, _more: keys.append((key, state)), SetForegroundWindow=lambda _window: None)
        with patch.object(pc_commands, '_user', return_value=user):
            pc_commands.bring_to_front(2)
            self.assertEqual(keys, [])
            pc_commands.bring_to_front(1)
        self.assertEqual(keys, [(0x12, 0), (0xE8, 0), (0xE8, 2), (0x12, 2)])  # another key while Alt is held: no menu

    def test_every_section_says_what_it_is_for_and_every_command_has_an_example(self):
        self.assertEqual(set(pc_commands.ABOUT), set(pc_commands.GROUPS))
        for code in ('en', 'fr'):
            commands = pc_commands.Commands(pc_commands.original(code))
            for action, (_group, _does, word) in pc_commands.ACTIONS.items():
                if word and action not in ('output.use', 'chat.focus', 'chat.write', 'chat.send'):
                    example = commands.example(action, 'hello')
                    self.assertNotIn('{', example)
                    if word in ('text', 'app', 'folder', 'level', 'number'):
                        self.assertEqual((commands.match(example) or ('',))[0].split(':')[0].replace('claude.', 'app.'), action.replace('claude.', 'app.'), example)

    def test_every_command_text_is_translated(self):
        french = json.loads((ROOT / 'src/interface/locales/fr.json').read_text(encoding='utf-8'))
        for action, (group, does, _word) in pc_commands.ACTIONS.items():
            self.assertIn(does, french, action)
            self.assertTrue(group in french or group in ('Mio', 'YouTube', 'Google', 'Claude'), group)  # proper names
        source = (ROOT / 'src/interface/commands_panel.py').read_text(encoding='utf-8')
        for text in re.findall(r"tr\('([^']+)'\)", source):
            self.assertIn(text, french)


if __name__ == '__main__':
    unittest.main()
