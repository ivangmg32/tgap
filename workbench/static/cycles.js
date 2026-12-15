/* Cyclic research outputs always use the selected experiment's measured data. */
function cycleCoverage(report,panel){
 const span=panel.time_range,observed=report.observation_range;
 if(!span||!observed||span[1]<=span[0])return null;
 return Math.max(0,Math.min(span[1],observed[1])-Math.max(span[0],observed[0]))/(span[1]-span[0]);
}
function cycleBars(title, rows,scale='linear') {
  const mapped=value=>scale==='log'?Math.log10(1+Math.abs(value)):Math.abs(value);
  const max=Math.max(...rows.map(r=>mapped(r.value)),1e-12), h=65+rows.length*32;
  let body='';rows.forEach((r,i)=>{const y=20+i*32;body+=`<text x="12" y="${y+15}" font-size="13">${esc(r.label)}</text><rect x="285" y="${y}" width="${mapped(r.value)/max*300}" height="20" fill="#31958b"/><text x="595" y="${y+15}" font-size="13">${number(r.value)}</text>`;});
  return svgFrame(title+(scale==='log'?' · log10(1 + value)':''),body,760,h);
}
function renderCycleResearch(result=state.result,host=$('result-body'),options={}){
 const previous=state.result;state.result=result;
 try {
 const r=result,a=r.cycle_analysis;
 if(!a){host.innerHTML='<p>Select the transaction dataset, directed graph mode or a cycle concept, then run an experiment.</p>';return;}
 const financial=a.financial_events_available ?? (r.spec.dataset==='ethereum_bytom');
 const report=Object.entries(a.reports), cards=[],scaled=[];
 const moneyCard=(id,title,description,rows,caption)=>{
   const positive=rows.map(r=>Math.abs(r.value)).filter(v=>v>0);
   const scale=positive.length&&Math.max(...positive)/Math.min(...positive)>1000?'log':'linear';
   scaled.push({id,title,rows});
   return figureCard(id,title,description,cycleBars(title,rows,scale),caption+' Bar labels keep raw values; logarithmic scale changes only the display.').replace('<div class="figure-downloads">',`<div class="figure-downloads"><label>Scale <select data-cycle-scale="${id}"><option value="linear" ${scale==='linear'?'selected':''}>Linear</option><option value="log" ${scale==='log'?'selected':''}>Logarithmic</option></select></label>`);
 };
 cards.push(figureCard('cycle-counts','Cycle concepts','Each concept uses its own observation scope.',cycleBars('Normalized cyclicity',report.map(([label,d])=>({label:label+(d.truncated?' (partial)':''),value:d.value}))),(a.method_version===3?'Count / (nodes + temporal interactions). ':'Count / (nodes + unique edges). ')+'Search-truncated counts are lower bounds; window-limit truncation yields a partial-window mean. Excluded runs cannot support conclusions.'));
 for(const field of ['cycles','transactions','amount','reciprocity','components']){
  if(!financial&&['transactions','amount'].includes(field))continue;
  const values=a.timeline.filter(t=>t[field]!=null);
  if(values.length){const rows=values.map(t=>({label:r.trajectory[t.index]?.label?.slice(0,10)||`Window ${t.index+1}`,value:t[field]}));
   cards.push(field==='amount'?moneyCard('cycle-'+field,'Transaction volume by observation window','Sum of supplied raw transfer amounts.',rows,'Raw supplied units; ETH conversion is unverified.'):
    figureCard('cycle-'+field,`Window ${field}`,'Measured across the original observation windows.',cycleBars(field,rows),field==='components'?(a.directed?'Strongly connected components':'Connected components'):'Full numerical data available in JSON and CSV.'));}
 }
 const sliding=a.reports['Window Cycles'];cards.push(figureCard('cycle-sliding','Sliding-window cyclicity',`Window ${sliding.window_seconds/86400} days · stride ${sliding.stride_seconds/86400} days`,cycleBars('Sliding-window normalized cycles',sliding.panels.map((p,i)=>({label:(p.time_range?new Date(p.time_range[0]*1000).toISOString().slice(0,10):`Window ${i+1}`)+(cycleCoverage(sliding,p)!==null&&cycleCoverage(sliding,p)<.999?' *':''),value:p.normalized}))),`Basis: ${sliding.window_basis||'event_time'}. Up to ${sliding.window_limit} windows; truncated: ${sliding.truncated}. Windows keep the original observation interval. * indicates a shortened observation period at the data boundary; lower end values can reflect incomplete coverage.`));
 if(a.directed){for(const key of ['in_degree','out_degree',...(financial?['incoming_amount','outgoing_amount']:[])]){
  const top=[...a.accounts].sort((x,y)=>Number(y[key])-Number(x[key])).slice(0,12),rows=top.map(n=>({label:`Account ${n.node}`,value:Number(n[key])}));
  const title=`Account ${key.replaceAll('_',' ')}`;
  cards.push(key.includes('amount')?moneyCard('cycle-account-'+key,title,'Top 12 accounts by observed flow.',rows,'Display uses floating point; the account table and CSV retain exact integer strings. This is not a fraud ranking.'):
   figureCard('cycle-account-'+key,title,'Top 12 accounts by structural degree.',cycleBars(title,rows),'Aggregate graph degrees, not model attribution.'));
 }}
 const after=a.effects.filter(e=>e.cycle_metrics['Window Cycles']?.after_panels);
 if(after.length)cards.push(figureCard('cycle-before-after','Sliding-window cycles before and after the intervention','The same observation intervals are used for every line.',cycleComparisonFigure(sliding,after),'Normalized cycles per window. Excluded interventions remain labelled as diagnostic; this is structural change, not model attribution.'));
 const witness=a.reports['Sequential Cycles'].panels.flatMap(p=>p.witnesses)[0];
 if(witness)cards.push(figureCard('cycle-witness','Time-respecting cycle example','One observed witness; event order follows the arrows.',cycleWitnessFigure(witness,a.directed),'This is an observed structural cycle with strictly increasing timestamps. Equal circulating amounts or manipulation are not established.'));
 const lengths=report[0][1].panels[0].lengths;
 cards.push(figureCard('cycle-lengths','Cycle length distribution','Aggregated graph; unique simple cycles.',cycleBars('Projection cycle lengths',Object.entries(lengths).map(([k,value])=>({label:`Length ${k}`,value}))),`Search length limit: ${report[0][1].max_length}. Reciprocal pairs count only in directed mode.`));
 cards.push(figureCard('cycle-edits','Intervention size','Measured edits across every snapshot.',cycleBars('Edge-edit ratio',a.effects.map(e=>({label:e.concept+' · '+e.direction,value:e.edge_edit_ratio}))),'Insertions + deletions / original edge count. This is edit cost, not Gummadi sparsity.'));
 if(financial&&a.effects.some(e=>e.event_edit_ratio!==undefined))cards.push(figureCard('cycle-event-edits','Temporal interaction edit cost','Counts inserted and deleted event instances, including changes within retained pairs.',cycleBars('Event-edit ratio',a.effects.map(e=>({label:e.concept+' · '+e.direction,value:e.event_edit_ratio||0}))),'Event insertions plus deletions divided by the original event count; may exceed one.'));
 const table=(headers,rows)=>`<div style="overflow:auto"><table><thead><tr>${headers.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(v=>`<td>${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
 host.innerHTML=`<p class="result-caption">${a.directed?'Directed':'Undirected'} · Every chart uses this run’s input. Change Graph interpretation and rerun to compare modes.</p>${![2,3].includes(a.method_version)?'<p class="result-note">Legacy cycle analysis: rerun this configuration to apply corrected undirected temporal traversal and fixed observation windows.</p>':''}${a.method_version===3?`<p class="result-note">${esc(a.reports['Sequential Cycles'].semantics)}</p>`:''}<button class="secondary" id="cycle-csv">Download cycle tables CSV</button><div class="figure-grid">${cards.join('')}</div><h3>Concept side effects and achieved changes</h3>`+table(['Intervention','Direction','Valid','Edited edges','Density change',...report.map(([n])=>n)],a.effects.map(e=>[e.concept,e.direction,e.valid,e.edited_edges,number(e.density_change),...report.map(([n])=>`${number(e.cycle_metrics[n].before)}${e.cycle_metrics[n].before_truncated?' [partial]':''} → ${number(e.cycle_metrics[n].after)}${e.cycle_metrics[n].after_truncated?' [partial]':''}`)]))+(a.method_version===3?'<h3>Paper intervention budgets</h3>'+table(['Concept','Direction','Requested edits/cycles','Applied','Resource cap','Capped'],a.effects.filter(e=>e.intervention).map(e=>[e.concept,e.direction,e.intervention.requested,e.intervention.applied,e.intervention.resource_cap,e.intervention.capped])):'')+'<h3>Observed sequential cycle witnesses</h3>'+table(['Accounts (in order)','Strict event timestamps','Duration (seconds)'],a.reports['Sequential Cycles'].panels.flatMap(p=>p.witnesses).map(w=>[w.nodes.concat(w.nodes[0]).join(' → '),w.timestamps.join(' < '),w.duration]))+'<h3>Account flows · aggregate graph</h3>'+table(a.directed?['Account','In-degree','Out-degree','Incoming raw amount','Outgoing raw amount']:['Account','Degree'],a.accounts.map(n=>a.directed?[n.node,n.in_degree,n.out_degree,financial?(n.incoming_amount??'N/A'):'N/A',financial?(n.outgoing_amount??'N/A'):'N/A']:[n.node,n.in_degree]))+a.notes.map(n=>`<p class="result-note">${esc(n)}</p>`).join('');
 if(options.prefix)host.innerHTML=host.innerHTML.replace(/(id|data-save-svg|data-save-png|data-cycle-scale)="(cycle-[^"]+)"/g,(_,attr,id)=>`${attr}="${options.prefix}${id}"`);
 host.querySelector('button[id$="cycle-csv"]').onclick=()=>{const lines=[['table','label','measure','value']];for(const [name,d] of report)lines.push(['concept',name,'normalized',d.value]);for(const [name,d] of report){for(const [i,p]of d.panels.entries()){
  for(const key of ['count','normalized','truncated'])lines.push(['cycle_panel',name+' #'+(i+1),key,p[key]]);
  if(p.time_range){lines.push(['cycle_panel',name+' #'+(i+1),'time_start',p.time_range[0]],['cycle_panel',name+' #'+(i+1),'time_end',p.time_range[1]]);}
  for(const [length,count]of Object.entries(p.lengths||{}))lines.push(['cycle_length',name+' #'+(i+1),length,count]);
  for(const [j,w]of (p.witnesses||[]).entries())lines.push(['cycle_witness',name+' #'+(j+1),'nodes',w.nodes.concat(w.nodes[0]).join(' -> ')],['cycle_witness',name+' #'+(j+1),'timestamps',w.timestamps.join(' < ')],['cycle_witness',name+' #'+(j+1),'duration',w.duration]);
 }}for(const t of a.timeline)for(const [key,value]of Object.entries(t))lines.push(['window',t.index,key,value]);for(const n of a.accounts)for(const [key,value]of Object.entries(n))lines.push(['account',n.node,key,value]);for(const e of a.effects){for(const key of ['valid','edited_edges','edge_edit_ratio','prediction_change','density_change'])lines.push(['intervention',e.concept+' '+e.direction,key,e[key]]);for(const [name,v]of Object.entries(e.cycle_metrics)){for(const [i,p]of (v.after_panels||[]).entries()){for(const key of ['count','normalized','truncated'])lines.push(['counterfactual_window',e.concept+' '+e.direction+' '+name+' #'+(i+1),key,p[key]]);if(p.time_range)lines.push(['counterfactual_window',e.concept+' '+e.direction+' '+name+' #'+(i+1),'time_start',p.time_range[0]],['counterfactual_window',e.concept+' '+e.direction+' '+name+' #'+(i+1),'time_end',p.time_range[1]]);}lines.push(['side_effect',e.concept+' '+e.direction,name+' before',v.before],['side_effect',e.concept+' '+e.direction,name+' after',v.after],['side_effect',e.concept+' '+e.direction,name+' before_truncated',v.before_truncated],['side_effect',e.concept+' '+e.direction,name+' after_truncated',v.after_truncated]);}}downloadText(lines.map(l=>l.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\n'),'cycle-research.csv','text/csv');};wireFigureDownloads(host,options.job||state.job,options.onMode||rerunFigureMode);
 host.querySelectorAll('[data-cycle-scale]').forEach(select=>select.onchange=()=>{
   const id=select.dataset.cycleScale,chart=scaled.find(c=>(options.prefix||'')+c.id===id);
   const saved=state.result;state.result=r;
   try{host.querySelector('#'+id).innerHTML=cycleBars(chart.title,chart.rows,select.value);}finally{state.result=saved;}
 });
 if(!options.prefix&&r.learned_model){const section=document.createElement('section');host.append(section);renderTransactionModel(r,section);wireFigureDownloads(section,options.job||state.job,options.onMode||rerunFigureMode);}
 } finally {state.result=previous;}
}

function rerunFigureMode(mode,givenSpec=null){
 const s=givenSpec||state.result.spec;
 $('dataset').value=s.dataset;$('model').value=s.model;$('seed').value=s.seed;$('delta').value=s.delta*100;
 $('graph-mode').value=mode;$('custom-code').value=s.custom_code||'';
 $('cycle-length').value=s.cycle_max_length||4;$('cycle-span').value=s.cycle_max_span||86400;
 $('cycle-window').value=s.cycle_window_days||60;$('cycle-stride').value=s.cycle_stride_days||30;
 $('cycle-amount').value=s.amount_strategy||'global_mean';
 document.querySelectorAll('[name=transformation]').forEach(e=>e.checked=s.transformations.includes(e.value));
 updateDescriptions();run();
}

function cycleWitnessFigure(w,directed){
 const n=w.nodes.length,points=w.nodes.map((id,i)=>({id,x:350+Math.cos(i*2*Math.PI/n-Math.PI/2)*140,y:190+Math.sin(i*2*Math.PI/n-Math.PI/2)*140}));
 let content='<defs><marker id="witness-arrow" viewBox="0 0 10 10" refX="18" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="#31958b"/></marker></defs>';
 points.forEach((a,i)=>{const b=points[(i+1)%n],x=(a.x+b.x)/2+(n===2?(b.y-a.y)/280*25:0),y=(a.y+b.y)/2;content+=n===2?`<path d="M ${a.x} ${a.y} Q ${(a.x+b.x)/2+(b.y-a.y)/280*50} ${(a.y+b.y)/2} ${b.x} ${b.y}" fill="none" stroke="#31958b" stroke-width="3" marker-end="url(#witness-arrow)"/>`:`<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#31958b" stroke-width="3" marker-end="url(#witness-arrow)"/>`;content+=`<circle cx="${x}" cy="${y}" r="12" fill="white" stroke="#31958b"/><text x="${x}" y="${y+4}" text-anchor="middle" font-size="12" fill="#29445f">${i+1}</text>`;});
 points.forEach(a=>{content+=`<circle cx="${a.x}" cy="${a.y}" r="24" fill="#4b71a5"/><text x="${a.x}" y="${a.y+5}" text-anchor="middle" fill="white" font-size="16">${esc(a.id)}</text>`;});
 content+=`<text x="80" y="390" font-size="13" font-weight="bold">Ordered transfer</text><text x="360" y="390" font-size="13" font-weight="bold">Observed timestamp (UTC)</text>`;
 points.forEach((a,i)=>{const b=points[(i+1)%n],stamp=new Date(w.timestamps[i]*1000).toISOString().replace('T',' ').slice(0,19);content+=`<text x="80" y="${416+i*24}" font-size="13"><title>${esc(a.id)} → ${esc(b.id)}</title>${i+1}: ${esc(String(a.id).slice(0,15))} → ${esc(String(b.id).slice(0,15))}</text><text x="360" y="${416+i*24}" font-size="13">${stamp}</text>`;});
 const bottom=440+n*24;
 content+=`<text x="350" y="${bottom}" text-anchor="middle" font-size="13">Duration ${w.duration} seconds · ${directed?'observed directed transfers':'time-ordered traversal of undirected projection'}</text>`;
 return svgFrame('Sequential cycle with observed event times',content,720,bottom+24);
}

function cycleComparisonFigure(before,effects){
 const series=[{label:'Original',color:'#345f92',panels:before.panels},...effects.map((e,i)=>({label:e.concept+' · '+e.direction+(e.valid?'':' [excluded]'),color:i%2?'#b56c38':'#31958b',panels:e.cycle_metrics['Window Cycles'].after_panels}))];
 const n=before.panels.length,max=Math.max(...series.flatMap(s=>s.panels.map(p=>p.normalized)),1e-9)*1.12,top=30+series.length*17,bottom=top+220,x=i=>85+620*i/Math.max(1,n-1),y=v=>bottom-v/max*220;
 let content='';
 const dx=620/Math.max(1,n-1);
 before.panels.forEach((p,i)=>{const coverage=cycleCoverage(before,p);if(coverage!==null&&coverage<.999){const left=Math.max(85,x(i)-dx/2),right=Math.min(705,x(i)+dx/2);content+=`<rect x="${left}" y="${top}" width="${right-left}" height="220" fill="#e9edf3"><title>Observed coverage: ${(coverage*100).toFixed(1)}% of the nominal window</title></rect>`;}});
 for(let i=0;i<5;i++){const value=max*i/4;content+=`<line x1="85" x2="705" y1="${y(value)}" y2="${y(value)}" stroke="#e1e9f1"/><text x="75" y="${y(value)+4}" text-anchor="end" font-size="12">${number(value)}</text>`;}
 series.forEach((s,j)=>{content+=`<line x1="85" x2="112" y1="${20+j*17}" y2="${20+j*17}" stroke="${s.color}" stroke-width="2"/><text x="120" y="${24+j*17}" font-size="12">${esc(s.label)}</text><polyline fill="none" stroke="${s.color}" stroke-width="2" ${j?'stroke-dasharray="5 3"':''} points="${s.panels.map((p,i)=>x(i)+','+y(p.normalized)).join(' ')}"/>`;s.panels.forEach((p,i)=>content+=`<circle cx="${x(i)}" cy="${y(p.normalized)}" r="3" fill="${s.color}"><title>${esc(s.label)}: window ${i+1}, ${p.count} cycles, normalized ${p.normalized}${p.truncated?' (partial)':''}</title></circle>`);});
 before.panels.forEach((p,i)=>{if(i%Math.max(1,Math.ceil(n/5))===0||i===n-1)content+=`<text x="${x(i)}" y="${bottom+24}" text-anchor="middle" font-size="11">${p.time_range?new Date(p.time_range[0]*1000).toISOString().slice(0,10):i+1}</text>`;});
 content+=`<text x="390" y="${bottom+50}" text-anchor="middle" font-size="13">Window start (UTC) · cycle count / (nodes + edges)</text>`;
 content+=`<text x="85" y="${bottom+72}" font-size="11">Shaded windows have shorter observed coverage at the data boundary.</text>`;
 return svgFrame('Fixed-window cyclicity: original and transformed',content,760,bottom+92);
}
