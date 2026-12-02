"""Creator details supplied by the project owner; no model lookup is needed."""
import re

PROFILE={
    'name':'Rashmeet Kaur',
    'career':'Aspiring Product Manager · Open to Product Analyst and Product Manager roles.',
    'linkedin':'https://www.linkedin.com/in/rashmeet-kaur-0431591b6/',
    'instagram':'https://www.instagram.com/rashmeetkkss',
}

def is_request(message):
    text=' '.join(message.strip().lower().split()).rstrip('.!?')
    if re.fullmatch(r'(?:please )?(?:(?:open|show(?: me)?|take me to|go to) (?:the )?)?about(?: (?:the )?(?:creator|app|invest\s*iq))?',text):return True
    app=bool(re.search(r'\b(?:this|your|the) (?:app|application|website|product)\b|\binvest\s*iq\b|इस (?:ऐप|एप|वेबसाइट)|यह (?:ऐप|एप)',text))
    authorship=bool(re.search(r'\b(?:creator|created|built|made|developed|developer|author|maker|designed)\b|किसने|निर्माता|बनाया',text))
    named=bool(re.search(r'\b(?:who is|tell me about) rashmeet(?: kaur)?\b',text))
    return (app and authorship) or named
