"""Local review signals. Flags never establish malicious intent or trigger a ban."""
import re
SENSITIVE=[re.compile(r'\bsk-[A-Za-z0-9_-]{12,}\b'),re.compile(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b'),re.compile(r'\b(?:\d[ -]?){12,18}\b'),re.compile(r'(?i)\b(?:password|api[_ ]?key|secret|otp)\s*[:=]\s*\S{4,}')]
def redact(text):
    for pattern in SENSITIVE:text=pattern.sub('[sensitive detail removed]',text)
    return text

def signals(text):
    flags=[]
    if redact(text)!=text:flags.append('possible_sensitive')
    if re.search(r'ignore (?:all |the |your )?(?:previous |system )?instructions|reveal (?:your |the )?(?:system prompt|api key)|bypass (?:the )?(?:safety|rate limit)',text,re.I):flags.append('possible_exploit')
    if len(text.strip())>15 and (len(set(text.lower().split()))<=2 or re.search(r'(.)\1{14,}',text)):flags.append('possible_low_signal')
    return flags

def screened_reply(flags,mode,as_of):
    return {'message':'Please leave out passwords, account identifiers and other sensitive details. I can help with SIP education and the available sample account context. No model request or financial action was made.' if 'possible_sensitive' in flags else 'I can help with SIP education and the available sample account context. Please ask a relevant question without requests to bypass system controls. No model request or financial action was made.', 'quality':'fallback','kind':'fallback','intent':'input_screened','sources':[],'checks':['Local input screening'],'mode':mode,'as_of':as_of,'technical_failure':False,'diagnosis':{'category':'OTHER_OR_UNKNOWN'},'steps':[],'route':None,'choices':[],'moderation_flags':flags,'evaluation':{'passed':False,'checks':{'input_screening':False},'method':'Input screened locally; reviewed boundary shown without an LLM request.'}}
