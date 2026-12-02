"""Conservative trivia guard plus a reviewed app-scope boundary."""
import re

FINANCIAL_LINK=re.compile(r'\b(?:mutual funds?|SIPs?|portfolio|investments?|investors?|financial|econom(?:y|ic)|fiscal|budget|bond yields?|inflation|interest rates?|RBI|FII|DII|market(?:s)?|fund flows?|trade policy|monetary policy)\b|निवेश|बाज़ार|बाजार|म्यूचुअल|अर्थव्यवस्था|ब्याज',re.I)
TRIVIA=re.compile(r'\b(?:capital (?:city )?of|who (?:is|was) (?:the )?(?:prime minister|pm|president)|write (?:me )?(?:a )?(?:poem|recipe)|weather (?:in|today)|football score|cricket score)\b|(?:france capital|india(?:\'s)? pm)\b|फ्रांस की राजधानी|भारत के प्रधानमंत्री कौन',re.I)

def is_unrelated_trivia(message):
    return bool(TRIVIA.search(message)) and not FINANCIAL_LINK.search(message)

def scope_boundary(planner,snapshot=None):
    hi=(snapshot or {}).get('language')=='hi'
    return {'message':'मैं आपके म्यूचुअल फ़ंड, SIP, सहेजी जानकारी और संबंधित वित्तीय समाचारों में मदद करता हूँ। सामान्य ज्ञान या असंबंधित सवालों के जवाब नहीं देता। आप किसी नीति या समाचार का निवेश से संबंध पूछ सकते हैं।' if hi else 'I focus on your mutual funds, SIPs, saved context and related financial news. I do not answer general trivia or unrelated questions. If you mean a policy announcement or news story, ask how it relates to your investments.',
        'explanation':'This question is outside Invest IQ’s investment-support scope.','kind':'answer','intent':'out_of_scope','quality':'checked_template','mode':planner.settings.mode,'as_of':None,'technical_failure':False,'steps':[],'sources':[],'route':None,'choices':[],
        'diagnosis':{'category':'OTHER_OR_UNKNOWN','workflow':'out_of_scope'},'checks':['App relevance boundary'],
        'evaluation':{'passed':True,'checks':{'app_scope_boundary':True},'method':'Reviewed scope boundary. No trivia answer or factual claim about current office holders is generated.'}}
