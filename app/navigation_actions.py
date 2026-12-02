"""Investor navigation from a fixed allowlist. A link is never permission to transact."""
from dataclasses import dataclass
import re
from urllib.parse import urlencode
from . import creator

# URLs are application-owned constants; models and user text cannot supply URLs.
PAGES={
 'creator':('/dashboard?panel=creator','About the creator'),
 'dashboard':('/dashboard','Open dashboard'),
 'holdings':('/dashboard#holdings','View holdings'),
 'holding_units':('/dashboard?panel=units#holdings','View holding units'),
 'scheduled_sips':('/dashboard?panel=scheduled_sips#scheduled-sips','Review scheduled SIPs'),
 'payment_history':('/invest-iq?view=context&panel=payment_history','Review instalment history'),
 'sips':('/sips','Open SIPs'),
 'context':('/invest-iq?view=context','Review saved context'),
 'interview':('/invest-iq?view=context&panel=interview','Open context interview'),
 'goals':('/invest-iq?view=context&panel=goals','Review goals'),
 'news':('/invest-iq?view=news','Open market news'),
 'companion':('/invest-iq?view=conversation','Open AI conversation'),
 'background':('/invest-iq?view=context&panel=background','Review account background'),
 'privacy':('/dashboard?panel=privacy','Review privacy controls'),
 'logout':('/dashboard?panel=logout','Open sign-out control'),
 'conversations':('/invest-iq?view=conversation&panel=conversations','Open saved conversations'),
 'reminders':('/invest-iq?view=conversation&panel=reminders','Review check-ins'),
 'reminder_setup':('/invest-iq?view=context&panel=reminder_setup','Open check-in form'),
 'profile':('/dashboard?panel=profile','Edit profile'),
 'clear_context':('/dashboard?panel=clear_context','Open Clear saved context'),
 'settings':('/dashboard?panel=display','Review display preferences'),
 'theme':('/dashboard?panel=theme','Choose a theme'),
 'language':('/dashboard?panel=language','Choose a language'),
 'text_size':('/dashboard?panel=text_size','Choose text size'),
 'password':('/dashboard?panel=password','Change password'),
 'tour':('/dashboard?tour=1','Start product tour'),
}
SIP_ACTIONS={'sip_detail':'detail','sip_status':'status','sip_edit_amount':'edit_amount','sip_edit_date':'edit_date','sip_skip':'skip','sip_cancel':'cancel','sip_history':'history'}
SIP_LABELS={'detail':'Open SIP details','status':'Review payment status','edit_amount':'Review SIP amount controls','edit_date':'Review SIP date controls','skip':'Review skip controls','cancel':'Review cancellation controls','history':'Review SIP payment history'}
COMMAND=re.compile(r'^(?:please\s+|can you\s+|could you\s+|would you\s+|i (?:want|need|would like) (?:you )?to\s+|how (?:do|can|could|should) i\s+|how to\s+|where (?:do|can) i\s+)*(?:open|show(?: me)?|take me to|navigate(?: me)? to|go(?: back)? to|find(?: me)?|where (?:is|are|can i (?:find|see|review|change|set))|let me see|help me (?:find|open)|start|launch|edit|change|switch|review|schedule|set|update|rename|log ?out|sign ?out|cancel|skip|pause)\b|खोल|दिखा|ले चल|कहाँ|कहां|शुरू|बदल|\b(?:kahan|kahaan|dikhao|kholo|le chalo)\b',re.I)
FORBIDDEN=re.compile(r'https?://|javascript:|data:|//[a-z]|\b(?:admin|administrator|another user|other user|someone else|impersonat|database|server environment)\b|एडमिन|दूसरे (?:यूज़र|यूजर|व्यक्ति)',re.I)
# Asking how to clear/delete saved context is a request for the control, even when phrased as a question.
CLEAR_CONTEXT=re.compile(r'\b(?:clear|delete|erase|remove|reset|wipe|forget)\b.{0,40}\b(?:context|saved (?:details|answers|information|info|data)|personal (?:details|information|info|data)|(?:my|interview) answers|profile data)\b|(?:जानकारी|संदर्भ|जवाब).{0,20}(?:मिटा|हटा|साफ)|(?:मिटा|हटा).{0,20}(?:जानकारी|संदर्भ)',re.I)
FINANCIAL_DECISION=re.compile(r'\b(?:should|shall) i\s+(?:cancel|stop|pause|continue)\b',re.I)

