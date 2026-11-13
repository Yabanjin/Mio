MIO CHAT APP — GUIDE FRANÇAIS
Mis à jour le 13 novembre 2026

INSTALLER OU METTRE À JOUR
Lancez l'installateur FR et choisissez le dossier de l'application. Pour une mise
à jour, fermez Mio Chat App et ses modules internes puis choisissez le MÊME dossier.
Ne désinstallez pas avant. Réglages, instructions, profils, souvenirs, clés API,
modèles et environnement Python sont conservés. Les réglages manquants sont ajoutés
sans remplacer vos choix. Les dépendances inchangées sont vérifiées et réutilisées.
Internet est nécessaire pour installer ou mettre à jour les dépendances Python.
Les applications externes et leurs modèles se configurent séparément.
Le raccourci s'appelle Mio Chat ; la barre du chat affiche le numéro de build.

PREMIER DÉMARRAGE
Ouvrez Mio Chat puis Réglages. Général est la première rubrique.
Choisissez les modules, configurez-les dans les pages portant leur nom, enregistrez
puis cliquez sur Démarrer. Ouvrir le chat ou les réglages ne charge pas les modèles.
Le menu de profils Quick setup a été supprimé.

GÉNÉRAL : INTERRUPTEURS DES MODULES
« Local activé et modules » contient les choix indépendants suivants :
- LLM local activé : conversation locale avec LM Studio. Désactivé, il empêche
  le chargement du modèle local et de la mémoire vectorielle. Le microphone,
  la caméra et la sortie vocale restent commandés par leurs propres cases.
- Entrée vocale : microphone, Whisper, commandes Vosk, Silero et WebRTC.
  Désactivée : discussion et commandes au clavier, sans MicroBoost ni identification vocale.
- Reconnaissance vocale : identification du locuteur par SpeechBrain, avec entrée
  vocale activée. Désactivée, la transcription reste disponible ; le choix de
  l'auteur au clavier reste possible.
- Reconnaissance faciale : Agent DVR, reconnaissance et autorisation par visage.
  Désactivée, elle empêche aussi le lancement d'Insta360 ; aucune autorisation caméra
  n'est alors nécessaire pour discuter.
- Sortie vocale : lecture des réponses. Désactivée : texte uniquement, sans modèles
  de synthèse locale ni Voice Changer.
- Voice Changer : conversion RVC des voix locales ou des API, avec sortie vocale
  activée. Désactivé : lecture de la voix synthétisée d'origine.
- Mémoire vectorielle : rappel et extraction des souvenirs locaux, avec LLM local
  activé. Désactivée : souvenirs conservés, sans rappel ni nouvelle extraction.
Les cases dépendantes gardent leur valeur enregistrée quand leur module parent est
désactivé. Réactiver le parent rétablit ces choix ; aucun souvenir n'est effacé.
GPT activé et GEMINI activé sont des pages séparées dans Général. Si le local est
désactivé, activez et configurez au moins un fournisseur en ligne. Plusieurs peuvent
être activés : appelez celui souhaité. Les conversations en ligne n'utilisent pas
la mémoire vectorielle locale ; cette possibilité est réservée à une évolution future.

LLM ET CONNEXIONS API
Dans LLM : connexion LM Studio, identifiant du modèle, chargement local, modèles
GPT/Gemini, clés API, source de voix, recherche web, instructions et commandes.
Utilisez l'identifiant exact du modèle. Pour le chargement local automatique,
l'identifiant de connexion doit correspondre au réglage de chargement du modèle.
Désactiver le chargement automatique suppose un modèle compatible déjà chargé
dans LM Studio ; cela ne désactive pas le module local. Utilisez Général pour cela.
Enregistrez la clé avec le bouton dédié ; elle reste dans le Gestionnaire
d'identifiants Windows. Le test de connexion vérifie les métadonnées, pas une
conversation complète ni l'audio. Un fournisseur activé nécessite modèle et clé API.
La voix API nécessite aussi un modèle vocal et une voix ; la voix locale utilise
Piper/Melo. Les requêtes API peuvent être facturées. Sélectionner Gemini lance une
courte requête de préparation, sans message ni répétition périodique ; une réponse
initiale plus rapide n'est pas garantie.

RUBRIQUES DES RÉGLAGES
Discussion : apparence et réponses automatiques.
Microphone : périphérique, niveau, test et lancement facultatif de MicroBoost.
Whisper / Vosk / SpeechBrain / Silero / WebRTC : réglages de chaque composant.
Sortie vocale / Piper / Melo : sortie audio, prononciation et synthèse.
Voice Changer : connexion de conversion, lancement et fenêtre de réglages.
Agent DVR / CodeProject.AI : connexions caméra et reconnaissance faciale.
Mémoire vectorielle : réglages locaux et instructions d'extraction.
Démarrage : Python, chemins des ressources, programmes externes et délai de démarrage.
L'activation des modules se trouve dans Général ; leurs réglages dans leur rubrique.

ENREGISTRER ET APPLIQUER
Enregistrer sauvegarde la page. Quitter une page modifiée propose de l'enregistrer.
Général > Redémarrer avec les modules sélectionnés arrête les services de cette
session et démarre la sélection. Cela fonctionne aussi après Décharger.
Recharger Mio relance normalement le moteur de dialogue. Si les modules ou les
réglages de lancement ont changé, il effectue le redémarrage complet nécessaire.
Les réglages propres à un serveur séparé peuvent nécessiter de redémarrer ce serveur.
Pour l'apparence ou le Python de l'interface, fermez puis rouvrez le chat.
Les cases de visibilité des fenêtres sont sauvegardées automatiquement.
Enregistrer seul ne démarre ni n'arrête les services. Une application externe déjà
lancée indépendamment peut rester ouverte : Mio ne prend pas possession de ces programmes.

