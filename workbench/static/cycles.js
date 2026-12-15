/* Cyclic research outputs always use the selected experiment's measured data. */
function cycleBars(title, rows) {
  const max=Math.max(...rows.map(r=>Math.abs(r.value)),1e-12), h=65+rows.length*32;
  let body='';rows.forEach((r,i)=>{const y=20+i*32;body+=`<text x="12" y="${y+15}" font-size="13">${esc(r.label)}</text><rect x="285" y="${y}" width="${Math.abs(r.value)/max*300}" height="20" fill="#31958b"/><text x="595" y="${y+15}" font-size="13">${number(r.value)}</text>`;});
  return svgFrame(title,body,760,h);
}
function renderCycleResearch(result=state.result,host=$('result-body'),options={}){
 const previous=state.result;state.result=result;
 try {
 const r=result,a=r.cycle_analysis;
 if(!a){host.innerHTML='<p>Select the transaction dataset, directed graph mode or a cycle concept, then run an experiment.</p>';return;}
 const financial=a.financial_events_available ?? (r.spec.dataset==='ethereum_bytom');
 const report=Object.entries(a.reports), cards=[];
 cards.push(figureCard('cycle-counts','Cycle concepts','Each concept uses its own observation scope.',cycleBars('Normalized cyclicity',report.map(([label,d])=>({label:label+(d.truncated?' (partial)':''),value:d.value}))),'Count / (nodes + unique edges). Search-truncated counts are lower bounds; window-limit truncation yields a partial-window mean. Excluded runs cannot support conclusions.'));
 for(const field of ['cycles','transactions','amount','reciprocity','components']){
  if(!financial&&['transactions','amount'].includes(field))continue;
  const values=a.timeline.filter(t=>t[field]!=null);
  if(values.length)cards.push(figureCard('cycle-'+field,`Window ${field}`,'Measured across the original observation windows.',cycleBars(field,values.map(t=>({label:r.trajectory[t.index]?.label||`Window ${t.index+1}`,value:t[field]}))),field==='amount'?'Raw supplied amount units; ETH conversion is unverified.':field==='components'?(a.directed?'Strongly connected components':'Connected components'):'Full numerical data available in JSON and CSV.'));
 }
 const sliding=a.reports['Window Cycles'];cards.push(figureCard('cycle-sliding','Sliding-window cyclicity',`Window ${sliding.window_seconds/86400} days · stride ${sliding.stride_seconds/86400} days`,cycleBars('Sliding-window normalized cycles',sliding.panels.map((p,i)=>({label:p.time_range?new Date(p.time_range[0]*1000).toISOString().slice(0,10):`Window ${i+1}`,value:p.normalized}))),`Basis: ${sliding.window_basis||'event_time'}. Up to ${sliding.window_limit} windows; truncated: ${sliding.truncated}. Windows keep the original observation interval during interventions.`));
 if(a.directed){for(const key of ['in_degree','out_degree',...(financial?['incoming_amount','outgoing_amount']:[])]){const top=[...a.accounts].sort((x,y)=>Number(y[key])-Number(x[key])).slice(0,12);cards.push(figureCard('cycle-account-'+key,`Account ${key.replaceAll('_',' ')}`,'Top 12 accounts by the selected structural/flow measure.',cycleBars(key,top.map(n=>({label:`Account ${n.node}`,value:Number(n[key])}))),key.includes('amount')?'Chart values use floating-point display; the account table and CSV retain exact integer strings. No fraud ranking is implied.':'Aggregate graph degrees; this is a structural ranking, not model attribution.'));}}
 const witness=a.reports['Sequential Cycles'].panels.flatMap(p=>p.witnesses)[0];
 if(witness)cards.push(figureCard('cycle-witness','Time-respecting cycle example','One observed witness; event order follows the arrows.',cycleWitnessFigure(witness,a.directed),'This is an observed structural cycle with strictly increasing timestamps. Equal circulating amounts or manipulation are not established.'));
 const lengths=report[0][1].panels[0].lengths;
 cards.push(figureCard('cycle-lengths','Cycle length distribution','Aggregated graph; unique simple cycles.',cycleBars('Projection cycle lengths',Object.entries(lengths).map(([k,value])=>({label:`Length ${k}`,value}))),`Search length limit: ${report[0][1].max_length}. Reciprocal pairs count only in directed mode.`));
 cards.push(figureCard('cycle-edits','Intervention size','Measured edits across every snapshot.',cycleBars('Edge-edit ratio',a.effects.map(e=>({label:e.concept+' · '+e.direction,value:e.edge_edit_ratio}))),'Insertions + deletions / original edge count. This is edit cost, not Gummadi sparsity.'));
 const table=(headers,rows)=>`<div style="overflow:auto"><table><thead><tr>${headers.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(v=>`<td>${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
 host.innerHTML=`<p class="result-caption">${a.directed?'Directed':'Undirected'} · Every chart uses this run’s input. Change Graph interpretation and rerun to compare modes.</p>${a.method_version!==2?'<p class="result-note">Legacy cycle analysis: rerun this configuration to apply corrected undirected temporal traversal and fixed observation windows.</p>':''}<button class="secondary" id="cycle-csv">Download cycle tables CSV</button><div class="figure-grid">${cards.join('')}</div><h3>Concept side effects and achieved changes</h3>`+table(['Intervention','Direction','Valid','Edited edges','Density change',...report.map(([n])=>n)],a.effects.map(e=>[e.concept,e.direction,e.valid,e.edited_edges,number(e.density_change),...report.map(([n])=>`${number(e.cycle_metrics[n].before)}${e.cycle_metrics[n].before_truncated?' [partial]':''} → ${number(e.cycle_metrics[n].after)}${e.cycle_metrics[n].after_truncated?' [partial]':''}`)]))+'<h3>Observed sequential cycle witnesses</h3>'+table(['Accounts (in order)','Strict event timestamps','Duration (seconds)'],a.reports['Sequential Cycles'].panels.flatMap(p=>p.witnesses).map(w=>[w.nodes.concat(w.nodes[0]).join(' → '),w.timestamps.join(' < '),w.duration]))+'<h3>Account flows · aggregate graph</h3>'+table(a.directed?['Account','In-degree','Out-degree','Incoming raw amount','Outgoing raw amount']:['Account','Degree'],a.accounts.map(n=>a.directed?[n.node,n.in_degree,n.out_degree,financial?(n.incoming_amount??'N/A'):'N/A',financial?(n.outgoing_amount??'N/A'):'N/A']:[n.node,n.in_degree]))+a.notes.map(n=>`<p class="result-note">${esc(n)}</p>`).join('');
 if(options.prefix)host.innerHTML=host.innerHTML.replace(/(id|data-save-svg|data-save-png)="(cycle-[^"]+)"/g,(_,attr,id)=>`${attr}="${options.prefix}${id}"`);
 host.querySelector('button[id$="cycle-csv"]').onclick=()=>{const lines=[['table','label','measure','value']];for(const [name,d] of report)lines.push(['concept',name,'normalized',d.value]);for(const t of a.timeline)for(const [key,value]of Object.entries(t))lines.push(['window',t.index,key,value]);for(const n of a.accounts)for(const [key,value]of Object.entries(n))lines.push(['account',n.node,key,value]);for(const e of a.effects){for(const key of ['valid','edited_edges','edge_edit_ratio','prediction_change','density_change'])lines.push(['intervention',e.concept+' '+e.direction,key,e[key]]);for(const [name,v]of Object.entries(e.cycle_metrics)){lines.push(['side_effect',e.concept+' '+e.direction,name+' before',v.before],['side_effect',e.concept+' '+e.direction,name+' after',v.after],['side_effect',e.concept+' '+e.direction,name+' before_truncated',v.before_truncated],['side_effect',e.concept+' '+e.direction,name+' after_truncated',v.after_truncated]);}}downloadText(lines.map(l=>l.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\n'),'cycle-research.csv','text/csv');};wireFigureDownloads(host,options.job||state.job,options.onMode||rerunFigureMode);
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
 points.forEach((a,i)=>{const b=points[(i+1)%n],t=new Date(w.timestamps[i]*1000).toISOString().replace('T',' ').slice(0,19);content+=`<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#31958b" stroke-width="3" marker-end="url(#witness-arrow)"/><text x="${(a.x+b.x)/2}" y="${(a.y+b.y)/2-12}" text-anchor="middle" font-size="12" fill="#29445f">${i+1}: ${esc(t)} UTC</text>`;});
 points.forEach(a=>{content+=`<circle cx="${a.x}" cy="${a.y}" r="24" fill="#4b71a5"/><text x="${a.x}" y="${a.y+5}" text-anchor="middle" fill="white" font-size="16">${esc(a.id)}</text>`;});
 content+=`<text x="350" y="385" text-anchor="middle" font-size="14">Duration ${w.duration} seconds · ${directed?'observed directed transfers':'time-ordered traversal of undirected projection'}</text>`;
 return svgFrame('Sequential cycle with observed event times',content,720,410);
}
