"""Ready-to-use connection profiles. Secrets stay in Windows Credential Manager."""
import json
import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from settings_store import ROOT, APPLICATION, read, write


def open_quick_setup(parent, saved):
    from online_credentials import save_key, read_key
    win = tk.Toplevel(parent)
    win.title('Mio — Quick setup')
    win.geometry('680x540')
    win.attributes('-topmost', True)
    profile = tk.StringVar(value='Gemini API + Mio Avatar')
    model = tk.StringVar()
    secret = tk.StringVar()
    input_mode = tk.StringVar(value='Windows default microphone')
    status = tk.StringVar(value='Select a profile, enter your key, load models, then Apply. Start Mio afterwards.')
    choices = ('Gemini API + Mio Avatar', 'GPT API + Mio Avatar', 'Local LM Studio + Mio Avatar')
    for title, variable, options in [('Connection profile',profile,choices), ('Microphone',input_mode,('Windows default microphone','VB-CABLE / MicroBoost already configured'))]:
        ttk.Label(win,text=title).pack(anchor='w',padx=16,pady=(12,2))
        ttk.Combobox(win,textvariable=variable,values=options,state='readonly',width=65).pack(padx=16,fill='x')
    ttk.Label(win,text='API key (leave empty to keep the saved key)').pack(anchor='w',padx=16,pady=(12,2))
    ttk.Entry(win,textvariable=secret,show='•').pack(padx=16,fill='x')
    ttk.Label(win,text='Reply model — loaded from your provider account; you can also enter its API ID').pack(anchor='w',padx=16,pady=(12,2))
    models=ttk.Combobox(win,textvariable=model,width=65)
    models.pack(padx=16,fill='x')
    def provider():
        return 'gemini' if profile.get().startswith('Gemini') else 'gpt' if profile.get().startswith('GPT') else 'local'
    def load_models():
        selected=provider()
        key=secret.get().strip() or (read_key(selected) if selected!='local' else '')
        if selected!='local' and not key:
            status.set('Enter your API key first.'); return
        status.set('Reading available models…')
        def worker():
            try:
                import requests
                if selected=='gemini':
                    response=requests.get('https://generativelanguage.googleapis.com/v1beta/models',headers={'x-goog-api-key':key},timeout=20)
                    response.raise_for_status()
                    names=[m['name'].removeprefix('models/') for m in response.json().get('models',[]) if 'generateContent' in m.get('supportedGenerationMethods',[]) and not any(x in m['name'] for x in ('tts','image','embedding','robotics','computer-use'))]
                else:
                    url='http://127.0.0.1:1234/v1/models' if selected=='local' else 'https://api.openai.com/v1/models'
                    response=requests.get(url,headers={} if selected=='local' else {'Authorization':'Bearer '+key},timeout=20)
                    response.raise_for_status()
                    names=[m['id'] for m in response.json().get('data',[]) if selected=='local' or (m['id'].startswith('gpt-') and not any(x in m['id'] for x in ('audio','realtime','transcribe','image','search','instruct')))]
                names=sorted(set(names))
                def done():
                    models.configure(values=names)
                    if names and model.get() not in names: model.set(names[0])
                    status.set('Choose a reply model from the list. Availability does not guarantee free quota.')
                win.after(0,done)
            except Exception:
                win.after(0,lambda:status.set('Could not list models. Check the key, connection and provider access.'))
        threading.Thread(target=worker,daemon=True).start()
    ttk.Button(win,text='Load available models',command=load_models).pack(padx=16,pady=8,anchor='w')
    def apply():
        try:
            selected=provider()
            if not model.get().strip(): raise ValueError('Choose a reply model first.')
            if selected!='local':
                if secret.get().strip(): save_key(selected,secret.get())
                if not read_key(selected): raise ValueError('Enter your API key.')
                p=ROOT/'settings/online'/ (selected+'.json'); value=read(p)
                value.update(enabled=True,llm_model=model.get().strip(),tts_source='local')
                write(p,value)
            else:
                p=ROOT/'settings/components/llm.json'; value=read(p); value['model']=model.get().strip();write(p,value)
                p=ROOT/'src/LM Studio/mio-load.json';value=read(p);value['api_identifier']=model.get().strip();value['model']=model.get().strip();write(p,value)
            config=read(APPLICATION);config['load_llm']=False
            write(APPLICATION,config)
            write(ROOT/'settings/session.json',{'provider':selected,'local_llm_enabled':selected=='local'})
            modules=read(ROOT/'settings/modules.json')
            modules.update(voice_input=True,speech_output=True,face_recognition=False,speaker_recognition=False,voice_changer=False,vector_memory=selected=='local')
            write(ROOT/'settings/modules.json',modules)
            p=ROOT/'src/MainApp/config/peripheriques_audio.json';audio=read(p)
            audio['microphone_source']='device' if input_mode.get().startswith('VB-CABLE') else 'default'
            audio['microphone_name_prefix']='CABLE Output' if audio['microphone_source']=='device' else ''
            audio['microphone_hostapi']='Windows WASAPI' if audio['microphone_source']=='device' else ''
            write(p,audio)
            secret.set('')
            saved()
            status.set('Saved. Start Mio. Avatar connects automatically when open. Local voice is used; no camera required.')
        except Exception as error: messagebox.showerror('Quick setup',str(error),parent=win)
    apply_row = ttk.Frame(win)
    apply_row.pack(fill='x', padx=16, pady=6)
    ttk.Button(apply_row, text='Apply profile', command=apply).pack(side='left')
    ttk.Label(apply_row, text='Saves this preset and changes enabled modules. '
              'Review General before starting Mio.', foreground='#c62828',
              wraplength=380).pack(side='left', padx=12)
    ttk.Label(win,textvariable=status,wraplength=580).pack(padx=16,fill='x')