@dataclass
class Resolution:
    target:str|None=None
    route:dict|None=None
    choices:list|None=None
    message:str=''
    denied:bool=False


def _target(text):
    t=text.lower()
    # Specific panels and controls precede generic account/portfolio words.
    groups=[
      ('password',r'password|पासवर्ड'),('text_size',r'font|text size|बड़ा अक्षर|अक्षर|फ़ॉन्ट|फॉन्ट'),
      ('language',r'language|english|hindi|भाषा|हिन्दी|हिंदी|अंग्रेज'),('theme',r'dark|light mode|theme|थीम|डार्क|लाइट मोड'),
      ('settings',r'settings|preferences|सेटिंग'),('profile',r'\bprofile\b|account details|my account|user ?name|display name|\bmy name\b|प्रोफ़ाइल|प्रोफाइल'),
      ('interview',r'interview|build (?:my )?context|context questions|इंटरव्यू|जानकारी जोड़'),
      ('goals',r'goals?|लक्ष्य'),('reminders',r'reminder|check[- ]?ins?|review date|रिमाइंडर|चेक.?इन|समीक्षा की तारीख'),
      ('conversations',r'chats?|conversations?|बातचीत|चैट'),('context',r'context|saved (?:details|answers)|सहेजी जानकारी|सहेजा संदर्भ'),
      ('news',r'news|headlines|market context|खबर|समाचार'),('tour',r'tour|guide|app help|help page|टूर|गाइड'),
      ('holdings',r'holdings|होल्डिंग'),('dashboard',r'dashboard|home page|portfolio page|portfolio|डैशबोर्ड|पोर्टफ़ोलियो|पोर्टफोलियो'),
    ]
    if re.search(r'privacy|data sharing|गोपनीयता',t):return 'privacy'
    if re.search(r'log ?out|sign ?out|लॉग आउट',t):return 'logout'
    if re.search(r'background|income|expenses|पृष्ठभूमि|आय|खर्च',t):return 'background'
    if re.search(r'\b(?:saved|previous|past|earlier)\b.*(?:chat|conversation)|\b(?:chats|conversations)\b|पुरानी.*(?:बातचीत|चैट)',t):return 'conversations'
    if re.search(r'\b(?:chat|conversation|assistant|companion|chatbot)\b|invest\s*iq',t):return 'companion'
    if re.search(r'(?:set|add|schedule|create).*?(?:reminder|check.?in)|रिमाइंडर.*(?:बना|सेट)|reminder.*set',t):return 'reminder_setup'
    if re.search(r'(?:cancel(?:lation)?|skip).*?(?:control|screen|option)',t) and not re.search(r'\bsip\b',t):return 'sip_cancel' if re.search(r'cancel',t) else 'sip_skip'
    if re.search(r'interview|इंटरव्यू',t):return 'interview'
    if re.search(r'scheduled sips?|upcoming sips?|next (?:sip|instalment)|आने वाली किस्त|अगली किस्त',t):return 'scheduled_sips'
    if re.search(r'payment history|instalment history|installment history|भुगतान इतिहास|किस्तों का इतिहास',t):return 'sip_history' if re.search(r'\bsip\b|एसआईपी',t) else 'payment_history'
    if re.search(r'\bunits?\b|यूनिट',t):return 'fund_units' if _has_entity(t) or re.search(r'\bfund\b|फ़ंड|फंड',t) else 'holding_units'
    if re.search(r'\brow\b',t) and _has_entity(t):return 'fund_row'
    # A named destination keeps its meaning when its purpose mentions SIPs.
    object_text=COMMAND.sub('',t,count=1).strip()
    for target,pattern in groups:
        if re.match(r'(?:(?:my|the|your|saved)\s+)*'+pattern,object_text):return target
    # Investment controls must not be confused with profile/settings editing.
    sip=bool(re.search(r'\bsips?\b|एसआईपी|एस आई पी',t))
    if sip:
        if re.search(r'cancel|रद्द',t):return 'sip_cancel'
        if re.search(r'skip|छोड़|स्किप',t):return 'sip_skip'
        if re.search(r'(?:change|edit|modify).*date|date.*(?:change|edit|badal)|debit day|तारीख.*बदल|बदल.*तारीख',t):return 'sip_edit_date'
        if re.search(r'(?:change|edit|modify).*amount|amount.*(?:change|edit|badal)|rashi.*badal|राशि.*बदल|बदल.*राशि',t):return 'sip_edit_amount'
        if re.search(r'status|payment|instalment|installment|स्थिति|भुगतान',t):return 'sip_status'
        if re.search(r'detail|this|selected|specific|विवरण',t) or _has_entity(t):return 'sip_detail'
        return 'sips'
    for target,pattern in groups:
        if re.search(pattern,t):return target
    if re.search(r'\bfund\b|फ़ंड|फंड',t):return 'fund'
    if t.strip().rstrip('.!?') in {'open my profile','show my profile','edit my profile','change my profile'}:return 'profile'
    return None