MICROPHONE ET FENÊTRES EXTERNES
Choisissez un microphone direct, ou CABLE Output si VB-CABLE/MicroBoost est configuré.
MicroBoost est facultatif ; sa case de lancement est dans Microphone. Réglez gain
et routage dans sa propre fenêtre. Le test du microphone vérifie les niveaux ;
Arrêter le test ferme seulement l'instance MicroBoost ouverte par ce test.
Attendez que Mio soit chargé avant d'ouvrir les réglages Voice Changer, MicroBoost
ou Agent DVR. Le bouton d'ouverture ne modifie pas la case de visibilité.
Cette case règle l'affichage au démarrage ; un module inactif ne s'ouvre pas automatiquement.
Utilisez Enregistrer/Appliquer dans l'application externe si nécessaire, puis
Recharger Mio pour fermer ou masquer sa fenêtre. La case enregistrée reste inchangée.
N'utilisez pas la croix pour fermer ces fenêtres ; celle du Voice Changer natif
peut arrêter son serveur. Voice Changer utilise une fenêtre Edge dédiée et Agent
DVR une fenêtre Chrome dédiée ; les fenêtres ordinaires du navigateur sont conservées.
Sans logiciel Insta360, désactivez son lancement puis choisissez votre caméra
directement dans Agent DVR. Désactiver la reconnaissance faciale empêche aussi son lancement.

COMMANDES ET DISCUSSION
Utilisez les commandes vocales configurées ou saisissez-les dans le chat.
Exemples FR : « réveille toi Mio », « réveille toi GPT », « réveille toi Gemini »,
« stop » et « dort ». Appelez un fournisseur directement, même depuis le sommeil ;
il doit être activé et configuré. Un réveil Mio sélectionne le local ; s'il est
désactivé, appelez explicitement GPT ou Gemini. Stop interrompt sans changer de
fournisseur. Le sommeil fonctionne avec chacun, même pendant la parole.
Le panneau de commandes affiche les phrases actives. Les règles d'accès par visage
s'appliquent seulement avec la reconnaissance faciale activée. Vous pouvez choisir
l'auteur au clavier et copier/coller descriptions et messages. Chaque fournisseur
a son historique. Vos réglages personnels ne sont pas inclus dans l'installateur.

DÉMARRER, DÉCHARGER, FERMER ET JOURNAUX
Démarrer charge les services sélectionnés. Décharger arrête le moteur de dialogue
et libère le LLM local, mais conserve les autres services pour reprendre plus vite.
Ce n'est pas un arrêt complet de tous les modèles. Démarrer reprend ou reconstruit
les services si les modules ou réglages de lancement ont changé pendant le déchargement.
Fermer Mio arrête les processus de cette session et décharge le modèle local qu'elle
a chargé. Les services externes déjà lancés indépendamment restent disponibles.
Les journaux sont accessibles par Journaux et dans data/logs. En cas d'échec,
consultez le service nommé et son journal. Évitez deux sessions utilisant les mêmes ports.

MIO AVATAR ET APPLICATIONS EXTERNES
Mio Avatar possède son installateur. Mio Chat peut découvrir et lancer l'avatar
installé via son pont. Dans Avatar, choisissez Connect Mio Chat pour l'animation vocale.
Applications externes, poids du LLM, pilotes audio, VB-CABLE et MicroBoost sont
configurés séparément. Ports habituels : LM Studio 1234, Agent DVR 8090,
CodeProject.AI 32168, Voice Changer 18000. Les ports internes doivent respecter
les valeurs exigées par Mio.
FR fournit interface et commandes par défaut françaises ; EN, anglaises.
Une mise à jour conserve les commandes et réglages Vosk existants, y compris
vos choix de langue. Elle ne les convertit pas automatiquement.

DÉSINSTALLATION
Utilisez Désinstaller Mio dans Démarrer ou les applications Windows. Après
confirmation, la désinstallation supprime les données locales et les clés GPT/Gemini
de cette installation. Les applications externes et autres installations sont
conservées. Ne désinstallez pas pour effectuer une mise à jour.

CLAVIER ET COMMANDES MODIFIABLES
Entrée envoie le message ; Maj+Entrée ajoute une ligne. Entrée du pavé numérique
envoie aussi. Ces raccourcis concernent seulement la saisie du chat, pas les descriptions.
Voix et clavier utilisent les MÊMES listes modifiables : Mots-clés Vosk pour
réveil, arrêt, sommeil et sortie des modes ; LLM / Commandes de changement pour
GPT et Gemini. Une commande complète par ligne. Enregistrez puis Recharger Mio.
Accents, majuscules et ponctuation sont normalisés. Un nom de fournisseur dans
une phrase ordinaire n'est pas une commande. Ajoutez les graphies souhaitées
dans la liste ; les retirer les retire pour les deux entrées. Le panneau du chat
affiche les commandes actives. Local désactivé sans fournisseur choisi : le statut
affiche Aucun modèle sélectionné. Appelez une commande GPT/Gemini configurée
pour le sélectionner directement depuis le sommeil.
