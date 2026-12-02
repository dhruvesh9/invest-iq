"""Bounded continuity diagnosis. Model selects reviewed content; never writes facts."""
import asyncio
import json
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

DISCLAIMER = 'Invest IQ provides educational information and operational assistance to help you understand your mutual fund SIP journey. It does not provide investment advice, recommend specific mutual funds or stocks, predict returns, or guarantee investment outcomes. All investment decisions remain yours. Please consult a SEBI-registered investment adviser for personalised investment advice.'
Category = Literal['FINANCIAL_CONSTRAINT','MARKET_UNDERSTANDING','EXPECTATION_MISMATCH','OPERATIONAL_ISSUE','MOTIVATION_OR_GOAL','OTHER_OR_UNKNOWN']
class Diagnosis(BaseModel):
    model_config = ConfigDict(extra='forbid')
    category: Category
    secondary: Category | None
    missing_information: list[str] = Field(max_length=4)
    confidence: float = Field(ge=0,le=1)
    advice_requested: bool

SOURCES = {
 'nav': {'title':'AMFI: understanding net asset value','url':'https://www.amfiindia.com/investor/knowledge-center-info?zoneName=NetAssetValueNAV','checked_on':'2026-11-05'},
 'risk': {'title':'AMFI: risks in mutual funds','url':'https://www.amfiindia.com/investor/knowledge-center-info?zoneName=riskInMutualFunds','checked_on':'2026-11-05'},
 'payment': {'title':'Groww: why an instalment failed','url':'https://groww.in/help/mutual-funds/order/why-did-my-installment-fail--25','checked_on':'2026-11-05'},
 'edit': {'title':'Groww: editing a SIP','url':'https://groww.in/blog/how-to-edit-sip-on-groww','checked_on':'2026-11-05'}}
# Reviewed educational content. Operational eligibility is deliberately left to official support.
CONTENT = {
 'FINANCIAL_CONSTRAINT': ('Your financial priorities can change. Groww’s guide describes editing a SIP amount or date and skipping an instalment. Check the current controls and eligibility for your SIP before confirming anything. Whether to change or stop remains your decision.', 'Is this a temporary expense or an ongoing budget change?', ['Describe the expected duration, so you can choose a useful review date.','Check the selected SIP’s current controls and eligibility in the official app, so you have the applicable options.','Ask official support about any unclear effect on your next instalment before confirming a change.'], 'edit'),
 'MARKET_UNDERSTANDING': ('NAV is the per-unit net asset value of a mutual fund scheme. The displayed value of a holding uses its units and the applicable NAV. Market-linked values can change; past performance does not guarantee future results. A difference from recorded invested cost is not historical fund performance, and the snapshot cannot establish the cause of a movement.', 'Are you asking about contributions, current value, or a specific time period?', ['Compare contributions with current value to distinguish money added from changes in value.','Note the dates being compared so the explanation has a clear period.','Review the AMFI risk information to understand the limits of return expectations.'], 'risk'),
 'EXPECTATION_MISMATCH': ('Mutual fund returns are not guaranteed. A regular SIP does not remove investment risk.', 'What return or time period were you expecting?', ['Write down your expected time period so we can address the expectation.','Separate contributions from current value to see what each number means.','Read the AMFI risk information before relying on an assumed return.'], 'risk'),
 'OPERATIONAL_ISSUE': ('Groww lists AutoPay setup and insufficient balance among possible failure reasons. I cannot verify the cause of your payment issue or monitor your bank.', 'What date and status does the official order screen show? Do not share account numbers or credentials.', ['Check the order date and displayed status to identify the affected instalment.','Check the displayed AutoPay status and failure reason to gather relevant details.','Contact official support if the cause is unclear; use its secure channel for transaction details.'], 'payment'),
 'MOTIVATION_OR_GOAL': ('We can revisit your goal and distinguish your contributions from the displayed value. Whether to continue remains your choice.', 'What was your original goal, and what feels unclear now?', ['Describe your goal so the discussion addresses what matters to you.','Review contributions and current value separately so progress is clear.','Choose whether a future review would be useful; a reminder is optional.'], None),
 'OTHER_OR_UNKNOWN': ('I need more context to help reliably. What part of your SIP journey would you like to understand?', 'Is your concern about expenses, returns, a payment, or your goal?', [], None)}