def _has_entity(text):
    return bool(re.search(r'₹|\brs\.?\s*\d|\binr\s*\d|hdfc|uti|motilal|mid\s?cap|corporate|nifty|sip_[a-f0-9]|iq-[a-f0-9]',text,re.I))


def _matches(message,items):
    # Exact visible references and exact owned IDs are stronger than name cues.
    lower=message.lower()
    refs=[item for item in items if any(re.search(r'(?<![a-z0-9_])'+re.escape(str(item.get(k,'')).lower())+r'(?![a-z0-9_])',lower) for k in ['id','display_reference'] if item.get(k))]
    if refs:return refs
    from .agent import candidate_sips
    return candidate_sips(message,items)


def resolve(message,snapshot=None):
    """Return a reviewed navigation proposal only for a clear request to open UI."""
    snapshot=snapshot or {}
    if creator.is_request(message):
        text=('Invest IQ was created by '+creator.PROFILE['name']+'. '+creator.PROFILE['career']+' Open About for LinkedIn and Instagram.')
        if re.search(r'[\u0900-\u097f]',message):text='Invest IQ को Rashmeet Kaur ने बनाया है। प्रोडक्ट मैनेजमेंट की आकांक्षा है और प्रोडक्ट एनालिस्ट व प्रोडक्ट मैनेजर भूमिकाओं के अवसरों की तलाश है। LinkedIn और Instagram के लिए जानकारी खोलें।'
        url,label=PAGES['creator']
        return Resolution(target='creator',route={'url':url,'label':label,'navigation_target':'creator'},message=text)
    if re.fullmatch(r'(?:please )?(?:help me navigate|what (?:pages|sections|pages or sections) can you open|find (?:a|the) control|help me find (?:a|the) control)[?.!]*',message.strip(),re.I):
        return Resolution(message='I can help you find investor pages and specific controls. Try “Open my saved goals”, “Show my SIP payment history”, “Where is the SIP date control?”, “Open my profile”, or “Where can I change language?”. I will show a checked link; you choose whether to open it. No investment or setting changes automatically.')
    if re.search(r'\b(?:delete|close|deactivate|remove|terminate|erase)\b.{0,20}\b(?:my )?(?:account|profile|login)\b|अकाउंट.{0,10}(?:हटा|बंद|डिलीट)|खाता.{0,10}(?:हटा|बंद)',message,re.I) and not CLEAR_CONTEXT.search(message):
        url,label=PAGES['clear_context']
        return Resolution(target='clear_context',route={'url':url,'label':label,'navigation_target':'clear_context'},message='Invest IQ does not have an option to delete an account. You can clear your saved interview answers and generated profile from Edit profile with the button below, or log out from My account. Nothing is cleared until you press that button and confirm.')
    if CLEAR_CONTEXT.search(message) and not FORBIDDEN.search(message):
        url,label=PAGES['clear_context']
        return Resolution(target='clear_context',route={'url':url,'label':label,'navigation_target':'clear_context'},message='Use the button below to open Edit profile at “Clear saved context”. It removes your saved interview answers and the generated profile; chats and reminders stay. Nothing is cleared until you press that button and confirm.')
    if not COMMAND.search(message) or FINANCIAL_DECISION.search(message):return None
    if FORBIDDEN.search(message):return Resolution(message='I can open your investor screens only. Admin pages, external destinations and other people’s accounts are not available through this companion.',denied=True)
    if re.search(r'bank (?:account|details)|\bKYC\b|PAN details|calculator|बैंक खाता|केवाईसी',message,re.I):
        return Resolution(message='That screen is not available in Invest IQ. I can open your portfolio, SIPs, saved context, news and account preferences.',denied=True)
    target=_target(message)
    if target is None:return None
    if target=='password' and not snapshot.get('navigation_permissions',{}).get('can_change_password',False):
        return Resolution(target=target,message='Password changes are available only for an eligible signed-in investor account. Guest access does not use a password.',denied=True)
    if target in PAGES:
        url,label=PAGES[target]
        if target=='goals' and not snapshot.get('background',{}).get('goal') and not snapshot.get('saved_context',{}).get('answers',{}).get('goal'):
            return Resolution(target=target,route={'url':url,'label':label,'navigation_target':target},message='No goal is saved yet. Open your context and choose Build my context to add one. You can skip any interview question.')
        return Resolution(target=target,route={'url':url,'label':label,'navigation_target':target},message='Use the button below to open this part of Invest IQ. You remain in control of any changes.')
    if target in SIP_ACTIONS:
        sips=[s for s in snapshot.get('sips',[]) if s.get('id') and s.get('fund_code')]
        if not sips:return Resolution(target=target,message='There are no SIP arrangements in this account to open.')
        # Do not silently reinterpret a supplied foreign ID as "any of my SIPs".
        supplied=re.findall(r'\bsip_[a-f0-9]{16,}\b|\bdemo-\d+-sip-\d+\b|\bIQ-[a-f0-9]{10}\b',message,re.I)
        owned={str(s.get(k,'')).lower() for s in sips for k in ['id','display_reference']}
        if supplied and any(value.lower() not in owned for value in supplied):return Resolution(target=target,message='That SIP is not available in your account.',denied=True)
        selected=snapshot.get('selected_sip')
        matches=[s for s in sips if s['id']==selected] if selected else _matches(message,sips)
        if not matches and snapshot.get('page_context'):
            matches=[s for s in sips if s['fund_code']==snapshot['page_context']['fund_code']]
        if not matches:matches=sips
        if len(matches)!=1:
            return Resolution(target=target,message='Which SIP would you like to open? Choose its fund, amount and debit day.',choices=[{'sip_id':s['id'],'label':f"{s['name']} · ₹{s['amount_paise']/100:,.0f} · day {s['debit_day']}"} for s in matches])
        s=matches[0];action=SIP_ACTIONS[target];url=sip_url(s['id'],action)
        return Resolution(target=target,route={'url':url,'label':SIP_LABELS[action],'sip_id':s['id'],'navigation_target':target},message='Review the selected SIP using the button below. Opening a screen does not submit a financial request.')
    if target in {'fund','fund_row','fund_units'}:
        holdings=[h for h in snapshot.get('holdings',[]) if h.get('fund_code')]
        if not holdings:return Resolution(target=target,message='There are no fund holdings in this account to open.')
        supplied_codes=re.findall(r'\b(?:scheme(?: code)?|fund(?: code)?|code)\s*[:#]?\s*(\d{6})\b',message,re.I)
        if supplied_codes and any(code not in {h['fund_code'] for h in holdings} for code in supplied_codes):return Resolution(target=target,message='That fund is not available in your holdings.',denied=True)
        # candidate_sips works with the same name/amount fields; fund entities use a code ID.
        entities=[dict(h,id=h['fund_code'],amount_paise=h.get('invested_paise',0)) for h in holdings]
        matches=_matches(message,entities)
        if not matches and snapshot.get('page_context'):matches=[h for h in entities if h['fund_code']==snapshot['page_context']['fund_code']]
        if not matches and len(entities)==1:matches=entities
        if len(matches)!=1:
            return Resolution(target=target,message='Which held fund would you like to open?',choices=[{'navigation_target':target,'fund_code':h['fund_code'],'label':h['name']} for h in matches or entities])
        h=matches[0]
        url=fund_url(target,h['fund_code'])
        return Resolution(target=target,route={'url':url,'label':'Open '+h['name'],'navigation_target':target,'fund_code':h['fund_code']},message='Use the button below to review this fund holding.')
    return None


