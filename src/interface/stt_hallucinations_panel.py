"""Editable hallucination list with per-entry confidence and explanations."""
import copy
import tkinter as tk
from tkinter import ttk
from anchored_section_menu import AnchoredSectionMenu  # list drawn inside the window (4K and zoom safe)
from stt_hallucinations import validate


class HallucinationsPanel(ttk.Frame):
    def __init__(self, parent, value, fields):
        super().__init__(parent)
        self.base = copy.deepcopy(value)
        self.rows = []
        ttk.Label(self, text='Filters applied on this computer before the chat and the memory, without asking the LLM. A higher threshold rejects more transcriptions; a lower one keeps more. A confidence of 75 % or more passes a 75 % threshold. The score does not guarantee the sentence is right.', wraplength=530).pack(fill='x',pady=8)
        self.body = ttk.Frame(self)
        self.body.pack(fill='x')
        for row in value['rules']:
            if row['unrecognized_only']:
                self.rows.append(copy.deepcopy(row))  # unknown voices are never heard: kept in the file, without effect
            else:
                self.add(row)
        ttk.Button(self,text='Add a filtered phrase',command=lambda:self.add(dict(text='',enabled=True,minimum_confidence_percent=75,use_confidence=True,unrecognized_only=False,match_mode='exact',minimum_repetitions=1,description=''))).pack(anchor='w',pady=8)
        ttk.Label(self,text='Phrase alone: the message must contain only this text (punctuation and spaces ignored). Repeated in the text: looks for a repeated sequence even among other words. Untick the confidence check to block it whatever the score. Save + Reload applies the changes.',wraplength=530).pack(fill='x',pady=8)
        fields.append(((),self.value))

    def add(self, row):
        box = ttk.LabelFrame(self.body,text='Hallucination',padding=8)
        box.pack(fill='x',pady=5)
        variables = {}
        for key,label in [('enabled','Filter on'),('use_confidence','Reject only below the confidence threshold')]:
            variable = tk.BooleanVar(self,value=row[key])
            ttk.Checkbutton(box,text=label,variable=variable).pack(anchor='w')
            variables[key] = variable
        for key,label in [('text','Text to catch'),('minimum_confidence_percent','Minimum threshold (%)'),('minimum_repetitions','Minimum number of repetitions in a row'),('description','Note')]:
            ttk.Label(box,text=label).pack(anchor='w')
            variable = tk.StringVar(self,value=str(row[key]))
            if key=='minimum_confidence_percent':
                ttk.Spinbox(box,from_=0,to=100,increment=1,textvariable=variable).pack(fill='x')
            elif key=='minimum_repetitions':
                ttk.Spinbox(box,from_=1,to=100,increment=1,textvariable=variable).pack(fill='x')
            else:
                ttk.Entry(box,textvariable=variable).pack(fill='x')
            variables[key] = variable
        mode = tk.StringVar(self,value='Phrase alone' if row['match_mode']=='exact' else 'Repeated in the text')
        AnchoredSectionMenu(box,textvariable=mode,values=('Phrase alone','Repeated in the text'),state='readonly').pack(fill='x',pady=5)
        item = (variables,mode)
        self.rows.append(item)
        def remove():
            self.rows.remove(item)
            box.destroy()
        ttk.Button(box,text='Remove this entry',command=remove).pack(anchor='w')

    def value(self):
        result = copy.deepcopy(self.base)
        result['rules'] = []
        for item in self.rows:
            if isinstance(item, dict):
                result['rules'].append(copy.deepcopy(item))
                continue
            variables,mode = item
            row = {key:variable.get() for key,variable in variables.items()}
            try:
                row['minimum_confidence_percent'] = float(row['minimum_confidence_percent'])
                row['minimum_repetitions'] = int(row['minimum_repetitions'])
            except ValueError as error:
                raise ValueError('Threshold: a number from 0 to 100; repetitions: a positive whole number.') from error
            row['unrecognized_only'] = False
            row['match_mode'] = 'exact' if mode.get()=='Phrase alone' else 'repeated'
            result['rules'].append(row)
        return validate(result)
