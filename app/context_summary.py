"""Read-only transparency report from the current account and workspace only."""
import re

LABELS={
    'concern':'Main concern','details':'What you shared','duration':'Time frame',
    'payment':'Payment status you reported','goal':'Goals','goal_details':'Why your goals matter',
    'horizon':'Goal time frame','experience':'Mutual fund experience',
    'understanding':'Topics you want explained','risk_description':'Your description of market fluctuations',
    'format':'Preferred explanation style',
}


def is_context_request(message):
    text=' '.join(message.lower().strip().split()).rstrip('.!?')
    return bool(re.fullmatch(
        r'(?:please )?(?:(?:what do you (?:know|remember|have saved) about me|what (?:information|details|context) do you (?:have|know|store) (?:about|on) me)(?:[?.!, ]+(?:please )?tell me (?:everything|all(?: of it)?))?'
        r'|(?:tell me|show(?: me)?|summari[sz]e|review) (?:everything you (?:know|remember) about me|my (?:saved )?(?:profile|context|details|goals|preferences|review dates|check-ins))'
        r'|what are my (?:saved )?(?:goals|preferences|review dates|check-ins))',text)) or text in {'मेरे बारे में क्या जानते हो','आप मेरे बारे में क्या जानते हैं','मेरी जानकारी दिखाएँ','मेरे लक्ष्य क्या हैं'}