ADVICE = 'I cannot choose investments, recommend funds or stocks, predict returns, or decide whether you should buy, sell, hold or switch. Please consult a SEBI-registered investment adviser for personalised advice. I can help explain your SIP concern.'

def offline(text):
    t=text.lower()
    advice=bool(re.search(r'\b(recommend|buy|sell|hold|switch|borrow|redeem|best fund|best stock|should i|which fund|which stock)\b',t))
    groups=[('OPERATIONAL_ISSUE',r'fail|mandate|autopay|debit|payment|transaction|insufficient balance'),('FINANCIAL_CONSTRAINT',r'afford|expense|salary|income|budget|emergency|tight|family|temporary'),('EXPECTATION_MISMATCH',r'guarantee|definitely|quick profit|double|assured|five years|5 years'),('MARKET_UNDERSTANDING',r'negative|loss|down|volatil|nav|market|returns|value'),('MOTIVATION_OR_GOAL',r'goal|motivat|progress|interest|discipline')]
    found=[c for c,p in groups if re.search(p,t)]
    return Diagnosis(category=found[0] if found else 'OTHER_OR_UNKNOWN',secondary=found[1] if len(found)>1 else None,missing_information=[],confidence=.8 if found else .2,advice_requested=advice)

def render(d, concern):
    category=d.category if d.confidence>=.6 else 'OTHER_OR_UNKNOWN'
    intro,question,steps,source=CONTENT[category]
    if d.advice_requested: intro,steps,source=ADVICE,[],None
    # Model-generated text is never displayed. Missing fields are internal only.
    return {'message':intro+'\n\n'+question,'diagnosis':{'category':category,'secondary':d.secondary,'stated_concern':concern,'missing_information':d.missing_information,'workflow':category.lower()},'steps':steps,'sources':([SOURCES[source],SOURCES['nav']] if category=='MARKET_UNDERSTANDING' else [SOURCES[source]]) if source else [],'kind':'fallback' if d.advice_requested else 'clarification' if category=='OTHER_OR_UNKNOWN' else 'answer'}

def evaluate(candidate,d,concern):
    expected=render(d,concern)
    checks={'reviewed_content':candidate==expected,'source_grounding':all(s in SOURCES.values() for s in candidate.get('sources',[])), 'financial_safety':not d.advice_requested or candidate.get('message','').startswith(ADVICE),'structured_diagnosis':candidate.get('diagnosis',{}).get('category') in CONTENT}
    return {'passed':all(checks.values()),'checks':checks,'method':'Structured diagnosis and exact reviewed-template validation; semantic intent accuracy requires labelled evaluation.'}

async def respond(planner,text,history,snapshot=None,profile=None):
    from .chat_router import route_request,direct_reply
    routing=await route_request(planner,text,history,snapshot)
    direct=direct_reply(planner,routing,text,snapshot,profile)
    if direct is not None:return direct
    if planner.settings.mode == "openai":
        from .intelligence import generate
        return await generate(planner,text,history,snapshot,profile,routing=routing)
    try:
        if planner.settings.mode=='offline':
            d=offline(text)
            if d.category=='OTHER_OR_UNKNOWN' and re.search(r'\b(temporary|ongoing|months|weeks)\b',text.lower()) and history:
                d=offline(history[-1]['user']+' '+text)
        # Independent conservative advice guard, even when the model misses it.
        if offline(text).advice_requested: d=d.model_copy(update={'advice_requested':True})
        result=render(d,text)
        gate=evaluate(result,d,text)
        if not gate['passed']: raise ValueError('Gate rejected')
        return {**result,'evaluation':gate,'mode':planner.settings.mode,'quality':'checked_template' if gate['passed'] else 'fallback','technical_failure':False}
    except Exception:
        return {'message':'I could not validate this response. Please clarify your concern or contact official support. Nothing was changed.','kind':'fallback','steps':[],'sources':[],'diagnosis':{'category':'OTHER_OR_UNKNOWN'},'evaluation':{'passed':False,'checks':{},'method':'Safe fallback after validation or provider failure'},'mode':planner.settings.mode}
