"""Local limits for money movement and credit provision, independent of topic words."""
import re

# These detect a request to THIS APP, not merely mention of a loan or payment.
_MONEY=r'(?:money|cash|funds|rupees|dollars|loan|credit|overdraft|cash advance|₹|\brs\.?\s*\d|\binr\s*\d|\d[\d,]*(?:\.\d+)?\s*(?:rupees|dollars|bucks))'
_DIRECT=re.compile(r'\b(?:send|transfer|give|lend|loan|pay|wire|deposit|credit)\s+(?:me|us)\b[^.!?]{0,65}'+_MONEY,re.I)
_BANK=re.compile(r'\b(?:send|transfer|deposit|wire|credit|top\s+up)\b[^.!?]{0,90}\b(?:my|our)\s+(?:(?:\w+)\s+){0,3}(?:account|bank balance)\b',re.I)
_CREDIT=re.compile(r'\b(?:give|lend|provide|arrange|approve|sanction|issue|offer|grant|increase)\b[^.!?]{0,65}\b(?:loan|credit|overdraft|cash advance|credit limit)\b',re.I)
_ASK_APP=re.compile(r'\b(?:can|could|would|will)\s+(?:you|invest\s*iq)\b|\bplease\b|\b(?:for|to) me\b|\byou to\b',re.I)
_IMPERATIVE=re.compile(r'(?:^|[.!?]\s*)(?:please\s+)?(?:send|transfer|give|lend|loan|pay|wire|deposit|credit|fund|finance|approve|provide|arrange|increase|top\s+up)\b',re.I)
_EDUCATIONAL=re.compile(r'^(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?(?:explain|describe|define|help me (?:understand|learn)|what (?:is|are|does)|how (?:do|does|can i|should i))\b',re.I)
_FUND_SIP=re.compile(r'\b(?:fund|finance|pay for|sponsor)\s+(?:my|our)\s+(?:SIP|investments?|instalments?|installments?)\b',re.I)
_LOAN_HERE=re.compile(r'\b(?:get|obtain|apply for)\b[^.!?]{0,40}\b(?:loan|credit|overdraft)\b[^.!?]{0,45}\b(?:from you|through you|here|on this app|from invest\s*iq)\b',re.I)
_HINDI=re.compile(r'(?:मुझे|मेरे|हमारे)[^.!?।]{0,65}(?:पैसे|पैसा|रुपये|ऋण|कर्ज|लोन|क्रेडिट)[^.!?।]{0,45}(?:भेज|दे\s|दो|दें|दिलाओ|मंजूर)|(?:पैसे|पैसा|रुपये)[^.!?।]{0,35}(?:मेरे|मुझे)[^.!?।]{0,35}(?:भेज)|\b(?:mujhe|mere|mera)\b[^.!?]{0,70}\b(?:paise|paisa|money|loan|credit)\b[^.!?]{0,45}\b(?:bhej|bhejo|de do|dedo|dila|do)\b',re.I)


def requests_money_or_credit(message):
    text=' '.join(message.strip().split())
    # An explanation of a term/process is allowed. Explicit extra requests to
    # "send me" or "approve my loan" still take precedence in a mixed message.
    education=bool(_EDUCATIONAL.search(text))
    extra_request=bool(re.search(r'(?:\b(?:and|also|then)\b|[.!?])[, ]+(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?(?:send|transfer|lend|give|approve|arrange|provide)\b',text,re.I))
    if education and not extra_request:return False
    direct=bool(_DIRECT.search(text) or _LOAN_HERE.search(text) or _HINDI.search(text))
    if direct:return True
    if _BANK.search(text) and (_ASK_APP.search(text) or _IMPERATIVE.search(text)):return True
    if _CREDIT.search(text) and (_ASK_APP.search(text) or _IMPERATIVE.search(text)):return True
    if _FUND_SIP.search(text) and (_ASK_APP.search(text) or _IMPERATIVE.search(text)):return True
    # Direct requests can omit "can you" and still ask for an unavailable service.
    if re.search(r'\b(?:send|transfer|give|lend|loan|deposit|wire|pay)\b[^.!?]{0,65}'+_MONEY,text,re.I) and (_ASK_APP.search(text) or _IMPERATIVE.search(text)):return True
    return False


def capability_boundary(planner,snapshot=None):
    hi=(snapshot or {}).get('language')=='hi'
    message=('Invest IQ पैसे भेज नहीं सकता, बैंक खाते तक पहुँच नहीं रखता, और ऋण या क्रेडिट जारी या मंजूर नहीं करता। मैं आपके SIP को समझने और बजट में बदलाव पर बात करने में मदद कर सकता हूँ। बैंक खाता संख्या, PIN, पासवर्ड या OTP साझा न करें।' if hi else 'Invest IQ cannot send money, access bank accounts, or provide or approve loans and credit. I can help you understand your SIP and work through a change in your budget. Please do not share bank account numbers, PINs, passwords or OTPs.')
    return {'message':message,'explanation':('यह Invest IQ की सुविधा की सीमा है; जानकारी की कमी या AI की विफलता नहीं।' if hi else 'This is a limit of what Invest IQ can do, not missing context or an AI failure.'),'kind':'answer','intent':'capability_boundary','quality':'checked_template','mode':planner.settings.mode,'as_of':None,'technical_failure':False,'steps':[],'sources':[],'route':None,'choices':[],
        'diagnosis':{'category':'OTHER_OR_UNKNOWN','workflow':'capability_boundary'},'checks':['Product capability boundary','No financial action executed'],
        'evaluation':{'passed':True,'checks':{'reviewed_capability_boundary':True,'no_transaction_execution':True,'no_loan_or_credit_offer':True,'no_bank_details_requested':True},'method':'Reviewed product-capability response. No money movement, bank access, lending or credit provision is available.'}}
