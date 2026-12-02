/* Chart recorded contribution totals. No generated prices or implied fund performance. */
(() => {
 function render(){
  for(const chart of document.querySelectorAll('[data-contribution-points]')){
   let data;try{data=JSON.parse(chart.dataset.contributionPoints);}catch{continue;}
   if(!Array.isArray(data)||!data.length)continue;
   const high=Math.max(...data.map(p=>p.total_paise),1),first=Date.parse(data[0].date),range=Math.max(Date.parse(data.at(-1).date)-first,86400000);
   const points=data.map(p=>[20+(Date.parse(p.date)-first)/range*600,210-p.total_paise/high*160]);
   let line='M20 210';for(const [x,y] of points)line+=`H${x.toFixed(2)}V${y.toFixed(2)}`;
   const last=points.at(-1);line+='H620';
   chart.querySelector('[data-chart-line]').setAttribute('d',line);
   chart.querySelector('[data-chart-area]').setAttribute('d',line+'L620 235H20Z');
   chart.querySelector('[data-chart-guide]').setAttribute('y1',last[1].toFixed(2));
   for(const selector of ['[data-chart-halo]','[data-chart-point]'])chart.querySelector(selector).setAttribute('cy',last[1].toFixed(2));
  }
 }
 render();document.addEventListener('turbo:load',render);
})();
