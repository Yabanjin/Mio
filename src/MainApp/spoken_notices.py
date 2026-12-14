"""Program notices Mio may say aloud (failed call to another assistant, refused action), in the language of the
conversation: French when it is in French, English otherwise."""

FRENCH = {
    'This call is turned off in the settings; nobody was called.': 'Cette consultation est désactivée ; aucun appel effectué.',
    'Mio is turned off; nobody was called.': 'Le LLM local est désactivé ; aucun appel effectué.',
    'This assistant is turned off or not connected; nobody was called.': 'Ce fournisseur est désactivé ou non configuré ; aucun appel effectué.',
    'This assistant is now turned off or not connected; nobody was called.': 'Ce fournisseur est maintenant désactivé ou non configuré ; aucun appel effectué.',
    'The call failed; no usable answer came back.': 'La consultation a échoué ; aucune réponse exploitable reçue.',
    'The question could not be passed on, even after a second try.': 'Le modèle n’a pas produit une action de transmission valide après correction.',
    'The assistant tried to pass the question on again instead of answering.': 'Le modèle a répété une consultation au lieu de répondre directement.',
    'The other assistant did not answer.': 'Aucune réponse reçue du modèle interrogé.',
    'The conversation was invented; no question was sent.': 'Dialogue inventé entre modèles ; aucune requête transmise.',
    'The question was incomplete; nothing was sent.': 'Action de consultation incomplète ; aucune requête transmise.',
    'Several calls were requested; only one is allowed at a time.': 'Plusieurs consultations demandées ; une seule est autorisée.',
    'It is not clear who should be called. Say which assistant.': 'Le dernier répondant n’est pas établi. Précise quel modèle contacter.',
    'The question was not valid; nothing was sent.': 'Action de consultation invalide ; aucune requête transmise.',
    'Action done.': 'Action effectuée.',
    'this action is not allowed now.': 'Action non autorisée dans ce tour.',
    'the command is not complete.': 'Format requis : cmd et args.',
    'this command is not available.': 'Commande indisponible ; aucune action effectuée.',
    'you did not ask for this action.': 'Action non autorisée par la demande utilisateur.',
}
PREFIXES = {
    'The call failed: ': 'La consultation a échoué : ',
    'Action not done: ': 'Action non effectuée : ',
}


def spoken_notice(text, language):
    """The notice in the language of the conversation; a text that is not a notice stays unchanged."""
    if language != 'French':
        return text
    for english, french in PREFIXES.items():
        if text.startswith(english):
            rest = text[len(english):]
            return french + FRENCH.get(rest, rest)
    return FRENCH.get(text, text)
