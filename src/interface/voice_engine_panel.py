"""One settings form for language routing and external speech endpoints."""
import copy
from i18n import tr
import tkinter as tk
from tkinter import ttk
from anchored_section_menu import AnchoredSectionMenu  # list drawn inside the window (4K and zoom safe)
from voice_routing import validate
from french_voice_panel import FrenchVoicePanel
class VoiceEnginePanel(ttk.Frame):
 def __init__(self,parent,value,fields,simple=False,speeds=None):
  super().__init__(parent);self.base=copy.deepcopy(value);self.vars={};self.box=self
  self.speeds={k:tk.StringVar(self,value=str(v)) for k,v in (speeds or {}).items()}  # speed of each language's included voice
  ttk.Label(self,text='Mio’s voice engine',font=('Segoe UI',12,'bold')).pack(anchor='w')
  ttk.Label(self,text='Voice used for each language. melo = the voice included with Mio.' if simple else 'The language of each voice is set to “external” in Mio’s voice › Voice engine and speed.',wraplength=550).pack(fill='x',pady=8)
  if simple:  # everyday page: engine and speed of each language; Advanced: external server only
   table=ttk.Frame(self);table.pack(anchor='w',pady=6);table.columnconfigure(1,minsize=24)
   ttk.Label(table,text='Voice engine').grid(row=0,column=0,sticky='w');ttk.Label(table,text='Speed (1 = normal)').grid(row=0,column=2,sticky='w')
   for n,(k,title) in enumerate([('french_engine','French'),('english_engine','English'),('japanese_engine','Japanese')]):
    ttk.Label(table,text=title,font=('Segoe UI',10,'bold')).grid(row=2*n+1,column=0,sticky='w',pady=(8,0))
    v=self.vars[k]=tk.StringVar(self,value=self.base.get(k,'melo'))
    AnchoredSectionMenu(table,textvariable=v,values=('melo','external'),state='readonly',width=16).grid(row=2*n+2,column=0,sticky='w')
    if title in self.speeds:ttk.Entry(table,textvariable=self.speeds[title],width=8).grid(row=2*n+2,column=2,sticky='w')
   ttk.Label(self,text='The speed applies to the voice included with Mio (melo). 1.2: a little faster; 0.9: a little slower. From 0.5 to 2; far from 1, the voice sounds less natural.',wraplength=550,foreground='#94a3b8',justify='left').pack(fill='x',pady=(2,6))
   FrenchVoicePanel(self).pack(fill='x',pady=(8,6))
  self.box=ttk.Frame(self)  # external voice server connection: Advanced tab only
  if not simple:self.box.pack(fill='x')
  ttk.Separator(self.box).pack(fill='x',pady=10)
  ttk.Label(self.box,text='External voice engine connection',font=('Segoe UI',11,'bold')).pack(anchor='w')
  for k,title in [('external_url','Speech address'),('external_health_url','Health check address'),('external_format','Request format'),('external_model','External model (OpenAI)'),('external_voice','External voice (OpenAI)')]:self.row(k,title,('text','melo','openai') if k=='external_format' else None)
  ttk.Label(self.box,text='Expected audio: a .wav file (RIFF/WAVE with header; 16-bit signed PCM recommended). The server must return the file bytes directly in the HTTP response, not JSON, base64, a link or raw PCM without header. The sample rate is read from the WAV file.\nExternal voice (OpenAI): a voice name known by your server, not an audio file. External model: the speech model name on that server.\nJSON request format: text sends {"text": ...}; melo adds the language code; openai sends input, model, voice and response_format=wav. This engine is never downloaded or started automatically.',wraplength=550).pack(fill='x',pady=8)
  for lang in ('French','English','Japanese'):self.row('language:'+lang,'External code — '+{'French':'French','English':'English','Japanese':'Japanese'}[lang],None,value['language_codes'][lang])
  ttk.Label(self.box,text='Codes are sent only with the melo format. Model and voice are sent only with the openai format. Addresses and choices are saved here and applied with Save + Reload. Melo is not started when every language uses the external engine.',wraplength=550).pack(fill='x',pady=8)
  fields.append(((),self.value))
 def row(self,key,title,choices=None,initial=None):
  parent=self if key.endswith('_engine') else self.box
  ttk.Label(parent,text=title).pack(anchor='w',pady=(5,0));v=tk.StringVar(self,value=self.base.get(key,'') if initial is None else initial);self.vars[key]=v
  if choices:AnchoredSectionMenu(parent,textvariable=v,values=choices,state='readonly').pack(fill='x')
  else:ttk.Entry(parent,textvariable=v).pack(fill='x')
 def value(self):
  result=copy.deepcopy(self.base)
  for k,v in self.vars.items():
   if k.startswith('language:'):result['language_codes'][k.split(':',1)[1]]=v.get()
   else:result[k]=v.get()
  return validate(result)
 def speed_values(self):
  result={}
  for language,variable in self.speeds.items():
   try:speed=float(variable.get().strip().replace(',','.'))
   except ValueError:speed=0
   if not 0.5<=speed<=2:raise ValueError(tr('Voice speed: enter a number from 0.5 to 2.')+' ('+tr(language)+')')
   result[language]=speed
  return result