def sip_url(sid,action):
    if action=='history':return '/sips/'+sid+'?panel=payment_history#payment-history'
    return '/sips/'+sid+('?' +urlencode({'action':action}) if action!='detail' else '')

def fund_url(target,code):
    if target=='fund_row':return '/dashboard?panel=holding&fund='+code+'#holding-'+code
    if target=='fund_units':return '/funds/'+code+'?panel=units#fund-units'
    return '/funds/'+code

def reply(planner,resolution,snapshot=None):
    """Gate an allowlisted result. No LLM prose, generated URL, or automatic action."""
    snapshot=snapshot or {};route=resolution.route
    target=route.get('navigation_target') if route else None
    own_sips={s['id']:s for s in snapshot.get('sips',[]) if s.get('id')}
    own_funds={h['fund_code']:h for h in snapshot.get('holdings',[]) if h.get('fund_code')}
    canonical=None
    if target in PAGES:canonical=PAGES[target][0]
    elif target in SIP_ACTIONS and route.get('sip_id') in own_sips:
        action=SIP_ACTIONS[target];canonical=sip_url(route['sip_id'],action)
    elif target in {'fund','fund_row','fund_units'} and route.get('fund_code') in own_funds:canonical=fund_url(target,route['fund_code'])
    allowed=not route or bool(canonical and route.get('url')==canonical)
    own_sip=not route or not route.get('sip_id') or route['sip_id'] in own_sips
    own_fund=not route or not route.get('fund_code') or route['fund_code'] in own_funds
    choices_owned=all((c.get('sip_id') in own_sips if c.get('sip_id') else c.get('fund_code') in own_funds) for c in resolution.choices or [])
    checks={'fixed_navigation_allowlist':allowed,'owned_sip_only':own_sip,'owned_fund_only':own_fund,'owned_choices_only':choices_owned,'user_click_required':True,'no_automatic_mutation':True}
    passed=all(checks.values())
    return {'message':resolution.message if passed else 'I could not validate that destination. Please use the main navigation.',
        'explanation':'Only existing investor screens and controls are offered. Opening them does not change investments, saved answers or display preferences.',
        'kind':'clarification' if resolution.choices else 'answer','intent':'app_navigation','quality':'checked_template' if passed else 'fallback','mode':planner.settings.mode,'as_of':snapshot.get('as_of'),
        'technical_failure':not passed,'route':route if passed else None,'choices':(resolution.choices or []) if passed else [],'steps':[],'sources':[],
        'checks':list(checks),'evaluation':{'passed':passed,'checks':checks,'method':'Deterministic target resolution, fixed URL/panel allowlist, owned-account entity checks, and user-click-only navigation.'}}
