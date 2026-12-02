/* Presentation only: keep full checked messages and provenance available. */
(() => {
  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  };
  function icon(kind) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', 'ui-icon');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', kind === 'route' ? 'M5 12h14m-6-6 6 6-6 6' : 'M12 8v8m0-12a8 8 0 1 0 0 16 8 8 0 0 0 0-16');
    svg.append(path);
    return svg;
  }
  function renderInto(reply, node, {onChoice, onRoute}) {
    node.replaceChildren();
    const paragraphs = reply.message.split(/\n\s*\n/);
    node.append(element('p', 'reply-lead', paragraphs.shift()));
    if (reply.quality === 'reviewed_ai' || ['portfolio_summary','profile_summary'].includes(reply.intent)) for (const paragraph of paragraphs) node.append(element('p', '', paragraph));
    const sources = reply.sources || [];
    if (reply.route) {
      const route = element('a', 'reply-route', reply.route.label);
      route.prepend(icon('route'));
      if(window.InvestIQActions)window.InvestIQActions.bindLink(route,reply.route,{kind:'overlay',before:onRoute});
      else{route.href=reply.route.url;route.addEventListener('click',()=>onRoute(reply.route.sip_id));}
      node.append(route);
    }
    for (const choice of reply.choices || []) {
      const button = element('button', 'reply-choice', choice.label);
      button.type = 'button';
      button.prepend(icon('route'));
      if(!window.InvestIQActions?.bindChoice(button,choice,{kind:'overlay',before:onRoute}))button.addEventListener('click',()=>onChoice(choice));
      node.append(button);
    }
    if (reply.explanation) node.append(element('p','reply-rationale',reply.explanation));
    if (reply.steps?.length) {
      const list=element('ol','reply-steps');
      for (const step of reply.steps) list.append(element('li','',step));
      node.append(list);
    }
    const row = element('div', 'reply-footer');
    const labels = {checked_template:'Checked', clarification:'Needs detail', fallback:'Not verified', reviewed_ai:'AI checks passed'};
    const quality = ['checked_template','clarification','fallback','reviewed_ai'].includes(reply.quality) ? reply.quality : 'fallback';
    row.append(element('span', `reply-quality quality-${quality}`, reply.intent==='app_navigation'?'Navigation checks passed':labels[quality]));
    const details = element('details', 'reply-details');
    const summary = element('summary', '', sources.length ? `Sources (${sources.length})` : 'Details');
    summary.prepend(icon('info'));
    details.append(summary);
    const content = element('div', 'reply-detail-content');
    if (reply.quality !== 'reviewed_ai' && !['portfolio_summary','profile_summary'].includes(reply.intent)) for (const paragraph of paragraphs) content.append(element('p', '', paragraph));
    if (reply.as_of && reply.as_of !== 'Not available') content.append(element('p', 'data-note', `Data as of ${window.InvestIQDate?window.InvestIQDate.format(reply.as_of):reply.as_of}`));
    if(reply.intent==='app_navigation'&&reply.evaluation?.method)content.append(element('p','data-note',reply.evaluation.method));
    else if (quality === 'checked_template') content.append(element('p', 'data-note', 'Template or route checks passed. This is not a measure of answer accuracy.'));
    for (const source of sources) {
      const link = element('a', '', source.title);
      link.href = source.url; link.target = '_blank'; link.rel = 'noopener noreferrer';
      content.append(link, element('small', '', `Checked ${source.checked_on}`));
    }
    details.append(content);
    row.append(details);
    node.append(row);
  }
  function turnLabel(turn, previous) {
    // A clarification selection is a SIP label, rather than a repeated question.
    if (previous?.user_text === turn.user_text) {
      const choice = previous.reply.choices?.find(item => item.sip_id === turn.reply.route?.sip_id);
      if (choice) return choice.label;
    }
    return turn.user_text;
  }
  window.SIPChatView = {renderInto, turnLabel};
})();