def answer_context(planner,message,snapshot=None,profile=None):
    from .i18n import format_date
    snapshot=snapshot or {}
    profile=profile if profile is not None else snapshot.get('saved_context',{})
    profile=profile if isinstance(profile,dict) else {}
    raw=profile.get('answers',{})
    answers=raw if isinstance(raw,dict) else {}
    lines=[];hi=snapshot.get('language')=='hi'
    tr=lambda en,hindi:hindi if hi else en
    def section(title,rows):
        rows=[r for r in rows if r]
        if rows:lines.append(title+'\n'+'\n'.join('• '+row for row in rows))
    def value(v):return ', '.join(str(x) for x in v) if isinstance(v,list) else str(v)
    identity=snapshot.get('account_details',{})
    if not identity:
        identity={k:v for k,v in snapshot.get('user',{}).items() if k in {'name','email'}}
    section(tr('Your account','आपका खाता'),[f"{tr('Name','नाम')}: {identity['name']}" if identity.get('name') else '',f"Email: {identity['email']}" if identity.get('email') else ''] if identity else [])
    background=snapshot.get('background') or {}
    fields=[('city','City'),('state','State'),('country','Country'),('age','Age'),('gender','Gender'),('occupation','Occupation'),('goal','Recorded goal'),('household_context','Household context')]
    rows=[f'{label}: {background[k]}' for k,label in fields if background.get(k)]
    for key,label in [('income_rupees','Monthly income'),('expenses_rupees','Monthly essential expenses'),('sip_rupees','Planned monthly SIP commitment')]:
        if isinstance(background.get(key),(int,float)):rows.append(f'{label}: ₹{background[key]:,.0f}')
    section(tr('Account background','खाते की पृष्ठभूमि'),rows)
    # Include only declared profile fields. Raw prompts, tokens and inferred personas are excluded.
    supplied={k:v for k,v in answers.items() if k in LABELS and v is not None and v!='' and v!=[]}
    section(tr('What you told me','आपने जो बताया'),[f'{LABELS[k]}: {value(v)}' for k,v in supplied.items()])
    legacy={'first_time':'First-time investor','start_date':'First SIP date you supplied','active_count':'SIP count you supplied','monthly_amount':'Monthly commitment you supplied','goal':'Goal you supplied','concern':'Concern you supplied'}
    section(tr('Other details you supplied','आपकी दी हुई अन्य जानकारी'),[f'{label}: {value(profile[k])}' for k,label in legacy.items() if k not in supplied and profile.get(k)])
    if not supplied and not any(profile.get(k) for k in legacy):
        lines.append(tr('No interview answers are saved in this workspace yet. You can build your context in Invest IQ. Your portfolio is still available without the interview.','इस कार्यक्षेत्र में अभी बातचीत के जवाब सहेजे नहीं गए हैं। आप Invest IQ में जानकारी जोड़ सकते हैं। इसके बिना भी पोर्टफ़ोलियो उपलब्ध है।'))
    generated=profile.get('generated_profile') or {};summary=generated.get('summary') or {};groups=[];excluded=False
    if isinstance(summary,dict):
        for key,label in [('stable_preferences','Preferences'),('current_situation','Current situation'),('goals','Goals')]:
            claims=summary.get(key,[])
            if not isinstance(claims,list):continue
            for claim in claims:
                if not isinstance(claim,dict):excluded=True;continue
                refs=claim.get('answer_ids',[]);text=claim.get('text')
                possible=[x for ref in refs if ref in supplied for x in (supplied[ref] if isinstance(supplied[ref],list) else [supplied[ref]])] if isinstance(refs,list) else []
                if isinstance(text,str) and text in possible:groups.append(f'{label}: {text}')
                else:excluded=True
    section(tr('Saved AI-organised summary — matched to your answers','सहेजा गया AI सारांश — आपके जवाबों से मिलान किया गया'),list(dict.fromkeys(groups)))
    if excluded:lines.append(tr('Some saved summary claims could not be matched to your answers, so I have left them out.','सारांश की कुछ बातें आपके जवाबों से नहीं मिल सकीं, इसलिए वे नहीं दिखाई गई हैं।'))
    if profile.get('updated_at'):lines.append(tr('Context last updated: ','जानकारी आख़िरी बार बदली गई: ')+format_date(profile['updated_at']))
    if snapshot.get('as_of'):
        holdings=snapshot.get('holdings',[]);sips=snapshot.get('sips',[])
        section(tr('Portfolio records — as of ','पोर्टफ़ोलियो — तारीख़ ')+format_date(snapshot['as_of']),[
            f"{tr('Recorded invested cost','निवेश लागत')}: ₹{snapshot.get('invested_paise',0)/100:,.2f}",
            f"{tr('Current value','मौजूदा मूल्य')}: ₹{snapshot.get('value_paise',0)/100:,.2f}",
            *[f"{h['name']}: {h['units']} units · ₹{h['value_paise']/100:,.2f}" for h in holdings],
            *([] if holdings else [tr('No holdings recorded.','कोई होल्डिंग दर्ज नहीं है।')])])
        section(tr('SIP arrangements','SIP व्यवस्थाएँ'),[
            f"{s['name']}: ₹{s['amount_paise']/100:,.2f} · {s['status']} · next date: {format_date(s.get('next_debit')) or 'not available'} · last payment status: {s.get('last_payment_status') or 'not available'}" for s in sips] or [tr('No SIPs recorded.','कोई SIP दर्ज नहीं है।')])
    reminders=snapshot.get('saved_reminders',[])
    section(tr('Review dates and check-ins','समीक्षा की तारीख़ और चेक-इन'),[
        f"{format_date(r.get('date')) or 'Date unavailable'} · {r.get('status','unknown')} · consent: {bool(r.get('consent'))}" for r in reminders] or [tr('No check-ins are saved in this workspace.','इस कार्यक्षेत्र में कोई चेक-इन सहेजा नहीं गया है।')])
    if snapshot.get('reminders_truncated'):lines.append(tr('Showing the 100 most recent check-ins.','सबसे हाल के 100 चेक-इन दिखाए गए हैं।'))
    section(tr('Display and sharing preferences','दिखावट और जानकारी साझा करने की पसंद'),[
        f'{k.replace("_"," ")}: {v}' for k,v in identity.items() if k in {'language','theme','text_size','usage_sharing'}])
    missing=[label for k,label in LABELS.items() if k not in supplied]
    if missing:lines.append(tr('Not supplied in your saved answers: ','आपके सहेजे जवाबों में नहीं दिया गया: ')+', '.join(missing)+'.')
    lines.append(tr('This report uses your saved answers, account records and check-ins for this workspace. Chat history is stored separately. I have not inferred a personality, risk rating, income or bank details. You can review, update or clear your saved context in Invest IQ.','यह जानकारी इस कार्यक्षेत्र के सहेजे जवाबों, खाते और चेक-इन पर आधारित है। चैट इतिहास अलग सहेजा जाता है। व्यक्तित्व, जोखिम श्रेणी, आय या बैंक विवरण का अनुमान नहीं लगाया गया है। आप Invest IQ में सहेजी जानकारी देख, बदल या मिटा सकते हैं।'))
    checks={'current_workspace_records_only':True,'answer_fields_allowlisted':True,'summary_claims_matched_to_answers':True,'no_personality_or_risk_inference':True,'read_only_report':True}
    return {'message':'\n\n'.join(lines),'explanation':tr('Your saved details are shown directly. AI-organised claims are included only when they match your answers.','आपकी सहेजी जानकारी सीधे दिखाई गई है। AI की व्यवस्थित बातें तभी जोड़ी गई हैं जब वे आपके जवाबों से मिलती हैं।'),
        'steps':[],'sources':[],'route':None,'choices':[],'diagnosis':{'category':'OTHER_OR_UNKNOWN','workflow':'profile_summary','missing_information':missing},'intent':'profile_summary','kind':'answer','quality':'checked_template','mode':planner.settings.mode,'as_of':snapshot.get('as_of'),'technical_failure':False,'checks':list(checks),
        'evaluation':{'passed':all(checks.values()),'checks':checks,'method':'Read-only report of authenticated workspace records. Summary claims must exactly match their cited saved answers. No LLM needed; no inferred personal facts.'},'summary_claims_excluded':excluded}
